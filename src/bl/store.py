"""Reading and writing the JSONL index, with an exclusive lock for writers."""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
from collections.abc import Iterator
from pathlib import Path

from .config import Config
from .model import BlError, Ticket


class Store:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg

    def load(self, path: Path | None = None) -> list[Ticket]:
        p = path or self.cfg.index
        rows: list[Ticket] = []
        if not p.exists():
            return rows
        with open(p, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as e:
                    raise BlError(f"{p}:{n}: invalid JSON: {e}") from None
                if not isinstance(row, dict):
                    raise BlError(f"{p}:{n}: expected a JSON object per line, got {type(row).__name__}")
                rows.append(row)
        return rows

    def require_index(self) -> None:
        if not self.cfg.index.exists():
            raise BlError(f"{self.cfg.index} does not exist (run `bl init`, or check bl.toml and BL_INDEX)")

    def load_archive(self) -> list[Ticket]:
        return self.load(self.cfg.archive)

    def dump(self, rows: list[Ticket], path: Path | None = None) -> None:
        p = Path(os.path.realpath(path or self.cfg.index))  # keep a symlinked index pointing at its target
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.tmp.{os.getpid()}")
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                for o in rows:
                    f.write(json.dumps(o, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, p)
        finally:
            if tmp.exists():
                tmp.unlink()

    @contextlib.contextmanager
    def lock(self) -> Iterator[None]:
        """Exclusive lock for a whole read-modify-write, so two writers cannot hand out one id."""
        lock_path = self.cfg.index.with_name(self.cfg.index.name + ".lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_path, "a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    def id_num(self, bid: str) -> int:
        m = self.cfg.id_re.fullmatch(bid)
        return int(m.group(1)) if m else -1

    def next_id(self, rows: list[Ticket]) -> str:
        n = max((self.id_num(str(o.get("id", ""))) for o in rows if self.id_num(str(o.get("id", ""))) >= 0), default=0)
        return f"{self.cfg.prefix}-{n + 1:03d}"

    def find(self, rows: list[Ticket], bid: str) -> Ticket:
        for o in rows:
            if o.get("id") == bid:
                return o
        raise BlError(f"{bid} not found")

    def spec_path(self, spec: str) -> Path:
        """A spec with a slash is root-relative; a bare filename lives in the backlog dir."""
        return self.cfg.root / spec if "/" in spec else self.cfg.backlog_dir / spec
