from __future__ import annotations

import asyncio
import contextlib
import logging
import random
import shutil
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar

from playwright.async_api import Page, Playwright, async_playwright

from tiktok_scraper import selectors as S
from tiktok_scraper.browser import ProfileInUse, is_browser_closed, launch, neutralize_overlays
from tiktok_scraper.captcha import CaptchaUnsolved, is_captcha_present, wait_for_captcha_solved
from tiktok_scraper.config import Config
from tiktok_scraper.interceptor import ApiCapture, EmptySearchResponse, select_items
from tiktok_scraper.models import Run, RunError, Video
from tiktok_scraper.navigator import Navigator
from tiktok_scraper.output import write_output
from tiktok_scraper.parsers import (
    NOTE_COMMENTS_DISABLED,
    NOTE_COMMENTS_TURNED_OFF,
    parse_comments,
    parse_video,
    to_int,
)

log = logging.getLogger(__name__)
T = TypeVar("T")


def backoff_delay(attempt: int, base_s: float, cap_s: float) -> float:
    # exponential backoff with equal jitter, so repeated retries don't hit TikTok at fixed intervals
    ceiling = min(cap_s, base_s * 2 ** (attempt - 1))
    return ceiling / 2 + random.uniform(0, ceiling / 2)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class Scraper:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.run_result = Run(keyword=config.keyword, started_at=_now(), requested_videos=config.videos)
        self.output_path = config.resolved_output()
        self.interrupted = False
        self.fatal = False
        self.duration_s = 0.0
        self._page: Page | None = None

    async def _ensure_no_captcha(self, stage: str) -> None:
        assert self._page is not None
        if not await is_captcha_present(self._page):
            return
        if self.config.headless:
            self.run_result.notes.append(f"captcha appeared at '{stage}' in headless mode; cannot be solved")
            raise CaptchaUnsolved(f"captcha at {stage} (headless)")
        started = time.monotonic()
        if not await wait_for_captcha_solved(self._page, self.config.captcha_timeout):
            raise CaptchaUnsolved(f"captcha at {stage} not solved within {self.config.captcha_timeout}s")
        self.run_result.notes.append(
            f"captcha solved manually at '{stage}' in {time.monotonic() - started:.0f}s"
        )

    async def guard(self, stage: str, step: Callable[[], Awaitable[T]]) -> T:
        assert self._page is not None
        log.info("[step] %s", stage)
        await self._ensure_no_captcha(stage)
        await neutralize_overlays(self._page)
        try:
            result = await step()
        except CaptchaUnsolved:
            raise
        except Exception:
            if await is_captcha_present(self._page):
                await self._ensure_no_captcha(stage)
                await neutralize_overlays(self._page)
                result = await step()
            else:
                raise
        await self._ensure_no_captcha(stage)
        return result

    async def run(self) -> Run:
        cfg, run = self.config, self.run_result
        run.source = {"search_endpoint": S.SEARCH_API_PATH, "comment_endpoint": S.COMMENT_API_PATH}
        if cfg.profile_dir.exists() and any(cfg.profile_dir.iterdir()):
            run.notes.append("existing browser profile reused (cookies/session kept between runs)")
        if cfg.more_comments:
            run.notes.append("--more-comments enabled: additional comment batches were requested")
        started = time.monotonic()
        try:
            async with async_playwright() as pw:
                await self._run_with_profile_rotation(pw)
        except CaptchaUnsolved as exc:
            run.errors.append(RunError(stage="captcha", message=str(exc)))
            for video in run.videos:
                if not video.comments and video.comments_note is None:
                    video.comments_note = "skipped: run stopped at an unsolved captcha"
        except ProfileInUse as exc:
            run.errors.append(RunError(stage="launch", message=str(exc)))
            log.error("%s", exc)
        except (KeyboardInterrupt, asyncio.CancelledError):
            self.interrupted = True
            run.notes.append("interrupted by user; partial results saved")
        except Exception as exc:
            if is_browser_closed(exc):
                run.errors.append(
                    RunError(stage="run", message="browser window was closed before the run finished")
                )
                log.error("browser window was closed; partial results saved")
                return run
            log.exception("run failed")
            run.errors.append(RunError(stage="run", message=f"{type(exc).__name__}: {exc}"))
        finally:
            self.duration_s = time.monotonic() - started
            run.finished_at = _now()
            run.notes.append(f"run duration: {self.duration_s:.1f}s")
            self.fatal = not run.videos
            write_output(run, self.output_path)
        return run

    async def _run_with_profile_rotation(self, pw: Playwright) -> None:
        cfg, run = self.config, self.run_result
        for attempt in range(1, cfg.profile_attempts + 1):
            context, page, browser_used = await launch(pw, cfg)
            if attempt == 1:
                run.notes.append(f"browser: {browser_used}")
            self._page = page
            try:
                await self._scrape(page)
                return
            except EmptySearchResponse:
                pass
            finally:
                await context.close()
            if attempt == cfg.profile_attempts:
                run.errors.append(
                    RunError(
                        stage="search",
                        message="TikTok answered /api/search/item/full/ with empty bodies for "
                        f"{attempt} browser profile(s) (client not trusted); re-run later",
                    )
                )
                return
            archived = self._archive_profile()
            delay = backoff_delay(attempt, cfg.backoff_base_s, cfg.backoff_cap_s)
            run.notes.append(
                f"browser profile distrusted (empty search answers); moved to {archived}; "
                f"retried after {delay:.1f}s"
            )
            log.info(
                "profile distrusted; retrying with a fresh profile in %.1fs (%d/%d)",
                delay,
                attempt + 1,
                cfg.profile_attempts,
            )
            await asyncio.sleep(delay)

    async def _scrape(self, page: Page) -> None:
        cfg, run = self.config, self.run_result
        capture = ApiCapture(page, verbose=cfg.verbose)
        capture.attach()
        nav = Navigator(page, capture, cfg)

        try:
            await self._search_videos(nav)
        except TimeoutError:
            run.errors.append(RunError(stage="search", message="no /api/search/item/full/ response captured"))
            return
        if capture.empty_search_responses:
            run.notes.append(
                f"search API returned {capture.empty_search_responses} empty answer(s) before data"
            )

        picked = select_items(capture.search_items(), cfg.videos)
        attempts = 0
        while len(picked) < cfg.videos and capture.search_has_more() and attempts < 3:
            attempts += 1
            try:
                await self.guard("more-results", nav.load_more_results)
            except TimeoutError:
                break
            picked = select_items(capture.search_items(), cfg.videos)

        if not picked:
            run.errors.append(RunError(stage="search", message="search returned no posts"))
            return
        if len(picked) < cfg.videos:
            run.notes.append(f"only {len(picked)} of {cfg.videos} requested posts were available")

        run.videos = [parse_video(item, pos) for pos, (_, item) in enumerate(picked, start=1)]
        log.info("captured %d posts from search API", len(run.videos))
        await self._collect_comments(nav, capture, [idx for idx, _ in picked])

    async def _search_videos(self, nav: Navigator) -> None:
        rounds = self.config.search_rounds
        for round_no in range(1, rounds + 1):
            await self.guard("home", nav.goto_home)
            await self.guard("search", lambda: nav.search(self.config.keyword))
            try:
                await self.guard("videos-tab", nav.open_videos_tab)
                return
            except EmptySearchResponse:
                if round_no == rounds:
                    raise
                backoff = backoff_delay(round_no, self.config.backoff_base_s, self.config.backoff_cap_s)
                self.run_result.notes.append(
                    f"empty search answers; waited {backoff:.1f}s and restarted from the home page"
                )
                log.info(
                    "empty search answers; waiting %.1fs, then starting over from home (round %d/%d)",
                    backoff,
                    round_no + 1,
                    rounds,
                )
                await asyncio.sleep(backoff)

    def _archive_profile(self) -> Path:
        src = self.config.profile_dir
        dst = src.with_name(f"{src.name}.distrusted-{datetime.now():%Y%m%d_%H%M%S_%f}")
        if src.exists():
            src.rename(dst)
        archives = sorted(p for p in src.parent.glob(f"{src.name}.distrusted-*") if p.is_dir())
        stale = archives[: max(0, len(archives) - self.config.keep_distrusted_profiles)]
        for old in stale:
            shutil.rmtree(old, ignore_errors=True)
        if stale:
            self.run_result.notes.append(f"deleted {len(stale)} older distrusted profile archive(s)")
        return dst

    async def _collect_comments(self, nav: Navigator, capture: ApiCapture, card_indexes: list[int]) -> None:
        run = self.run_result
        viewer_open = False
        prev_photo = False
        total = len(run.videos)
        for i, (video, card_index) in enumerate(zip(run.videos, card_indexes, strict=True)):
            stage = f"video {i + 1}/{total}"
            try:
                if not viewer_open:
                    reached = await self.guard(stage, lambda v=video, c=card_index: nav.open_card(c, v.id))
                elif prev_photo:  # a photo carousel's own arrows could be taken for "next video"
                    reached = await self.guard(stage, lambda v=video, c=card_index: nav.reopen_card(c, v.id))
                else:
                    reached = await self.guard(stage, lambda v=video: nav.next_video(v.id))
                if not reached:
                    log.info("viewer did not reach %s; closing it and clicking the card directly", video.id)
                    reached = await self.guard(stage, lambda v=video, c=card_index: nav.reopen_card(c, v.id))
                viewer_open = reached
                if not reached:
                    await nav.close_viewer()
                    self._comments_failed(video, "unavailable", "viewer did not open this post")
                    continue
                prev_photo = video.post_type == "photo"
                await self._capture_comments(video, capture, nav)
            except CaptchaUnsolved:
                raise
            except Exception as exc:
                if is_browser_closed(exc):
                    raise
                self._comments_failed(video, "unavailable", f"{type(exc).__name__}: {exc}")
                viewer_open = False

    async def _capture_comments(self, video: Video, capture: ApiCapture, nav: Navigator) -> None:
        cfg = self.config
        if video.flags.get("comments_disabled"):
            with contextlib.suppress(TimeoutError):
                payload = await capture.wait_comments(video.id, 0, cfg.disabled_comments_wait_ms)
                video.comments_total = to_int(payload.get("total")) or 0
            video.comments_note = NOTE_COMMENTS_TURNED_OFF
            log.info("  %s: comments are turned off by the author", video.id)
            return
        try:
            payload = await self._wait_first_comments(video, capture, nav)
        except TimeoutError:
            if (video.stats.get("comments") or 0) == 0:
                video.comments_note = "no comments (comment count is 0)"
            else:
                self._comments_failed(video, "timeout", "no /api/comment/list/ response in time")
            return
        video.comments, video.comments_total, video.comments_has_more, video.comments_note = parse_comments(
            payload, video.id
        )
        expected = video.stats.get("comments") or 0
        if not video.comments and video.comments_note == NOTE_COMMENTS_DISABLED and expected:
            # re-opening the post does not help: TikTok serves the same answer from its client cache
            self._comments_failed(
                video,
                NOTE_COMMENTS_DISABLED,
                f"comment API returned no comments although the post has {expected}",
            )
            return
        batch = 1
        while cfg.more_comments and video.comments_has_more and batch <= cfg.max_extra_comment_batches:
            try:
                await nav.scroll_comments()
                payload = await capture.wait_comments(video.id, batch, cfg.api_timeout_ms)
            except Exception:
                break
            more, _, has_more, _ = parse_comments(payload, video.id)
            known = {c.id for c in video.comments}
            video.comments.extend(c for c in more if c.id not in known)
            video.comments_has_more = has_more
            batch += 1
        log.info("  %s: %d comments (total %s)", video.id, len(video.comments), video.comments_total)

    async def _wait_first_comments(self, video: Video, capture: ApiCapture, nav: Navigator) -> dict:
        cfg = self.config
        # late comments may mean a content-warning screen is holding the post back
        first = min(cfg.content_warning_check_ms, cfg.api_timeout_ms)
        try:
            return await capture.wait_comments(video.id, 0, first)
        except TimeoutError:
            if await nav.pass_content_warning():
                self.run_result.notes.append(f"content warning passed for {video.id}")
                log.info("  %s: content warning screen; clicked 'Watch'", video.id)
            return await capture.wait_comments(video.id, 0, max(cfg.api_timeout_ms - first, 1))

    def _comments_failed(self, video: Video, note: str, message: str) -> None:
        video.comments_note = note
        self.run_result.errors.append(RunError(stage="comments", message=message, video_id=video.id))
        log.warning("  %s: comments %s (%s)", video.id, note, message)
