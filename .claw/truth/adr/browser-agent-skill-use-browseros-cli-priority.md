# ADR: browser-agent skill 优先使用 browseros-cli

## Status

accepted

## Context

browser-agent 原先直接依赖 BrowserOS MCP 调用链。随着 `browseros-cli` 成为本地可执行入口，技能层需要收口到统一 CLI，避免继续让上层直接感知裸 MCP 细节。

这样做的背景是：

- 直接调用 MCP 会把协议、进程管理和命令语义耦合到 skill 里。
- CLI 已经成为更稳定的本地入口，便于统一调试、封装和后续替换后端。
- 技能层如果继续保留裸 MCP 调用，将和 CLI 架构目标相冲突。

## Decision

将 `browser-agent` skill 的首选执行路径改为 **`browseros-cli`**，由 CLI 负责再向下对接后端能力；不再把 BrowserOS MCP 作为技能层的首选直连方式。

技能层的职责边界应收敛为：

1. 优先调用 `browseros-cli` 完成浏览器相关操作。
2. 仅在 CLI 不可用或明确需要降级时，再考虑底层协议级路径。
3. 技能文档和实现说明应围绕 CLI 入口组织，而不是围绕 MCP 端点组织。

## Alternatives Considered

- **继续直接调 BrowserOS MCP**：保留了协议细节暴露，且与 CLI 统一入口目标相反。
- **同时保留 CLI 与 MCP 双路径并列**：会让技能选择逻辑长期分叉，增加维护和回归成本。
- **仅做命令说明更新，不改优先级**：无法真正约束后续调用路径。

## Related Code

| Path | Role |
| --- | --- |
| `browser-agent` skill 文档 | 技能调用路径与优先级说明 |
| `browseros-cli` | 本地浏览器操作入口 |
| BrowserOS MCP 相关调用链 | 旧的底层直连路径 |

## Consequences

- 技能调用链更统一，后续排障优先看 CLI 层而不是裸 MCP。
- 需要补充 CLI 不可用时的降级策略说明，避免技能在边界条件下失去可用性。
- 若以后更换后端实现，技能层通常不需要再次改写，只要 CLI 语义保持稳定。

## Search Terms

- `browser-agent`
- `browseros-cli`
- `BrowserOS MCP`
- `MCP`
- `skill`
