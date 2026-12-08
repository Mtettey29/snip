from datetime import UTC, datetime, timedelta

import pytest
from app.links.service import LinkError, create_link, list_links, redirect, stats
from tests.memory_store import MemoryStore

NOW = datetime(2026, 12, 6, 9, 14, tzinfo=UTC)
HOST = "snip.example"


def make(store=None, url="https://example.com/handbook", code=None, owner="user_a", limit=30):
    return create_link(
        store or MemoryStore(),
        owner,
        url,
        code,
        now=NOW,
        limit=limit,
        site_host=HOST,
    )


def test_blank_code_stores_a_new_link():
    store = MemoryStore()
    link, existing = make(store, code="")
    assert existing is False
    assert link.url == "https://example.com/handbook"
    assert link.clicks == 0
    assert link.owner_id == "user_a"
    assert len(link.code) == 7
    assert link.created_at == NOW


def test_custom_code_is_stored_as_typed():
    link, existing = make(code="Docs")
    assert existing is False
    assert link.code == "Docs"


def test_same_owner_and_exact_url_returns_the_stored_code():
    store = MemoryStore()
    first, _ = make(store, code="docs")
    again, existing = create_link(
        store,
        "user_a",
        "https://example.com/handbook",
        "other",
        now=NOW + timedelta(hours=2),
        limit=30,
        site_host=HOST,
    )
    assert existing is True
    assert again.code == first.code
    assert again.created_at == first.created_at
    assert len(store.rows) == 1


def test_trailing_slash_is_a_different_destination():
    store = MemoryStore()
    make(store, url="https://example.com", code="root")
    link, existing = make(store, url="https://example.com/", code="slash")
    assert existing is False
    assert link.code == "slash"


def test_another_account_gets_its_own_code():
    store = MemoryStore()
    make(store, code="docs")
    link, existing = make(store, code="docs-b", owner="user_b")
    assert existing is False
    assert link.code == "docs-b"
    assert link.owner_id == "user_b"


def test_taken_name_is_rejected_and_stores_nothing():
    store = MemoryStore()
    make(store, url="https://example.com/one", code="docs")
    with pytest.raises(LinkError) as caught:
        make(store, url="https://example.com/two", code="docs")
    assert caught.value.status == 400
    assert caught.value.message.startswith("That short name is already taken.")
    assert len(store.rows) == 1


def test_invalid_url_stores_nothing():
    store = MemoryStore()
    with pytest.raises(LinkError) as caught:
        make(store, url="example.com", code="docs")
    assert caught.value.status == 400
    assert "http:// or https://" in caught.value.message
    assert store.rows == {}


def test_empty_url_stores_nothing():
    store = MemoryStore()
    with pytest.raises(LinkError) as caught:
        make(store, url="  ")
    assert caught.value.message.startswith("Enter a URL.")
    assert store.rows == {}


def test_snip_host_is_rejected():
    store = MemoryStore()
    with pytest.raises(LinkError) as caught:
        make(store, url="https://snip.example/home", code="loop")
    assert "points at Snip" in caught.value.message
    assert store.rows == {}


def test_long_url_is_rejected():
    store = MemoryStore()
    with pytest.raises(LinkError) as caught:
        make(store, url="https://example.com/" + ("a" * 2048))
    assert "2048" in caught.value.message
    assert store.rows == {}


@pytest.mark.parametrize(
    ("code", "fragment"),
    [
        ("no", "3 to 32"),
        ("bad code", "can't use"),
        ("health", "reserved"),
        ("api", "reserved"),
        ("sign-out", "reserved"),
        ("create", "reserved"),
    ],
)
def test_bad_custom_code_stores_nothing(code, fragment):
    store = MemoryStore()
    with pytest.raises(LinkError) as caught:
        make(store, code=code)
    assert caught.value.status == 400
    assert fragment in caught.value.message
    assert store.rows == {}


def test_limit_blocks_a_new_link_and_still_returns_an_existing_one():
    store = MemoryStore()
    make(store, url="https://example.com/old", code="old")
    with pytest.raises(LinkError) as caught:
        make(store, url="https://example.com/new", code="new", limit=1)
    assert caught.value.status == 429
    assert caught.value.message == (
        "This account has reached 1 new links this hour. Wait, then try again."
    )
    again, existing = make(store, url="https://example.com/old", code="ignored", limit=1)
    assert existing is True
    assert again.code == "old"


def test_generated_code_retries_a_collision(monkeypatch):
    store = MemoryStore()
    make(store, code="aaaaaaa")
    codes = iter(["aaaaaaa", "health", "bbbbbbb"])
    monkeypatch.setattr("app.links.service._random_code", lambda: next(codes))
    link, existing = create_link(
        store,
        "user_a",
        "https://example.com/other",
        "",
        now=NOW,
        limit=30,
        site_host=HOST,
    )
    assert existing is False
    assert link.code == "bbbbbbb"


def test_redirect_counts_one_click_and_unknown_code_does_not():
    store = MemoryStore()
    make(store, code="docs")
    make(store, url="https://example.com/other", code="theirs", owner="user_b")
    assert redirect(store, "docs", now=NOW) == "https://example.com/handbook"
    assert store.get_by_code("docs").clicks == 1
    redirect(store, "theirs", now=NOW)
    assert store.clicks_since("user_a", NOW - timedelta(days=1)) == [NOW]
    assert store.clicks_since("user_b", NOW - timedelta(days=1)) == [NOW]
    assert redirect(store, "missing", now=NOW) is None
    assert store.get_by_code("docs").clicks == 1
    assert stats(store, "user_a", "docs").clicks == 1
    assert store.clicks_since("user_a", NOW - timedelta(days=1)) == [NOW]


def test_stats_are_owner_only_and_do_not_add_a_click():
    store = MemoryStore()
    make(store, code="docs")
    assert stats(store, "user_a", "docs").clicks == 0
    assert stats(store, "user_b", "docs") is None
    assert stats(store, "user_a", "missing") is None
    assert store.get_by_code("docs").clicks == 0
    assert store.clicks_since("user_a", NOW - timedelta(days=1)) == []


def test_list_is_newest_first_for_that_account_only():
    store = MemoryStore()
    make(store, url="https://example.com/old", code="old")
    create_link(
        store,
        "user_a",
        "https://example.com/new",
        "new",
        now=NOW + timedelta(minutes=5),
        limit=30,
        site_host=HOST,
    )
    make(store, url="https://example.com/other", code="theirs", owner="user_b")
    codes = [link.code for link in list_links(store, "user_a")]
    assert codes == ["new", "old"]
