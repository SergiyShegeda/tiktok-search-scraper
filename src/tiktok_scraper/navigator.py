from __future__ import annotations

import asyncio
import logging
import random
import re

from playwright.async_api import Page

from tiktok_scraper import selectors as S
from tiktok_scraper.config import Config
from tiktok_scraper.interceptor import ApiCapture

log = logging.getLogger(__name__)


class Navigator:
    def __init__(self, page: Page, capture: ApiCapture, config: Config) -> None:
        self.page = page
        self.capture = capture
        self.config = config

    async def _settle(self, url_part: str, timeout_ms: int = 15_000) -> None:
        # acting before the page's signing SDK has made its own call leads to empty search bodies
        try:
            await self.page.wait_for_event(
                "response", lambda r: url_part in r.url and r.status == 200, timeout=timeout_ms
            )
        except Exception:
            log.debug("settle: no %s response within %sms", url_part, timeout_ms)
        await self._pause()

    async def _pause(self) -> None:
        low, high = self.config.human_pause_ms
        if high > 0:
            await self.page.wait_for_timeout(random.randint(low, high))

    async def goto_home(self) -> None:
        settle = (
            asyncio.ensure_future(self._settle(S.HOME_FEED_API_PART)) if self.config.wait_home_feed else None
        )
        await self.page.goto(S.HOME_URL, wait_until="domcontentloaded")
        await self.page.locator(S.NAV_SEARCH).first.wait_for(state="attached")
        if settle:
            await settle
        else:
            await self._pause()

    async def search(self, keyword: str) -> None:
        await self.page.locator(S.NAV_SEARCH).first.click()
        box = self.page.locator(f"{S.SEARCH_INPUT}:visible").first
        await box.wait_for(state="visible")
        await box.click()
        if self.config.typing_delay_ms > 0:
            await box.fill("")
            await box.press_sequentially(keyword, delay=self.config.typing_delay_ms)
        else:
            await box.fill(keyword)
        settle = asyncio.ensure_future(self._settle(S.SEARCH_TOP_API_PATH))
        await box.press("Enter")
        await self.page.wait_for_url(re.compile(r"/search"), timeout=self.config.nav_timeout_ms)
        await settle

    async def open_videos_tab(self) -> dict:
        already, empty = len(self.capture.search_payloads), self.capture.empty_search_responses
        by_text = self.page.locator(S.TAB_BAR).get_by_text(S.VIDEOS_TAB_TEXT, exact=True)
        if await by_text.count():
            await by_text.first.click()
        else:  # non-English UI; the API response and URL check below confirm the right tab
            log.info(
                "'%s' tab text not found (UI language?); using tab #%d",
                S.VIDEOS_TAB_TEXT,
                S.VIDEOS_TAB_INDEX + 1,
            )
            await self.page.locator(S.SEARCH_TAB_BUTTONS).nth(S.VIDEOS_TAB_INDEX).click()
        payload = await self.capture.wait_search_page(already, self.config.api_timeout_ms, empty)
        await self.page.wait_for_url(re.compile(r"/search/video"), timeout=self.config.nav_timeout_ms)
        return payload

    async def load_more_results(self) -> dict:
        already = len(self.capture.search_payloads)
        await self.page.locator(S.VIDEO_CARD).last.scroll_into_view_if_needed()
        await self.page.mouse.wheel(0, 2500)
        return await self.capture.wait_search_page(already, self.config.api_timeout_ms)

    def _video_url_re(self, video_id: str) -> re.Pattern[str]:
        return re.compile(rf"/(video|photo)/{re.escape(video_id)}")

    async def _reached(self, video_id: str, timeout_ms: int = 10_000) -> bool:
        try:
            await self.page.wait_for_url(self._video_url_re(video_id), timeout=timeout_ms)
            return True
        except Exception:
            return False

    async def open_card(self, index: int, video_id: str) -> bool:
        await self.page.locator(S.VIDEO_CARD).nth(index).click()
        return await self._reached(video_id)

    async def next_video(self, video_id: str, max_steps: int = 3) -> bool:
        arrow = self.page.locator(S.ARROW_NEXT).first  # ads/LIVE can sit between posts in the viewer
        for _ in range(max_steps):
            if not (await arrow.count() and await arrow.is_visible()):
                return False
            await arrow.click(timeout=5_000)
            if await self._reached(video_id, timeout_ms=6_000):
                return True
        return False

    async def close_viewer(self) -> None:
        close = self.page.locator(S.BROWSE_CLOSE)
        if await close.count() and await close.first.is_visible():
            await close.first.click()
            await self.page.wait_for_url(re.compile(r"/search"), timeout=10_000)

    async def reopen_card(self, index: int, video_id: str) -> bool:
        await self.close_viewer()
        return await self.open_card(index, video_id)

    async def pass_content_warning(self) -> bool:
        button = self.page.get_by_role("button", name=S.CONTENT_WARNING_BUTTON).filter(visible=True).first
        if not await button.count():
            return False
        await button.click(timeout=5_000)
        return True

    async def scroll_comments(self) -> None:
        panel = self.page.locator(S.COMMENT_PANEL).first
        await panel.hover()
        await self.page.mouse.wheel(0, 4000)
