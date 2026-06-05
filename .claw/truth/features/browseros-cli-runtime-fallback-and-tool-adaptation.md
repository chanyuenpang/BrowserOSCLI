# browseros-cli 运行时兜底与工具适配

## 结论

`browseros-cli` 在切到 `chrome-devtools-mcp` 后，必须继续对外表现为稳定的单一 CLI 入口；当后端工具名、能力集或返回结构发生漂移时，CLI 要通过本地合成、动态映射和受控降级兜住，而不是把 `Tool not found` 直接暴露给用户。

## 长期行为 / 规则

- `tools/list` 的解析必须兼容两类返回：JSON-RPC `result` 包装结构，以及后端直接返回 `{tools: [...]}` 的结构。
- `page`、`tab`、`window`、`action`、`history`、`bookmark` 这类高层命令，应该通过运行时能力映射到后端真实工具；映射不到时，返回受控降级 envelope，而不是硬失败。
- `doctor`、`health`、`ping` 这类诊断命令，不应依赖旧的后端诊断工具名，优先用本地合成结果表达后端连通性或工具握手结果。
- 当后端不支持某个能力时，稳定返回 `supported: false` 和 `alternatives`，让上层知道“不可用但可解释”，而不是把异常链路抛穿。
- `browseros-cli` 的稳定性优先于后端工具名一致性；registry/handler 和后端工具集不一致时，先保 CLI 可用。

## 关联代码

| 路径 | 作用 |
| ---- | ---- |
| `src/browseros_cli/commands.py` | 命令层兜底逻辑、高层能力适配、本地合成诊断结果的集中点 |
| `src/browseros_cli/driver_session.py` | `tools/list` 响应解析，兼容直接 `tools` 结构与嵌套 `result.tools` 结构 |
| `src/browseros_cli/cli.py` | 启动时不要强制 eager `ensure_ready()`，改为按需触发能力协商 |
| `src/browseros_cli/errors.py` | 后端异常提示收敛到 `browseros-cli doctor` 这类 CLI 级诊断入口 |
| `src/browseros_cli/registry.yaml` | 命令注册与本地合成诊断命名对齐 |

## 真实调用链路

1. `cli.py` 只负责入口分发，不应在启动期提前把所有后端能力一次性拉起。
2. `commands.py` 在真正执行命令时，先通过 `list_tools` 获取真实可用工具集。
3. `driver_session.py` 负责把后端返回的 `tools/list` 结果稳定解析成可判断的工具清单。
4. `commands.py` 再根据 `HIGH_LEVEL_CAPABILITIES` 做映射：能映射就执行，不能映射就返回受控降级结果。
5. `doctor`、`health`、`ping` 走本地合成，不再把旧 MCP 诊断工具名当成硬依赖。

## 已知陷阱

- `tools/list` 如果只按 `response.get("result").get("tools")` 取值，会在后端直接返回 `{tools: [...]}` 时拿到空结果，误判为没有工具。
- `page --op list` 这类高层操作不要再硬绑旧工具名；旧注册名可能只是历史遗留，不代表新后端仍支持同名工具。
- `window` / `history` 之类命令在后端不支持时，最危险的不是“不可用”，而是直接死在 `Tool not found`，导致用户看不到替代方案。
- `doctor` / `health` / `ping` 的价值是诊断链路，不是复现旧后端管理协议；不要让它们重新依赖已经失效的旧工具名。

## 验证标准

- `tools/list` 能正确识别真实工具数量，不能再把真实工具解析成 0。
- `page --op list` 能自动映射到后端真实的 `list_pages` 等工具，而不是调用旧命名。
- `doctor` / `health` / `ping` 能在本地合成路径下输出稳定结果。
- 后端不支持 `window` / `history` 时，应返回稳定的 `supported: false` 和 alternatives，而不是抛 `Tool not found`。

## 关键检索词

- `HIGH_LEVEL_CAPABILITIES`
- `tools/list`
- `list_tools`
- `Tool not found`
- `supported: false`
- `alternatives`
- `doctor`
- `health`
- `ping`
- `page --op list`
