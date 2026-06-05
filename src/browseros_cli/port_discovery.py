"""候选端口探测框架 - 扫描本机或指定主机的候选端口，识别 BrowserOS/MCP 服务.

采用两级探测策略：
1) TCP connect — 判断端口是否可达
2) HTTP GET（可选增强）— 在 TCP 可达基础上进一步确认 HTTP 服务存在

输出结构化 ProbeResult 列表，供 readiness / endpoint_resolver 消费。
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Sequence

# ---------------------------------------------------------------------------
# 默认值
# ---------------------------------------------------------------------------
DEFAULT_HOST = "127.0.0.1"
DEFAULT_CONNECT_TIMEOUT = 2.0   # 秒
DEFAULT_REQUEST_TIMEOUT = 3.0   # 秒
DEFAULT_MAX_PROBES = 50
DEFAULT_CONCURRENCY = 20
MCP_PATH = "/mcp"


# ---------------------------------------------------------------------------
# 类型
# ---------------------------------------------------------------------------
@dataclass(slots=True, frozen=True)
class ProbeResult:
    """单端口探测结果.

    Attributes:
        host: 目标主机地址.
        port: 探测端口号.
        url: 构造出的完整 MCP endpoint URL.
        reachable: 端口是否可达（TCP 层面）.
        probe_latency_ms: 探测耗时（毫秒），仅在探测曾发起时存在.
        probe_source: 探测来源 — ``"tcp_connect"`` 或 ``"http_probe"``.
        error: 失败原因（可达时为 None）.
    """

    host: str
    port: int
    url: str
    reachable: bool
    probe_latency_ms: float | None = None
    probe_source: str | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        """返回可用于序列化的普通 dict."""
        return {
            "host": self.host,
            "port": self.port,
            "url": self.url,
            "reachable": self.reachable,
            "probe_latency_ms": self.probe_latency_ms,
            "probe_source": self.probe_source,
            "error": self.error,
        }


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------
def _wrap_host(host: str) -> str:
    """IPv6 地址加方括号，IPv4/域名原样返回."""
    return f"[{host}]" if ":" in host else host


def _make_url(host: str, port: int) -> str:
    if port == 443:
        return f"https://{_wrap_host(host)}{MCP_PATH}"
    return f"http://{_wrap_host(host)}:{port}{MCP_PATH}"


def _is_valid_port(port: int) -> bool:
    return 1 <= port <= 65535


# ---------------------------------------------------------------------------
# 单端口探测（异步核心）
# ---------------------------------------------------------------------------
async def _tcp_probe(
    host: str, port: int, timeout: float
) -> tuple[bool, float | None, str | None]:
    """TCP 连接探测.

    Returns:
        (是否成功, 延迟-ms, 错误信息).
    """
    start = time.monotonic()
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
            timeout=timeout,
        )
        latency = (time.monotonic() - start) * 1000
        writer.close()
        await writer.wait_closed()
        return True, latency, None
    except asyncio.TimeoutError:
        return False, None, f"TCP connect timed out after {timeout}s"
    except OSError as exc:
        return False, None, f"TCP connect failed: {exc}"
    except Exception as exc:
        return False, None, f"TCP connect error: {exc}"


async def _http_probe_raw(
    host: str, port: int, timeout: float, path: str = MCP_PATH
) -> tuple[bool, float | None, str | None, int | None]:
    """纯 asyncio HTTP GET 探测（零依赖），返回 (成功, 延迟ms, 错误, HTTP状态码)."""
    start = time.monotonic()
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )
    except asyncio.TimeoutError:
        return False, None, f"HTTP connect timed out after {timeout}s", None
    except OSError as exc:
        return False, None, f"HTTP connect failed: {exc}", None
    except Exception as exc:
        return False, None, f"HTTP connect error: {exc}", None

    connect_elapsed = time.monotonic() - start
    remaining = timeout - connect_elapsed

    host_hdr = f"{host}:{port}" if ":" not in host else f"[{host}]:{port}"
    request = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {host_hdr}\r\n"
        f"User-Agent: BrowserOSCLI-port-probe/0.1\r\n"
        f"Connection: close\r\n\r\n"
    ).encode()

    try:
        writer.write(request)
        await writer.drain()
    except OSError as exc:
        writer.close()
        await writer.wait_closed()
        return False, None, f"HTTP write failed: {exc}", None

    if remaining <= 0:
        writer.close()
        await writer.wait_closed()
        return (
            False,
            None,
            f"HTTP request timeout: connect took {connect_elapsed * 1000:.0f}ms",
            None,
        )

    try:
        response_line = await asyncio.wait_for(reader.readline(), timeout=remaining)
    except asyncio.TimeoutError:
        writer.close()
        await writer.wait_closed()
        return False, None, f"HTTP response read timed out after {timeout}s (total)", None
    except OSError as exc:
        writer.close()
        await writer.wait_closed()
        return False, None, f"HTTP read failed: {exc}", None

    total_latency = (time.monotonic() - start) * 1000

    writer.close()
    await writer.wait_closed()

    if not response_line:
        return False, total_latency, "Empty HTTP response", None

    # 解析状态行: HTTP/1.x <code> ...
    status_code: int | None = None
    try:
        parts = response_line.decode("ascii", errors="replace").strip().split()
        if len(parts) >= 2:
            status_code = int(parts[1])
    except (ValueError, IndexError):
        pass

    return True, total_latency, None, status_code


async def probe_port(
    host: str,
    port: int,
    *,
    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
    request_timeout: float = DEFAULT_REQUEST_TIMEOUT,
) -> ProbeResult:
    """探测单个端口.

    两级策略：
    1. TCP connect
    2. 仅当 TCP 可达时，追加 HTTP GET 探测

    Args:
        host: 目标主机.
        port: 目标端口.
        connect_timeout: TCP 连接超时（秒）.
        request_timeout: HTTP 探测超时（秒）.

    Returns:
        ``ProbeResult`` — 所有异常均被捕获并反映在 ``error`` 字段中.
    """
    url = _make_url(host, port)

    # ---- 输入校验 ----
    if not host or not host.strip():
        return ProbeResult(
            host=host or "",
            port=port,
            url=url,
            reachable=False,
            error="Empty or whitespace-only host",
        )

    if not _is_valid_port(port):
        return ProbeResult(
            host=host,
            port=port,
            url=url,
            reachable=False,
            error=f"Invalid port {port} (must be 1-65535)",
        )

    # ---- 一级：TCP ----
    tcp_ok, tcp_latency, tcp_error = await _tcp_probe(host, port, connect_timeout)

    if not tcp_ok:
        return ProbeResult(
            host=host,
            port=port,
            url=url,
            reachable=False,
            probe_latency_ms=tcp_latency,
            probe_source="tcp_connect",
            error=tcp_error,
        )

    # ---- 二级：HTTP ----
    http_ok, http_latency, http_error, _status_code = await _http_probe_raw(
        host, port, request_timeout
    )

    if http_ok:
        return ProbeResult(
            host=host,
            port=port,
            url=url,
            reachable=True,
            probe_latency_ms=http_latency,
            probe_source="http_probe",
            error=None,
        )

    # TCP 可达但 HTTP 无响应 — 仍标记为 reachable
    return ProbeResult(
        host=host,
        port=port,
        url=url,
        reachable=True,
        probe_latency_ms=tcp_latency,
        probe_source="tcp_connect",
        error=f"HTTP probe: {http_error}" if http_error else None,
    )


# ---------------------------------------------------------------------------
# 批量并发探测
# ---------------------------------------------------------------------------
async def _probe_with_semaphore(
    sem: asyncio.Semaphore,
    host: str,
    port: int,
    connect_timeout: float,
    request_timeout: float,
) -> ProbeResult:
    async with sem:
        return await probe_port(
            host=host,
            port=port,
            connect_timeout=connect_timeout,
            request_timeout=request_timeout,
        )


async def discover_ports(
    host: str = DEFAULT_HOST,
    ports: Sequence[int] = (),
    *,
    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
    request_timeout: float = DEFAULT_REQUEST_TIMEOUT,
    max_probes: int = DEFAULT_MAX_PROBES,
    concurrency: int = DEFAULT_CONCURRENCY,
) -> list[ProbeResult]:
    """对一组候选端口执行并发探测.

    Args:
        host: 目标主机地址.
        ports: 候选端口列表（可为 range / tuple / list）.
        connect_timeout: 单端口 TCP 连接超时（秒）.
        request_timeout: 单端口 HTTP 探测超时（秒）.
        max_probes: 最大探测数量 — 超过部分被静默截断.
        concurrency: 最大并发度（≥1）.

    Returns:
        按端口号升序排列的 ``ProbeResult`` 列表.
        空输入返回空列表；任何极端异常均被隔离为单条 ``ProbeResult``.
    """
    if not ports:
        return []

    # 截断
    ports_to_probe = list(ports)
    if len(ports_to_probe) > max_probes:
        ports_to_probe = ports_to_probe[:max_probes]

    if concurrency < 1:
        concurrency = 1

    semaphore = asyncio.Semaphore(concurrency)
    tasks = [
        _probe_with_semaphore(
            semaphore, host, port, connect_timeout, request_timeout
        )
        for port in ports_to_probe
    ]

    raw_results = await asyncio.gather(*tasks, return_exceptions=True)

    # 将意外异常包装为安全结果
    safe: list[ProbeResult] = []
    for port, raw in zip(ports_to_probe, raw_results):
        if isinstance(raw, ProbeResult):
            safe.append(raw)
        else:
            safe.append(
                ProbeResult(
                    host=host,
                    port=port,
                    url=_make_url(host, port),
                    reachable=False,
                    error=f"Internal probe exception: {raw}",
                )
            )

    safe.sort(key=lambda r: r.port)
    return safe


# ---------------------------------------------------------------------------
# 同步便捷封装
# ---------------------------------------------------------------------------
def discover_ports_sync(
    host: str = DEFAULT_HOST,
    ports: Sequence[int] = (),
    *,
    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
    request_timeout: float = DEFAULT_REQUEST_TIMEOUT,
    max_probes: int = DEFAULT_MAX_PROBES,
    concurrency: int = DEFAULT_CONCURRENCY,
) -> list[ProbeResult]:
    """同步版 discover_ports，内部调用 ``asyncio.run``."""
    try:
        return asyncio.run(
            discover_ports(
                host=host,
                ports=ports,
                connect_timeout=connect_timeout,
                request_timeout=request_timeout,
                max_probes=max_probes,
                concurrency=concurrency,
            )
        )
    except RuntimeError:
        # 已在运行的事件循环（例如 Jupyter）— 回退到线程式调用
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            fut = executor.submit(
                asyncio.run,
                discover_ports(
                    host=host,
                    ports=ports,
                    connect_timeout=connect_timeout,
                    request_timeout=request_timeout,
                    max_probes=max_probes,
                    concurrency=concurrency,
                ),
            )
            return fut.result()
