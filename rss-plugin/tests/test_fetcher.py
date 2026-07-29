import asyncio
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from rss_plugin.fetcher import fetch_article, fetch_feed


def test_fetch_rss_and_article(tmp_path: Path, monkeypatch):
    fixture = Path(__file__).parent / "fixtures"
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        lambda *args, **kwargs: SimpleHTTPRequestHandler(
            *args, directory=str(fixture), **kwargs
        ),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("FEED_ALL_ALLOW_PRIVATE_URLS", "1")
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        feed = asyncio.run(fetch_feed(f"{base}/feed.xml"))
        assert feed["success"] is True
        assert feed["entries"][0]["title"] == "Fixture Article"
        article, error = asyncio.run(fetch_article(f"{base}/article.html"))
        assert error is None
        assert "full article content" in article
    finally:
        server.shutdown()
