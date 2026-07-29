from __future__ import annotations

from calendar import timegm
from typing import Any
from urllib.parse import urljoin

import feedparser
import httpx

from .utils import MAX_RESPONSE_BYTES, clean_html, now_ts, validate_url

USER_AGENT = "feed-all/0.2 (+https://github.com/Moon84/feed-all-skill)"


async def fetch_text(url: str, timeout: float = 30) -> tuple[str | None, str | None]:
    safe_url = validate_url(url)
    try:
        async with httpx.AsyncClient(
            timeout=timeout, follow_redirects=False
        ) as client:
            for _ in range(6):
                # Validate every hop. Checking only the initial URL leaves an
                # SSRF gap when a public source redirects to a private host.
                safe_url = validate_url(safe_url)
                async with client.stream(
                    "GET", safe_url, headers={"User-Agent": USER_AGENT}
                ) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            return None, f"HTTP {response.status_code}: redirect without Location"
                        safe_url = urljoin(safe_url, location)
                        continue
                    response.raise_for_status()
                    chunks: list[bytes] = []
                    size = 0
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > MAX_RESPONSE_BYTES:
                            return None, f"Response exceeds {MAX_RESPONSE_BYTES} bytes"
                        chunks.append(chunk)
                    return b"".join(chunks).decode(
                        response.encoding or "utf-8", errors="replace"
                    ), None
            return None, "Too many redirects"
    except ValueError as exc:
        return None, str(exc)
    except httpx.TimeoutException:
        return None, f"Request timed out after {timeout:g}s"
    except httpx.HTTPStatusError as exc:
        return None, f"HTTP {exc.response.status_code}: {exc.response.reason_phrase}"
    except httpx.RequestError as exc:
        return None, f"Request failed: {exc}"


def _timestamp(entry: Any) -> int:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        value = getattr(entry, key, None)
        if value:
            return timegm(value)
    return now_ts()


def _authors(entry: Any) -> list[str]:
    if getattr(entry, "authors", None):
        return [
            item.get("name", "")
            for item in entry.authors
            if isinstance(item, dict) and item.get("name")
        ]
    author = getattr(entry, "author", "")
    return [author] if author else []


async def fetch_feed(url: str, timeout: float = 30) -> dict[str, Any]:
    text, error = await fetch_text(url, timeout)
    if error or text is None:
        return {"success": False, "error": error or "Empty response", "entries": []}
    parsed = feedparser.parse(text)
    if parsed.bozo and not parsed.entries:
        return {
            "success": False,
            "error": f"Invalid feed: {parsed.bozo_exception}",
            "entries": [],
        }
    entries = []
    for item in parsed.entries:
        link = getattr(item, "link", "") or ""
        if not link:
            continue
        content = ""
        if getattr(item, "content", None):
            content = "".join(
                part.get("value", "") for part in item.content if isinstance(part, dict)
            )
        content = content or getattr(item, "summary", "") or ""
        entries.append(
            {
                "title": getattr(item, "title", "") or link,
                "url": link,
                "published_at": _timestamp(item),
                "updated_at": _timestamp(item),
                "content": content,
                "preview": clean_html(content)[:500],
                "authors": _authors(item),
            }
        )
    return {
        "success": True,
        "title": getattr(parsed.feed, "title", "") or url,
        "description": getattr(parsed.feed, "description", "") or "",
        "feed_type": "atom"
        if "atom" in str(getattr(parsed, "version", "")).lower()
        else "rss",
        "entries": entries,
        "entry_count": len(entries),
    }


async def fetch_article(url: str) -> tuple[str | None, str | None]:
    html, error = await fetch_text(url)
    return (
        (clean_html(html), None)
        if html and not error
        else (None, error or "Empty article")
    )


async def discover_feed_urls(url: str) -> list[str]:
    html, _ = await fetch_text(url)
    if not html:
        return []
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    result: list[str] = []
    for link in soup.find_all("link"):
        if link.get("type") in {
            "application/rss+xml",
            "application/atom+xml",
        } and link.get("href"):
            result.append(urljoin(url, link["href"]))
    for anchor in soup.find_all("a", href=True):
        href = urljoin(url, anchor["href"])
        if "rss" in href.lower() or "atom" in href.lower():
            result.append(href)
    return list(dict.fromkeys(result))
