import json
from pathlib import Path

from tiktok_scraper.models import Run
from tiktok_scraper.output import write_output
from tiktok_scraper.parsers import parse_comments, parse_video

SCHEMA = json.loads(
    (Path(__file__).parents[1] / "schema/output.schema.json").read_text()
)


def build_run(search_payload, comment_payload) -> Run:
    run = Run(keyword="travel", started_at="2026-12-02T00:00:00Z", requested_videos=2)
    for pos, item in enumerate(search_payload["item_list"][:2], start=1):
        run.videos.append(parse_video(item, pos))
    v = run.videos[1]
    v.comments, v.comments_total, v.comments_has_more, v.comments_note = parse_comments(comment_payload, v.id)
    run.finished_at = "2026-12-02T00:01:00Z"
    return run


def check_schema_required(obj: dict, schema: dict, defs: dict, path="$"):
    if "$ref" in schema:
        schema = defs[schema["$ref"].split("/")[-1]]
    for key in schema.get("required", []):
        assert key in obj, f"{path}: missing {key}"
    for key, sub in schema.get("properties", {}).items():
        if key not in obj or obj[key] is None:
            continue
        if sub.get("type") == "array" and "items" in sub:
            for i, el in enumerate(obj[key]):
                if isinstance(el, dict):
                    check_schema_required(el, sub["items"], defs, f"{path}.{key}[{i}]")
        elif "$ref" in sub:
            check_schema_required(obj[key], sub, defs, f"{path}.{key}")
        if "enum" in sub:
            assert obj[key] in sub["enum"], f"{path}.{key}={obj[key]!r}"


def validate(doc: dict):
    check_schema_required(doc, SCHEMA, SCHEMA["$defs"])
    for v in doc["videos"]:
        for c in v["comments"]:
            assert c["video_id"] == v["id"]
    ids = [v["id"] for v in doc["videos"]]
    assert len(ids) == len(set(ids))
    assert [v["position"] for v in doc["videos"]] == list(range(1, len(ids) + 1))
    assert doc["collected_videos"] == len(doc["videos"]) <= doc["requested_videos"]


def test_run_roundtrip_and_invariants(tmp_path, search_payload, comment_payload):
    run = build_run(search_payload, comment_payload)
    path = write_output(run, tmp_path / "out" / "result.json")
    text = path.read_text(encoding="utf-8")
    assert "\\u" not in text[:2000] or "😭" in text  # non-ASCII kept readable
    doc = json.loads(text)
    validate(doc)
    assert doc["collected_videos"] == 2
    assert len(doc["videos"][1]["comments"]) == len(comment_payload["comments"])


def test_sample_output_if_present():
    for sample in (Path(__file__).parents[1] / "output").glob("sample_*.json"):
        validate(json.loads(sample.read_text(encoding="utf-8")))
