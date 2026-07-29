---
name: rss-plugin-installer
description: RSS MCP 插件安装与基础使用；兼容 GitHub 上游 skill 名称，实际能力由 feed-all MCP 服务提供
tags: [rss, feed, mcp, install, compatibility]
metadata:
  canonical_skill: feed-all
  mcp_server: feed_all
---

# RSS MCP 插件兼容入口

这是 GitHub `Moon84/feed-all-skill` 使用的原始 skill 名称，保留它是为了
兼容已有 Codex、Claude 或其他 Agent 配置。新的配置和能力说明以同目录
下的 `feed-all` skill 以及 MCP `tools/list` 为准。

## 本地 EntroFeed checkout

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

## 已发布版本

当 `feed-all` 的目标版本已发布到 PyPI 后，使用 `uvx feed-all`。当前 0.2.1
要求 `mcp>=1,<2`；不要把尚未发布的本地 checkout 能力误认为 PyPI 版本能力。

使用 `rss_fetch`/`rss_discover` 验证来源，使用 `rss_subscribe` 订阅，使用
`rss_refresh` 刷新，再用 `rss_list_entries`、`rss_search` 和 `rss_get_entry`
读取。日报优先使用 `since`、`category`、`feed_id`、`offset` 和 `has_more`。
私有 URL 默认禁用；正文按需读取且默认不持久化。
