"""数据采集层：只负责"把一个原始序列拿回来"，不做任何指标计算。

统一契约：返回 {raw_key: [(iso_date, float), ...]}，日期升序，缺失值已剔除。

源选择的原则是"稳定性优先"：
  cboe:   CBOE 官方 CSV，日更、无 key、历史回到 1990（波动率类首选）
  em:     东方财富 kline，全历史、无限流（指数/商品/外汇首选）
  kraken: 加密现货日线，无 key（BTC 波动率）
  yahoo:  只留东财没有的少数指标（MOVE、10Y），且限速 + 熔断 + 磁盘缓存
  crypto: alternative.me 恐惧贪婪指数
  fred:   需 FRED_API_KEY，缺失自动跳过

单个源失败不抛异常：优先降级到磁盘缓存（标记 STALE），否则记 FAIL。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
from typing import Callable, Dict, List, Optional, Tuple

import requests

Series = List[Tuple[str, float]]

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_session = requests.Session()
_session.headers.update({"User-Agent": UA, "Accept": "*/*"})

EM_UT = "fa5fd1943c7b386f172d6893dbfba10b"
CACHE_DIR = os.path.join("data", "cache")


class SourceError(RuntimeError):
    """采集失败，但**构造时就把异常压成一句人话**。

    为什么需要这层：环境里只要设了 HTTP_PROXY，urllib3 就会把服务端的
    "握手成功、零字节断开" 包装成

        ProxyError('Unable to connect to proxy',
                   RemoteDisconnected('Remote end closed connection without response'))

    2026-12-02 东财 push2 断连时，报告和仪表盘上写的就是这句 ProxyError。
    它把排查方向**指向本地代理**——实测代理无恙：关掉代理直连一样失败、
    换隧道出口一样失败、两条出口同一秒一起失败又一起恢复。错误文案指错地方，
    比没有文案更贵：它会让下一个人（包括下一个 agent）先花一小时去查代理。

    所以：RemoteDisconnected 优先于 ProxyError 判定；代理真的连不上才叫
    PROXY_DOWN。判据与结论见 doc/corrections.md #20。
    """

    def __init__(self, kind: str, hint: str = "", raw: str = ""):
        self.kind = kind
        self.hint = hint
        self.raw = raw
        super().__init__(f"{kind} {hint}".strip() if hint else kind)


# 对端在握手后直接断开：TCP/TLS 都通，HTTP 层一个字节都没有。
_DROP_MARKS = (
    "remotedisconnected",
    "remote end closed connection",
    "connection aborted",
)


def _chain_text(exc: BaseException) -> str:
    """把异常链（cause / context / args）拼成一段可搜索的小写文本。"""
    seen, parts, cur = set(), [], exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        parts.append(f"{type(cur).__name__} {cur}")
        parts.append(repr(cur.args))
        cur = cur.__cause__ or cur.__context__
    return " ".join(parts).lower()


def classify_error(exc: BaseException) -> Tuple[str, str]:
    """异常 → (KIND, 中文说明)。KIND 为空表示「不是传输层错误，原样透传」。"""
    blob = _chain_text(exc)
    if any(m in blob for m in _DROP_MARKS):
        # 必须先判这一条：ProxyError 的 args 里也带着 RemoteDisconnected。
        return ("EMPTY_REPLY", "对端空响应（握手成功、零字节断开；源站限流或故障，不是本地代理）")
    if "unable to connect to proxy" in blob or "proxyerror" in blob:
        return ("PROXY_DOWN", "本地代理连不上（检查 HTTP(S)_PROXY 指向的那个端口）")
    if "nodename nor servname" in blob or "getaddrinfo" in blob or "name resolution" in blob:
        return ("DNS", "域名解析失败")
    if "certificate verify failed" in blob or "sslerror" in blob:
        return ("TLS", "TLS 握手失败")
    if "timed out" in blob or "timeout" in blob:
        return ("TIMEOUT", "超时（连上但没等到响应）")
    return ("", "")


def describe_error(exc: BaseException) -> str:
    """给 status 字符串用：认识的原因给一句人话，不认识的保留原文但截断。"""
    if isinstance(exc, SourceError):
        return str(exc)
    kind, hint = classify_error(exc)
    if kind:
        return f"{kind} {hint}"
    msg = " ".join(str(exc).split())
    return f"{type(exc).__name__}: {msg[:180]}"


def http_get(url: str, params: dict = None, tries: int = 3, timeout: int = 20) -> requests.Response:
    last: SourceError | None = None
    for i in range(tries):
        try:
            r = _session.get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                return r
            last = SourceError(f"HTTP_{r.status_code}", f"服务端返回 HTTP {r.status_code}")
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        except Exception as e:  # noqa: BLE001
            kind, hint = classify_error(e)
            last = SourceError(kind or type(e).__name__, hint, raw=_chain_text(e))
        time.sleep(1.2 * (2 ** i))
    raise last or SourceError("REQUEST_FAILED", "未知错误")


# ------------------------------------------------------------------ 缓存
def _cache_path(key: str, cache_dir: str = CACHE_DIR) -> str:
    safe = key.replace("/", "_").replace(":", "__").replace("*", "_")
    return os.path.join(cache_dir, safe + ".json")


def cache_save(key: str, series: Series, cache_dir: str = CACHE_DIR) -> None:
    try:
        os.makedirs(cache_dir, exist_ok=True)
        with open(_cache_path(key, cache_dir), "w", encoding="utf-8") as f:
            json.dump(
                {"fetched_at": dt.datetime.now().isoformat(timespec="seconds"),
                 "series": series[-1500:]},
                f,
            )
    except Exception:  # noqa: BLE001
        pass


def cache_load(key: str, cache_dir: str = CACHE_DIR) -> Optional[Tuple[Series, str]]:
    p = _cache_path(key, cache_dir)
    if not os.path.exists(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            obj = json.load(f)
        series = [(d, float(v)) for d, v in obj["series"]]
        return series, obj.get("fetched_at", "?")[:10]
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ CBOE
def fetch_cboe(series_name: str) -> Series:
    url = (
        "https://cdn.cboe.com/api/global/us_indices/daily_prices/"
        f"{series_name}_History.csv"
    )
    r = http_get(url)
    out: Series = []
    for i, line in enumerate(r.text.strip().splitlines()):
        if i == 0:
            continue
        parts = line.split(",")
        if len(parts) < 2:
            continue
        try:
            d = dt.datetime.strptime(parts[0].strip(), "%m/%d/%Y").date().isoformat()
            v = float(parts[-1])
        except ValueError:
            continue
        out.append((d, v))
    out.sort(key=lambda x: x[0])
    return out


# ------------------------------------------------------------------ 东方财富 kline
def fetch_em_kline(secid: str) -> Series:
    """全历史日线收盘。secid 形如 100.SPX / 1.000001 / 101.GC00Y / 119.USDJPY。"""
    url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
    r = http_get(
        url,
        params={
            "secid": secid,
            "klt": 101,
            "fqt": 0,
            "beg": 0,
            "end": 20500101,
            "fields1": "f1,f2,f3",
            "fields2": "f51,f53",
        },
    )
    data = r.json().get("data") or {}
    out: Series = []
    for line in data.get("klines") or []:
        parts = line.split(",")
        if len(parts) < 2:
            continue
        try:
            out.append((parts[0], float(parts[1])))
        except ValueError:
            continue
    out.sort(key=lambda x: x[0])
    return out


# ------------------------------------------------------------------ Yahoo（限速）
def fetch_yahoo(symbol: str, rng: str = "5y", attempts: int = 5) -> Series:
    """Yahoo 的 429 是间歇性抖动，不是永久失效。

    实测（2026-11-29）：同一 URL、同一请求头连发 8 次，200 占比 ~87%，
    个别请求还会 ReadTimeout——但下一次立刻就好。之前用 tries=1 一次判死，
    把 ^MOVE 记成长期 FAIL，美股 coverage 常年 0.88，G4 天天告警却没人修。

    策略：短间隔多次（0.8s × 5 轮），理论成功率 ≈ 1 - 0.13^5。仍失败才交给
    上层降级到磁盘缓存。主机也轮询 query1/query2：两者限流互相独立。
    """
    from urllib.parse import quote as _q

    sym = _q(symbol, safe="")
    # query1 与 query2 的限流是各自独立的：实测同一条 ^MOVE，query2 稳定 429、
    # query1 连发 3 次全 200。所以轮询两台主机，而不是在单台上傻等。
    hosts = ("query1", "query2")
    last = None
    for i in range(attempts):
        host = hosts[i % len(hosts)]
        url = f"https://{host}.finance.yahoo.com/v8/finance/chart/" + sym
        try:
            r = http_get(url, params={"range": rng, "interval": "1d"}, tries=1, timeout=15)
            break
        except Exception as e:  # noqa: BLE001
            last = e
            if i < attempts - 1:
                time.sleep(0.8)   # 抖动是瞬时的，短间隔多次比长间隔少数次划算
    else:
        raise RuntimeError(str(last) if last else "yahoo failed")
    data = r.json()["chart"]["result"][0]
    offset = int(data["meta"].get("gmtoffset") or 0)
    ts = data.get("timestamp") or []
    closes = (data.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
    out: Series = []
    for t, c in zip(ts, closes):
        if c is None:
            continue
        d = dt.datetime.fromtimestamp(t, dt.timezone(dt.timedelta(seconds=offset)))
        out.append((d.date().isoformat(), float(c)))
    out.sort(key=lambda x: x[0])
    return out


# ------------------------------------------------------------------ Kraken
def fetch_kraken(pair: str = "XBTUSD") -> Series:
    r = http_get("https://api.kraken.com/0/public/OHLC",
                 params={"pair": pair, "interval": 1440}, timeout=20)
    obj = r.json()
    if obj.get("error"):
        raise RuntimeError(str(obj["error"]))
    res = obj.get("result") or {}
    key = next((k for k in res if k != "last"), None)
    if not key:
        raise RuntimeError("kraken empty result")
    out: Series = []
    for row in res[key]:
        try:
            d = dt.datetime.fromtimestamp(int(row[0]), dt.timezone.utc).date().isoformat()
            out.append((d, float(row[4])))
        except (IndexError, ValueError):
            continue
    out.sort(key=lambda x: x[0])
    return out


# ------------------------------------------------------------------ 东财快照
def fetch_em_breadth() -> Dict[str, float]:
    r = http_get(
        "https://push2.eastmoney.com/api/qt/ulist.np/get",
        params={"fltt": 2, "secids": "1.000001,0.399001",
                "fields": "f2,f3,f6,f104,f105,f106"},
    )
    rows = (r.json().get("data") or {}).get("diff") or []
    return {
        "up": sum(int(x.get("f104") or 0) for x in rows),
        "down": sum(int(x.get("f105") or 0) for x in rows),
        "flat": sum(int(x.get("f106") or 0) for x in rows),
        "amount": sum(float(x.get("f6") or 0) for x in rows),
    }


def _limit_pct(code: str, name: str) -> float:
    if name and "ST" in name.upper():
        return 5.0
    if code.startswith(("30", "68")):
        return 20.0
    if code.startswith(("8", "4", "92")):
        return 30.0
    return 10.0


def fetch_em_limitdown(max_pages: int = 25) -> Dict[str, float]:
    """按跌幅升序翻页，按每只股票自己的涨跌幅限制判定"封死跌停"。"""
    base = {
        "pn": 1, "pz": 100, "po": 0, "np": 1, "fltt": 2, "invt": 2, "fid": "f3",
        "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048",
        "fields": "f2,f3,f12,f14",
    }
    counted, scanned, total = 0, 0, 0
    for pn in range(1, max_pages + 1):
        r = http_get("https://push2.eastmoney.com/api/qt/clist/get",
                     params=dict(base, pn=pn))
        data = r.json().get("data") or {}
        total = data.get("total") or total
        rows = data.get("diff") or []
        if not rows:
            break
        stop = False
        for row in rows:
            chg = row.get("f3")
            if chg in (None, "-"):
                continue
            chg = float(chg)
            scanned += 1
            if chg <= -(_limit_pct(str(row.get("f12") or ""),
                                   str(row.get("f14") or "")) - 0.3):
                counted += 1
            if chg > -4.6:      # 已跌不到 ST 的 5% 限制，后面不必再看
                stop = True
                break
        if stop:
            break
    return {"limitdown": counted, "scanned": scanned, "total": total}


# ------------------------------------------------------------------ 加密恐惧贪婪
def fetch_crypto_fng() -> Series:
    r = http_get("https://api.alternative.me/fng/",
                 params={"limit": 0, "format": "json"}, timeout=20)
    dedup: Dict[str, float] = {}
    for item in r.json().get("data", []):
        try:
            ts, v = int(item["timestamp"]), float(item["value"])
        except (KeyError, TypeError, ValueError):
            continue
        dedup[dt.datetime.fromtimestamp(ts, dt.timezone.utc).date().isoformat()] = v
    return sorted(dedup.items())


# ------------------------------------------------------------------ 东财宏观 EDB
# 为什么不走 mx-ds-mcp：宏观要消耗积分，而且只回最近 10 个点；
# 东财 EDB 是直连 HTTP、无 key、无额度、一次 226 个月。同一个 M2 同比，
# 10 个点算不出可信分位，226 个点可以。
EDB_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
EDB_HEADERS = {"Referer": "https://data.eastmoney.com/"}


def fetch_edb(report: str, field: str) -> Series:
    """取东财宏观报表的某个字段，返回 [(YYYY-MM, value), ...]。

    raw key 形如 `edb:RPT_ECONOMY_CURRENCY_SUPPLY.BASIC_CURRENCY_SAME`
    （报表名.字段名）。日期统一成 YYYY-MM——宏观只有月度粒度。
    """
    r = _session.get(
        EDB_URL,
        params={
            "reportName": report,
            "columns": "ALL",
            "pageSize": 1000,
            "pageNumber": 1,
            "sortColumns": "REPORT_DATE",
            "sortTypes": "-1",
        },
        headers=EDB_HEADERS,
        timeout=25,
    )
    r.raise_for_status()
    obj = r.json()
    res = obj.get("result") or {}
    rows = res.get("data") or []
    if not rows:
        raise RuntimeError(f"EDB {report} 无数据（{obj.get('message')}）")
    if field not in rows[0]:
        raise RuntimeError(
            f"EDB {report} 没有字段 {field}；可用：{sorted(rows[0].keys())[:10]}"
        )
    out: Series = []
    for row in rows:
        raw_date = row.get("REPORT_DATE") or ""
        val = row.get(field)
        if not raw_date or val is None:
            continue
        out.append((raw_date[:7], float(val)))
    out.sort(key=lambda x: x[0])
    dedup: Dict[str, float] = {}
    for d, v in out:
        dedup[d] = v
    return sorted(dedup.items())


# ------------------------------------------------------------------ 妙想 Skills API
# 为什么不走 mx-ds-mcp：MCP 按**积分**计费，拉一次 95 个月历史就烧掉一截；
# 妙想 Skills 是同一个数据源的另一种接法，按**每日调用次数**限制、走 MX_APIKEY，
# 与 MCP 积分池分开。这里直接打它背后的 API，不依赖 .dsh/skills 下的脚本文件，
# 这样 daily.py 仍是自包含的纯脚本。
MXAPI_URL = "https://mkapi2.dfcfs.com/finskillshub/api/claw/query"


def fetch_mxapi(query: str, api_key: str) -> Series:
    """用自然语言问句取一条序列。返回 [(YYYY-MM-DD, value), ...]。

    响应结构：data.data.searchDataResultDTO.dataTableDTOList[0]
        .table = {"headName": [日期...], "<指标编码>": [值...]}
    日期列可能带 `(日)` `(月)` 后缀，值可能带 `倍` `元` 单位，都要剥掉。
    """
    r = _session.post(
        MXAPI_URL,
        headers={"Content-Type": "application/json", "apikey": api_key},
        json={"toolQuery": query},
        timeout=45,
    )
    r.raise_for_status()
    obj = r.json()
    if obj.get("status") != 0:
        raise RuntimeError(f"mxapi status={obj.get('status')} {obj.get('message')}")

    inner = ((obj.get("data") or {}).get("data") or {})
    tables = (inner.get("searchDataResultDTO") or {}).get("dataTableDTOList") or []
    if not tables:
        raise RuntimeError("mxapi 返回里没有 dataTableDTOList（问句可能不被支持）")

    best: Series = []
    for t in tables:
        tbl = t.get("table") or {}
        heads = tbl.get("headName") or []
        keys = [k for k in tbl if k != "headName"]
        if not heads or not keys:
            continue
        vals = tbl[keys[0]] or []
        out: Series = []
        for d, v in zip(heads, vals):
            dt_txt = str(d)[:10].replace("/", "-")
            if len(dt_txt) != 10:
                continue
            num = _to_float(v)
            if num is not None:
                out.append((dt_txt, num))
        if len(out) > len(best):
            best = out
    if not best:
        raise RuntimeError("mxapi 表里没解析出数值")
    best.sort(key=lambda x: x[0])
    return best


def _to_float(raw) -> float | None:
    """'13.66倍' -> 13.66；'1.0785元' -> 1.0785；'--' -> None。"""
    import re as _re  # noqa: PLC0415

    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).strip()
    if text in ("", "-", "--", "—"):
        return None
    m = _re.search(r"-?\d+(?:\.\d+)?", text)
    return float(m.group()) if m else None


# ------------------------------------------------------------------ FRED
def fetch_fred(series_id: str, api_key: str) -> Series:
    r = http_get(
        "https://api.stlouisfed.org/fred/series/observations",
        params={"series_id": series_id, "api_key": api_key, "file_type": "json",
                "observation_start": (dt.date.today() - dt.timedelta(days=365 * 6)).isoformat()},
    )
    out: Series = []
    for ob in r.json().get("observations", []):
        if ob.get("value") in (None, ".", ""):
            continue
        try:
            out.append((ob["date"], float(ob["value"])))
        except (KeyError, ValueError):
            continue
    out.sort(key=lambda x: x[0])
    return out


# ------------------------------------------------------------------ 编排
def fetch_danjuan(name: str) -> Series:
    """`dj:CODE:kind` 里的 `CODE:kind` → 周频原始序列。kind = pe | pb。"""
    code, _, kind = name.partition(":")
    if kind not in ("pe", "pb") or not code:
        raise RuntimeError(f"dj 键格式应为 dj:代码:pe|pb，收到 {name!r}")
    return fetch_danjuan_history(code, kind)


_FETCHERS: Dict[str, Callable[[str], Series]] = {
    "cboe": fetch_cboe,
    "em": fetch_em_kline,
    "kraken": fetch_kraken,
    "dj": fetch_danjuan,
}

# 这些 em: 键是当日快照，不能走缓存（缓存会给一个旧日期的假当前值）
EM_SNAPSHOT = {"breadth", "amount", "limitdown"}


def collect(needed_raw: List[str], log=print, cache_dir: str = CACHE_DIR):
    raw: Dict[str, Series] = {}
    status: Dict[str, str] = {}
    yahoo_fails = 0

    def try_cached(key: str, fetcher: Callable[[], Series], cacheable: bool = True,
                   throttle: float = 0.0) -> Series:
        if throttle:
            time.sleep(throttle)
        try:
            s = fetcher()
            if not s:
                raise RuntimeError("空序列")
            if cacheable:
                cache_save(key, s, cache_dir)
            return s
        except Exception as e:  # noqa: BLE001
            if cacheable:
                hit = cache_load(key, cache_dir)
                if hit:
                    s, at = hit
                    status[key] = f"STALE 缓存 {at}｜{describe_error(e)}"
                    log(f"  ~ {key}: 降级到缓存 {at}")
                    return s
            status[key] = f"FAIL {describe_error(e)}"
            log(f"  !! {key}: {e}")
            return []

    # 1) 历史序列类
    for key in needed_raw:
        proto, name = key.split(":", 1)
        if proto == "em" and name in EM_SNAPSHOT:
            continue

        if proto in _FETCHERS:
            s = try_cached(key, lambda: _FETCHERS[proto](name))
            if s:
                raw[key] = s
                status.setdefault(key, f"ok {len(s)} obs")
            continue

        if proto == "yahoo":
            if yahoo_fails >= 2:  # 熔断：不再打 Yahoo
                hit = cache_load(key, cache_dir)
                if hit:
                    raw[key], at = hit
                    status[key] = f"STALE 缓存 {at}｜Yahoo 熔断"
                    log(f"  ~ {key}: Yahoo 熔断，用缓存 {at}")
                else:
                    status[key] = "FAIL Yahoo 熔断（无缓存）"
                continue
            s = try_cached(key, lambda: fetch_yahoo(name), throttle=1.5)
            if s:
                raw[key] = s
                status.setdefault(key, f"ok {len(s)} obs")
            else:
                yahoo_fails += 1
            continue

        if proto == "crypto":
            s = try_cached(key, fetch_crypto_fng, cacheable=False)
            if s:
                raw[key] = s
                status.setdefault(key, f"ok {len(s)} obs")
            continue

        if proto == "mxapi":
            api_key = os.environ.get("MX_APIKEY", "").strip()
            if not api_key:
                status[key] = "SKIP 未设置 MX_APIKEY（写在 .env）"
                continue
            try:
                ser = fetch_mxapi(name, api_key)
                raw[key] = ser
                status[key] = f"ok {len(ser)} obs（{ser[0][0]}→{ser[-1][0]}）"
            except Exception as e:  # noqa: BLE001
                status[key] = f"FAIL {describe_error(e)}"
                log(f"  !! {key}: {e}")
            continue

        if proto == "edb":
            report, _, field = name.partition(".")
            try:
                ser = fetch_edb(report, field)
                raw[key] = ser
                status[key] = f"ok {len(ser)} obs（{ser[0][0]}→{ser[-1][0]}）"
            except Exception as e:  # noqa: BLE001
                status[key] = f"FAIL {describe_error(e)}"
                log(f"  !! {key}: {e}")
            continue

        if proto == "mx":
            # `mx:` 是退场的协议：2026-11-30 起估值走 `dj:`（蛋卷），由 build 自己取。
            # 保留这条分支只为 `_stripped()` 能继续给库里的历史 mx 序列去前缀；
            # 配置里再出现 mx: 键会被 G3 直接拦住（见 freshness_check）。
            status[key] = "RETIRED 该源已停用（估值改走 dj:）"
            continue

        if proto == "fred":
            api_key = os.environ.get("FRED_API_KEY", "").strip()
            if not api_key:
                status[key] = "SKIP 未设置 FRED_API_KEY"
                hit = cache_load(key, cache_dir)
                if hit:
                    raw[key], at = hit
                    status[key] = f"STALE 缓存 {at}｜未设 FRED_API_KEY"
                continue
            s = try_cached(key, lambda: fetch_fred(name, api_key))
            if s:
                raw[key] = s
                status.setdefault(key, f"ok {len(s)} obs")
            continue

        status[key] = f"FAIL 未知源 {proto}"

    # 2) 东财当日快照
    # A股快照必须盖"最近交易日"而不是"今天"：否则周末/盘前跑来一次，
    # 就会在库里塞进一个 11-29（周日）的幽灵观测，污染分位。
    today = dt.date.today().isoformat()
    kline = raw.get("em:1.000001")
    snap_date = kline[-1][0] if kline else today
    if any(k.startswith("em:") and k.split(":", 1)[1] in EM_SNAPSHOT for k in needed_raw):
        try:
            b = fetch_em_breadth()
            denom = b["up"] + b["down"]
            if denom:
                raw["em:breadth"] = [(snap_date, b["down"] / denom * 100.0)]
                status["em:breadth"] = f"ok 上涨 {b['up']} / 下跌 {b['down']}"
            raw["em:amount"] = [(snap_date, b["amount"] / 1e8)]
            status["em:amount"] = f"ok {b['amount']/1e8:.0f} 亿 @ {snap_date}"
        except Exception as e:  # noqa: BLE001
            status["em:breadth"] = f"FAIL {describe_error(e)}"
            status["em:amount"] = f"FAIL {describe_error(e)}"
            log(f"  !! em:breadth/amount: {e}")

        try:
            ld = fetch_em_limitdown()
            raw["em:limitdown"] = [(snap_date, float(ld["limitdown"]))]
            status["em:limitdown"] = (
                f"ok {ld['limitdown']} 跌停／扫描 {ld['scanned']}／全市场 {ld['total']} @ {snap_date}"
            )
        except Exception as e:  # noqa: BLE001
            status["em:limitdown"] = f"FAIL {describe_error(e)}"
            log(f"  !! em:limitdown: {e}")

    return raw, status


def needed_raw_keys(cfg: dict) -> List[str]:
    keys: List[str] = []

    def take(metric: dict) -> None:
        # retired 的项冻结为史：不再抓取，也不再占用 mxapi 的每日调用次数。
        if metric.get("retired"):
            return
        if metric.get("raw"):
            keys.append(metric["raw"])
        t = metric.get("transform") or {}
        for f in ("num", "den"):
            if t.get(f):
                keys.append(t[f])

    for m in cfg.get("markets", {}).values():
        for metric in m["metrics"]:
            take(metric)
    for metric in cfg.get("watchlist", []):
        take(metric)
    return sorted(set(keys))


# ------------------------------------------------------------------ 板块估值（蛋卷 index_eva）
# 为什么是这一家：它是同一天同一批指数的 pe / pb / roe / 股息率 + **原始周频历史**
# （516 点 ≈ 10 年），无密钥、可重跑。2026-11-30 与那份「指数估值观察表」逐格对齐
# 验证过（沪深300 13.7117 / pb 1.3623、标普500 22.4505 / pb 5.0781、上证50 12.0507）。
#
# 为什么不用它算好的分位：那是别人用未知窗口算的，我们既不能验、也不能重算。
# 这里只取**原始值**，分位由 core.pct_rank 用我们自己的窗口算——和 metrics.yaml
# 第 2 行的「只存原始值 + 算滚动分位」是同一条规矩。
DJ_BASE = "https://danjuanfunds.com/djapi/index_eva"
DJ_HEADERS = {"Referer": "https://danjuanfunds.com/djmodule/value-center"}
# 历史回灌的默认触发线（正常一条 516 点）。阈值在 sectors.yaml 的 settings.hist_min：
# 不能按「是否够 516」判——国证地产的 PE 常年为 0，有效点永远只有 399，
# 按 516 判会让它每天重下一遍十年历史。
DJ_HIST_MIN = 60


def _dj_date(ts) -> Optional[str]:
    """毫秒时间戳 → 北京时间的 YYYY-MM-DD。

    源给的 `date` 只有 '11-30' 没有年份，`ts` 是 UTC 毫秒。直接 utcfromtimestamp
    会整体偏一天（1795968000000 落在 UTC 的 11-29，实际是 11-30），
    周末/盘前跑一次就会在库里塞进一个日期错位的点，污染分位。
    """
    if not ts:
        return None
    try:
        return dt.datetime.utcfromtimestamp((float(ts) + 8 * 3600e3) / 1000.0).strftime("%Y-%m-%d")
    except (ValueError, OSError):
        return None


def _dj_get(path: str) -> dict:
    r = _session.get(DJ_BASE + path, headers=DJ_HEADERS, timeout=25)
    r.raise_for_status()
    obj = r.json()
    if obj.get("result_code") not in (0, None):
        raise RuntimeError(f"danjuan result_code={obj.get('result_code')} {obj.get('message')}")
    return obj.get("data") or {}


def fetch_danjuan_list() -> Dict[str, dict]:
    """一次拿全部指数的当日值。返回 {代码: {name, pe, pb, roe, dy, date, pb_flag}}。"""
    out: Dict[str, dict] = {}
    for it in _dj_get("/dj").get("items") or []:
        code = it.get("index_code")
        d = _dj_date(it.get("ts"))
        if not code or not d:
            continue
        out[code] = {
            "name": it.get("name") or code,
            "pe": _to_float(it.get("pe")),
            "pb": _to_float(it.get("pb")),
            "roe": _to_float(it.get("roe")),
            "dy": _to_float(it.get("yeild")),
            "pb_flag": bool(it.get("pb_flag")),
            "date": d,
        }
    if not out:
        raise RuntimeError("danjuan 列表为空（接口结构可能变了）")
    return out


_DJ_HIST = {
    "pe": ("pe_history", "index_eva_pe_growths", "pe"),
    "pb": ("pb_history", "index_eva_pb_growths", "pb"),
}


def fetch_danjuan_history(code: str, kind: str) -> Series:
    """周频原始序列（约 516 点 / 10 年）。kind = pe | pb。"""
    path, key, field = _DJ_HIST[kind]
    rows = _dj_get(f"/{path}/{code}?day=all").get(key) or []
    out: Series = []
    for r in rows:
        d = _dj_date(r.get("ts"))
        v = _to_float(r.get(field))
        if d and v is not None and v > 0:
            out.append((d, v))
    if not out:
        raise RuntimeError(f"{code} 的 {kind} 历史为空")
    out.sort(key=lambda x: x[0])
    return out


def collect_sectors(cfg: dict, obs: Dict[str, Series], log=lambda *a: None,
                    cache_dir: str = CACHE_DIR) -> Tuple[Dict[str, Series], Dict[str, str], List[str]]:
    """抓板块层的 pe/pb 历史 + 当日 roe/股息率。

    返回 (要落库的序列, 状态, 提示)。一次列表调用 + 缺历史时的逐指数回灌；
    已经攒够 516 点的指数每天只追加当日那一个点，不重复下载十年历史。
    """
    sectors = cfg.get("sectors") or []
    hist_min = int((cfg.get("settings") or {}).get("hist_min", DJ_HIST_MIN))
    status: Dict[str, str] = {}
    notes: List[str] = []
    series: Dict[str, Series] = {}

    try:
        listing = fetch_danjuan_list()
        status["dj:list"] = f"ok {len(listing)} 个指数"
    except Exception as e:  # noqa: BLE001
        hit = cache_load("dj:list", cache_dir)
        if hit:
            listing, at = hit
            status["dj:list"] = f"STALE 缓存 {at}｜{describe_error(e)}"
            listing = {row[0]: {} for row in listing}   # 缓存里只有代码，没有当日值
            notes.append(f"板块列表降级到缓存 {at}：当日 pe/pb 缺，只有历史分位")
        else:
            status["dj:list"] = f"FAIL {describe_error(e)}"
            notes.append(f"板块层取数失败（{e}）：这一节本期为空")
            return {}, status, notes

    # 1) 哪些指数需要回灌历史（库里点数腰斩 / 从没抓过）
    need: List[Tuple[str, str, str]] = []      # (key, code, kind)
    for sec in sectors:
        code = str(sec.get("code") or "").strip()
        if not code:
            continue
        for kind in ("pe", "pb"):
            # reuse：这条估值轴借的是市场层的序列，不用再抓一份
            # （沪深300 / 恒生 / 标普500）。G11-a 保证 reuse 指向市场真在用的键。
            if sec.get("reuse" if kind == "pe" else "reuse_pb"):
                continue
            key = f"sec_{code.lower()}_{kind}"
            if len(obs.get(key) or []) < hist_min:
                need.append((key, code, kind))

    fetched: Dict[str, Series] = {}
    if need:
        log(f"  · 板块历史回灌 {len(need)} 条（每条约 516 周）")
        from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415

        def work(item):
            key, code, kind = item
            try:
                s = fetch_danjuan_history(code, kind)
                cache_save(f"dj:{code}:{kind}", s, cache_dir)
                return key, s, None
            except Exception as e:  # noqa: BLE001
                hit = cache_load(f"dj:{code}:{kind}", cache_dir)
                if hit:
                    return key, hit[0], f"STALE 缓存 {hit[1]}｜{describe_error(e)}"
                return key, [], describe_error(e)

        with ThreadPoolExecutor(max_workers=6) as ex:
            for key, s, err in ex.map(work, need):
                if s:
                    fetched[key] = s
                    if err:
                        status[key] = f"STALE {err}"
                else:
                    status[key] = f"FAIL {err}"

    # 2) 组装：历史 + 当日点
    misses: List[str] = []
    for sec in sectors:
        code = str(sec.get("code") or "").strip()
        if not code:
            continue
        name = sec.get("name") or code
        cur = listing.get(code) or {}
        today = cur.get("date")
        for kind, field in (("pe", "pe"), ("pb", "pb")):
            key = f"sec_{code.lower()}_{kind}"
            s = list(fetched.get(key) or obs.get(key) or [])
            v = cur.get(field)
            # pe=0 是「这个指数 PE 无意义」（国证地产），不是"0 倍"。存进去会把
            # 分位算成 0 分、把判断算成"极低估"——一个数字把结论翻个面。
            if today and v is not None and v > 0:
                s = [p for p in s if p[0] != today] + [(today, v)]
                s.sort(key=lambda x: x[0])
            if s:
                series[key] = s
        for kind, field in (("roe", "roe"), ("dy", "dy")):
            v = cur.get(field)
            if today and v is not None and v > 0:
                series[f"sec_{code.lower()}_{kind}"] = [(today, v)]
        if not any(k.startswith(f"sec_{code.lower()}_") for k in series):
            misses.append(name)

    if misses:
        notes.append("板块层取不到数据：" + "、".join(misses[:8])
                     + ("…" if len(misses) > 8 else "")
                     + "（源可能下架了该指数，检查 sectors.yaml 的 code）")

    ok = len({k.split("_")[1] for k in series})
    status.setdefault("dj:hist", f"ok {ok} 个板块有序列")
    return series, status, notes
