from __future__ import annotations

import json
from pathlib import Path

from tiktok_scraper.models import Run


def write_output(run: Run, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path
