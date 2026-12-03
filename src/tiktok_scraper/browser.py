from __future__ import annotations

import logging

from playwright.async_api import BrowserContext, Page, Playwright

from tiktok_scraper import selectors as S
from tiktok_scraper.config import Config

log = logging.getLogger(__name__)


class ProfileInUse(RuntimeError):
    pass


_PROFILE_IN_USE_HINTS = ("existing browser session", "already in use", "processsingleton", "singletonlock")
_CHANNEL_MISSING_HINTS = ("is not found", "executable doesn't exist", "not installed")


def classify_launch_error(message: str) -> str | None:
    text = message.lower()
    if any(h in text for h in _PROFILE_IN_USE_HINTS):
        return "in_use"
    if any(h in text for h in _CHANNEL_MISSING_HINTS):
        return "missing"
    return None


def is_browser_closed(exc: BaseException) -> bool:
    text = str(exc)
    return type(exc).__name__ == "TargetClosedError" or "has been closed" in text or "Target crashed" in text


async def launch(pw: Playwright, config: Config) -> tuple[BrowserContext, Page, str]:
    config.profile_dir.mkdir(parents=True, exist_ok=True)
    options: dict = dict(
        headless=config.headless,
        viewport={"width": 1366, "height": 900},
        locale=config.locale,
        slow_mo=config.slow_mo,
        args=["--disable-blink-features=AutomationControlled", "--mute-audio"],
    )
    used = config.browser_channel if config.browser_channel != "chromium" else None
    # fall back to bundled Chromium only if the channel is missing: on a locked profile it could damage it
    try:
        try:
            context = await pw.chromium.launch_persistent_context(
                str(config.profile_dir), **({"channel": used} if used else {}), **options
            )
        except Exception as exc:
            if not used or classify_launch_error(str(exc)) != "missing":
                raise
            log.warning("browser channel %r is not installed; falling back to bundled Chromium", used)
            used = None
            context = await pw.chromium.launch_persistent_context(str(config.profile_dir), **options)
    except Exception as exc:
        if classify_launch_error(str(exc)) == "in_use":
            raise ProfileInUse(
                f"browser profile {config.profile_dir} is already in use by another run or browser window; "
                "close it or pass a different --profile-dir"
            ) from None
        raise
    context.set_default_timeout(config.nav_timeout_ms)
    page = context.pages[0] if context.pages else await context.new_page()
    return context, page, used or "chromium"


async def _click_if_visible(page: Page, locator_desc: str, locator) -> bool:
    try:
        visible = locator.filter(visible=True).first
        if await visible.count():
            await visible.click(timeout=3_000)
            log.debug("overlay: clicked %s", locator_desc)
            return True
    except Exception as exc:
        log.debug("overlay: could not click %s: %s", locator_desc, exc)
    return False


async def neutralize_overlays(page: Page) -> None:
    await _click_if_visible(page, "cookie decline", page.get_by_role("button", name=S.COOKIE_DECLINE_TEXT))
    await _click_if_visible(page, "modal close", page.locator(S.MODAL_CLOSE))
    await _click_if_visible(page, "interests modal close", page.locator(S.TUX_MODAL_CLOSE))
    try:
        await page.evaluate(
            """([styleId, css]) => {
                if (!document.getElementById(styleId)) {
                    const style = document.createElement('style');
                    style.id = styleId;
                    style.textContent = css;
                    document.head.appendChild(style);
                }
                document.querySelectorAll('[inert]').forEach(e => e.removeAttribute('inert'));
            }""",
            [S.OVERLAY_STYLE_ID, S.OVERLAY_CSS],
        )
    except Exception as exc:
        log.debug("overlay: css injection failed: %s", exc)
