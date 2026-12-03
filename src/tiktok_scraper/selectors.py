import re

HOME_URL = "https://www.tiktok.com/"

NAV_SEARCH = '[data-e2e="nav-search"]'
SEARCH_INPUT = 'input[data-e2e="search-user-input"]'
TAB_BAR = '[class*="DivSearchTabBarContainer"]'
VIDEOS_TAB_TEXT = "Videos"
# UI language can follow the IP region, so the tab text may differ; tabs go Top, Users, Videos, ...
SEARCH_TAB_BUTTONS = '#search-tabs button[data-testid="tux-web-tab-bar"]'
VIDEOS_TAB_INDEX = 2
VIDEO_CARD = '[data-e2e="search_video-item"]'
RESULTS_LIST = '[data-e2e="search_video-item-list"]'
ARROW_NEXT = '[data-e2e="arrow-right"]'
BROWSE_CLOSE = '[data-e2e="browse-close"]'
COMMENT_PANEL = '[data-e2e="search-comment-container"]'

LOGIN_MODAL = '[data-e2e="login-modal"]'
MODAL_CLOSE = '[data-e2e="modal-close-inner-button"]'
# "What would you like to watch on TikTok?" onboarding modal
TUX_MODAL_CLOSE = '[class*="tux-modal"] [class*="DivCloseButtonWrapper"]'
COOKIE_DECLINE_TEXT = "Decline optional cookies"
CONTENT_WARNING_BUTTON = re.compile(r"^\s*watch(\s+(anyway|video))?\s*$", re.IGNORECASE)
OVERLAY_STYLE_ID = "tts-overlay-neutralizer"
# Hidden, never removed: removing the modal nodes crashes TikTok's React app
OVERLAY_CSS = """
[data-e2e="login-modal"],
[class*="DivModalContainer"]:has([data-e2e="login-modal"]) { display: none !important; }
#app, #app * { pointer-events: auto !important; }
body.hidden { overflow: auto !important; }
"""

CAPTCHA_SELECTORS = (
    "#captcha-verify-container-main-page",
    "#captcha_container",
    '[class*="captcha_verify"]',
    '[class*="CaptchaContainer"]',
    'iframe[src*="captcha"]',
)
CAPTCHA_VISIBLE = ", ".join(f"{sel}:visible" for sel in CAPTCHA_SELECTORS)

SEARCH_API_PATH = "/api/search/item/full/"
SEARCH_TOP_API_PATH = "/api/search/general/full/"  # readiness signal only
HOME_FEED_API_PART = "/item_list/"  # readiness signal only
COMMENT_API_PATH = "/api/comment/list/"
TIKTOK_HOST_SUFFIX = "tiktok.com"

VIDEO_URL_TEMPLATE = "https://www.tiktok.com/@{username}/{kind}/{id}"
PROFILE_URL_TEMPLATE = "https://www.tiktok.com/@{username}"
