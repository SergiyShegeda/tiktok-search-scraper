from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from tiktok_scraper.models import Author, Comment, PostType, Video
from tiktok_scraper.selectors import PROFILE_URL_TEMPLATE, VIDEO_URL_TEMPLATE

JSON = dict[str, Any]

NOTE_COMMENTS_DISABLED = "comments disabled or unavailable"
NOTE_COMMENTS_TURNED_OFF = "comments turned off"


def ts_to_iso(ts: Any) -> str | None:
    value = to_int(ts)
    if value is None or value <= 0:
        return None
    return datetime.fromtimestamp(value, tz=UTC).isoformat().replace("+00:00", "Z")


def to_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def first_url(obj: Any) -> str | None:
    if isinstance(obj, str):
        return obj or None
    if isinstance(obj, dict):
        for key in ("url_list", "urlList", "UrlList"):
            urls = obj.get(key)
            if isinstance(urls, list) and urls:
                return urls[0]
    return None


def _str_or_none(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value)
    return s if s != "" else None


def profile_url(username: str | None) -> str | None:
    return PROFILE_URL_TEMPLATE.format(username=username) if username else None


def post_type_of(item: JSON) -> PostType:
    return "photo" if item.get("imagePost") else "video"


def video_url(item: JSON) -> str:
    username = (item.get("author") or {}).get("uniqueId") or "_"
    return VIDEO_URL_TEMPLATE.format(username=username, kind=post_type_of(item), id=item.get("id"))


def parse_author_from_item(item: JSON) -> Author:
    a = item.get("author") or {}
    stats = item.get("authorStats") or {}
    stats_v2 = item.get("authorStatsV2") or {}

    def stat(key: str) -> int | None:
        return to_int(stats.get(key, stats_v2.get(key)))

    username = _str_or_none(a.get("uniqueId"))
    return Author(
        id=_str_or_none(a.get("id")),
        username=username,
        nickname=_str_or_none(a.get("nickname")),
        sec_uid=_str_or_none(a.get("secUid")),
        avatar_url=_str_or_none(a.get("avatarLarger") or a.get("avatarMedium") or a.get("avatarThumb")),
        verified=a.get("verified") if isinstance(a.get("verified"), bool) else None,
        bio=a.get("signature") if isinstance(a.get("signature"), str) else None,
        followers=stat("followerCount"),
        following=stat("followingCount"),
        total_likes=stat("heartCount") if stat("heartCount") is not None else stat("heart"),
        video_count=stat("videoCount"),
        profile_url=profile_url(username),
    )


def _hashtags(item: JSON) -> list[str]:
    tags: list[str] = []
    for ch in item.get("challenges") or []:
        if ch.get("title"):
            tags.append(ch["title"])
    for te in item.get("textExtra") or []:
        if te.get("hashtagName"):
            tags.append(te["hashtagName"])
    return list(dict.fromkeys(tags))


def _mentions(item: JSON) -> list[str]:
    names = [te.get("userUniqueId") for te in item.get("textExtra") or []]
    return list(dict.fromkeys(n for n in names if n))


def _stats(item: JSON) -> dict[str, int | None]:
    s = item.get("stats") or {}
    s2 = item.get("statsV2") or {}

    def pick(key: str) -> int | None:
        value = to_int(s.get(key))
        return value if value is not None else to_int(s2.get(key))

    return {
        "likes": pick("diggCount"),
        "comments": pick("commentCount"),
        "views": pick("playCount"),
        "shares": pick("shareCount"),
        "saves": pick("collectCount"),
        "reposts": pick("repostCount"),
    }


def _music(item: JSON) -> dict[str, Any] | None:
    m = item.get("music")
    if not m:
        return None
    return {
        "id": _str_or_none(m.get("id")),
        "title": m.get("title"),
        "author": m.get("authorName"),
        "album": m.get("album") or None,
        "original": m.get("original"),
        "duration": to_int(m.get("duration")),
        "play_url": _str_or_none(m.get("playUrl")),
        "cover_url": _str_or_none(m.get("coverLarge") or m.get("coverMedium") or m.get("coverThumb")),
    }


def _media(item: JSON) -> dict[str, Any]:
    v = item.get("video") or {}
    image_post = item.get("imagePost") or {}
    images = [u for u in (first_url(img.get("imageURL")) for img in image_post.get("images") or []) if u]
    cover = _str_or_none(v.get("cover")) or first_url((image_post.get("cover") or {}).get("imageURL"))
    return {
        "duration": to_int(v.get("duration")),
        "width": to_int(v.get("width")),
        "height": to_int(v.get("height")),
        "ratio": _str_or_none(v.get("ratio")),
        "cover": cover,
        "origin_cover": _str_or_none(v.get("originCover")),
        "dynamic_cover": _str_or_none(v.get("dynamicCover")),
        "play_url": _str_or_none(v.get("playAddr")),
        "download_url": _str_or_none(v.get("downloadAddr")),
        "images": images,
    }


def comments_turned_off(item: JSON) -> bool:
    # "Comments are turned off" in the UI: itemCommentStatus != 0 with commentCount == 0
    if (item.get("item_control") or {}).get("can_comment") is False:
        return True
    status = to_int(item.get("itemCommentStatus"))
    count = to_int((item.get("stats") or {}).get("commentCount"))
    return bool(status) and not count


def _flags(item: JSON) -> dict[str, Any]:
    return {
        "is_ad": bool(item.get("isAd")),
        "comments_status": to_int(item.get("itemCommentStatus")),
        "comments_disabled": comments_turned_off(item),
        "duet_enabled": item.get("duetEnabled"),
        "stitch_enabled": item.get("stitchEnabled"),
        "share_enabled": item.get("shareEnabled"),
        "private": item.get("privateItem"),
        "aigc_description": item.get("AIGCDescription") or None,
    }


def parse_video(item: JSON, position: int) -> Video:
    created = to_int(item.get("createTime"))
    return Video(
        position=position,
        id=str(item["id"]),
        post_type=post_type_of(item),
        url=video_url(item),
        description=item.get("desc") or "",
        created_ts=created,
        created_at=ts_to_iso(created),
        language=_str_or_none(item.get("textLanguage")),
        author=parse_author_from_item(item),
        stats=_stats(item),
        hashtags=_hashtags(item),
        mentions=_mentions(item),
        music=_music(item),
        media=_media(item),
        flags=_flags(item),
        raw=item,
        comments_note=NOTE_COMMENTS_TURNED_OFF if comments_turned_off(item) else None,
    )


def parse_comment_author(user: JSON | None) -> Author:
    u = user or {}
    username = _str_or_none(u.get("unique_id"))
    return Author(
        id=_str_or_none(u.get("uid")),
        username=username,
        nickname=_str_or_none(u.get("nickname")),
        sec_uid=_str_or_none(u.get("sec_uid")),
        avatar_url=first_url(u.get("avatar_thumb")),
        profile_url=profile_url(username),
    )


def parse_comment(c: JSON) -> Comment:
    created = to_int(c.get("create_time"))
    return Comment(
        id=str(c["cid"]),
        video_id=str(c.get("aweme_id")),
        text=c.get("text") or "",
        created_ts=created,
        created_at=ts_to_iso(created),
        likes=to_int(c.get("digg_count")),
        reply_count=to_int(c.get("reply_comment_total")),
        language=_str_or_none(c.get("comment_language")),
        is_pinned=bool(c.get("author_pin")) or (to_int(c.get("stick_position")) or 0) > 0,
        liked_by_author=c.get("is_author_digged") if isinstance(c.get("is_author_digged"), bool) else None,
        author=parse_comment_author(c.get("user")),
        raw=c,
    )


def parse_comments(payload: JSON | None, video_id: str) -> tuple[list[Comment], int | None, bool, str | None]:
    if not payload:
        return [], None, False, NOTE_COMMENTS_DISABLED
    raw_comments = payload.get("comments")
    total = to_int(payload.get("total"))
    has_more = to_int(payload.get("has_more")) == 1
    if not raw_comments:
        return [], total, has_more, NOTE_COMMENTS_DISABLED if raw_comments is None else "no comments"
    comments = [
        parse_comment(c)
        for c in raw_comments
        if c.get("cid") and str(c.get("aweme_id", video_id)) == str(video_id)
    ]
    return comments, total, has_more, None
