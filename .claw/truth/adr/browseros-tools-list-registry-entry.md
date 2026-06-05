# ADR: BrowserOS tools/list 命令注册入口收口

## Status

accepted

## Context

BrowserOS CLI 的 `tools/list` 实现已经存在于命令与调用链路中，但在实际运行中，问题出在“实现存在”与“命令入口可执行”之间的注册收口。验证结果表明：

- `tools/list` 能真实列出 BrowserOS 工具。
- 只读工具调用 `get_active_page` 能成功执行。
- 但在此之前，命令层存在入口注册缺口，导致实现无法被稳定触达。

这类问题不是协议层或后端能力缺失，而是**命令注册与实现分离后，缺少最终挂载点**造成的可用性断层。

## Decision

将 BrowserOS 的 `tools/list` 能力收敛为**真正可执行的命令入口**，并以最小注册修正保证：

1. `tools list` 必须挂到实际 CLI 命令注册表中；
2. 命令入口必须能够直接触发既有的 `tools/list` 实现；
3. 只读工具调用链路必须保持可达，作为注册收口后的验证锚点。

以后新增或调整 BrowserOS 工具命令时，不能只实现 handler，还必须同时确认命令注册、解析与实际可执行入口已闭环。

## Alternatives Considered

- **仅保留实现，不补注册入口**：实现虽存在，但用户无法稳定触达，等于不可用。
- **重构整个命令层**：风险过大，不符合本次“最小收口”的目标。
- **迁移到更激进的替代路线**：该问题本身可通过注册修正解决，不应扩大为架构迁移。

## Related Code

| Path | Role |
| --- | --- |
| `src/browseros_cli/registry.yaml` | 命令注册表，`tools/list` 的挂载来源 |
| `src/browseros_cli/cli.py` | 命令解析与入口分发 |
| `src/browseros_cli/commands.py` | `tools/list` 业务实现 |

## Consequences

- `tools list` 从“代码里有实现”变成“用户可执行入口”。
- 只读工具调用可作为回归锚点，证明命令注册和调用链路完整。
- 后续命令扩展必须同时维护实现、注册与验证三者一致。

## Search Terms

- `tools list`
- `get_active_page`
- `registry.yaml`
- `commands.py`
- `cli.py`
