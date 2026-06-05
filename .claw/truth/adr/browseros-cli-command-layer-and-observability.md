# ADR: browser cli 最小命令层与统一错误观测

## Status

accepted

## Context

在 BrowserOS 路线受阻并转向 chrome-devtools-mcp 后，browser cli 需要一个稳定、可逐步扩展的最小命令层。项目曾经历过以下问题：

- CLI 只停留在 transport/driver，缺少面向用户的可操作命令入口。
- 错误输出不统一，难以区分启动失败、后端不可用、协议错误与普通命令失败。
- 调试信息与正常输出容易混在一起，影响机器可读性。

为了让后续命令层能稳定承接 `version`、`tool list`、`tool call`、`backend status` 等入口，需要先把命令分发、统一输出和错误包装固定下来。

## Decision

browser cli 采用最小命令层加统一观测输出的设计：

1. CLI 只负责参数解析、命令分发和结果包装，不把业务逻辑直接堆在入口层。
2. 所有命令都走统一输出 envelope，正常结果与错误结果保持一致的结构化格式。
3. 错误统一映射为可读、可判定的标准类型，并支持 debug 开关输出额外诊断信息。
4. `version`、`tool list`、`tool call`、`backend status` 作为最小可用命令集，且在进入命令前自动 `ensure_ready`。

## Alternatives Considered

- **把逻辑直接写进 CLI 入口**：实现快，但后续会迅速变成难维护的脚本式入口。
- **只做简单打印，不做统一 envelope**：对人类可读，但对自动化和稳定验证不友好。
- **把所有错误都原样抛出**：调试方便，但用户体验差，且无法形成稳定的退出码约定。

## Related Code

| Path                         | Role                               |
| ---------------------------- | ---------------------------------- |
| `src/browseros_cli/cli.py`   | 命令入口与分发                     |
| `src/browseros_cli/output.py`| 统一输出 envelope 与结果包装        |
| `src/browseros_cli/errors.py`| 标准错误与退出码映射               |
| `src/browseros_cli/driver_*` | 命令执行前的 ready/lifecycle 保障   |

## Consequences

- CLI 的用户入口稳定下来，后续新增命令时不会反复重写入口逻辑。
- 输出格式统一后，脚本调用、验证脚本和人工排障都更容易。
- 错误码与 debug 机制形成明确边界，后续回归更容易定位到 transport、driver 或命令层。
- 需要持续维护 `ensure_ready` 的启动开销和错误分流，避免命令层变重。

## Search Terms

- `version`
- `tool list`
- `tool call`
- `backend status`
- `OutputEnvelope`
- `ensure_ready`