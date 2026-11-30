"""Read pinned browser dependencies and exchange trusted fixture measurements."""
import json
from pathlib import Path
from queue import Empty, Queue
import subprocess
from threading import Thread

from .core import ROOT
from .decklab import PIN


def playwright_dependency(decklab: Path):
    review_dir = Path('decklab', 'ui_review')
    module = decklab.resolve() / review_dir / 'node_modules' / 'playwright-core'
    lock = subprocess.check_output(['git', '-C', str(decklab), 'show',
                                    f'{PIN}:{review_dir.as_posix()}/package-lock.json'],
                                   encoding='utf-8', timeout=30)
    expected = json.loads(lock)['packages']['node_modules/playwright-core']['version']
    installed = json.loads((module / 'package.json').read_text(encoding='utf-8'))['version']
    if installed != expected:
        raise ValueError(f'Local playwright-core {installed} differs from pinned {expected}')
    return module, installed


class SceneWorker:
    """Own one offline browser worker. Send one request at a time from the trusted broker."""

    def __init__(self, script: str, module: Path, browser: Path | None):
        self.command = ['node', str(ROOT / 'percept' / script), str(module)]
        if browser:
            self.command.append(str(browser.resolve(strict=True)))
        self.lines = Queue()

    def __enter__(self):
        self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        encoding='utf-8', bufsize=1)
        self.reader = Thread(target=self._read_lines, daemon=True)
        self.reader.start()
        return self

    def _read_lines(self):
        try:
            for line in self.process.stdout:
                self.lines.put(line)
        finally:
            self.lines.put(None)

    def request(self, operation, **fields):
        self.process.stdin.write(json.dumps(dict(operation=operation, **fields), allow_nan=False) + '\n')
        self.process.stdin.flush()
        try:
            line = self.lines.get(timeout=45)
        except Empty as exc:
            raise TimeoutError(f'Browser worker timed out during {operation}') from exc
        if line is None:
            raise RuntimeError(f'Browser worker exited during {operation}')
        reply = json.loads(line)
        if reply.get('ok') is not True:
            raise RuntimeError(f'Browser operation {operation} failed: {reply.get("error", "unknown error")}')
        return reply['value']

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            try:
                self.process.stdin.close()
            except BrokenPipeError:
                pass
            try:
                status = self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
                if exc_type is None:
                    raise RuntimeError('Browser worker did not dispose on EOF')
                return
            if status and exc_type is None:
                raise RuntimeError(f'Browser worker exited with status {status}')
        finally:
            self.reader.join(timeout=5)
            self.process.stdout.close()
