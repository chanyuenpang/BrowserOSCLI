# ADR: browserCLI skill 统一沿用 `browseros-cli` 入口

## Status

accepted

## Context

本次计划原本目标是整理一份新的 browserCLI skill 到 `.openclaw/skills/`，但完成记录显示，最终并没有新建重复 skill，而是增强既有的 `browser-agent-workflow`，把浏览器类技能统一收口到 `browseros-cli`。

这说明当前真正需要固化的不是“再造一个 browserCLI skill”，而是：后续新增或整理浏览器类 skill 时，不应再次引入新的直连入口，而应继续沿用 `browseros-cli` 作为统一用户入口。

## Decision

浏览器类 skill 的对外入口继续统一为 `browseros-cli`，并以 `browser-agent-workflow` 作为默认承载与说明载体；不再为 browserCLI 方向单独新建重复 skill 入口。

具体约束如下：

1. 新增浏览器相关 skill 时，优先复用既有 `browser-agent-workflow` / `browseros-cli` 体系，不再创建并列的 browserCLI 主入口。
2. skill 文案与流程说明应围绕 `browseros-cli` 组织，避免再次引入 MCP / Playwright 直连作为用户主路径。
3. 若需要扩展浏览器能力，应优先增强现有 skill 的规则与边界，而不是复制出新的同类 skill。

## Alternatives Considered

- **新建独立 browserCLI skill**：会制造与现有 `browser-agent-workflow`、`browseros-cli` 的并列入口，增加理解和维护成本。
- **保留多入口并行**：会让用户在不同 browser skill 之间选择，最终破坏统一收口目标。
- **只更新文案，不固化入口**：无法防止后续再次生成重复 skill。

## Related Code

| Path | Role |
| --- | --- |
| `.openclaw/skills/browser-agent-workflow/` | 本次最终被增强的统一承载 skill |
| `.openclaw/skills/` | 浏览器类 skill 的入口归属目录 |
| `browseros-cli` | 统一浏览器操作入口 |

## Consequences

- 后续整理 browserCLI 相关能力时，决策标准更明确：优先增强既有统一入口，而不是新建重复 skill。
- skill 体系的浏览器入口更少分叉，用户更容易判断该走哪条路径。
- 如果未来确实需要新的浏览器类 skill，必须先说明它与 `browser-agent-workflow` / `browseros-cli` 的边界差异。

## Search Terms

- `browserCLI`
- `browser-agent-workflow`
- `browseros-cli`
- `.openclaw/skills`
- `Playwright`
- `MCP`