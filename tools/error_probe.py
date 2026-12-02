#!/usr/bin/env python3
"""error_probe.py — 采集层「错误归一化」的红绿回归（给 tools/selftest.py 用）。

为什么它不写成 checker：`classify_error` 判的是「异常长什么样」，不是「文件长什么样」，
塞不进 fixture 工程的模型。可它恰恰是 2026-12-02 那次事故里唯一能防住
「下一个人照着 ProxyError 去查本地代理」的东西——我被那句话送去查了 mihomo、
查了规则、查了 DNS，全是白工。所以它必须被断言，而不是靠注释提醒。

用法：
    python3 tools/error_probe.py wrapped   # 被 ProxyError 包装的断连 → EMPTY_REPLY
    python3 tools/error_probe.py refused   # 代理真拒连           → PROXY_DOWN
    python3 tools/error_probe.py http502   # 服务端 502           → HTTP_502

退出码：0 判对了；1 判错（闸门回归会红）。
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))


def _sources():
    from ymarket import sources  # noqa: PLC0415

    return sources


def build(kind: str) -> BaseException:
    """造出与生产环境同形的异常，而不是自己编一个字符串。"""
    from requests.exceptions import ConnectionError as ReqConnectionError
    from requests.exceptions import ProxyError
    from urllib3.exceptions import MaxRetryError, NewConnectionError, ProtocolError

    if kind == "wrapped":
        # 实测形态：Environment 里有 HTTP_PROXY 时，urllib3 把服务端的
        # RemoteDisconnected 包进 ProxyError('Unable to connect to proxy')
        inner = ProtocolError(
            "('Connection aborted.', RemoteDisconnected('Remote end closed "
            "connection without response'))"
        )
        return ProxyError("Unable to connect to proxy", inner)
    if kind == "refused":
        inner = NewConnectionError(
            None, "Failed to establish a new connection: [Errno 61] Connection refused"
        )
        return ProxyError("Cannot connect to proxy.", MaxRetryError(None, "/", inner))
    if kind == "http502":
        return _sources().SourceError("HTTP_502", "服务端返回 HTTP 502")
    raise SystemExit(f"未知用例 {kind}")


EXPECT = {"wrapped": "EMPTY_REPLY", "refused": "PROXY_DOWN", "http502": "HTTP_502"}


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in EXPECT:
        print(f"用法：python3 tools/error_probe.py {{{','.join(EXPECT)}}}")
        return 2
    case = sys.argv[1]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        text = _sources().describe_error(build(case))
    want = EXPECT[case]
    print(f"{case}: {text}")
    if not text.startswith(want):
        print(f"✗ 期望以 {want} 开头 —— 判定顺序被改坏了：RemoteDisconnected 必须优先于 "
              f"ProxyError，否则文案会把排查者指向本地代理")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())