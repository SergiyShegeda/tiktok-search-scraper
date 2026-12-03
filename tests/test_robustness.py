from pathlib import Path

from tiktok_scraper.browser import classify_launch_error, is_browser_closed
from tiktok_scraper.config import Config
from tiktok_scraper.parsers import comments_turned_off
from tiktok_scraper.scraper import Scraper, backoff_delay


def test_launch_error_classification():
    assert classify_launch_error("Opening in existing browser session. ...") == "in_use"
    assert (
        classify_launch_error("Chromium distribution 'chrome' is not found at /Applications/...") == "missing"
    )
    assert classify_launch_error("net::ERR_INTERNET_DISCONNECTED") is None


def test_browser_closed_detection():
    class TargetClosedError(Exception):
        pass

    assert is_browser_closed(TargetClosedError("x"))
    assert is_browser_closed(RuntimeError("Target page, context or browser has been closed"))
    assert is_browser_closed(RuntimeError("Locator.count: Target crashed"))
    assert not is_browser_closed(RuntimeError("timeout"))


def test_comments_turned_off_by_item_control():
    item = {"itemCommentStatus": 0, "stats": {"commentCount": 7}, "item_control": {"can_comment": False}}
    assert comments_turned_off(item)
    assert not comments_turned_off({**item, "item_control": {"can_comment": True}})


def test_archived_profiles_are_pruned(tmp_path: Path):
    profile = tmp_path / ".browser-profile"
    for ts in ("20260101_000000_000000", "20260102_000000_000000", "20260103_000000_000000"):
        (tmp_path / f".browser-profile.distrusted-{ts}").mkdir()
    profile.mkdir()
    scraper = Scraper(Config(profile_dir=profile, keep_distrusted_profiles=2))

    archived = scraper._archive_profile()

    remaining = sorted(p.name for p in tmp_path.iterdir())
    assert not profile.exists()
    assert remaining == [".browser-profile.distrusted-20260103_000000_000000", archived.name]


def test_backoff_delay_is_exponential_jittered_and_capped():
    for attempt, (low, high) in {1: (1.5, 3.0), 2: (3.0, 6.0), 3: (6.0, 12.0), 6: (15.0, 30.0)}.items():
        delays = [backoff_delay(attempt, base_s=3.0, cap_s=30.0) for _ in range(200)]
        assert all(low <= d <= high for d in delays)
        assert len({round(d, 3) for d in delays}) > 1


def test_videos_option_is_limited_to_five(capsys):
    from tiktok_scraper.cli import EXIT_FATAL, main

    assert main(["--videos", "6"]) == EXIT_FATAL
    assert main(["--videos", "0"]) == EXIT_FATAL
    assert "between 1 and 5" in capsys.readouterr().err
