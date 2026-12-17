import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SRC = str(Path(__file__).resolve().parent.parent / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


class Project(unittest.TestCase):
    """A temp project with `bl init` already run; `bl(...)` runs the CLI there."""

    prefix = "ACME"

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.bl("init", "--prefix", self.prefix)

    def bl(self, *args: str, ok: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        e = {**os.environ, "PYTHONPATH": SRC, **(env or {})}
        for k in ("BL_INDEX", "BL_ARCHIVE", "BL_PREFIX", "BL_CONFIG"):
            if not env or k not in env:
                e.pop(k, None)
        p = subprocess.run([sys.executable, "-m", "bl", *args], cwd=self.root, env=e, capture_output=True, text=True)
        if ok and p.returncode != 0:
            self.fail(f"bl {' '.join(args)} exited {p.returncode}: {p.stderr}")
        if not ok and p.returncode == 0:
            self.fail(f"bl {' '.join(args)} should have failed: {p.stdout}")
        return p

    def add(self, title: str = "A ticket", rice: str = "3,3,3,3", **extra: str) -> str:
        args = ["add", "--title", title, "--area", "core", "--kind", extra.pop("kind", "bug"),
                "--severity", extra.pop("severity", "medium"), "--problem", "p", "--rice", rice]
        for k, v in extra.items():
            args += [f"--{'class' if k == 'cls' else k.replace('_', '-')}", v]
        out = self.bl(*args).stdout
        return out.split()[1].rstrip(":")

    @property
    def index(self) -> Path:
        return self.root / "docs" / "backlog" / "index.jsonl"

    def rows(self) -> list[dict[str, object]]:
        return [json.loads(line) for line in self.index.read_text().splitlines() if line.strip()]
