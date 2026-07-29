# feed-all

Portable RSS, Atom, webpage subscription, article reading, and MCP service.

## Install

The workspace implementation is currently `0.2.1`. For a local checkout:

```bash
uv run --directory rss-plugin feed-all
```

After a release is published to PyPI, the portable installation is:

```bash
uvx feed-all
```

Use `FEED_ALL_DATA_DIR` to select the SQLite data directory. The default is
`~/.feed-all`. Local/private URLs are disabled by default; set
`FEED_ALL_ALLOW_PRIVATE_URLS=1` only for controlled tests.

## Host configuration

Claude Code/Desktop and compatible MCP hosts use JSON:

```json
{
  "mcpServers": {
    "feed-all": {
      "command": "uvx",
      "args": ["feed-all"]
    }
  }
}
```

For a local checkout, replace the command and args with:

```json
{
  "command": "uv",
  "args": ["run", "--directory", "/ABSOLUTE/PATH/rss-plugin", "feed-all"]
}
```

Codex uses TOML:

```toml
[mcp_servers.feed_all]
command = "uvx"
args = ["feed-all"]
```

The MCP `tools/list` response is the authoritative runtime contract. The
current tool names are recorded in `references/tools.md`.

`mcp` is intentionally constrained to `<2` in the package metadata because
the current server uses the MCP 1.x `fastmcp` import path.

Entries retain title, URL, date, source, authors, preview, and read state by
default. Full article content is fetched on demand and is not persisted unless
`FEED_ALL_PERSIST_CONTENT=1` is set. Use `FEED_ALL_MAX_ENTRIES` and
`FEED_ALL_RETENTION_DAYS` to bound local storage.

## Workflow

1. Discover or preview a URL with `rss_discover` or `rss_fetch`.
2. Subscribe with `rss_subscribe` (`rss`, `atom`, or `webpage`).
3. Refresh one source or all sources with `rss_refresh`.
4. Search and read with `rss_list_entries`, `rss_search`, and `rss_get_entry`.
   Use `offset` plus the returned `has_more` flag for pagination, or use
   `since`, `feed_id`, and `category` to reduce daily digest input.
5. Use `rss_check_health` when diagnosing a source.

The skill documentation is available in `SKILL.md`. The compatibility skill
name `rss-plugin-installer` is retained for hosts that use the GitHub skill's
original trigger name.
