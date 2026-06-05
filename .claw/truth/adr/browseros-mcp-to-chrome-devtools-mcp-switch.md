# ADR: 后端从 BrowserOS MCP 切换到 chrome-devtools-mcp

## Status

accepted

## Context

BrowserOS MCP CLI 化项目最初基于 BrowserOS 的 MCP endpoint 设计，默认指向 `http://127.0.0.1:9200/mcp`。经过多轮端口探测与最小 JSON-RPC 协议测试，确认：

- BrowserOS server **v0.0.82** 的 `/mcp` POST 端点对 `initialize`/`tools/list` 最小请求直接返回 HTTP 500（服务端内部未处理异常）。
- 9000/9001/9100 等其他端口均不构成可用的 MCP 入口（返回 503 或外壳响应）。
- 上游公开版本停留于 v0.0.82，无可升级版本，Issue #929 仅间接相关，无公开修复证据。

继续围绕 BrowserOS 推进会导致无限等待上游修复，且 CLI 项目无法验证端到端路径。

## Decision

放弃 BrowserOS MCP 路线，转向 **chrome-devtools-mcp** 作为后端。

chrome-devtools-mcp 是一个基于 Chrome DevTools Protocol (CDP) 的 MCP 服务器实现，可通过 stdout/stderr stdio 方式与 CLI 通信，不再依赖 HTTP 端点的可用性。

## Alternatives Considered

- **Playwright MCP**: 调研过，但 chrome-devtools-mcp 更轻量、可直接接入当前浏览器实例、接管已登录页面能力更好。
- **Puppeteer/CDP 直连**: 绕过 MCP 直接使用 CDP，但会失去 MCP 协议层的标准化工具封装。
- **mcp-proxy 转 HTTP**: 额外引入代理层，增加复杂度，不如 stdio 直连简洁。

## Related Code

| Path                                                 | Role                                       |
| ---------------------------------------------------- | ------------------------------------------ |
| `src/browseros_cli/`                                 | CLI 项目源码入口（从 browseros 迁移而来）      |
| `scripts/browseros-start.sh`                         | 遗留 BrowserOS 唤醒脚本，保留作为参考         |

## Consequences

- 端到端验证路径打通：stdout/stdin stdio 通信不受 HTTP 端口可用性影响。
- 依赖反向变化：不再需要 BrowserOS 进程始终存活并暴露 9200 MCP。
- 原有 BrowserOS MCP 命令的白名单注册（registry.yaml）迁移到 chrome-devtools-mcp 工具列表自动发现。
- 上游修复后可随时切回，架构层面 transport 层已抽象为接口。

## Search Terms

- `browseros_server`
- `chrome-devtools-mcp`
- `9200/mcp`
- `HTTP 500`
- `initialize tools/list`
