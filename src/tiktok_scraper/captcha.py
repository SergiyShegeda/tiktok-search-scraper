from __future__ import annotations

import asyncio
import logging
import random

from playwright.async_api import Page

from tiktok_scraper import selectors as S

log = logging.getLogger(__name__)


class CaptchaUnsolved(RuntimeError):
    pass


async def is_captcha_present(page: Page) -> bool:
    try:
        return await page.locator(S.CAPTCHA_VISIBLE).count() > 0
    except Exception:
        return False


async def wait_for_captcha_solved(page: Page, timeout_s: int, poll_s: float = 2.0) -> bool:
    log.warning("[captcha] Captcha detected — solve it in the browser window (timeout %ss)…", timeout_s)
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while loop.time() < deadline:
        await asyncio.sleep(poll_s * random.uniform(0.75, 1.25))
        if not await is_captcha_present(page):
            log.warning("[captcha] solved, continuing")
            await asyncio.sleep(1.5)
            return True
    log.error("[captcha] not solved in %ss — saving partial results", timeout_s)
    return False
