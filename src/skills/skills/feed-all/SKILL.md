---
name: feed-all
description: RSS、Atom、网页订阅与文章读取，通过 feed-all MCP 服务执行
metadata:
  mcp_server: feed_all
  compatibility_alias: rss-plugin-installer
---

# feed-all

本 skill 对应独立的 `feed-all` MCP 服务。MCP 的 `tools/list` 是工具能力的权威来源。

工作流：

1. 用 `rss_discover` 或 `rss_fetch` 验证来源。
2. RSS/Atom 使用 `rss_subscribe`；网页使用 `feed_type="webpage"`。
3. 用 `rss_refresh` 刷新一个或全部订阅。
4. 用 `rss_list_entries`、`rss_search`、`rss_get_entry` 读取条目；日报优先使用 `since`、`category`、`feed_id`、`offset` 和 `has_more` 控制输入规模。
5. 只有对选中的条目明确调用 `rss_get_entry(fetch_content=true)` 时才读取链接正文；0.2.1 默认不持久化正文。
6. 用 `rss_check_health` 检查来源状态。

Codex、Claude Code、Claude Desktop、Cline 等宿主必须分别注册 MCP server。当前 EntroFeed 的 Codex 配置使用绝对路径和 `uv run` 启动 `rss-plugin`。PyPI/uvx 安装时需保持 `mcp>=1,<2`；遇到 MCP 2.x 解析冲突时，使用固定依赖的独立 venv。

默认只持久化订阅元数据、链接、有限 preview 和阅读状态。仅设置
`FEED_ALL_PERSIST_CONTENT=1` 时才保存正文；`FEED_ALL_MAX_ENTRIES`、
`FEED_ALL_RETENTION_DAYS` 和 `FEED_ALL_MAX_PREVIEW_CHARS` 用于限制存储规模。
