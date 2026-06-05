# ADR: browseros-cli 精简 skill 仅负责 CLI 心智模型

## Status

accepted

## Context

本次完成的目标不是再造一套浏览器执行工作流，而是新增一个独立的 `browseros-cli` 精简 skill，用极少上下文解释 CLI 如何工作，并把真正的执行流程留给 `browser-agent-workflow`。

当用户强调 context 珍贵时，如果 skill 继续复制完整工作流，会把命令面、边界说明、执行说明重复写一遍，导致技能入口变重，也会和已有 `browser-agent-workflow` 的职责重叠。

## Decision

`browseros-cli` skill 只承担“CLI 如何工作”的说明职责，采用极简结构：

1. 只保留最小命令面与运行心智模型，不复制完整浏览器任务流程。
2. 与 `browser-agent-workflow` 的分工清晰：前者解释入口与工作方式，后者承载执行型流程。
3. 新增或整理浏览器相关 skill 时，优先采用“心智模型 + 最小命令面 + 跳转边界”的写法，避免把完整流程塞进入口 skill。

## Alternatives Considered

- **把完整 browser workflow 一并写进新 skill**：信息量过大，会重复消耗 context，也会和既有 workflow 形成职责重叠。
- **只做一句话跳转，不解释 CLI**：虽然更短，但无法建立用户对 CLI 的基本工作模型。
- **继续复用旧浏览器 skill 入口**：会让新的 CLI 入口缺少明确边界，不利于后续统一。

## Related Code

| Path | Role |
| --- | --- |
| `.openclaw/skills/browseros-cli/SKILL.md` | 新增的极简 CLI skill 入口 |
| `.openclaw/skills/browser-agent-workflow/` | 承担具体浏览器执行流程的既有 skill |

## Consequences

- 用户可以用更少的上下文理解 `browseros-cli`，降低入口成本。
- 执行型流程被稳定留在 `browser-agent-workflow`，职责边界更清楚。
- 后续若再扩展浏览器类 skill，应优先继承这种“轻入口、重跳转”的结构，避免重复膨胀。

## Search Terms

- `browseros-cli`
- `browser-agent-workflow`
- `SKILL.md`
- `help`
- `health`
- `tools list`
- `call`