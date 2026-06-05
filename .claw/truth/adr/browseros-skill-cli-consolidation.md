# ADR: skills 层浏览器操作统一收口到 browseros-cli

## Status

accepted

## Context

`.openclaw/skills` 中原先存在多条面向浏览器、DOM、页面操作的用户路径，部分仍会把 MCP、Playwright 等旧入口暴露给使用者。随着 `browseros-cli` 成为统一的本地执行入口，技能层如果继续保留旧入口，会让用户流程分叉，也会让后续新增 skill 继续复制旧路径。

这次扫描与收口覆盖了 `browser-agent-workflow`、`scraper-agent-workflow`、`adaptive-announcement-scraper`（Stage 2）、`playwright`、`crawler-optimizer`，并保留 `automation-workflows`。结论是：浏览器相关 skill 应统一以 `browseros-cli` 为唯一用户入口，避免继续暴露 MCP/Playwright 直连路径。

## Decision

所有涉及浏览器、DOM、页面操作的 skill，在面向使用者的流程上统一收口到 `browseros-cli`：

1. skill 文档和默认流程优先描述 `browseros-cli`，不再把 MCP/Playwright 作为用户首选入口。
2. 旧的 MCP 或 Playwright 直连路径只能作为兼容或降级说明，不得作为主流程对外呈现。
3. 新增浏览器相关 skill 时，默认沿用 `browseros-cli` 作为唯一用户入口，避免重新引入多入口分叉。
4. `automation-workflows` 这类不直接面向浏览器操作的 skill 可保留原有定位，不强制改写为浏览器 CLI 流程。

## Alternatives Considered

- **继续保留 MCP / Playwright 作为并列主入口**：会让技能层长期双轨并存，用户和维护者都更难判断该走哪条路。
- **只改文案，不收口流程**：无法阻止后续实现继续复用旧入口。
- **所有 skill 一刀切改成同一套流程**：会误伤 `automation-workflows` 这类本来不需要浏览器 CLI 的 skill。

## Related Code

| Path | Role |
| --- | --- |
| `.openclaw/skills/browser-agent-workflow/` | 已收口到 `browseros-cli` 的浏览器类 skill 代表 |
| `.openclaw/skills/scraper-agent-workflow/` | 已收口到 `browseros-cli` 的抓取类 skill 代表 |
| `.openclaw/skills/adaptive-announcement-scraper/` | Stage 2 收口对象 |
| `.openclaw/skills/playwright/` | 旧入口需要退出用户主流程 |
| `.openclaw/skills/crawler-optimizer/` | 已改为 CLI 化的优化类 skill |
| `.openclaw/skills/automation-workflows/` | 保留项，说明并未被统一改写 |

## Consequences

- 用户侧浏览器类技能入口更统一，后续不会继续看到 MCP / Playwright 旧路径。
- 新增浏览器相关 skill 时更容易复用同一入口规范，减少重复设计。
- 需要持续复核旧术语残留，确保文案和流程没有悄悄回退到旧入口。
- 后续若新增 `daily-news-crawler` 之类的 skill，需要按 `browseros-cli` 的 tool call 示例来设计，不要再回到旧协议直连思路。

## Search Terms

- `browseros-cli`
- `MCP`
- `Playwright`
- `browser-agent-workflow`
- `scraper-agent-workflow`
- `adaptive-announcement-scraper`
- `crawler-optimizer`
- `automation-workflows`
