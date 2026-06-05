# ADR: browseros-cli 本机安装闭环

## Status

accepted

## Context

browseros-cli 的目标不只是“能被导入或通过 `python3 -m browseros_cli` 运行”，而是要作为本机真实安装后的命令直接可用。否则用户每次都要记住模块启动方式，CLI 的使用路径就不算收口。

本次计划明确了几个长期约束：

- 安装前必须先确认 `pyproject.toml`、entry point、包结构与当前命令可见性，不能默认已经具备可安装前提。
- 安装动作必须落到本机真实命令发现结果，验证标准是 shell 中直接运行 `browseros-cli --help` 能成功。
- 计划必须包含命令级验证，不只是“装上了”就结束；至少要覆盖 `--help`、`doctor`、`health`、`ping`、`tools list`、`page --op read` 这类关键闭环命令。
- 若安装或直跑链路出现缺口，需要优先修复入口、打包、资源或命令链问题，再重新验证，而不是把 `python3 -m browseros_cli` 当作最终交付口径。
- 用户侧口径应围绕 `browseros-cli` 自身命令与能力组织，避免暴露不必要的内部实现细节。

## Decision

将 `browseros-cli` 的交付目标固定为“本机真实安装后可直接调用的命令闭环”，并把以下规则作为长期约束：

1. `browseros-cli` 必须作为正式 CLI 入口存在，用户的默认使用方式应是直接运行该命令，而不是依赖 `python3 -m browseros_cli`。
2. 安装前要先做入口与打包侦察，确认 `pyproject.toml`、entry point、包结构和 PATH 可见性，否则不把安装失败视为意外。
3. 只有当 `browseros-cli --help` 能在本机直接成功返回时，才算安装链路起点成立。
4. 关键命令验证是交付的一部分，至少要覆盖 `--help`、`doctor`、`health`、`ping`、`tools list`、`page --op read` 的直跑结果。
5. 若发现安装、入口或命令链缺口，应优先修复可执行闭环，再重新安装与验证，直到本机真实命令可用。

## Alternatives Considered

- **继续只用 `python3 -m browseros_cli`**：虽然能绕过入口安装问题，但没有完成 CLI 交付闭环，用户使用成本仍然高。
- **只确认安装成功，不做命令验证**：无法证明命令真的可发现、可直跑，容易把“装上了”误判为“可用”。
- **先做功能扩展再补安装闭环**：会让入口问题继续累积，最终仍然需要回头修正基础使用路径。

## Related Code

| Path | Role |
| --- | --- |
| `pyproject.toml` | CLI entry point 与安装声明的主要配置锚点 |
| `src/browseros_cli/` | CLI 包结构与命令实现的主体 |
| `README.md` | 用户侧直接使用方式与最小口径说明 |
| `tests/` | 安装后命令可发现性与关键命令回归验证 |

## Consequences

- 用户可以把 `browseros-cli` 当作真正的本机命令使用，不需要再记模块启动方式。
- 安装与入口问题会被提前暴露，减少“看似安装成功、实际上命令不可用”的误判。
- 交付标准从“可安装”提升为“可安装且可直跑关键命令”，验证成本会上升，但稳定性更高。
- 后续若 CLI 入口、打包方式或关键命令集合变化，这条 ADR 需要同步更新。

## Search Terms

- `browseros-cli`
- `python3 -m browseros_cli`
- `pyproject.toml`
- `entry point`
- `doctor`
- `health`
- `ping`
- `tools list`
- `page --op read`
- `--help`
