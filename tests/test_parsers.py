import copy

from tiktok_scraper.parsers import (
    NOTE_COMMENTS_DISABLED,
    first_url,
    parse_comments,
    parse_video,
    to_int,
    ts_to_iso,
)


def test_ts_to_iso_utc():
    assert ts_to_iso(1735908375) == "2025-01-03T12:46:15Z"
    assert ts_to_iso(None) is None
    assert ts_to_iso(0) is None


def test_to_int_and_first_url():
    assert to_int("53200") == 53200
    assert to_int(None) is None
    assert to_int(True) is None
    assert first_url({"url_list": ["a", "b"]}) == "a"
    assert first_url({"urlList": ["x"]}) == "x"
    assert first_url({}) is None


def test_parse_video_maps_mandatory_fields(search_payload):
    item = search_payload["item_list"][1]
    v = parse_video(item, position=2)

    assert v.position == 2
    assert v.id == "7464712852234980630"
    assert v.post_type == "video"
    assert v.url == "https://www.tiktok.com/@best_spots_in/video/7464712852234980630"
    assert v.description == item["desc"]
    assert v.created_ts == item["createTime"]
    assert v.created_at and v.created_at.endswith("Z")
    assert v.stats["likes"] == item["stats"]["diggCount"]
    assert v.stats["comments"] == item["stats"]["commentCount"]
    assert v.stats["views"] == item["stats"]["playCount"]
    assert v.stats["shares"] == item["stats"]["shareCount"]
    assert v.stats["saves"] == item["stats"]["collectCount"]
    assert v.stats["reposts"] == int(item["statsV2"]["repostCount"])
    assert v.author.username == "best_spots_in"
    assert v.author.id == item["author"]["id"]
    assert v.author.followers == item["authorStats"]["followerCount"]
    assert v.author.profile_url == "https://www.tiktok.com/@best_spots_in"
    assert v.media["cover"] and v.media["play_url"]
    assert v.media["images"] == []
    assert v.music and v.music["id"] == item["music"]["id"]
    assert v.raw is item
    assert v.flags["is_ad"] is False


def test_parse_video_hashtags_dedup_and_order(search_payload):
    item = search_payload["item_list"][0]
    v = parse_video(item, 1)
    titles = [c["title"] for c in item["challenges"]]
    assert v.hashtags[: len(titles)] == list(dict.fromkeys(titles))
    assert len(v.hashtags) == len(set(v.hashtags))


def test_parse_photo_post():
    item = {
        "id": "123",
        "desc": "carousel",
        "createTime": 1700000000,
        "author": {"uniqueId": "someone", "id": "9"},
        "imagePost": {
            "images": [
                {"imageURL": {"urlList": ["https://img/1.jpg"]}},
                {"imageURL": {"urlList": ["https://img/2.jpg"]}},
            ],
            "cover": {"imageURL": {"urlList": ["https://img/cover.jpg"]}},
        },
        "stats": {"diggCount": 1, "commentCount": 2, "playCount": 3},
    }
    v = parse_video(item, 1)
    assert v.post_type == "photo"
    assert v.url == "https://www.tiktok.com/@someone/photo/123"
    assert v.media["images"] == ["https://img/1.jpg", "https://img/2.jpg"]
    assert v.media["cover"] == "https://img/cover.jpg"
    assert v.stats["shares"] is None


def test_comments_turned_off_detected_from_search_item(search_payload):
    off = parse_video(search_payload["item_list"][0], 1)  # @paula.biew: "Comments are turned off"
    assert off.flags["comments_status"] == 3
    assert off.flags["comments_disabled"] is True
    assert off.comments_note == "comments turned off"
    assert off.comments == []

    on = parse_video(search_payload["item_list"][1], 2)
    assert on.flags["comments_disabled"] is False
    assert on.comments_note is None


def test_comments_turned_off_requires_zero_count():
    item = {"id": "1", "author": {"uniqueId": "u"}, "itemCommentStatus": 3, "stats": {"commentCount": 5}}
    assert parse_video(item, 1).flags["comments_disabled"] is False


def test_parse_comments_maps_fields(comment_payload):
    vid = "7464712852234980630"
    comments, total, has_more, note = parse_comments(comment_payload, vid)
    assert len(comments) == len(comment_payload["comments"])
    assert total == comment_payload["total"]
    assert has_more is True
    assert note is None

    c, src = comments[0], comment_payload["comments"][0]
    assert c.id == src["cid"]
    assert c.video_id == vid
    assert c.text == src["text"]
    assert c.created_ts == src["create_time"] and c.created_at.endswith("Z")
    assert c.likes == src["digg_count"]
    assert c.reply_count == src["reply_comment_total"]
    assert c.author.username == src["user"]["unique_id"]
    assert c.author.avatar_url and c.author.avatar_url.startswith("https://")
    assert isinstance(c.is_pinned, bool)
    assert c.raw is src


def test_parse_comments_discards_foreign_and_idless(comment_payload):
    payload = copy.deepcopy(comment_payload)
    payload["comments"][0]["aweme_id"] = "999"
    del payload["comments"][1]["cid"]
    comments, *_ = parse_comments(payload, "7464712852234980630")
    assert len(comments) == len(comment_payload["comments"]) - 2


def test_parse_comments_disabled(comment_disabled_payload):
    comments, total, has_more, note = parse_comments(comment_disabled_payload, "1")
    assert comments == []
    assert has_more is False
    assert note == NOTE_COMMENTS_DISABLED


def test_parse_comments_missing_payload():
    assert parse_comments(None, "1") == ([], None, False, NOTE_COMMENTS_DISABLED)
