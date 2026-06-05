# ADR: BrowserOSCLI 全量 CLI 功能验证

## Status

proposed

## Context

本次计划的目标是完整验证 `browseros-cli` 当前 CLI 的实际可用性与失败边界，重点确认命令入口、默认 `stdio` 路径、显式 `endpoint` 路径、主要子命令行为是否与用户文档一致，并在发现问题时区分为代码缺陷还是环境限制。

这类验证的价值不在于单次修复，而在于为后续 CLI 入口稳定性提供可复用的边界认知，避免把环境问题误判成实现问题，也避免把实现缺陷当作文档偏差放过。

## Decision

将 `browseros-cli` 的全量功能验证作为一条可沉淀的架构验证结论：

1. 以命令入口、默认 `stdio`、显式 `endpoint`、主要子命令行为为核心检查面。
2. 验证结果必须回收为“实现约束”或“环境限制”的明确结论，而不是只记录执行状态。
3. 若验证发现 CLI 文档、入口行为或子命令语义之间存在稳定偏差，应以 ADR 形式固化为后续实现约束，避免重复踩坑。

## Alternatives Considered

- **只保留一次性验证记录**：信息会随任务结束而散失，无法长期约束后续 CLI 迭代。
- **直接写成特性文档**：会把验证结论写成使用说明，混淆“事实边界”和“功能介绍”。
- **不做沉淀**：如果问题属于稳定的入口/边界偏差，后续仍会反复调查。

## Related Code

| Path | Role |
| --- | --- |
| `browseros-cli` | 被验证的 CLI 入口与子命令集合 |
| `docs/` | 用户文档与 CLI 行为对照的参照来源 |

## Consequences

- 后续 `browseros-cli` 相关问题可以直接对照这条验证结论，减少重复排查。
- 促使 CLI 的入口、`stdio` 路径与 `endpoint` 路径保持文档一致性。
- 若发现稳定偏差，后续修复会更容易被定位为架构约束或兼容性问题。

## Search Terms

- `browseros-cli`
- `stdio`
- `endpoint`
- `tools list`
- `help`
- `health`
- `status`
