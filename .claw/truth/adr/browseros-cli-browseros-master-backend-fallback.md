# ADR: browseros-cli 回切 BrowserOS 主后端并保留 Chrome 兼容降级

## Status

accepted

## Context

本轮计划确认：BrowserOS 当前已恢复可用，且 `browseros-cli` 的主叙事不应继续围绕 `chrome-devtools-mcp`。之前把 BrowserOS 是否可用、CLI 默认后端选择、以及历史 Chrome 方案混在一起判断，容易造成“看起来还能跑，但主后端其实已经偏航”的问题。

计划同时确认了两个长期约束：

- 当 BrowserOS 可用时，`browseros-cli` 应全面回切到 BrowserOS 主路线，对用户侧隐藏 Chrome 作为主方案的存在感。
- Chrome 路线仍可保留，但只能作为显式或兼容性降级，不再作为默认主实现。

## Decision

将 `browseros-cli` 的默认后端固定回 BrowserOS，并把 Chrome 方案降级为兼容 fallback。

具体规则是：

1. 无显式 endpoint 时，CLI 优先走 BrowserOS MCP 自动发现与初始化。
2. BrowserOS 一旦可用，就作为唯一主后端对外呈现；用户不应再把 Chrome 视为主方案。
3. Chrome 仅保留为 fallback，用于 BrowserOS 暂时不可用、或需要兼容旧环境时的降级路径。
4. 后续诊断、错误提示、测试基线与文档语义都应以 BrowserOS 为主叙事，不再默认围绕 `chrome-devtools-mcp` 展开。

## Alternatives Considered

- **继续以 `chrome-devtools-mcp` 作为主后端**：会延续旧叙事，和当前已确认可用的 BrowserOS 状态冲突。
- **BrowserOS / Chrome 双主并列**：会让默认行为与用户预期变模糊，也不利于收口。
- **彻底删除 Chrome 兼容路径**：虽然更干净，但会降低对历史环境的兼容性，不符合当前“主路线收口 + 最小降级保留”的策略。

## Related Code

| Path | Role |
| --- | --- |
| `src/browseros_cli/` | CLI 主实现与后端选择入口 |
| `src/browseros_cli/driver_session.py` | 后端自动发现、初始化与动作桥接核心路径 |
| `src/browseros_cli/commands/` | `doctor`、`health`、`ping`、`tools` 等命令输出语义收口点 |
| `tests/` | 默认后端选择、fallback 行为与真实命令回归覆盖 |

## Consequences

- 用户侧默认看到的是 BrowserOS 主路线，Chrome 不再抢占主叙事。
- 兼容 fallback 仍可保留，降低切回主后端后的历史环境风险。
- 未来若 BrowserOS 再次不可用，问题会更集中地暴露在 fallback 触发与诊断上，而不是悄悄退回旧方案。
- 若后续再次变更主后端选择策略，这条 ADR 需要同步更新。

## Search Terms

- `BrowserOS`
- `chrome-devtools-mcp`
- `fallback`
- `9201`
- `tools/list`
- `doctor`
- `health`
