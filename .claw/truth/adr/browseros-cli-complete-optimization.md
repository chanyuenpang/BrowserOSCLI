# ADR: browseros-cli 完整优化与真实动作闭环

## Status

accepted

## Context

browseros-cli 之前已经解决了入口统一、后端适配和基础验证，但本轮计划暴露出一组会长期影响使用体验的剩余问题：

- `tools/call`、`new_page`、`list_pages` 等真实动作在某些链路上会出现 `result=null`，导致 CLI 看起来“执行了”，但用户拿不到可判读结果。
- `doctor`、`health`、`ping`、`tools`、`page`、`tab`、`window`、`action`、`history`、`bookmark`、`call` 的成功、降级、失败语义不够统一，底层能力差异容易直接泄漏到用户侧。
- 顶层同名包导入冲突、`cleanup` 退出阻塞、旧工具名错位等问题说明，仅有命令注册和后端适配还不够，CLI 还需要把真实运行链收口成稳定入口。
- 验证不能只靠 mock，必须覆盖真实命令、真实浏览器动作，以及至少到达凭证/2FA 输入点的端到端链路。

## Decision

将 `browseros-cli` 的目标从“可用入口”提升为“屏蔽底层差异的统一真实动作入口”，并固定以下长期约束：

1. `tools/call` 及其高层命令必须返回可观测、可判读的结果；`result=null` 视为需要修复的失效链路，而不是可接受状态。
2. `doctor`、`health`、`ping`、`tools`、`page`、`tab`、`window`、`action`、`history`、`bookmark`、`call` 的输出语义要统一收敛为成功、降级、失败三类，避免把后端状态直接原样甩给用户。
3. `cleanup`、导入冲突、旧工具名错位等运行时问题必须作为 CLI 稳定性的组成部分处理，不允许只修单点命令而留下退出或加载层隐患。
4. 真实验证矩阵必须包含 `--help`、`doctor`、`health`、`ping`、`tools list`、`call new_page`、`call list_pages`、`take_snapshot`，并再加一个真实网页登录链路，至少验证到用户需要接手输入凭证或 2FA 为止。
5. 文档与测试只做最小同步：补回归、补关键约束说明，但不把临时排障过程写成长期行为规范。

## Alternatives Considered

- **只修 `result=null` 的单点问题**：能缓解一个症状，但无法阻止命令语义继续漂移。
- **继续以 mock 验证为主**：无法证明真实浏览器链路可用，也无法暴露退出清理、导入冲突这类运行时问题。
- **把失败统一暴露给用户**：会破坏 `browseros-cli` 作为统一入口的目标，用户仍需理解底层实现细节。
- **只更新文档，不补真实验证矩阵**：会让“看起来修好了”替代“真的能跑通”。

## Related Code

| Path | Role |
| --- | --- |
| `src/browseros_cli/driver_session.py` | `call_tool` 与真实动作结果桥接的核心路径 |
| `src/browseros_cli/commands/` | `doctor`、`health`、`ping`、`tools`、`page` 等命令语义收口点 |
| `src/browseros_cli/cleanup.py` | 退出清理与阻塞控制相关路径 |
| `src/browseros_cli/__init__.py` | 顶层导入与同名包冲突的入口锚点 |
| `tests/` | `result`、`cleanup`、导入冲突、命令语义与回归覆盖 |
| `README.md` | 用户侧命令说明与最小行为约束 |

## Consequences

- 使用者更容易拿到真实、可判读的命令结果，而不是只有“看似执行成功”的空壳输出。
- 命令层的成功/降级/失败语义会更稳定，后端差异不再轻易泄漏。
- 退出清理、导入冲突、旧工具名错位这类问题会被视为核心稳定性问题，不能只在局部命令里修补。
- 真实端到端验证成本会上升，但能显著降低“mock 通过、真实链路失败”的误判。
- 若后续 `tools/call` 的结果包装、命令语义或验证矩阵变化，这条 ADR 需要同步更新。

## Search Terms

- `tools/call`
- `new_page`
- `list_pages`
- `take_snapshot`
- `result=null`
- `doctor`
- `health`
- `ping`
- `cleanup`
- `browseros-cli`
