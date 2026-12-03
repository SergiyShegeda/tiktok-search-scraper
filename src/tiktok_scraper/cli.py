from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from tiktok_scraper.config import MAX_VIDEOS, Config
from tiktok_scraper.scraper import Scraper

EXIT_OK, EXIT_FATAL, EXIT_PARTIAL, EXIT_INTERRUPTED = 0, 1, 2, 130


def build_parser() -> argparse.ArgumentParser:
    d = Config()
    p = argparse.ArgumentParser(
        prog="tiktok-scraper",
        description="Search TikTok, open the 'Videos' tab and collect the first N posts and their comments "
        "from intercepted TikTok web API responses.",
    )
    p.add_argument("--keyword", default=d.keyword, help=f"search query (default: {d.keyword!r})")
    p.add_argument(
        "--videos", type=int, default=d.videos, help=f"posts to collect, 1-{MAX_VIDEOS} (default: {d.videos})"
    )
    p.add_argument(
        "--output", type=Path, help="result JSON path (default: output/tiktok_<keyword>_<ts>.json)"
    )
    p.add_argument("--headless", action="store_true", help="run without a window (captcha can't be solved)")
    p.add_argument(
        "--browser-channel",
        default=d.browser_channel,
        choices=["chrome", "msedge", "chromium"],
        help="browser to drive (default: installed Google Chrome; 'chromium' = Playwright's bundled build)",
    )
    p.add_argument("--profile-dir", type=Path, default=d.profile_dir, help="persistent browser profile dir")
    p.add_argument(
        "--captcha-timeout", type=int, default=d.captcha_timeout, help="seconds to wait for a human"
    )
    p.add_argument("--more-comments", action="store_true", help="also load further comment batches (scroll)")
    pace = p.add_mutually_exclusive_group()
    pace.add_argument(
        "--careful",
        action="store_true",
        help="slower human-like pacing (2.5-4.5 s pauses, 120 ms/key); use if captchas appear often",
    )
    pace.add_argument(
        "--fast",
        action="store_true",
        help="no human pauses and no wait for the home feed (~2 s faster, higher captcha risk)",
    )
    p.add_argument("--locale", default=d.locale, help=f"browser UI locale (default: {d.locale})")
    p.add_argument("--slow-mo", type=int, default=d.slow_mo, help="Playwright slow motion in ms")
    p.add_argument("--verbose", "-v", action="store_true", help="debug logging (every intercepted API URL)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not 1 <= args.videos <= MAX_VIDEOS:
        print(f"--videos must be between 1 and {MAX_VIDEOS}", file=sys.stderr)
        return EXIT_FATAL
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(message)s",
        stream=sys.stderr,
    )
    logging.getLogger("asyncio").setLevel(logging.WARNING)

    config = Config(
        keyword=args.keyword,
        videos=args.videos,
        output=args.output,
        headless=args.headless,
        browser_channel=args.browser_channel,
        profile_dir=args.profile_dir,
        captcha_timeout=args.captcha_timeout,
        more_comments=args.more_comments,
        slow_mo=args.slow_mo,
        verbose=args.verbose,
        locale=args.locale,
    )
    if args.careful:
        config.apply_careful()
    if args.fast:
        config.apply_fast()
    scraper = Scraper(config)
    try:
        run = asyncio.run(scraper.run())
    except KeyboardInterrupt:
        run = scraper.run_result
        scraper.interrupted = True

    print(
        f"Saved {len(run.videos)} videos, {run.comment_count} comments in {scraper.duration_s:.1f}s"
        f" → {scraper.output_path}",
        file=sys.stderr,
    )
    if scraper.interrupted:
        return EXIT_INTERRUPTED
    if scraper.fatal:
        return EXIT_FATAL
    if len(run.videos) < config.videos or run.errors:
        return EXIT_PARTIAL
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
