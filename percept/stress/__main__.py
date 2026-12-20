"""CLI entrypoint for `python -m percept.stress`."""

from .runner import main

if __name__ == "__main__":
    raise SystemExit(main())
