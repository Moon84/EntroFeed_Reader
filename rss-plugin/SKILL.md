---
name: feed-all
description: Cross-host RSS, Atom, webpage subscription and article-reading service through MCP.
metadata:
  mcp_server: feed-all
  entrypoint: feed-all
  data_dir_env: FEED_ALL_DATA_DIR
---

# feed-all

Use the `feed-all` MCP server for RSS/Atom subscriptions, webpage subscriptions, refresh, search, and article reading.

## Host setup

Start the server with an absolute path and `uv`:

```json
{
  "mcpServers": {
    "feed-all": {
      "command": "uv",
      "args": ["run", "--directory", "/ABSOLUTE/PATH/rss-plugin", "feed-all"]
    }
  }
}
```

Claude Code, Claude Desktop, Cline, and Codex must each register the MCP server in their own host configuration. The skill document is guidance; MCP `tools/list` is the authoritative capability contract.

## Workflow

1. Use `rss_discover` or `rss_fetch` to validate a source.
2. Use `rss_subscribe` with `feed_type="rss"`/`"atom"` for feeds or `feed_type="webpage"` for a page snapshot.
3. Use `rss_refresh` to fetch new items.
4. Use `rss_list_entries` or `rss_search` with `offset`, `since`, `feed_id`, and `category` filters for compact selection. Follow `has_more` for pagination.
5. Use `rss_get_entry(fetch_content=true)` only for selected entries that need article text. Content is ephemeral by default; set `FEED_ALL_PERSIST_CONTENT=1` only when explicit persistence is required.
6. Use `rss_check_health` before diagnosing a failed source.

Do not subscribe to private, paid, or authenticated content without authorization. Local/private URLs are disabled by default; set `FEED_ALL_ALLOW_PRIVATE_URLS=1` only for controlled local testing.
