"""Execute an explicitly selected fixture script with its siblings and Percept available for import."""
from pathlib import Path
import runpy
import sys


def main():
    script = Path(sys.argv.pop(1)).resolve(strict=True)
    sys.path.insert(0, str(script.parent))
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
