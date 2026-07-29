from __future__ import annotations

import asyncio
from hashlib import sha256
from typing import Any
from xml.sax.saxutils import escape

from mcp.server.fastmcp import FastMCP

from .fetcher import discover_feed_urls, fetch_article, fetch_feed
from .models import Entry, Feed
from .storage import RSSStorage
from .utils import MAX_PREVIEW_CHARS, REFRESH_TIMEOUT_SECONDS, markdown_entry, now_ts, validate_url

mcp = FastMCP(
    "feed-all", instructions="RSS, Atom, webpage subscriptions and article reading"
)
_storage: RSSStorage | None = None


def storage() -> RSSStorage:
    global _storage
    if _storage is None:
        _storage = RSSStorage()
    return _storage


def _entry_id(feed_id: str, url: str) -> str:
    return sha256(f"{feed_id}\0{url}".encode()).hexdigest()[:32]


def _entry_dict(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        key: entry.get(key)
        for key in (
            "id",
            "feed_id",
            "feed_name",
            "feed_url",
            "feed_category",
            "feed_type",
            "title",
            "url",
            "published_at",
            "preview",
            "authors",
            "is_read",
            "entry_type",
        )
    }


def _result(
    render_type: str, data: dict[str, Any], markdown: str = ""
) -> dict[str, Any]:
    return {
        "success": True,
        "render_type": render_type,
        "data": data,
        "markdown": markdown,
    }


def _stored_content(value: str) -> str:
    """Keep feed content ephemeral unless explicitly enabled by the host."""
    import os

    return value if os.getenv("FEED_ALL_PERSIST_CONTENT", "0") == "1" else ""


@mcp.tool()
async def rss_subscribe(
    url: str,
    name: str | None = None,
    category: str = "uncategorized",
    feed_type: str = "auto",
    requires_vpn: bool = False,
) -> dict[str, Any]:
    """Subscribe to an RSS/Atom feed or a webpage snapshot."""
    safe_url = validate_url(url)
    feed_type = feed_type.lower()
    if feed_type not in {"auto", "rss", "atom", "webpage"}:
        return {
            "success": False,
            "error": "feed_type must be auto, rss, atom, or webpage",
        }
    resolved_url, resolved_type, title = safe_url, feed_type, name
    if feed_type in {"auto", "rss", "atom"}:
        parsed = await fetch_feed(safe_url)
        if parsed["success"]:
            resolved_type, title = (
                parsed.get("feed_type", "rss"),
                title or parsed.get("title"),
            )
        elif feed_type != "auto":
            return {"success": False, "error": parsed.get("error", "Invalid feed")}
        else:
            discovered = []
            try:
                discovered = await discover_feed_urls(safe_url)
            except ValueError as exc:
                return {"success": False, "error": str(exc)}
            for candidate in discovered:
                parsed = await fetch_feed(candidate)
                if parsed["success"]:
                    resolved_url, resolved_type = (
                        candidate,
                        parsed.get("feed_type", "rss"),
                    )
                    title = title or parsed.get("title")
                    break
            else:
                resolved_type = "webpage"
    existing = storage().get_feed_by_url(resolved_url)
    if existing:
        return _result(
            "rss.feed",
            {
                "feed_id": existing.id,
                "name": existing.name,
                "url": existing.url,
                "type": existing.type,
            },
            "Already subscribed",
        )
    feed = Feed(
        name=title or resolved_url,
        url=resolved_url,
        category=category,
        type=resolved_type,
        requires_vpn=requires_vpn,
        added_at=now_ts(),
    )
    if not storage().add_feed(feed):
        return {"success": False, "error": "Feed already exists"}
    if resolved_type in {"rss", "atom"}:
        if not parsed.get("success"):
            storage().remove_feed(feed.id)
            return {"success": False, "error": parsed.get("error", "Feed fetch failed")}
        for item in parsed.get("entries", []):
            storage().add_entry(
                Entry(
                    feed_id=feed.id,
                    id=_entry_id(feed.id, item["url"]),
                    title=item["title"],
                    url=item["url"],
                    published_at=item["published_at"],
                    updated_at=item["updated_at"],
                    content=_stored_content(item.get("content", "")),
                    preview=item.get("preview", "")[:MAX_PREVIEW_CHARS],
                    authors=item.get("authors", []),
                )
            )
        storage().record_success(feed.id, now_ts())
    return _result(
        "rss.feed",
        {"feed_id": feed.id, "name": feed.name, "url": feed.url, "type": feed.type},
        f"Subscribed: {feed.name}",
    )


@mcp.tool()
async def rss_fetch(
    url: str, count: int = 10, full_content: bool = False
) -> dict[str, Any]:
    """Preview an RSS feed or read one webpage without subscribing."""
    parsed = await fetch_feed(url)
    if parsed["success"]:
        entries = parsed["entries"][: min(max(count, 1), 50)]
        if not full_content:
            entries = [{**item, "content": ""} for item in entries]
        return _result(
            "rss.entry_list",
            {"source": "rss", "title": parsed.get("title"), "entries": entries},
            "\n".join(markdown_entry(item) for item in entries),
        )
    article, error = await fetch_article(url)
    if article:
        return _result(
            "rss.entry_detail",
            {
                "source": "webpage",
                "url": url,
                "title": url,
                "content": article if full_content else article[:500],
            },
            f"# {url}\n\n{article[:MAX_PREVIEW_CHARS]}",
        )
    return {
        "success": False,
        "error": error or parsed.get("error", "Could not fetch URL"),
    }


@mcp.tool()
async def rss_list_feeds() -> dict[str, Any]:
    feeds = storage().list_feeds()
    data = [
        {
            "id": f.id,
            "name": f.name,
            "url": f.url,
            "category": f.category,
            "type": f.type,
            "refresh_enabled": f.refresh_enabled,
            "auto_disabled": f.auto_disabled,
            "last_error": f.last_error,
            "consecutive_failures": f.consecutive_failures,
            "last_polled_at": f.last_polled_at,
            "requires_vpn": f.requires_vpn,
        }
        for f in feeds
    ]
    return _result(
        "rss.feed_list",
        {"count": len(data), "feeds": data},
        "\n".join(f"- {item['name']}: {item['url']}" for item in data),
    )


@mcp.tool()
async def rss_refresh(feed_id: str | None = None) -> dict[str, Any]:
    """Refresh one feed or all eligible feeds and return per-feed results."""
    feeds = [storage().get_feed(feed_id)] if feed_id else storage().list_feeds()
    feeds = [
        feed
        for feed in feeds
        if feed and (feed_id or (feed.refresh_enabled and not feed.auto_disabled))
    ]
    results, total = [], 0

    async def refresh_one(feed: Feed) -> int:
        if feed.is_webpage():
            article, error = await fetch_article(feed.url)
            if error or not article:
                raise RuntimeError(error or "No readable webpage content")
            item = {
                "title": feed.name,
                "url": f"{feed.url}#snapshot-{sha256(article.encode()).hexdigest()}",
                "published_at": now_ts(),
                "updated_at": now_ts(),
                "content": _stored_content(article),
                "preview": article[:MAX_PREVIEW_CHARS],
                "authors": [],
            }
            count = int(
                storage().add_entry(
                    Entry(
                        feed_id=feed.id,
                        id=_entry_id(feed.id, item["url"]),
                        entry_type="webpage_snapshot",
                        **item,
                    )
                )
            )
        else:
            parsed = await fetch_feed(feed.url)
            if not parsed["success"]:
                raise RuntimeError(parsed.get("error", "Feed fetch failed"))
            count = 0
            for item in parsed["entries"]:
                count += int(
                    storage().add_entry(
                        Entry(
                            feed_id=feed.id,
                            id=_entry_id(feed.id, item["url"]),
                            content=_stored_content(item.get("content", "")),
                            preview=item.get("preview", "")[:MAX_PREVIEW_CHARS],
                            title=item["title"],
                            url=item["url"],
                            published_at=item["published_at"],
                            updated_at=item["updated_at"],
                            authors=item.get("authors", []),
                        )
                    )
                )
        storage().prune_entries(feed.id)
        return count

    for feed in feeds:
        try:
            count = await asyncio.wait_for(
                refresh_one(feed), timeout=REFRESH_TIMEOUT_SECONDS
            )
            storage().record_success(feed.id, now_ts())
            total += count
            results.append({"feed_id": feed.id, "status": "ok", "new_entries": count})
        except Exception as exc:
            results.append(
                {
                    "feed_id": feed.id,
                    "status": "error",
                    "error": str(exc),
                    "auto_disabled": storage().record_error(feed.id, str(exc)),
                }
            )
    return _result(
        "rss.refresh_result",
        {"feeds_refreshed": len(feeds), "new_entries": total, "results": results},
        "\n".join(f"- {item['feed_id']}: {item['status']}" for item in results),
    )


@mcp.tool()
async def rss_list_entries(
    feed_id: str | None = None,
    limit: int = 50,
    unread_only: bool = False,
    query: str | None = None,
    offset: int = 0,
    since: int | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    safe_limit = min(max(limit, 1), 200)
    safe_offset = max(offset, 0)
    entries = storage().list_entries(
        feed_id, safe_limit, unread_only, query, safe_offset, since, category
    )
    has_more = bool(
        storage().list_entries(
            feed_id, 1, unread_only, query, safe_offset + safe_limit, since, category
        )
    )
    data = [_entry_dict(entry) for entry in entries]
    return _result(
        "rss.entry_list",
        {
            "count": len(data),
            "entries": data,
            "offset": safe_offset,
            "limit": safe_limit,
            "has_more": has_more,
        },
        "\n".join(markdown_entry(entry) for entry in data),
    )


@mcp.tool()
async def rss_search(
    query: str,
    limit: int = 20,
    offset: int = 0,
    since: int | None = None,
    feed_id: str | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    """Search subscribed entries by title, preview, or stored content."""
    safe_limit = min(max(limit, 1), 200)
    safe_offset = max(offset, 0)
    entries = storage().list_entries(
        limit=safe_limit,
        query=query,
        offset=safe_offset,
        since=since,
        feed_id=feed_id,
        category=category,
    )
    has_more = bool(
        storage().list_entries(
            limit=1,
            query=query,
            offset=safe_offset + safe_limit,
            since=since,
            feed_id=feed_id,
            category=category,
        )
    )
    data = [_entry_dict(entry) for entry in entries]
    return _result(
        "rss.entry_list",
        {
            "query": query,
            "count": len(data),
            "entries": data,
            "offset": safe_offset,
            "limit": safe_limit,
            "has_more": has_more,
        },
        "\n".join(markdown_entry(entry) for entry in data),
    )


@mcp.tool()
async def rss_get_entry(entry_id: str, fetch_content: bool = False) -> dict[str, Any]:
    """Read an entry and optionally fetch/cache its linked webpage content."""
    entry = storage().get_entry(entry_id)
    if not entry:
        return {"success": False, "error": "Entry not found"}
    content = storage().get_content(entry_id) or entry.get("content", "")
    if fetch_content and entry.get("url") and len(content) < 800:
        fetched, _ = await fetch_article(entry["url"])
        if fetched:
            content = fetched
            storage().save_content(entry_id, entry["url"], content)
    storage().mark_read(entry_id)
    entry["content"] = content
    entry["is_read"] = True
    return _result(
        "rss.entry_detail",
        {"entry": entry},
        f"# {entry.get('title', 'Untitled')}\n\n{content[:8000]}",
    )


@mcp.tool()
async def rss_discover(url: str) -> dict[str, Any]:
    candidates = []
    try:
        parsed = await fetch_feed(url)
        if parsed["success"]:
            candidates.append(
                {
                    "url": url,
                    "title": parsed.get("title"),
                    "type": parsed.get("feed_type"),
                }
            )
        for candidate in await discover_feed_urls(url):
            if candidate == url:
                continue
            check = await fetch_feed(candidate)
            if check["success"]:
                candidates.append(
                    {
                        "url": candidate,
                        "title": check.get("title"),
                        "type": check.get("feed_type"),
                    }
                )
    except ValueError as exc:
        return {"success": False, "error": str(exc)}
    return _result(
        "rss.discovery",
        {"url": url, "feeds": candidates},
        "\n".join(f"- {item['url']}" for item in candidates),
    )


@mcp.tool()
async def rss_check_health(
    feed_id: str | None = None, revalidate: bool = False
) -> dict[str, Any]:
    feeds = [storage().get_feed(feed_id)] if feed_id else storage().list_feeds()
    result = []
    for feed in [item for item in feeds if item]:
        item = {
            "feed_id": feed.id,
            "name": feed.name,
            "url": feed.url,
            "type": feed.type,
            "refresh_enabled": feed.refresh_enabled,
            "auto_disabled": feed.auto_disabled,
            "consecutive_failures": feed.consecutive_failures,
            "last_error": feed.last_error,
            "last_polled_at": feed.last_polled_at,
        }
        if revalidate:
            if feed.is_webpage():
                _, error = await fetch_article(feed.url)
                item["reachable"] = error is None
                item["revalidate_error"] = error
            else:
                check = await fetch_feed(feed.url)
                item["reachable"] = check["success"]
                item["revalidate_error"] = check.get("error")
        result.append(item)
    return _result(
        "rss.source_health",
        {"feeds": result},
        "\n".join(
            f"- {item['name']}: {'ok' if item.get('reachable', not item['last_error']) else 'error'}"
            for item in result
        ),
    )


@mcp.tool()
async def rss_mark_read(entry_id: str) -> dict[str, Any]:
    return _result(
        "rss.entry_state",
        {"entry_id": entry_id, "is_read": storage().mark_read(entry_id)},
        "Marked as read",
    )


@mcp.tool()
async def rss_unsubscribe(feed_id: str) -> dict[str, Any]:
    return _result(
        "rss.op_result",
        {"feed_id": feed_id, "deleted": storage().remove_feed(feed_id)},
        "Unsubscribed",
    )


@mcp.tool()
async def rss_update_feed(
    feed_id: str,
    name: str | None = None,
    category: str | None = None,
    refresh_enabled: bool | None = None,
    check_interval_units: int | None = None,
    tags: list[str] | None = None,
    requires_vpn: bool | None = None,
) -> dict[str, Any]:
    values = {
        key: value
        for key, value in {
            "name": name,
            "category": category,
            "refresh_enabled": refresh_enabled,
            "check_interval_units": check_interval_units,
            "tags": tags,
            "requires_vpn": requires_vpn,
        }.items()
        if value is not None
    }
    if check_interval_units is not None and check_interval_units < 1:
        return {"success": False, "error": "check_interval_units must be >= 1"}
    feed = storage().update_feed(feed_id, values)
    return (
        _result(
            "rss.feed",
            {"feed": feed.__dict__ if feed else None},
            "Updated feed" if feed else "Feed not found",
        )
        if feed
        else {"success": False, "error": "Feed not found"}
    )


@mcp.tool()
async def rss_export_opml() -> dict[str, Any]:
    outlines = "".join(
        f'<outline text="{escape(feed.name)}" title="{escape(feed.name)}" type="rss" xmlUrl="{escape(feed.url)}" />'
        for feed in storage().list_feeds()
    )
    content = f'<?xml version="1.0" encoding="UTF-8"?><opml version="2.0"><head><title>feed-all</title></head><body>{outlines}</body></opml>'
    return _result(
        "rss.opml_result",
        {"opml_content": content, "feed_count": len(storage().list_feeds())},
        content,
    )


@mcp.tool()
async def rss_import_opml(opml_content: str) -> dict[str, Any]:
    from xml.etree import ElementTree

    try:
        root = ElementTree.fromstring(opml_content)
    except ElementTree.ParseError as exc:
        return {"success": False, "error": f"Invalid OPML XML: {exc}"}
    urls = []
    for outline in root.iter():
        url = outline.attrib.get("xmlUrl") or outline.attrib.get("url")
        if url:
            urls.append(url)
    imported = 0
    for url in dict.fromkeys(urls):
        try:
            result = await rss_subscribe(url)
            imported += int(
                result.get("success", False)
                and result.get("data", {}).get("feed_id") is not None
            )
        except ValueError:
            continue
    return _result(
        "rss.opml_result",
        {"imported": imported, "discovered": len(urls)},
        f"Imported {imported} feeds",
    )


def run_server() -> None:
    mcp.run(transport="stdio")
