"""Run the archived app's fake server on a socket owned by this fixture."""
from hashlib import sha256
from contextlib import closing
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import runpy
import socket
import sqlite3
import sys
from threading import Thread
from time import sleep


def main():
    import uvicorn

    scratch, snapshot = map(Path, sys.argv[1:])
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

        def serve(app, **kwargs):
            if kwargs.get("host") != "127.0.0.1" or kwargs.get("port") != port:
                raise ValueError("Fake server requested an unexpected listening address")
            # Created time is visible in the lightbox. Give the two real fake-server
            # records the same reproducible creation dates in every disposable gallery.
            with closing(sqlite3.connect(scratch / "data" / "auradream.db")) as database, database:
                for seed in (1, 2):
                    count = database.execute(
                        "UPDATE images SET created_at=? WHERE job_id='planted' AND seed=?",
                        (f"2025-01-06T12:00:0{seed}+00:00", seed),
                    ).rowcount
                    if count != 1:
                        raise ValueError("Expected one synthetic gallery image for each seed")
            if order := os.environ.get("PERCEPT_BIN_ORDER"):
                from bin_return_seed import seed_bin
                seed_bin(scratch, order)
            config = uvicorn.Config(app, **kwargs)
            server = uvicorn.Server(config)

            def stop_when_requested():
                while not (scratch / "stop-server").exists():
                    sleep(.1)
                server.should_exit = True

            Thread(target=stop_when_requested, daemon=True).start()
            distributions = sorted((d.metadata["Name"].lower(), d.version) for d in importlib.metadata.distributions())
            ready = dict(port=port, pid=os.getpid(), python=platform.python_version(),
                         packages_sha256=sha256(json.dumps(distributions).encode()).hexdigest())
            path = scratch / "server-ready.json"
            path.with_suffix(".tmp").write_text(json.dumps(ready), encoding="utf-8")
            path.with_suffix(".tmp").replace(path)
            server.run(sockets=[listener])

        # The app retains its real routes, fake backend, seed data and lifespan.
        # Supplying the already-bound socket avoids racing other concurrent fixtures.
        uvicorn.run = serve
        script = snapshot / "tools" / "fake_server.py"
        sys.argv = [str(script), "--port", str(port), "--data", str(scratch / "data")]
        runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
