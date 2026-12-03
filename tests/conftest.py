import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def search_payload():
    return load("search_item_full.json")


@pytest.fixture
def comment_payload():
    return load("comment_list.json")


@pytest.fixture
def comment_disabled_payload():
    return load("comment_list_disabled.json")
