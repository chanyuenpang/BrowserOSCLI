# ADR: browseros-cli 页面读取链采用分层 fallback 顺序

## Status

accepted

## Context

browseros-cli 在真实公开站点上曾出现“页面已打开，但内容或快照为空”的假成功问题。现有验证表明，`get_page_content` 在复杂站点上更容易返回空内容，而 `get_dom` 与 `take_enhanced_snapshot` 在同类站点上更能稳定拿到真实页面结构与文本。

如果页面读取链仍然把 `get_page_content` 作为单一成功终点，就会继续出现：

- 页面看起来执行成功，但用户拿不到正文或 DOM。
- 空结果被误判为成功，掩盖真实可读内容。
- 不同站点、不同后端返回结构差异导致 CLI 结果漂移。

## Decision

`browseros-cli` 的页面读取链必须采用分层 fallback 顺序，而不是把单一工具结果直接当成最终成功：

1. 先尝试 `take_enhanced_snapshot`。
2. 再回退到 `get_dom`。
3. 最后才使用 `get_page_content`。
4. 结果判定必须包含“有用文本”检查；空内容、空快照或 `isError=true` 不能包装成成功终点。
5. 当当前页不可读时，命令应返回受控 `degraded` 结果，并带上 `attemptedTools`，而不是制造假成功。

## Alternatives Considered

- **继续以 `get_page_content` 为主**：在复杂公开站点上空结果概率更高，无法满足稳定读取目标。
- **只做错误重试，不改变优先级**：无法解决工具本身在复杂页面上的适配差异。
- **强制用户显式指定工具**：违背 `browseros-cli` 作为统一入口的目标，也增加使用成本。

## Related Code

| Path | Role |
| --- | --- |
| `src/browseros_cli/commands/page.py` | `page --op read` 的读页入口与 fallback 逻辑 |
| `src/browseros_cli/commands.py` | 页面读取命令的统一语义收口点 |
| `src/browseros_cli/driver_session.py` | 后端调用与结果桥接 |
| `tests/` | 真实读页链、降级语义与空结果回归覆盖 |

## Consequences

- 复杂公开站点的读页成功率更高，用户更容易拿到真实正文或可用 DOM。
- `get_page_content` 不再是默认的唯一成功标准，CLI 行为更接近真实可读结果而非空壳输出。
- 受控 `degraded` 会成为可接受的中间状态，但必须明确告知尝试过哪些工具。
- 后续新增读页相关命令时，必须沿用同样的 fallback 和空结果收紧规则。

## Search Terms

- `take_enhanced_snapshot`
- `get_dom`
- `get_page_content`
- `page --op read`
- `degraded`
- `attemptedTools`
- `isError=true`