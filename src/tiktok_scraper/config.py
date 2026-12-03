from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


def default_output_path(keyword: str, now: datetime | None = None) -> Path:
    now = now or datetime.now()
    slug = re.sub(r"[^\w-]+", "_", keyword.strip().lower()).strip("_") or "query"
    return Path("output") / f"tiktok_{slug}_{now:%Y%m%d_%H%M%S}.json"


# TikTok renders only 6 result cards for guests; posts beyond that cannot be opened for comments
MAX_VIDEOS = 5


@dataclass
class Config:
    keyword: str = "travel"
    videos: int = 5
    output: Path | None = None
    headless: bool = False
    # TikTok answers bundled Chromium with empty search bodies; installed Chrome gets data
    browser_channel: str = "chrome"
    profile_dir: Path = field(default_factory=lambda: Path(".browser-profile"))
    captcha_timeout: int = 300
    more_comments: bool = False
    max_extra_comment_batches: int = 3
    slow_mo: int = 0
    verbose: bool = False
    locale: str = "en-US"

    nav_timeout_ms: int = 45_000
    api_timeout_ms: int = 25_000
    disabled_comments_wait_ms: int = 2_000
    content_warning_check_ms: int = 6_000
    typing_delay_ms: int = 0  # 0 = paste the keyword at once
    human_pause_ms: tuple[int, int] = (500, 1_500)
    wait_home_feed: bool = True
    # A distrusted device id gets empty search bodies: restart the flow, then switch to a fresh profile
    search_rounds: int = 2
    backoff_base_s: float = 3.0
    backoff_cap_s: float = 30.0
    profile_attempts: int = 3
    keep_distrusted_profiles: int = 3

    def apply_careful(self) -> None:
        self.typing_delay_ms = 120
        self.human_pause_ms = (2_500, 4_500)

    def apply_fast(self) -> None:
        self.human_pause_ms = (0, 0)
        self.wait_home_feed = False

    def resolved_output(self) -> Path:
        return self.output or default_output_path(self.keyword)
