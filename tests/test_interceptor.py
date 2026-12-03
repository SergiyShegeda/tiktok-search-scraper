from tiktok_scraper.interceptor import aweme_id_of, is_comment_url, is_search_url, select_items

SEARCH = "https://www.tiktok.com/api/search/item/full/?keyword=travel&count=12&cursor=0"
GENERAL = "https://www.tiktok.com/api/search/general/full/?keyword=travel"
COMMENTS = "https://www.tiktok.com/api/comment/list/?aweme_id=7464712852234980630&count=20&cursor=0"


def test_url_predicates():
    assert is_search_url(SEARCH)
    assert not is_search_url(GENERAL)
    assert not is_search_url("https://evil.example.com/api/search/item/full/")
    assert is_comment_url(COMMENTS)
    assert not is_comment_url(SEARCH)


def test_aweme_id_of():
    assert aweme_id_of(COMMENTS) == "7464712852234980630"
    assert aweme_id_of(SEARCH) is None


def test_select_items_keeps_order_and_limit(search_payload):
    items = search_payload["item_list"]
    picked = select_items(items, 5)
    assert [i for i, _ in picked] == [0, 1, 2, 3, 4]
    assert [it["id"] for _, it in picked] == [it["id"] for it in items[:5]]


def test_select_items_skips_ads_duplicates_and_idless():
    items = [
        {"id": "1"},
        {"id": "2", "isAd": True},
        {"id": "1"},
        {"desc": "no id"},
        {"id": "3", "liveRoomInfo": {"x": 1}},
        {"id": "4", "video": {}},
        {"id": "5"},
    ]
    picked = select_items(items, 3)
    assert [(i, it["id"]) for i, it in picked] == [(0, "1"), (5, "4"), (6, "5")]
