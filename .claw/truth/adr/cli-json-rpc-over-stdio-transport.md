# ADR: CLI 使用 JSON-RPC over stdio 对接 MCP server

## Status

accepted

## Context

browser cli 需要与后端 MCP server（chrome-devtools-mcp）通信。备选方案包括：

- **HTTP transport**: 类似 BrowserOS 路线通过 HTTP POST 发 JSON-RPC 请求，但强依赖 server 的 HTTP 端口可达。
- **stdio transport**: 通过子进程的 stdin/stdout 传递 JSON-RPC 消息，不依赖端口绑定，便于开发调试与进程生命周期管理。
- **Puppeteer SDK 直连**: 绕过 MCP 直接使用 Node SDK，丧失协议层封装。

调研阶段曾尝试多轮 HTTP 端口探测无果（9200/9001 均不可用），转 stdio 路线后被采纳为正式方案。

## Decision

采用 **JSON-RPC over stdio** 作为 browser cli 与后端 MCP server 的通信方式。实现为独立模块：

1. `jsonrpc.py` — JSON-RPC 2.0 消息编解码与 pending request 路由（request ID → future 映射）。
2. `stdio_transport.py` — 子进程生命周期管理、stdin 写入、stdout 行协议读取、错误分流。

CLI 启动时自动 spawn 后端进程，通过 stdio 发初始化请求，待 `initialized` 确认后进入就绪状态。

## Alternatives Considered

- **HTTP transport**（BrowserOS 路线经验证不可用）
- **mcp-proxy 转 HTTP**：额外的代理依赖，调试链路更长
- **Puppeteer 直连 SDK**：丧失 MCP 协议层工具发现/调用封装

## Related Code

| Path                                  | Role                                          |
| ------------------------------------- | --------------------------------------------- |
| `src/browseros_cli/jsonrpc.py`        | JSON-RPC 2.0 编解码 + pending request 路由     |
| `src/browseros_cli/stdio_transport.py` | stdio 进程管理 + 消息收发                       |
| `src/browseros_cli/driver_process.py`  | 子进程 ensure_ready 与生命周期控制               |

## Consequences

- **端到端可达**：不依赖特定端口可用性，cli 在 dev 模式下即可验证。
- **进程管理复杂度**：需要正确处理子进程的启动、健康探测、崩溃检测与清理。
- **消息线协议**：stdout 行协议需保证每条 JSON-RPC 消息严格一行，多行消息需序列化。
- **stdin/stdout 隔离**：stderr 用于日志/调试输出，保证 stdout 仅传输协议消息。
- 标准输入输出不与终端用户交互冲突，stderr 分流日志。

## Search Terms

- `stdio_transport`
- `jsonrpc`
- `JSON-RPC over stdio`
- `ensure_ready`
- `SubprocessCrashError`
