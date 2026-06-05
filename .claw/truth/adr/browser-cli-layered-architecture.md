# ADR: browser cli 分层接口与类型设计

## Status

accepted

## Context

browser cli 需要同时支持命令解析、后端进程管理、MCP 协议通信与结构化输出等职责。若混在一层实现，将导致：

- 无法独立替换后端（BrowserOS MCP → chrome-devtools-mcp）
- 测试困难（进程管理和协议编解码耦合）
- 命令扩张时职责边界模糊

项目早期（BrowserOS 路线）的 registry + call 层架构将命令注册、MCP 调用、输出逻辑混合在少量模块中，替换后端时不适配。

## Decision

采用**四层接口 + 协议基类**的分层设计：

1. **Transport 层**（`TransportClient`）：进程生命周期 + 消息收发 + 错误过滤。关注 JSON-RPC over stdio 的编解码和通道管理。
2. **Driver 层**（`BackendDriver`）：会话管理 + 工具代理 + 保活与健康探测。对 transport 层建封装，向上层暴露 `ensure_ready` / `call_tool` / `list_tools` 等操作。
3. **Command 层**（`CliCommand`）：CLI 子命令注册与分发。调用 driver 层执行，输出走统一 envelope。
4. **CLI 入口层**：全局参数解析 + 子命令路由 + 输出格式控制（`--json` / 纯文本）。

层间契约通过 `protocol.py` 中定义的 `ToolInfo` / `ToolCallRequest` / `ToolCallResult` 等协议类型约束，各层实现可独立替换。

各层职责边界：

| 层               | 依赖             | 对外暴露                               |
| ---------------- | ---------------- | -------------------------------------- |
| TransportClient  | jsonrpc, subprocess | send_request, read_response, close    |
| BackendDriver    | TransportClient, session | ensure_ready, call_tool, list_tools |
| CliCommand       | BackendDriver, output | run(args) -> OutputEnvelope            |
| cli.py           | CliCommand, argparse | 入口 + 路由                            |

## Alternatives Considered

- **单体实现**：所有逻辑混在 cli.py 中快速开发，但替换后端需重写全部，且无法单层测试。
- **二分层（transport + cli）**：缺少 driver 层，transport 直接暴露 JSON-RPC 细节到命令层，耦合偏高。

## Related Code

| Path                                    | Role                                        |
| --------------------------------------- | ------------------------------------------- |
| `src/browseros_cli/interfaces.py`       | TransportClient、BackendDriver 抽象接口       |
| `src/browseros_cli/types.py`            | ToolInfo、ToolCallRequest 等类型定义           |
| `src/browseros_cli/protocol.py`         | Request/Response protocol 基类                |
| `src/browseros_cli/jsonrpc.py`          | Transport 层实现                              |
| `src/browseros_cli/stdio_transport.py`  | Transport 层实现                              |
| `src/browseros_cli/driver_index.py`     | Driver 层入口                                 |
| `src/browseros_cli/driver_session.py`   | Driver 会话管理                                |
| `src/browseros_cli/driver_process.py`   | 子进程生命周期                                 |
| `src/browseros_cli/driver_types.py`     | Driver 专用类型                                |
| `src/browseros_cli/driver_errors.py`    | Driver 专用错误                                |
| `src/browseros_cli/cli.py`              | CLI 入口 + 命令注册                            |

## Consequences

- 替换后端只需实现新的 driver 实现（替换 `driver_index.py` 的 `create_driver` 工厂），transport 与 command 层无需修改。
- 单层可独立测试：transport 层可用 mock stdio 测试，driver 层可用 mock transport 测试，command 层可用 mock driver 测试。
- 新增命令只需注册新的 `CliCommand` 子类并调用 driver 方法，无需关心底层通信细节。
- 抽象接口增加了少量样板代码（interfaces.py + types.py + protocol.py），但提高了架构清晰度与可测性。

## Search Terms

- `TransportClient`
- `BackendDriver`
- `CliCommand`
- `interfaces.py`
- `protocol.py`
- `ensure_ready`
