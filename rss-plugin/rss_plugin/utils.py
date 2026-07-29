from __future__ import annotations

import ipaddress
import os
import re
import socket
from datetime import datetime, timezone
from urllib.parse import urlparse


def _env_int(name: str, default: int, minimum: int = 0) -> int:
    try:
        return max(int(os.getenv(name, str(default))), minimum)
    except ValueError:
        return default


def _env_float(name: str, default: float, minimum: float = 0.1) -> float:
    try:
        return max(float(os.getenv(name, str(default))), minimum)
    except ValueError:
        return default


MAX_RESPONSE_BYTES = _env_int("FEED_ALL_MAX_RESPONSE_BYTES", 8 * 1024 * 1024, 1024)
MAX_PREVIEW_CHARS = _env_int("FEED_ALL_MAX_PREVIEW_CHARS", 500, 80)
REFRESH_TIMEOUT_SECONDS = _env_float("FEED_ALL_REFRESH_TIMEOUT_SECONDS", 45)


def now_ts() -> int:
    return int(datetime.now(timezone.utc).timestamp())


def validate_url(url: str) -> str:
    value = url.strip()
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only http:// and https:// URLs are supported")
    if parsed.username or parsed.password:
        raise ValueError("URLs with embedded credentials are not supported")
    if os.getenv("FEED_ALL_ALLOW_PRIVATE_URLS", "0") != "1":
        host = parsed.hostname.lower().rstrip(".")
        try:
            addresses = {ipaddress.ip_address(host)}
        except ValueError:
            try:
                addresses = {
                    ipaddress.ip_address(item[4][0])
                    for item in socket.getaddrinfo(host, None)
                }
            except socket.gaierror as exc:
                raise ValueError(f"URL host cannot be resolved: {host}") from exc
        if any(
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
            for address in addresses
        ):
            raise ValueError(
                "Private and loopback URLs are disabled; set FEED_ALL_ALLOW_PRIVATE_URLS=1 for local testing"
            )
    return value


def clean_html(html: str) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html or "", "html.parser")
    for node in soup(
        ["script", "style", "nav", "header", "footer", "aside", "noscript", "iframe"]
    ):
        node.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()


def markdown_entry(entry: dict) -> str:
    title = entry.get("title") or "Untitled"
    url = entry.get("url") or ""
    preview = entry.get("preview") or entry.get("content") or ""
    return (
        f"- [{title}]({url})\n  {preview[:500]}"
        if url
        else f"- {title}\n  {preview[:500]}"
    )
