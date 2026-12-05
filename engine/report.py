"""报表输出：CSV 用 utf-8-sig，Excel 双击不乱码。"""

from __future__ import annotations

import csv
from pathlib import Path


def write_csv(path: str | Path, rows: list[dict], columns: list[str] | None = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return path
    cols = columns or list(rows[0].keys())
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: _cell(row.get(k, "")) for k in cols})
    return path


def _cell(v):
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, bytes):
        return v.decode("utf-8", "replace")
    return v
