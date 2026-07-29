from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4


@dataclass
class Feed:
    name: str
    url: str
    category: str = "uncategorized"
    type: str = "rss"
    id: str = field(default_factory=lambda: uuid4().hex)
    refresh_enabled: bool = True
    check_interval_units: int = 1
    requires_vpn: bool = False
    tags: list[str] = field(default_factory=list)
    parser_config: dict[str, Any] = field(default_factory=dict)
    added_at: int = 0
    last_polled_at: int | None = None
    consecutive_failures: int = 0
    last_error: str | None = None
    auto_disabled: bool = False

    def is_webpage(self) -> bool:
        return self.type in {"webpage", "crawl4ai"}


@dataclass
class Entry:
    feed_id: str
    title: str
    url: str
    published_at: int
    updated_at: int
    content: str = ""
    preview: str = ""
    authors: list[str] = field(default_factory=list)
    entry_type: str = "rss"
    id: str = field(default_factory=lambda: uuid4().hex)
    is_read: bool = False
