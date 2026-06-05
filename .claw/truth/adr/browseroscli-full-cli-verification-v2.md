# ADR: BrowserOSCLI 全量 CLI 功能验证 v2

## Status

accepted

## Context

本轮全量验证不是单纯确认“命令挂载成功”，而是要把 BrowserOSCLI 的入口、参数暴露、处理器消费和后端模式差异一次性闭环起来。计划记录里暴露了三类长期会反复踩坑的问题：

- 默认 `stdio` 路径下，入口可达性必须与后端真实可用性区分开，不能只看壳层启动成功。
- `help` / `argparse` / `handler` 三层必须同步，否则用户看到的参数和实际消费的参数会漂移。
- 显式 `--endpoint` 模式下，ready 校验、错误包装与失败语义要稳定可判定，方便定位是环境问题还是实现问题。

## Decision

将 BrowserOSCLI 的全量 CLI 验证固定为长期约束，并把“参数真实消费”纳入必检项：

1. `doctor`、`health`、`ping`、`call`、`tools`、`page`、`tab`、`window`、`action`、`history`、`bookmark` 必须纳入统一验证矩阵。
2. 验证必须同时覆盖默认 `stdio` 模式与显式 `--endpoint` 模式，且分别记录结果。
3. `help`、`argparse` 与 `handler` 必须保持同步；新增或调整参数后，不仅要在帮助中暴露，还要通过 payload 断言确认参数真实进入下游调用。
4. 默认 `stdio` 路径的后端包名必须保持为 `chrome-devtools-mcp@latest`，避免旧包名残留导致统一阻塞。
5. 每条结果都要明确区分“入口可达”“后端能力成功”“环境受限”三种状态，不能混写成单一通过结论。
6. 后续新增或修改 CLI 命令时，必须按命令 × 模式 × 参数消费矩阵补齐回归，不再只做抽样。

## Alternatives Considered

- **只做帮助页与命令注册验证**：无法证明默认路径真实可用，也无法发现参数只是“展示了但没被消费”。
- **只保留任务级验证报告**：报告会随任务结束而失去约束力，后续容易重复踩坑。
- **只验证默认 `stdio`，不管 `--endpoint`**：会漏掉模式差异带来的错误语义问题。
- **只补 help，不补 handler payload 断言**：会把“参数可见”误判成“参数已生效”。

## Related Code

| Path | Role |
| --- | --- |
| `src/browseros_cli/cli.py` | CLI 入口、子命令路由与参数消费链路 |
| `src/browseros_cli/registry.yaml` | 11 个命令的注册清单 |
| `src/browseros_cli/stdio_transport.py` | 默认 `stdio` 后端启动与 transport 入口 |
| `src/browseros_cli/errors.py` | 显式 `--endpoint` 模式下的错误包装与语义 |
| `README.md` | 用户侧使用方式与模式说明 |
| `docs/` | 验证结论回填与排障说明参考 |

## Consequences

- 验证口径从“命令存在”升级为“命令在两种模式下都能被准确判定，并且参数真的被下游消费”。
- 后续回归时，可以直接按命令 × 模式 × 参数矩阵复核，减少口头争论。
- `chrome-devtools-mcp@latest` 成为默认 stdio 后端的稳定基线，旧包名残留不应再进入主路径。
- 需要维护更细的证据记录，验证成本会上升，但能显著降低误判。
- 若后续文档、入口行为、参数暴露或错误输出变化，这条 ADR 需要同步更新。

## Search Terms

- `doctor`
- `health`
- `ping`
- `call`
- `tools`
- `page`
- `tab`
- `window`
- `action`
- `history`
- `bookmark`
- `--endpoint`
- `stdio`
- `chrome-devtools-mcp@latest`
- `payload`
- `argparse`
- `help`
