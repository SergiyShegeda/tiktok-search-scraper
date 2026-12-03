from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlparse

from playwright.async_api import Page, Response

from tiktok_scraper import selectors as S

log = logging.getLogger(__name__)
JSON = dict[str, Any]


def _parsed(url: str):
    p = urlparse(url)
    return p, p.netloc.endswith(S.TIKTOK_HOST_SUFFIX)


def is_search_url(url: str) -> bool:
    p, ok = _parsed(url)
    return ok and p.path == S.SEARCH_API_PATH


def is_comment_url(url: str) -> bool:
    p, ok = _parsed(url)
    return ok and p.path == S.COMMENT_API_PATH


def aweme_id_of(url: str) -> str | None:
    values = parse_qs(urlparse(url).query).get("aweme_id")
    return values[0] if values else None


def select_items(item_list: list[JSON], n: int) -> list[tuple[int, JSON]]:
    # the index in item_list is kept: it is the position of the matching on-screen card
    seen: set[str] = set()
    picked: list[tuple[int, JSON]] = []
    for idx, item in enumerate(item_list):
        if len(picked) >= n:
            break
        item_id = item.get("id") if isinstance(item, dict) else None
        if not item_id or item.get("isAd") or str(item_id) in seen:
            continue
        if item.get("liveRoomInfo") and not (item.get("video") or item.get("imagePost")):
            continue
        seen.add(str(item_id))
        picked.append((idx, item))
    return picked


class EmptySearchResponse(RuntimeError):
    pass


class ApiCapture:
    def __init__(self, page: Page, verbose: bool = False) -> None:
        self.page = page
        self.verbose = verbose
        self.search_payloads: list[JSON] = []
        self.comment_payloads: dict[str, list[JSON]] = {}
        self.empty_search_responses = 0
        self._event = asyncio.Event()

    def attach(self) -> None:
        self.page.on("response", self._on_response)

    async def _on_response(self, response: Response) -> None:
        url = response.url
        search, comment = is_search_url(url), is_comment_url(url)
        if self.verbose and "/api/" in url:
            log.debug("[api] %s %s", response.status, url.split("?")[0])
        if not (search or comment):
            return
        try:
            body = await response.body()
            payload = json.loads(body) if body else None
        except Exception as exc:
            log.debug("could not read %s: %s", url.split("?")[0], exc)
            payload = None
        if payload is None:
            if search:
                # TikTok answers 200 with an empty body when it distrusts the client
                self.empty_search_responses += 1
                log.info("search API answered with an empty body (#%d)", self.empty_search_responses)
                self._event.set()
            return
        if not isinstance(payload, dict):
            return
        if search:
            self.search_payloads.append(payload)
            log.debug(
                "captured search page #%d (%d items)",
                len(self.search_payloads),
                len(payload.get("item_list") or []),
            )
        else:
            aweme_id = aweme_id_of(url)
            if aweme_id:
                self.comment_payloads.setdefault(aweme_id, []).append(payload)
                log.debug(
                    "captured comments for %s (batch %d)", aweme_id, len(self.comment_payloads[aweme_id])
                )
        self._event.set()

    def search_items(self) -> list[JSON]:
        items: list[JSON] = []
        for payload in self.search_payloads:
            items.extend(payload.get("item_list") or [])
        return items

    def search_has_more(self) -> bool:
        return bool(self.search_payloads) and bool(self.search_payloads[-1].get("has_more"))

    def comment_batches(self, aweme_id: str) -> list[JSON]:
        return self.comment_payloads.get(aweme_id, [])

    async def _wait(self, check: Callable[[], Any], timeout_ms: int) -> Any:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout_ms / 1000
        while True:
            self._event.clear()
            result = check()
            if result is not None:
                return result
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise TimeoutError
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._event.wait(), remaining)

    async def wait_search_page(
        self, already_seen: int, timeout_ms: int, empty_seen: int | None = None
    ) -> JSON:

        def check() -> JSON | None:
            if len(self.search_payloads) > already_seen:
                return self.search_payloads[already_seen]
            if empty_seen is not None and self.empty_search_responses > empty_seen:
                raise EmptySearchResponse
            return None

        return await self._wait(check, timeout_ms)

    async def wait_comments(self, aweme_id: str, batch_index: int, timeout_ms: int) -> JSON:

        def check() -> JSON | None:
            batches = self.comment_batches(aweme_id)
            return batches[batch_index] if len(batches) > batch_index else None

        return await self._wait(check, timeout_ms)
