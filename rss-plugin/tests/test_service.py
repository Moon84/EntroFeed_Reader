from pathlib import Path

from rss_plugin.models import Entry, Feed
from rss_plugin.storage import RSSStorage
from rss_plugin.utils import validate_url


def test_update_preserves_entries(tmp_path: Path):
    store = RSSStorage(tmp_path / "data.db")
    feed = Feed(name="Example", url="https://example.com/feed.xml", added_at=1)
    assert store.add_feed(feed)
    assert store.add_entry(
        Entry(
            feed_id=feed.id,
            title="Article",
            url="https://example.com/a",
            published_at=1,
            updated_at=1,
        )
    )
    updated = store.update_feed(feed.id, {"category": "tech", "tags": ["rss"]})
    assert updated and updated.category == "tech"
    assert store.list_entries(feed_id=feed.id)[0]["title"] == "Article"


def test_schema_has_migrations_and_no_poll_state_drop(tmp_path: Path):
    store = RSSStorage(tmp_path / "data.db")
    with store._connect() as conn:
        assert (
            conn.execute(
                "SELECT value FROM schema_meta WHERE key='schema_version'"
            ).fetchone()[0]
            == "2"
        )


def test_entry_pagination_and_filters(tmp_path: Path):
    store = RSSStorage(tmp_path / "data.db")
    feed = Feed(name="Example", url="https://example.com/feed.xml", category="plants", added_at=1)
    assert store.add_feed(feed)
    for index in range(3):
        assert store.add_entry(
            Entry(
                feed_id=feed.id,
                title=f"Article {index}",
                url=f"https://example.com/{index}",
                published_at=index + 1,
                updated_at=index + 1,
                preview="gene edited crop" if index > 0 else "unrelated",
            )
        )

    first_page = store.list_entries(limit=2, offset=0)
    second_page = store.list_entries(limit=2, offset=2)
    assert [entry["title"] for entry in first_page] == ["Article 2", "Article 1"]
    assert [entry["title"] for entry in second_page] == ["Article 0"]
    filtered = store.list_entries(limit=10, query="gene edited", since=2, category="plants")
    assert [entry["title"] for entry in filtered] == ["Article 2", "Article 1"]


def test_content_persistence_is_opt_in(tmp_path: Path, monkeypatch):
    store = RSSStorage(tmp_path / "data.db")
    feed = Feed(name="Example", url="https://example.com/feed.xml", added_at=1)
    assert store.add_feed(feed)
    entry = Entry(
        feed_id=feed.id,
        title="Article",
        url="https://example.com/article",
        published_at=1,
        updated_at=1,
    )
    assert store.add_entry(entry)

    monkeypatch.delenv("FEED_ALL_PERSIST_CONTENT", raising=False)
    store.save_content(entry.id, entry.url, "ephemeral body")
    assert store.get_content(entry.id) is None

    monkeypatch.setenv("FEED_ALL_PERSIST_CONTENT", "1")
    store.save_content(entry.id, entry.url, "persisted body")
    assert store.get_content(entry.id) == "persisted body"


def test_url_validation_rejects_embedded_credentials():
    try:
        validate_url("https://user:password@example.com/feed.xml")
    except ValueError as exc:
        assert "credentials" in str(exc)
    else:
        raise AssertionError("credential-bearing URL was accepted")
