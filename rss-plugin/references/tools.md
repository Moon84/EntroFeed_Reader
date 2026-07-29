# MCP tool contract

This list documents the `feed-all` 0.2.1 server surface. Host runtimes should
use MCP `tools/list` as the final authority.

| Tool | Purpose |
| --- | --- |
| `rss_subscribe` | Subscribe to RSS, Atom, or webpage sources |
| `rss_fetch` | Preview a source without subscribing |
| `rss_list_feeds` | List subscriptions |
| `rss_refresh` | Refresh one source or all eligible sources |
| `rss_list_entries` | List stored entries with `offset`, `since`, `feed_id`, and `category` filters; returns `has_more` |
| `rss_search` | Search stored title/preview/content with pagination and source/time filters |
| `rss_get_entry` | Read an entry; set `fetch_content=true` for selected article content |
| `rss_discover` | Discover feed URLs from a webpage |
| `rss_check_health` | Inspect or revalidate source health |
| `rss_mark_read` | Mark an entry as read |
| `rss_unsubscribe` | Remove a subscription |
| `rss_update_feed` | Update subscription metadata |
| `rss_export_opml` | Export subscriptions as OPML |
| `rss_import_opml` | Import subscriptions from OPML |

## Daily digest contract

Use `rss_refresh`, then request compact pages from `rss_list_entries` or
`rss_search`. Start with `limit=100`, increment `offset` only when
`has_more=true`, and filter by `since`/`category` before asking the Agent to
summarize. Do not assume full text is stored or use a scheduler inside this
service.

## Retention and content

The default is metadata plus a bounded preview. Article content is ephemeral
unless `FEED_ALL_PERSIST_CONTENT=1` is explicitly enabled. Storage bounds are
controlled by `FEED_ALL_MAX_ENTRIES` (default 5000 per feed),
`FEED_ALL_RETENTION_DAYS` (default 0, disabled), and
`FEED_ALL_MAX_PREVIEW_CHARS` (default 500).
