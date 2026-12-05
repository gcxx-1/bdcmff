"""状态台账：追加写 jsonl，重跑时按 key 去重。"""

from __future__ import annotations

import json
import time
from pathlib import Path


def make_key(archive: str, size: int, mtime: float) -> str:
    return f"{archive}|{size}|{int(mtime)}"


class Manifest:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._state: dict[str, dict] = {}
        self.load()

    def load(self) -> None:
        self._state.clear()
        if not self.path.exists():
            return
        try:
            text = self.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            key = rec.get("key")
            if key:
                self._state[key] = rec

    def get(self, archive: str, size: int, mtime: float) -> dict | None:
        return self._state.get(make_key(archive, size, mtime))

    def status(self, archive: str, size: int, mtime: float) -> str:
        rec = self.get(archive, size, mtime)
        return (rec or {}).get("status", "")

    def put(self, record: dict) -> None:
        record.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%S"))
        self._state[record["key"]] = record
        try:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for rec in self._state.values():
            s = rec.get("status", "?")
            out[s] = out.get(s, 0) + 1
        return out
