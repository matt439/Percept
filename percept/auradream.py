"""Run a pinned AuraDream gallery workflow in a fresh, synthetic fixture."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
from zipfile import ZipFile

from .auradream_tasks import GALLERY_RENDERING, GALLERY_ROUTES_640, TASKS
from .core import ROOT
from .demo import BASELINE, NARROW, load_persona

PIN = "59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe"
SUITE = "percept-qualification"
PLAYWRIGHT_VERSION = "1.65.0"
RUNTIME_PATHS = ("backend", "web", "tools/fake_server.py", "tests/fakes.py", "docs/usage.md", "pyproject.toml", "uv.lock")


def argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auradream", type=Path, required=True, help="local checkout containing the pinned commit")
    parser.add_argument("--revision", default=PIN, help="full application Git commit for a revision comparison")
    parser.add_argument("--fixture-python", default=sys.executable, help="AuraDream's development Python")
    parser.add_argument("--output", type=Path, required=True, help="new evidence directory outside the source checkout")
    parser.add_argument("--playwright", type=Path, help="directory of the installed playwright-core package")
    parser.add_argument("--browser", type=Path, help="Chrome, Chromium or Edge executable")
    parser.add_argument("--task", choices=tuple(TASKS), required=True)
    parser.add_argument("--layout", help="layout to measure (defaults to the selected task's baseline)")
    profiles = sorted({profile for task in TASKS.values() for profile in task.profiles})
    renderings = sorted({rendering for task in (*TASKS.values(), GALLERY_RENDERING) for rendering in task.renderings})
    strategies = sorted({strategy for task in TASKS.values() for strategy in task.strategies})
    parser.add_argument("--policy", choices=profiles, required=True)
    parser.add_argument("--rendering", choices=renderings, default="default")
    parser.add_argument("--viewport-width", choices=(640, 960), type=int,
                        help="measure gallery Restore at this CSS-pixel width and a fixed height of 720")
    parser.add_argument("--scan-strategy", choices=strategies, default="coverage")
    parser.add_argument("--max-looks", type=int)
    parser.add_argument("--recovery-condition", choices=("uninterrupted", "interrupted"),
                        help="measure a gallery Restore search with or without a task interruption")
    parser.add_argument("--recovery-lifetime", choices=("timed", "persistent"),
                        help="exercise the native gallery Restore button with the scheduled fixture clock")
    parser.add_argument("--timing-schedule", choices=("before", "delayed"))
    parser.add_argument("--conformance", action="store_true", help="run the adapter conformance policy")
    parser.add_argument("--broken-fixture", action="store_true", help="omit the requested placement")
    return parser


def _browser(explicit):
    if explicit:
        return Path(explicit).resolve(strict=True)
    names = ("google-chrome", "chromium", "chromium-browser", "google-chrome-stable", "chrome", "msedge")
    paths = [Path(p) for name in names if (p := shutil.which(name))]
    for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if root := os.environ.get(name):
            paths += [Path(root, tail) for tail in ("Google/Chrome/Application/chrome.exe",
                                                    "Microsoft/Edge/Application/msedge.exe")]
    paths += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
              Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")]
    for path in paths:
        if path.is_file():
            return path.resolve()
    raise ValueError("Install a local Chrome/Chromium browser or pass --browser")


def _playwright(explicit):
    location = explicit or os.environ.get("PERCEPT_PLAYWRIGHT")
    if location is None:
        result = subprocess.run(["node", "-p", "require.resolve('playwright-core/package.json')"],
                                cwd=ROOT, capture_output=True, text=True, timeout=10)
        if result.returncode:
            raise ValueError("Pass --playwright with the directory containing playwright-core " + PLAYWRIGHT_VERSION)
        location = Path(result.stdout.strip()).parent
    path = Path(location).resolve(strict=True)
    package = json.loads((path / "package.json").read_bytes())
    if (package.get("name"), package.get("version")) != ("playwright-core", PLAYWRIGHT_VERSION):
        raise ValueError(f"Expected playwright-core {PLAYWRIGHT_VERSION} in {path}")
    return path


def _archive(checkout, revision, scratch):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("--revision must be a full lowercase Git commit SHA")
    git = ["git", "-C", str(checkout)]
    commit = subprocess.check_output([*git, "rev-parse", "--verify", revision + "^{commit}"], text=True, timeout=15)
    if commit.strip() != revision:
        raise ValueError("The requested revision does not identify a commit")
    archive, snapshot = scratch / "source.zip", scratch / "source"
    subprocess.run([*git, "archive", "--format=zip", "-o", str(archive), revision, "--", *RUNTIME_PATHS],
                   check=True, timeout=60)
    with ZipFile(archive) as source:
        source.extractall(snapshot)
    tree = subprocess.check_output([*git, "rev-parse", revision + "^{tree}"], text=True, timeout=15).strip()
    return snapshot, tree


def _source_digest(snapshot):
    digest = sha256()
    for path in sorted(p for p in snapshot.rglob("*") if p.is_file()):
        digest.update(path.relative_to(snapshot).as_posix().encode("utf-8") + b"\0")
        digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _environment(scratch):
    names = ("PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "SYSTEMDRIVE",
             "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "LANG", "LC_ALL",
             "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH")
    env = {key: os.environ[key] for key in names if key in os.environ}
    for key in ("TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "XDG_CACHE_HOME"):
        env[key] = str(scratch / "runtime")
    (scratch / "runtime").mkdir()
    return dict(env, PYTHONNOUSERSITE="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
                HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", CUDA_VISIBLE_DEVICES="")


def _descendants(proc):
    import psutil
    try:
        return proc.children(recursive=True)
    except psutil.NoSuchProcess:
        return []


def _stop(proc, observed):
    """Dispose children observed while their parent was owned, including Chromium's separate groups."""
    import psutil
    if proc is None:
        return True
    processes = set(observed) | set(_descendants(proc)) | {proc}
    for member in processes:
        try:
            member.kill()  # psutil checks process identity before signalling.
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(processes, timeout=8)
    return not alive


def _ready(proc, scratch, seconds=100):
    deadline = monotonic() + seconds
    path = scratch / "server-ready.json"
    client = build_opener(ProxyHandler({}))
    while proc.poll() is None and monotonic() < deadline:
        if path.exists():
            info = json.loads(path.read_bytes())
            # A Windows venv executable may own a second Python process.
            owned = {proc.pid, *(p.pid for p in _descendants(proc))}
            if info["pid"] not in owned or type(info["port"]) != int or not 0 < info["port"] <= 65535:
                raise ValueError("Fake server did not own its announced loopback socket")
            url = f"http://127.0.0.1:{info['port']}"
            try:
                with client.open(url + "/api/status", timeout=.5) as response:
                    if response.status == 200:
                        return url, info
            except (URLError, TimeoutError, ConnectionError):
                pass
        sleep(.1)
    raise RuntimeError("Fake server exited or timed out before readiness")


def _wait_worker(worker, server, scratch, url, server_info, observed, callback):
    marker = scratch / "browser-ready"
    deadline = monotonic() + 130
    while worker.poll() is None:
        if server.poll() is not None:
            raise RuntimeError("Fake server exited during the episode")
        if monotonic() >= deadline:
            raise RuntimeError("Timed out waiting for the browser episode")
        children = _descendants(worker)
        observed.update(children)
        if callback and marker.is_file():
            ready = dict(server_pid=server_info["pid"], worker_pid=worker.pid, scratch=scratch, base_url=url)
            browser_pid = json.loads(marker.read_bytes()).get("browser_pid")
            if browser_pid and browser_pid in {p.pid for p in children}:
                ready["browser_pid"] = browser_pid
            callback(ready)
            (scratch / "browser-continue").touch()
            callback = None
        sleep(.15)
    return worker.returncode


def run_episode(args, *, on_ready=None):
    task = TASKS[args.task]
    if args.layout is None:
        args.layout = task.baseline
    condition = getattr(args, "recovery_condition", None)
    width = getattr(args, "viewport_width", None)
    lifetime = getattr(args, "recovery_lifetime", None)
    schedule = getattr(args, "timing_schedule", None)
    if lifetime is not None or schedule is not None:
        if (lifetime not in ("timed", "persistent") or schedule not in ("before", "delayed")
                or (args.task, args.layout, args.policy, args.rendering, args.scan_strategy)
                != ("gallery-restore", "native", "reference", "default", "coverage")
                or args.conformance or args.broken_fixture or width is not None or condition is not None
                or args.max_looks is not None):
            raise ValueError("A recovery lifetime and timing schedule require the native reference gallery comparison")
    if width is not None:
        if args.conformance or condition is not None:
            raise ValueError("--viewport-width requires an uninterrupted deterministic gallery comparison")
        if args.task == "gallery-restore" and width in (640, 960):
            task = GALLERY_RENDERING
        elif args.task == "gallery-routes" and width == 640:
            task = GALLERY_ROUTES_640
        else:
            raise ValueError("Unsupported gallery task and viewport width")
    if condition is not None and (args.task != "gallery-restore" or args.conformance
                                  or condition not in ("uninterrupted", "interrupted")):
        raise ValueError("--recovery-condition requires the deterministic gallery-restore task")
    for value, choices, label in ((args.layout, task.layouts, "layout"), (args.policy, task.profiles, "policy"),
                                  (args.rendering, task.renderings, "rendering"),
                                  (args.scan_strategy, task.strategies, "scan strategy")):
        if value not in choices:
            raise ValueError(f"{task.id} supports {label} {', '.join(choices)}")
    if args.max_looks is not None:
        limit = load_persona(NARROW if args.policy == "narrow" else BASELINE)["run_budget"]["max_looks"]
        if not 1 <= args.max_looks <= limit:
            raise ValueError(f"--max-looks must be between 1 and {limit}")
    return run_fixture(args, on_ready=on_ready)


def run_fixture(args, *, on_ready=None, bin_order=None, bin_caption_placement=None, record_wheel_targets=False):
    """Archive one pin, run its own fake server and dispose the owned process tree."""
    try:
        import psutil
    except ImportError as exc:
        raise ValueError("Install psutil==7.2.2 in Percept's Python for disposable fixture cleanup") from exc
    checkout, output = args.auradream.resolve(strict=True), args.output.absolute()
    if (output.resolve().is_relative_to(checkout) or
            any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (output, *output.parents))):
        raise ValueError("Choose a fresh evidence directory outside AuraDream without directory links")
    width = getattr(args, "viewport_width", None)
    condition = getattr(args, "recovery_condition", None)
    lifetime = getattr(args, "recovery_lifetime", None)
    schedule = getattr(args, "timing_schedule", None)
    worker_script = "auradream_worker.cjs"
    if bin_caption_placement is not None and (
            bin_order is None or bin_caption_placement not in ("overlay", "below") or args.layout != "previous"):
        raise ValueError("Bin caption placement requires a seeded bin and the previous return position")
    if record_wheel_targets and bin_caption_placement is None:
        raise ValueError("A wheel target comparison requires a caption placement")
    if bin_order is not None:
        if bin_order not in ("fixed", "farther") or args.task != "bin-return":
            raise ValueError("Unexpected bin return fixture")
        worker_script = "bin_return_worker.cjs"
    browser, module = _browser(args.browser), _playwright(args.playwright)
    node = shutil.which("node")
    if node is None:
        raise ValueError("Node.js is required")
    evidence = output / SUITE
    output.mkdir(parents=True, exist_ok=False)
    evidence.mkdir()
    cleanup = dict(complete=False, browsers_closed=False, server_stopped=False, fixture_temporary_data_removed=False)
    report = dict(completed=False, interrupted=False, source=dict(pinned_archive_commit=args.revision),
                  source_changed_during_run=None, cleanup=cleanup)
    code, scratch, observed = 1, None, set()
    try:
        with TemporaryDirectory(prefix="percept-aura-") as tmp:
            scratch = Path(tmp)
            snapshot, tree = _archive(checkout, args.revision, scratch)
            digest = _source_digest(snapshot)
            report["source"].update(digest=digest, tree=tree)
            env = _environment(scratch)
            if bin_order is not None:
                env["PERCEPT_BIN_ORDER"] = bin_order
            if bin_caption_placement is not None:
                env["PERCEPT_BIN_CAPTION_PLACEMENT"] = bin_caption_placement
            if record_wheel_targets:
                env["PERCEPT_RECORD_WHEEL_TARGETS"] = "1"
            options = dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == "nt" else dict(start_new_session=True)
            server = worker = None
            try:
                cmd = [str(args.fixture_python), str(ROOT / "percept" / "auradream_server.py"), str(scratch), str(snapshot)]
                server = psutil.Popen(cmd, cwd=snapshot, env=env, stdin=subprocess.DEVNULL, **options)
                url, info = _ready(server, scratch)
                report["toolchain"] = dict(fixture_python=info["python"], fixture_packages_sha256=info["packages_sha256"],
                                           fixture_sources_sha256={path: sha256((snapshot / path).read_bytes()).hexdigest()
                                                                   for path in ("tools/fake_server.py", "tests/fakes.py")},
                                           playwright=PLAYWRIGHT_VERSION, node=subprocess.check_output(
                                               [node, "--version"], text=True, timeout=10).strip())
                # Windows Chrome consults USERPROFILE to identify and refuse its default
                # profile. Playwright creates the actual browser profile under scratch TEMP.
                if os.name == "nt":
                    env["USERPROFILE"] = os.environ["USERPROFILE"]
                env.update(PERCEPT_BASE_URL=url, PERCEPT_OUTPUT=str(evidence), PERCEPT_BROWSER=str(browser),
                           PERCEPT_PLAYWRIGHT=str(module), PERCEPT_TASK=args.task, PERCEPT_LAYOUT=args.layout,
                           PERCEPT_FIXTURE_LAYOUT=TASKS[args.task].baseline if args.broken_fixture else args.layout,
                           PERCEPT_POLICY=args.policy, PERCEPT_SCAN_STRATEGY=args.scan_strategy,
                           PERCEPT_RENDERING=args.rendering, PERCEPT_ROOT=str(ROOT), PERCEPT_PYTHON=sys.executable,
                           PERCEPT_SCRATCH=str(scratch))
                if args.max_looks is not None:
                    env["PERCEPT_MAX_LOOKS"] = str(args.max_looks)
                if width is not None:
                    env["PERCEPT_VIEWPORT_WIDTH"] = str(width)
                if condition is not None:
                    env["PERCEPT_RECOVERY_CONDITION"] = condition
                if lifetime is not None:
                    from .recovery_timing_plan import EXPIRY_MS, SCHEDULES
                    env["PERCEPT_RECOVERY_TIMING"] = json.dumps({
                        "variant": lifetime, "schedule": schedule, "expiry_ms": EXPIRY_MS, **SCHEDULES[schedule],
                    })
                if args.conformance:
                    env["PERCEPT_CONFORMANCE"] = "1"
                if on_ready:
                    env["PERCEPT_READY_ACK"] = "1"
                worker = psutil.Popen([node, str(ROOT / "percept" / worker_script)],
                                      cwd=ROOT, env=env, stdin=subprocess.DEVNULL, **options)
                code = _wait_worker(worker, server, scratch, url, info, observed, on_ready)
                summary = json.loads((evidence / "summary.json").read_bytes())
                report["completed"] = summary["completed"] is True
            finally:
                cleanup["browsers_closed"] = _stop(worker, observed)
                if server is not None and server.poll() is None:
                    (scratch / "stop-server").touch()
                    try:
                        server.wait(timeout=6)
                    except (psutil.TimeoutExpired, subprocess.TimeoutExpired):
                        pass
                cleanup["server_stopped"] = _stop(server, set())
                report["source_changed_during_run"] = _source_digest(snapshot) != digest
    except KeyboardInterrupt:
        report["interrupted"] = True
        code = 130
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError, psutil.Error) as exc:
        report["error"] = str(exc)
        print(f"AuraDream fixture failed: {exc}", file=sys.stderr)
        code = 1
    finally:
        cleanup["fixture_temporary_data_removed"] = scratch is not None and not scratch.exists()
        cleanup["complete"] = all(cleanup[key] for key in ("browsers_closed", "server_stopped",
                                                          "fixture_temporary_data_removed"))
        (output / "run.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if code == 0 and (not report["completed"] or not cleanup["complete"] or report["source_changed_during_run"]):
        return 1
    return code


def main(argv=None):
    parser = argument_parser()
    args = parser.parse_args(argv)

    def interrupt(signum, frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, interrupt)
    try:
        return run_episode(args)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"AuraDream fixture failed: {exc}\n")
    finally:
        signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    raise SystemExit(main())
