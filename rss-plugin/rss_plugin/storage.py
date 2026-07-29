from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from .models import Entry, Feed
from .utils import now_ts


def data_path() -> Path:
    return (
        Path(os.getenv("FEED_ALL_DATA_DIR", str(Path.home() / ".feed-all"))) / "data.db"
    )


class RSSStorage:
    def __init__(self, path: Path | None = None):
        self.path = path or data_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=15000")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS feeds (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE,
                    category TEXT NOT NULL DEFAULT 'uncategorized', type TEXT NOT NULL DEFAULT 'rss',
                    refresh_enabled INTEGER NOT NULL DEFAULT 1, check_interval_units INTEGER NOT NULL DEFAULT 1,
                    requires_vpn INTEGER NOT NULL DEFAULT 0, tags TEXT NOT NULL DEFAULT '[]',
                    parser_config TEXT NOT NULL DEFAULT '{}', added_at INTEGER NOT NULL,
                    last_polled_at INTEGER, consecutive_failures INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT, auto_disabled INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS entries (
                    id TEXT PRIMARY KEY, feed_id TEXT NOT NULL REFERENCES feeds(id) ON DELETE CASCADE,
                    title TEXT NOT NULL, url TEXT NOT NULL, published_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL, content TEXT NOT NULL DEFAULT '', preview TEXT NOT NULL DEFAULT '',
                    authors TEXT NOT NULL DEFAULT '[]', is_read INTEGER NOT NULL DEFAULT 0,
                    entry_type TEXT NOT NULL DEFAULT 'rss', UNIQUE(feed_id, url)
                );
                CREATE TABLE IF NOT EXISTS entry_content (
                    entry_id TEXT PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE,
                    url TEXT NOT NULL, content TEXT NOT NULL, created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_entries_feed_date ON entries(feed_id, published_at DESC);
                CREATE INDEX IF NOT EXISTS idx_entries_read_date ON entries(is_read, published_at DESC);
            """)
            conn.execute(
                "INSERT OR REPLACE INTO schema_meta(key, value) VALUES('schema_version', '2')"
            )

    @staticmethod
    def _feed(row: sqlite3.Row) -> Feed:
        return Feed(
            id=row["id"],
            name=row["name"],
            url=row["url"],
            category=row["category"],
            type=row["type"],
            refresh_enabled=bool(row["refresh_enabled"]),
            check_interval_units=row["check_interval_units"],
            requires_vpn=bool(row["requires_vpn"]),
            tags=json.loads(row["tags"] or "[]"),
            parser_config=json.loads(row["parser_config"] or "{}"),
            added_at=row["added_at"],
            last_polled_at=row["last_polled_at"],
            consecutive_failures=row["consecutive_failures"],
            last_error=row["last_error"],
            auto_disabled=bool(row["auto_disabled"]),
        )

    def add_feed(self, feed: Feed) -> bool:
        with self._connect() as conn:
            try:
                conn.execute(
                    """INSERT INTO feeds
                    (id,name,url,category,type,refresh_enabled,check_interval_units,requires_vpn,tags,parser_config,added_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        feed.id,
                        feed.name,
                        feed.url,
                        feed.category,
                        feed.type,
                        int(feed.refresh_enabled),
                        feed.check_interval_units,
                        int(feed.requires_vpn),
                        json.dumps(feed.tags),
                        json.dumps(feed.parser_config),
                        feed.added_at or now_ts(),
                    ),
                )
                return True
            except sqlite3.IntegrityError:
                return False

    def update_feed(self, feed_id: str, values: dict[str, Any]) -> Feed | None:
        allowed = {
            "name",
            "category",
            "refresh_enabled",
            "check_interval_units",
            "requires_vpn",
            "tags",
            "parser_config",
        }
        values = {key: value for key, value in values.items() if key in allowed}
        if not values:
            return self.get_feed(feed_id)
        if "tags" in values:
            values["tags"] = json.dumps(values["tags"])
        if "parser_config" in values:
            values["parser_config"] = json.dumps(values["parser_config"])
        assignments = ", ".join(f"{key} = ?" for key in values)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE feeds SET {assignments} WHERE id = ?",
                (*values.values(), feed_id),
            )
        return self.get_feed(feed_id)

    def get_feed(self, feed_id: str) -> Feed | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM feeds WHERE id = ?", (feed_id,)
            ).fetchone()
        return self._feed(row) if row else None

    def get_feed_by_url(self, url: str) -> Feed | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM feeds WHERE url = ?", (url,)).fetchone()
        return self._feed(row) if row else None

    def list_feeds(self) -> list[Feed]:
        with self._connect() as conn:
            return [
                self._feed(row)
                for row in conn.execute("SELECT * FROM feeds ORDER BY added_at DESC")
            ]

    def remove_feed(self, feed_id: str) -> bool:
        with self._connect() as conn:
            return (
                conn.execute("DELETE FROM feeds WHERE id = ?", (feed_id,)).rowcount > 0
            )

    def add_entry(self, entry: Entry) -> bool:
        with self._connect() as conn:
            cursor = conn.execute(
                """INSERT OR IGNORE INTO entries
                (id,feed_id,title,url,published_at,updated_at,content,preview,authors,is_read,entry_type)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    entry.id,
                    entry.feed_id,
                    entry.title,
                    entry.url,
                    entry.published_at,
                    entry.updated_at,
                    entry.content,
                    entry.preview,
                    json.dumps(entry.authors),
                    int(entry.is_read),
                    entry.entry_type,
                ),
            )
            return cursor.rowcount > 0

    def list_entries(
        self,
        feed_id: str | None = None,
        limit: int = 50,
        unread_only: bool = False,
        query: str | None = None,
        offset: int = 0,
        since: int | None = None,
        category: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses, args = [], []
        if feed_id:
            clauses.append("e.feed_id = ?")
            args.append(feed_id)
        if unread_only:
            clauses.append("e.is_read = 0")
        if query:
            clauses.append("(e.title LIKE ? OR e.preview LIKE ? OR e.content LIKE ?)")
            pattern = f"%{query}%"
            args.extend([pattern, pattern, pattern])
        if since is not None:
            clauses.append("e.published_at >= ?")
            args.append(since)
        if category:
            clauses.append("f.category = ?")
            args.append(category)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"""SELECT e.*, f.name feed_name, f.url feed_url, f.category feed_category, f.type feed_type
                FROM entries e JOIN feeds f ON f.id=e.feed_id {where}
                ORDER BY e.published_at DESC LIMIT ? OFFSET ?""",
                (*args, min(max(limit, 1), 200), max(offset, 0)),
            ).fetchall()
        return [
            dict(row) | {"authors": json.loads(row["authors"] or "[]")} for row in rows
        ]

    def get_entry(self, entry_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """SELECT e.*, f.name feed_name, f.url feed_url, f.category feed_category, f.type feed_type
                FROM entries e JOIN feeds f ON f.id=e.feed_id WHERE e.id=?""",
                (entry_id,),
            ).fetchone()
        return (
            dict(row) | {"authors": json.loads(row["authors"] or "[]")} if row else None
        )

    def mark_read(self, entry_id: str) -> bool:
        with self._connect() as conn:
            return (
                conn.execute(
                    "UPDATE entries SET is_read=1 WHERE id=?", (entry_id,)
                ).rowcount
                > 0
            )

    def save_content(self, entry_id: str, url: str, content: str) -> None:
        if os.getenv("FEED_ALL_PERSIST_CONTENT", "0") != "1":
            return
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO entry_content(entry_id,url,content,created_at) VALUES(?,?,?,?)",
                (entry_id, url, content, now_ts()),
            )
            conn.execute(
                "UPDATE entries SET content=?, preview=? WHERE id=?",
                (content, content[:500], entry_id),
            )

    def prune_entries(self, feed_id: str | None = None) -> int:
        try:
            max_entries = max(int(os.getenv("FEED_ALL_MAX_ENTRIES", "5000")), 0)
        except ValueError:
            max_entries = 5000
        try:
            retention_days = max(int(os.getenv("FEED_ALL_RETENTION_DAYS", "0")), 0)
        except ValueError:
            retention_days = 0
        deleted = 0
        with self._connect() as conn:
            feed_ids = [feed_id] if feed_id else [
                row["id"] for row in conn.execute("SELECT id FROM feeds")
            ]
            for current_feed_id in feed_ids:
                if retention_days > 0:
                    cursor = conn.execute(
                        "DELETE FROM entries WHERE feed_id=? AND published_at < ?",
                        (current_feed_id, now_ts() - retention_days * 86400),
                    )
                    deleted += cursor.rowcount
                if max_entries > 0:
                    cursor = conn.execute(
                        """DELETE FROM entries
                        WHERE feed_id=? AND id NOT IN (
                            SELECT id FROM entries WHERE feed_id=?
                            ORDER BY published_at DESC LIMIT ?
                        )""",
                        (current_feed_id, current_feed_id, max_entries),
                    )
                    deleted += cursor.rowcount
        return deleted

    def get_content(self, entry_id: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT content FROM entry_content WHERE entry_id=?", (entry_id,)
            ).fetchone()
        return row["content"] if row else None

    def record_error(self, feed_id: str, message: str) -> bool:
        with self._connect() as conn:
            conn.execute(
                "UPDATE feeds SET consecutive_failures=consecutive_failures+1,last_error=? WHERE id=?",
                (message[:500], feed_id),
            )
            row = conn.execute(
                "SELECT consecutive_failures FROM feeds WHERE id=?", (feed_id,)
            ).fetchone()
            disabled = bool(row and row["consecutive_failures"] >= 10)
            if disabled:
                conn.execute(
                    "UPDATE feeds SET auto_disabled=1,refresh_enabled=0 WHERE id=?",
                    (feed_id,),
                )
        return disabled

    def record_success(self, feed_id: str, polled_at: int) -> None:
        with self._connect() as conn:
            conn.execute(
                """UPDATE feeds SET consecutive_failures=0,last_error=NULL,auto_disabled=0,last_polled_at=? WHERE id=?""",
                (polled_at, feed_id),
            )
