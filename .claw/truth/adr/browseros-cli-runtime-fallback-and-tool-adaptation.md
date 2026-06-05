# ADR: browseros-cli 运行时兜底与工具适配

## Status

accepted

## Context

browseros-cli 已经切到 `chrome-devtools-mcp` 作为后端，但使用者仍然只应看到一个稳定的 CLI 入口，而不是被迫理解底层 MCP server 状态或工具名差异。

这次完成的计划再次确认了同一类长期问题：CLI 的命令层、registry/handler 与新后端工具集并不完全一致。现场验证与回归结果表明，若不做运行时兜底，`doctor`、`health`、`ping`、`tools list` 以及 `page`、`tab`、`window`、`action`、`history`、`bookmark` 等命令会在后端工具缺失、命名变化或能力差异时直接失败，破坏“只用 `browseros-cli` 就能运行”的使用预期。

## Decision

`browseros-cli` 必须在运行时对后端能力差异做兜底与适配，保证对外表现为稳定 CLI，而不是把后端不一致直接泄漏给使用者。

具体约束：

1. 对 `doctor`、`health`、`ping`、`tools list` 等命令，优先提供本地合成的可解释结果或受控错误，不把后端管理细节原样暴露给用户。
2. 对 `page`、`tab`、`window`、`action`、`history`、`bookmark` 等命令，允许根据后端实际能力进行动态适配、降级或错误收敛；其中 `page` 命令可以映射到能力等价的列表/发现路径，例如 `list_pages`。
3. `tools/list` 必须解析真实工具集，而不是继续硬编码旧 BrowserOS MCP 工具名；命令层应以运行时能力发现为准。
4. registry/handler 与后端工具集不一致时，以 CLI 的稳定性为优先，必要时通过本地合成结果、动态适配或友好错误来维持可用性。
5. 验收标准不是“后端工具名完全一致”，而是目标命令在新后端下仍能稳定执行，并给出可控结果；当后端不支持时，应返回受控降级而不是 `Tool not found`。

## Alternatives Considered

- **继续强依赖旧 BrowserOS MCP 工具名**：会把后端变化直接放大成用户侧故障，维护成本高。
- **要求用户手动切换后端模式**：违背单一入口原则，也会让 CLI 失去“开箱即用”的价值。
- **只修 `tools/list` 映射**：只能解决发现层，不足以覆盖实际执行路径上的能力差异。
- **继续让 `doctor`、`health`、`ping` 直连后端管理面**：会让诊断链依赖后端是否暴露特定工具名，和稳定 CLI 目标冲突。

## Related Code

| Path | Role |
| --- | --- |
| `src/browseros_cli/registry.yaml` | 命令注册与能力入口清单 |
| `src/browseros_cli/commands.py` | 命令执行与兜底逻辑集中点 |
| `src/browseros_cli/driver/` | 后端调用、会话和传输适配层 |
| `src/browseros_cli/session/` | 运行时会话与能力协商入口 |
| `src/browseros_cli/capabilities.py` | 运行时能力发现与命令映射的关键锚点 |

## Consequences

- 用户侧继续保持单一 `browseros-cli` 入口，不需要理解底层 MCP server 差异。
- 后端切换或能力漂移时，CLI 可以通过适配和降级维持可用性，而不是直接整体失效。
- `doctor`、`health`、`ping` 不再把后端管理负担暴露给用户，诊断链更稳定。
- 需要维护一层命令与后端能力映射，复杂度会上升，但能显著降低“后端换了就全坏”的风险。
- 主会话真实执行 `doctor` 仍暴露出打包/导入层的额外挂起风险，说明运行时兜底之外还需要补真实端到端回归。
- 后续新增命令时，必须同时考虑注册、适配和受控错误三条路径。

## Search Terms

- `browseros-cli`
- `chrome-devtools-mcp`
- `doctor`
- `health`
- `ping`
- `tools list`
- `list_pages`
- `registry`
- `handler`
- `Tool not found`
