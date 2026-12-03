#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
招商银行理财产品信息查询工具(Python 版,零第三方依赖)

数据来源:招商银行官网理财频道公开接口 https://cfweb.paas.cmbchina.com/api/**
(公开披露数据,无需登录;签名算法见 README.md「接口与签名」一节)

用法示例:
    python3 cmb_wealth.py list                     # 在售个人理财产品(第一页)
    python3 cmb_wealth.py list --page 2 --size 30  # 翻页
    python3 cmb_wealth.py search 招睿              # 关键词搜索
    python3 cmb_wealth.py detail 103198            # 产品详情
    python3 cmb_wealth.py nav 620091X              # 理财业绩/收益(净值走势)
    python3 cmb_wealth.py series                   # 产品系列
    python3 cmb_wealth.py companies                # 发行/代销机构
    python3 cmb_wealth.py list --json              # JSON 原始输出
    python3 cmb_wealth.py fund list --keyword 白酒  # 全量基金列表(过滤/分页)
    python3 cmb_wealth.py fund search 沪深300       # 基金关键词搜索(名称→代码)
    python3 cmb_wealth.py fund all 510330          # 基金频道:华夏沪深300ETF 汇总
    python3 cmb_wealth.py fund nav 000051          # 基金净值走势
    python3 cmb_wealth.py fund holdings 510330     # 基金资产配置与持仓

也可以作为库导入:
    from cmb_wealth import CmbWealthClient
    c = CmbWealthClient()
    print(c.search_products("招睿"))
"""

import argparse
import base64
import json
import sys
import time
import unicodedata
import urllib.error
import urllib.request

__version__ = "1.0.0"

APP_ID = "LB50.22_CFWebUI"
SIGN_KEY = b"9qwBGju73JAXid48"  # 由前端环境变量 AUTH_SN/CFWEB_C2 派生,见 README
BASE_URL = "https://cfweb.paas.cmbchina.com"
BID = {
    "personal": "LB502215022970",   # 个人理财产品
    "corporate": "LB502215022971",  # 公司理财产品
}
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120 Safari/537.36"
)

# ---------------------------------------------------------------------------
# SM4 分组密码(GB/T 32907-2016,纯 Python 实现)
# ---------------------------------------------------------------------------

_SBOX = [
    0xD6, 0x90, 0xE9, 0xFE, 0xCC, 0xE1, 0x3D, 0xB7, 0x16, 0xB6, 0x14, 0xC2, 0x28, 0xFB, 0x2C, 0x05,
    0x2B, 0x67, 0x9A, 0x76, 0x2A, 0xBE, 0x04, 0xC3, 0xAA, 0x44, 0x13, 0x26, 0x49, 0x86, 0x06, 0x99,
    0x9C, 0x42, 0x50, 0xF4, 0x91, 0xEF, 0x98, 0x7A, 0x33, 0x54, 0x0B, 0x43, 0xED, 0xCF, 0xAC, 0x62,
    0xE4, 0xB3, 0x1C, 0xA9, 0xC9, 0x08, 0xE8, 0x95, 0x80, 0xDF, 0x94, 0xFA, 0x75, 0x8F, 0x3F, 0xA6,
    0x47, 0x07, 0xA7, 0xFC, 0xF3, 0x73, 0x17, 0xBA, 0x83, 0x59, 0x3C, 0x19, 0xE6, 0x85, 0x4F, 0xA8,
    0x68, 0x6B, 0x81, 0xB2, 0x71, 0x64, 0xDA, 0x8B, 0xF8, 0xEB, 0x0F, 0x4B, 0x70, 0x56, 0x9D, 0x35,
    0x1E, 0x24, 0x0E, 0x5E, 0x63, 0x58, 0xD1, 0xA2, 0x25, 0x22, 0x7C, 0x3B, 0x01, 0x21, 0x78, 0x87,
    0xD4, 0x00, 0x46, 0x57, 0x9F, 0xD3, 0x27, 0x52, 0x4C, 0x36, 0x02, 0xE7, 0xA0, 0xC4, 0xC8, 0x9E,
    0xEA, 0xBF, 0x8A, 0xD2, 0x40, 0xC7, 0x38, 0xB5, 0xA3, 0xF7, 0xF2, 0xCE, 0xF9, 0x61, 0x15, 0xA1,
    0xE0, 0xAE, 0x5D, 0xA4, 0x9B, 0x34, 0x1A, 0x55, 0xAD, 0x93, 0x32, 0x30, 0xF5, 0x8C, 0xB1, 0xE3,
    0x1D, 0xF6, 0xE2, 0x2E, 0x82, 0x66, 0xCA, 0x60, 0xC0, 0x29, 0x23, 0xAB, 0x0D, 0x53, 0x4E, 0x6F,
    0xD5, 0xDB, 0x37, 0x45, 0xDE, 0xFD, 0x8E, 0x2F, 0x03, 0xFF, 0x6A, 0x72, 0x6D, 0x6C, 0x5B, 0x51,
    0x8D, 0x1B, 0xAF, 0x92, 0xBB, 0xDD, 0xBC, 0x7F, 0x11, 0xD9, 0x5C, 0x41, 0x1F, 0x10, 0x5A, 0xD8,
    0x0A, 0xC1, 0x31, 0x88, 0xA5, 0xCD, 0x7B, 0xBD, 0x2D, 0x74, 0xD0, 0x12, 0xB8, 0xE5, 0xB4, 0xB0,
    0x89, 0x69, 0x97, 0x4A, 0x0C, 0x96, 0x77, 0x7E, 0x65, 0xB9, 0xF1, 0x09, 0xC5, 0x6E, 0xC6, 0x84,
    0x18, 0xF0, 0x7D, 0xEC, 0x3A, 0xDC, 0x4D, 0x20, 0x79, 0xEE, 0x5F, 0x3E, 0xD7, 0xCB, 0x39, 0x48,
]

_FK = [0xA3B1BAC6, 0x56AA3350, 0x677D9197, 0xB27022DC]
_CK = [
    0x00070E15, 0x1C232A31, 0x383F464D, 0x545B6269, 0x70777E85, 0x8C939AA1, 0xA8AFB6BD, 0xC4CBD2D9,
    0xE0E7EEF5, 0xFC030A11, 0x181F262D, 0x343B4249, 0x50575E65, 0x6C737A81, 0x888F969D, 0xA4ABB2B9,
    0xC0C7CED5, 0xDCE3EAF1, 0xF8FF060D, 0x141B2229, 0x30373E45, 0x4C535A61, 0x686F767D, 0x848B9299,
    0xA0A7AEB5, 0xBCC3CAD1, 0xD8DFE6ED, 0xF4FB0209, 0x10171E25, 0x2C333A41, 0x484F565D, 0x646B7279,
]


def _rotl(x, n):
    return ((x << n) | (x >> (32 - n))) & 0xFFFFFFFF


def _tau(x):
    return (
        (_SBOX[(x >> 24) & 0xFF] << 24)
        | (_SBOX[(x >> 16) & 0xFF] << 16)
        | (_SBOX[(x >> 8) & 0xFF] << 8)
        | _SBOX[x & 0xFF]
    ) & 0xFFFFFFFF


def _sm4_round_keys(key: bytes):
    """密钥扩展。注意标准写法:rk[i] = K[i+4],首轮即参与 T' 混合。"""
    if len(key) != 16:
        raise ValueError("SM4 key must be 16 bytes")
    k = [int.from_bytes(key[i * 4:i * 4 + 4], "big") for i in range(4)]
    k = [(k[i] ^ _FK[i]) & 0xFFFFFFFF for i in range(4)]
    rk = []
    for i in range(32):
        x = (k[1] ^ k[2] ^ k[3] ^ _CK[i]) & 0xFFFFFFFF
        t = _tau(x)
        rki = (k[0] ^ t ^ _rotl(t, 13) ^ _rotl(t, 23)) & 0xFFFFFFFF
        rk.append(rki)
        k = [k[1], k[2], k[3], rki]
    return rk


def sm4_ecb_encrypt(key: bytes, data: bytes, padding=True) -> bytes:
    """SM4-ECB 加密,PKCS7 填充(与招行前端 encodeWithPKCS5 一致)。"""
    if padding:
        pad = 16 - len(data) % 16
        data = data + bytes([pad]) * pad
    if len(data) % 16 != 0:
        raise ValueError("data length must be multiple of 16 when padding=False")
    rk = _sm4_round_keys(key)

    def _round(x0, x1, x2, x3):
        for i in range(0, 32, 4):
            for j in range(4):
                t = (x1 ^ x2 ^ x3 ^ rk[i + j]) & 0xFFFFFFFF
                y = _tau(t)
                f = (y ^ _rotl(y, 2) ^ _rotl(y, 10) ^ _rotl(y, 18) ^ _rotl(y, 24)) & 0xFFFFFFFF
                x0, x1, x2, x3 = x1, x2, x3, (x0 ^ f) & 0xFFFFFFFF
        return x3, x2, x1, x0  # 输出为 (X35, X34, X33, X32)

    out = bytearray()
    for off in range(0, len(data), 16):
        blk = data[off:off + 16]
        x = [int.from_bytes(blk[i * 4:i * 4 + 4], "big") for i in range(4)]
        y = _round(x[0], x[1], x[2], x[3])
        for v in y:
            out += v.to_bytes(4, "big")
    return bytes(out)


# ---------------------------------------------------------------------------
# 接口签名与 HTTP 客户端
# ---------------------------------------------------------------------------

class CmbApiError(Exception):
    """招行接口返回错误(业务错误码或 HTTP 错误)。"""


def make_signature(timespan_ms: str) -> str:
    """signature = base64(SM4-ECB-PKCS7(key, appId + "|" + timespan))"""
    payload = f"{APP_ID}|{timespan_ms}".encode("utf-8")
    return base64.b64encode(sm4_ecb_encrypt(SIGN_KEY, payload)).decode("ascii")


class CmbWealthClient:
    """招商银行理财产品公开接口客户端。"""

    def __init__(self, channel="personal", timeout=20, polite_delay=0.0):
        if channel not in BID:
            raise ValueError(f"channel must be one of {list(BID)}")
        self.channel = channel
        self.timeout = timeout
        self.polite_delay = polite_delay

    # -- 底层请求 ----------------------------------------------------------

    def _request(self, path, body=None, channel=None):
        channel = channel or self.channel
        ts = str(int(time.time() * 1000))
        headers = {
            "appId": APP_ID,
            "timespan": ts,
            "signature": make_signature(ts),
            "X-B3-BusinessId": BID[channel],
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "Referer": BASE_URL + "/",
            "Accept": "application/json, text/plain, */*",
        }
        payload = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            BASE_URL + path, data=payload, headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            raise CmbApiError(f"HTTP {e.code}: {raw[:300]}")
        except urllib.error.URLError as e:
            raise CmbApiError(f"网络错误: {e.reason}")
        if self.polite_delay:
            time.sleep(self.polite_delay)
        try:
            result = json.loads(raw)
        except json.JSONDecodeError:
            raise CmbApiError(f"响应不是 JSON: {raw[:200]}")
        if result.get("returnCode") != "SUC0000":
            raise CmbApiError(
                f"接口返回错误: {result.get('returnCode')} {result.get('errorMsg') or ''}".strip()
            )
        return result

    # -- 业务接口 ----------------------------------------------------------

    def list_products(self, keyword="", prd_type="01", page=1, size=15, channel=None):
        """产品列表(在售/存续)。prd_type: 01=个人理财, 02=公司理财。"""
        r = self._request(
            "/api/ProductInfo/getProductByFilterByPage",
            {"keyWord": keyword or "", "prdType": prd_type, "pageIndex": page, "pageSize": size},
            channel=channel,
        )
        body = r.get("body") or {}
        return {"total": body.get("totalRecord"), "items": body.get("data") or []}

    def search_products(self, keyword, prd_type="01", page=1, size=15, channel=None):
        return self.list_products(keyword=keyword, prd_type=prd_type, page=page, size=size, channel=channel)

    def product_detail(self, code, channel=None):
        return (self._request(
            f"/api/ProductInfo/getProductDetailInfo?prdCode={code}", {}, channel=channel
        ).get("body") or {})

    def product_nav(self, code, page=1, size=10, channel=None):
        """产品业绩与收益数据(统一入口,自动区分代销/自营产品)。

        代销产品(isSA=1):每日单位/累计净值、七日年化、万份收益、近1月/3月/6月/1年收益率;
        自营产品:期次收益表(业绩比较基准/实际收益率)与客户收益率历史。
        返回 {"kind": "sa"|"proprietary", "total": n, "items": [...], "investRates": [...]}
        """
        d = self.product_detail(code, channel=channel)
        if not d:
            raise CmbApiError(f"未查询到产品 {code}")

        if str(d.get("isSA")) == "1":
            body = (self._request(
                "/api/ProductValue/getSAValueByPage",
                {"saaCod": d.get("saaCod") or "", "funCod": d.get("funCod") or code,
                 "pageIndex": page, "pageSize": size},
                channel=channel,
            ).get("body") or {})
            items = [
                {
                    "date": r.get("znavDat"),          # 净值日期
                    "unitNav": r.get("znavVal"),        # 单位净值
                    "accNav": r.get("znavCtl"),         # 累计净值
                    "yield7d": r.get("znavPct"),        # 七日年化(%)
                    "yieldPer10k": r.get("znavChg"),    # 万份收益
                    "ret1m": r.get("zprf1mn"),          # 近1月收益率(%)
                    "ret3m": r.get("zprf3mn"),          # 近3月
                    "ret6m": r.get("zprf6mn"),          # 近6月
                    "ret1y": r.get("zprf1ye"),          # 近1年
                    "sinceInception": r.get("zprfEst"), # 成立以来
                    "ret3y": r.get("zprf3ye"),          # 近3年
                    "retThisYear": r.get("zprfTye"),    # 今年以来
                    "name": r.get("zripSnm"),
                }
                for r in (body.get("data") or [])
            ]
            return {
                "kind": "sa",
                "prdCode": code,
                "total": body.get("totalRecord"),
                "items": items,
                "investRates": [],
            }

        # 自营产品
        tc = d.get("typeCode") or ""
        value_body = (self._request(
            "/api/ProductValue/getProductValueByPage",
            {"prdCode": code, "typeCode": tc, "pageIndex": page, "pageSize": size},
            channel=channel,
        ).get("body") or {})
        items = [
            {
                "startDate": r.get("valueDate"),        # 起息日
                "expDate": r.get("expDate"),            # 到期日
                "benchmark": r.get("zprfBas"),          # 业绩比较基准(%)
                "realRate": r.get("zprfRea"),           # 实际收益率(%)
            }
            for r in (value_body.get("data") or [])
        ]
        inv_body = (self._request(
            "/api/ProductValue/getProductInvestRateByPage",
            {"prdCode": code, "pageIndex": page, "pageSize": size},
            channel=channel,
        ).get("body") or {})
        invest_rates = [
            {
                "date": r.get("valueDate"),             # 收益率日期
                "clientRate": r.get("clientRate"),      # 客户收益率(%)
                "updateTime": r.get("updateTime"),
            }
            for r in (inv_body.get("data") or [])
        ]
        return {
            "kind": "proprietary",
            "prdCode": code,
            "rateType": value_body.get("rateType"),
            "total": value_body.get("totalRecord"),
            "items": items,
            "investRates": invest_rates,
        }

    def series(self, main_type="01", channel=None):
        """产品系列列表。main_type: 01=个人, 02=公司。"""
        return self._request(
            f"/api/ProductInfo/getProdSeries?mainType={main_type}", {}, channel=channel
        ).get("body") or []

    def companies(self, com_type="01", channel=None):
        """发行/代销机构列表。"""
        return self._request(
            f"/api/ProductInfo/getAllComByType?type={com_type}", {}, channel=channel
        ).get("body") or []

    def product_documents(self, code, info_type="A", channel=None):
        """产品信息披露文档(说明书等,含 PDF 链接)。"""
        return (self._request(
            f"/api/ProductNotice/getProdFpInfoByCode?prdCode={code}&infoType={info_type}",
            {}, channel=channel,
        ).get("body") or {})


# ---------------------------------------------------------------------------
# 基金频道(公募基金/ETF,含华夏沪深300ETF 等)
# 数据来源:招商银行基金超市 https://fund.cmbchina.com/api/v1/**(公开接口,无需鉴权)
# ---------------------------------------------------------------------------

FUND_BASE_URL = "https://fund.cmbchina.com"
_FUND_LIST_URL = "https://fund.eastmoney.com/js/fundcode_search.js"
_fund_list_cache = {"ts": 0.0, "rows": None}


def _load_fund_list():
    """加载天天基金全量基金列表(带内存/磁盘缓存,磁盘缓存 24 小时)。"""
    import os
    import tempfile
    import re as _re

    now = time.time()
    if _fund_list_cache["rows"] is not None and now - _fund_list_cache["ts"] < 3600:
        return _fund_list_cache["rows"]

    cache_file = os.path.join(tempfile.gettempdir(), "cmb-wealth-kit-fundcode.js")
    if os.path.exists(cache_file) and now - os.path.getmtime(cache_file) < 24 * 3600:
        try:
            raw = open(cache_file, encoding="utf-8-sig").read()
            m = _re.search(r"\[\[.*\]\]", raw, _re.S)
            if m:
                rows = json.loads(m.group(0))
                _fund_list_cache.update(ts=now, rows=rows)
                return rows
        except Exception:
            pass

    req = urllib.request.Request(_FUND_LIST_URL, headers={
        "User-Agent": USER_AGENT,
        "Referer": "https://fund.eastmoney.com/",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8-sig")
    m = _re.search(r"\[\[.*\]\]", raw, _re.S)
    if not m:
        raise CmbApiError("基金列表数据解析失败")
    rows = json.loads(m.group(0))
    _fund_list_cache.update(ts=now, rows=rows)
    try:
        os.makedirs(os.path.dirname(cache_file), exist_ok=True)
        with open(cache_file, "w", encoding="utf-8") as fh:
            fh.write(raw)
    except Exception:
        pass
    return rows


def _latest_quarter_end(today=None):
    """返回最近一个已结束的季度末日(YYYYMMDD),用于持仓/资产配置的默认查询日期。"""
    import datetime
    today = today or datetime.date.today()
    y, m = today.year, today.month
    if m <= 3:
        return "%04d0331" % (y - 1)
    if m <= 6:
        return "%04d0331" % y
    if m <= 9:
        return "%04d0630" % y
    return "%04d0930" % y


class CmbFundClient:
    """招商银行基金频道公开接口客户端(无签名,直接 HTTP)。"""

    def __init__(self, timeout=20):
        self.timeout = timeout

    def _get(self, path, params=None):
        import urllib.parse
        url = FUND_BASE_URL + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        req = urllib.request.Request(url, headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
        })
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
        try:
            result = json.loads(raw)
        except json.JSONDecodeError:
            raise CmbApiError(f"基金接口响应不是 JSON: {raw[:200]}")
        if result.get("returnCode") != "SUC0000":
            raise CmbApiError(
                f"基金接口返回错误: {result.get('returnCode')} {result.get('errorMsg') or ''}".strip()
            )
        return result

    def _post(self, path, body):
        req = urllib.request.Request(
            FUND_BASE_URL + path,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
        result = json.loads(raw)
        if result.get("returnCode") != "SUC0000":
            raise CmbApiError(
                f"基金接口返回错误: {result.get('returnCode')} {result.get('errorMsg') or ''}".strip()
            )
        return result

    def fund_list(self, keyword=None, page=1, size=20):
        """全量基金列表(约 3 万只,含场内/场外),支持按名称/代码/拼音过滤与分页。

        数据来自天天基金公开列表文件(https://fund.eastmoney.com/js/fundcode_search.js),
        结果仅用于浏览与"名称→代码"映射,详情数据仍以招商银行基金频道为准。
        """
        import os
        import tempfile
        import re as _re

        rows = _load_fund_list()
        if keyword:
            kw = keyword.lower()
            rows = [r for r in rows if (
                kw in r[0].lower() or kw in r[1].lower()
                or kw in r[2].lower() or kw in r[4].lower()
            )]
        total = len(rows)
        start = (page - 1) * size
        items = [
            {"code": r[0], "name": r[2], "pinyin": r[1], "fundType": r[3]}
            for r in rows[start:start + size]
        ]
        return {"total": total, "page": page, "items": items}

    def search(self, keyword, limit=20):
        """按关键词搜索基金(名称/代码/拼音缩写)。

        搜索数据来自天天基金公开搜索接口(仅用于"名称→代码"映射),
        详情数据仍以招商银行基金频道为准。
        """
        import urllib.parse
        url = ("https://fundsuggest.eastmoney.com/FundSearch/api/FundSearchAPI.ashx"
               "?m=1&key=" + urllib.parse.quote(keyword))
        req = urllib.request.Request(url, headers={
            "User-Agent": USER_AGENT,
            "Referer": "https://fund.eastmoney.com/",
        })
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            raise CmbApiError("基金搜索接口响应异常")
        items = []
        for d in (data.get("Datas") or [])[:limit]:
            base = d.get("FundBaseInfo") or {}
            items.append({
                "code": d.get("CODE"),
                "name": d.get("NAME"),
                "pinyin": d.get("JP"),
                "category": d.get("CATEGORYDESC"),
                "company": base.get("JJGS"),
                "fundType": base.get("FUNDTYPE"),
            })
        return items

    def overview(self, fund_code):
        """基金基本信息(名称/类型/成立日期/投资目标等)。"""
        body = (self._get("/api/v1/fund/overview", {"fundCode": fund_code}).get("body") or [])
        return body[0] if body else {}

    def nav(self, fund_code, page=1, size=20):
        """净值走势(分页,最新在前):净值日期/单位净值/累计净值/涨跌幅/日收益率。"""
        body = (self._post(
            "/api/v1/fund/nv/list-paged",
            {"fundCode": fund_code, "pageIndex": page, "pageSize": size},
        ).get("body") or {})
        items = [
            {
                "date": r.get("navDat"),          # 净值日期
                "unitNav": r.get("navVal"),        # 单位净值
                "accNav": r.get("navCum"),         # 累计净值
                "navPct": r.get("navPct"),         # 涨跌幅(%)
                "navChg": r.get("navChg"),         # 涨跌额
                "dayYield": r.get("dayYld"),       # 日收益率(%)
            }
            for r in (body.get("fundValueList") or [])
        ]
        return {"fundCode": fund_code, "nameAbbr": body.get("nameAbbr"), "items": items}

    def dividends(self, fund_code, date=None):
        """分红拆分记录。date 为 YYYYMMDD,可省略。"""
        body = (self._get(
            "/api/v1/fund/dividend-split",
            {"fundCode": fund_code, "date": date or _latest_quarter_end()},
        ).get("body") or {})
        return body.get("fd2PnrDbZ1s") or []

    def stock_holdings(self, fund_code, date=None):
        """前十大股票持仓(需报告期日期)。"""
        date = date or _latest_quarter_end()
        body = self._get("/api/v1/fund/stock", {"code": fund_code, "date": date}).get("body") or []
        return [{
            "name": r.get("name"),
            "ratioInNV": r.get("ratioInNV"),       # 占净值比例(%)
            "marketValue": r.get("marketValue"),   # 持仓市值(万元)
            "reportDate": (r.get("reportDate") or "")[:10],
        } for r in body]

    def bond_holdings(self, fund_code, date=None):
        """前五大债券持仓。"""
        date = date or _latest_quarter_end()
        body = self._get("/api/v1/fund/bond", {"code": fund_code, "date": date}).get("body") or []
        return body

    def allocation(self, fund_code, date=None, alloc_type="Asset"):
        """资产配置(type=Asset 资产类别 / Industry 行业配置)。"""
        date = date or _latest_quarter_end()
        body = (self._get(
            "/api/v1/fund/pie", {"code": fund_code, "date": date, "type": alloc_type}
        ).get("body") or [])
        return [{
            "name": r.get("ratioName"),
            "ratioInNV": r.get("ratioInNV"),
            "marketValue": r.get("marketValue"),
            "reportDate": (r.get("reportDate") or "")[:10],
        } for r in body]

    def detail(self, fund_code, date=None):
        """一键汇总:基本信息 + 最新净值 + 资产配置/持仓 + 分红拆分。"""
        date = date or _latest_quarter_end()
        info = self.overview(fund_code)
        nav = self.nav(fund_code, page=1, size=5)
        latest = nav["items"][0] if nav["items"] else None
        alloc = self.allocation(fund_code, date)
        stocks = self.stock_holdings(fund_code, date)
        bonds = self.bond_holdings(fund_code, date)
        divs = self.dividends(fund_code, date)
        return {
            "info": info,
            "latestNav": latest,
            "navTotal": None,  # 分页总数接口未返回,可调用 nav 获取更多
            "allocation": alloc,
            "stockHoldings": stocks,
            "bondHoldings": bonds,
            "dividends": divs[:5],
            "queryDate": date,
        }




def _disp_width(s: str) -> int:
    """按终端显示宽度计算(中文等全角字符按 2 列)。"""
    return sum(
        2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1
        for ch in str(s)
    )


def _pad(s: str, width: int) -> str:
    return s + " " * max(0, width - _disp_width(s))


def _print_table(headers, rows, max_col=48):
    cells = []
    for row in rows:
        line = []
        for i, h in enumerate(headers):
            v = str(row[i] if i < len(row) else "")
            if len(v) > max_col:
                v = v[: max_col - 1] + "…"
            line.append(_pad(v, max_col if _disp_width(v) > 30 else 0))
        cells.append(line)
    widths = []
    for i in range(len(headers)):
        widths.append(max(
            [_disp_width(c[i]) for c in cells] + [_disp_width(headers[i])] + [1]
        ))
    header = "  ".join(_pad(h, w) for h, w in zip(headers, widths)).rstrip()
    print(header)
    print("-" * _disp_width(header))
    for c in cells:
        print("  ".join(_pad(v, w) for v, w in zip(c, widths)).rstrip())


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _fmt_int(v):
    return v if v is not None else "-"


def cmd_list(args, client):
    r = client.list_products(
        keyword="", prd_type=args.type, page=args.page, size=args.size,
        channel=args.channel,
    )
    if args.json:
        print(json.dumps({"total": r["total"], "items": r["items"]}, ensure_ascii=False, indent=2))
        return
    print(f"共 {_fmt_int(r['total'])} 只产品(第 {args.page} 页,每页 {args.size} 条)")
    _print_table(
        ["产品代码", "产品简称", "风险等级", "期限", "管理人"],
        [
            (p.get("prdCode"), p.get("prdBrief"), p.get("risk") or "-",
             p.get("term") or "-", p.get("comNam") or "")
            for p in r["items"]
        ],
    )


def cmd_search(args, client):
    r = client.search_products(
        keyword=args.keyword, prd_type=args.type, page=args.page, size=args.size,
        channel=args.channel,
    )
    if args.json:
        print(json.dumps({"total": r["total"], "items": r["items"]}, ensure_ascii=False, indent=2))
        return
    print(f"搜索「{args.keyword}」: 共 {_fmt_int(r['total'])} 条结果(第 {args.page} 页)")
    _print_table(
        ["产品代码", "产品简称", "投资性质", "管理人"],
        [
            (p.get("prdCode"), p.get("prdBrief"), p.get("style") or "-", p.get("comNam") or "")
            for p in r["items"]
        ],
    )


_DETAIL_KEYS = [
    ("prdCode", "产品代码"), ("prdBrief", "产品简称"), ("prdName", "产品全称"),
    ("typeName", "产品系列"), ("comNam", "管理人"), ("risk", "风险等级"),
    ("term", "投资期限"), ("style", "投资性质"), ("currency", "币种"),
    ("initMoney", "起购金额"), ("beginDate", "募集起始"), ("endDate", "募集结束"),
    ("expireDate", "到期日"), ("status", "状态"), ("regCode", "登记编码"),
    ("rateDes", "业绩基准"), ("saleChannel", "销售渠道"),
]


def cmd_detail(args, client):
    d = client.product_detail(args.code, channel=args.channel)
    if args.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
        return
    if not d:
        print("未查询到该产品,请确认产品代码。")
        return
    for key, label in _DETAIL_KEYS:
        v = d.get(key)
        if v not in (None, ""):
            print(f"{_pad(label, 12)}: {v}")
    intro = d.get("prdIntro")
    if intro:
        import re as _re
        text = _re.sub(r"<[^>]+>", "", intro)
        text = _re.sub(r"\s+", " ", text).strip()
        print(f"{_pad('产品简介', 12)}: {text[:200]}")


def cmd_nav(args, client):
    r = client.product_nav(args.code, page=args.page, size=args.size, channel=args.channel)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return
    if r["kind"] == "sa":
        print(f"{args.code} 净值/收益走势记录 {r['total']} 条(第 {args.page} 页):")
        _print_table(
            ["净值日期", "单位净值", "累计净值", "七日年化%", "万份收益", "近1月%", "近1年%"],
            [
                (i.get("date"), i.get("unitNav"), i.get("accNav"),
                 i.get("yield7d"), i.get("yieldPer10k"), i.get("ret1m"), i.get("ret1y"))
                for i in r["items"]
            ],
        )
        if r["items"]:
            latest = r["items"][0]
            print("最新: 净值日期 %s | 单位净值 %s | 累计净值 %s | 七日年化 %s%% | 万份收益 %s" % (
                latest.get("date"), latest.get("unitNav"), latest.get("accNav"),
                latest.get("yield7d"), latest.get("yieldPer10k")))
    else:
        print(f"{args.code} 期次收益记录 {r['total']} 条(类型 {r.get('rateType')})(第 {args.page} 页):")
        _print_table(
            ["起息日", "到期日", "业绩比较基准%", "实际收益率%"],
            [
                (i.get("startDate"), i.get("expDate"), i.get("benchmark"), i.get("realRate"))
                for i in r["items"]
            ],
        )
        if r["investRates"]:
            print(f"客户收益率历史(最近 {len(r['investRates'])} 条):")
            for i in r["investRates"][:5]:
                print("  %s: %s%% (更新 %s)" % (i.get("date"), i.get("clientRate"), i.get("updateTime")))


def cmd_series(args, client):
    items = client.series(main_type=args.type, channel=args.channel)
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return
    _print_table(
        ["系列代码", "系列名称"],
        [(s.get("typeCode"), s.get("typeName")) for s in items],
    )


def cmd_companies(args, client):
    items = client.companies(com_type=args.type, channel=args.channel)
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return
    _print_table(
        ["机构代码", "机构名称"],
        [(c.get("comCod"), c.get("comNam")) for c in items],
    )


def _fund_client():
    return CmbFundClient()


def cmd_fund_list(args, client=None):
    c = _fund_client()
    r = c.fund_list(keyword=args.keyword, page=args.page, size=args.size)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return
    title = f"基金列表(共 {r['total']} 只,第 {args.page} 页)"
    if args.keyword:
        title = f"基金列表 过滤「{args.keyword}」(共 {r['total']} 只,第 {args.page} 页)"
    print(title)
    _print_table(
        ["基金代码", "基金名称", "类型", "拼音缩写"],
        [
            (i.get("code"), i.get("name"), i.get("fundType"), i.get("pinyin"))
            for i in r["items"]
        ],
    )


def cmd_fund_search(args, client=None):
    c = _fund_client()
    items = c.search(args.keyword, limit=args.limit)
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return
    print(f"搜索「{args.keyword}」: 共 {len(items)} 条(名称→代码映射来自天天基金公开搜索,详情请用 fund 子命令查询)")
    _print_table(
        ["基金代码", "基金名称", "类型", "基金公司"],
        [
            (i.get("code"), i.get("name"), i.get("category") or "-", i.get("company") or "-")
            for i in items
        ],
    )


def cmd_fund_info(args, client=None):
    c = _fund_client()
    info = c.overview(args.code)
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return
    if not info:
        print("未查询到该基金,请确认基金代码。")
        return
    for key, label in [
        ("fundCode", "基金代码"), ("name", "基金全称"), ("nameAbbr", "基金简称"),
        ("fundType", "基金类型"), ("establishDate", "成立日期"),
        ("investTarget", "投资目标"), ("fundScale", "基金规模"), ("trusteeFee", "托管费率%"),
    ]:
        v = info.get(key)
        if v not in (None, ""):
            print(f"{_pad(label, 12)}: {v}")


def cmd_fund_nav(args, client=None):
    c = _fund_client()
    r = c.nav(args.code, page=args.page, size=args.size)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return
    print(f"{args.code} {r.get('nameAbbr') or ''} 净值走势(第 {args.page} 页):")
    _print_table(
        ["净值日期", "单位净值", "累计净值", "涨跌幅%", "日收益率%"],
        [
            (i.get("date"), i.get("unitNav"), i.get("accNav"), i.get("navPct"), i.get("dayYield"))
            for i in r["items"]
        ],
    )


def cmd_fund_holdings(args, client=None):
    c = _fund_client()
    date = args.date or _latest_quarter_end()
    alloc = c.allocation(args.code, date)
    stocks = c.stock_holdings(args.code, date)
    bonds = c.bond_holdings(args.code, date)
    if args.json:
        print(json.dumps({"date": date, "allocation": alloc, "stocks": stocks, "bonds": bonds},
                         ensure_ascii=False, indent=2))
        return
    print(f"{args.code} 资产配置与持仓(报告期 {date}):")
    if alloc:
        _print_table(["资产类别", "占净值比例%", "市值(元)", "报告期"], [
            (a.get("name"), a.get("ratioInNV"), a.get("marketValue"), a.get("reportDate")) for a in alloc
        ])
    if stocks:
        _print_table(["股票", "占净值比例%", "市值(万元)", "报告期"], [
            (s.get("name"), s.get("ratioInNV"), s.get("marketValue"), s.get("reportDate")) for s in stocks
        ])
    if bonds:
        _print_table(["债券", "占净值比例%", "市值(万元)"], [
            (b.get("name"), b.get("ratioInNV"), b.get("marketValue")) for b in bonds
        ])
    if not (alloc or stocks or bonds):
        print("该基金无公开持仓数据(或报告期内无数据)。")


def cmd_fund_dividends(args, client=None):
    c = _fund_client()
    items = c.dividends(args.code, args.date)
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return
    print(f"{args.code} 分红拆分记录:")
    _print_table(
        ["日期", "分红金额(每份)", "累计分红(每份)"],
        [(d.get("ZREFDAT"), d.get("ZRHTAMT"), d.get("ZRHTCUM")) for d in items],
    )


def cmd_fund_all(args, client=None):
    c = _fund_client()
    r = c.detail(args.code, args.date)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return
    info = r["info"]
    if not info:
        print("未查询到该基金,请确认基金代码。")
        return
    print(f"{info.get('nameAbbr') or info.get('name')} ({info.get('fundCode')})")
    if r["latestNav"]:
        n = r["latestNav"]
        print(f"最新净值({n.get('date')}): 单位 {n.get('unitNav')} | 累计 {n.get('accNav')} | 涨跌 {n.get('navPct')}% | 日收益 {n.get('dayYield')}%")
    if r["allocation"]:
        print("资产配置: " + ", ".join(
            f"{a.get('name')} {a.get('ratioInNV')}%" for a in r["allocation"]))
    if r["stockHoldings"]:
        print("十大持仓: " + ", ".join(
            f"{s.get('name')} {s.get('ratioInNV')}%" for s in r["stockHoldings"][:10]))
    if r["dividends"]:
        print("最近分红: " + ", ".join(
            f"{d.get('ZREFDAT')} 每份{d.get('ZRHTAMT')}" for d in r["dividends"]))


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="cmb_wealth",
        description="招商银行理财产品信息查询工具(数据来源:招商银行官网公开披露数据)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python3 cmb_wealth.py list\n"
            "  python3 cmb_wealth.py search 招睿\n"
            "  python3 cmb_wealth.py detail 103198\n"
            "  python3 cmb_wealth.py nav 620091X\n"
            "\n提示:本工具查询的是公开披露信息,仅供个人参考,不构成投资建议。\n"
            "理财非存款、产品有风险、投资须谨慎。"
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p):
        p.add_argument("--channel", choices=list(BID), default="personal",
                       help="频道:personal=个人理财(默认), corporate=公司理财")
        p.add_argument("--type", default="01",
                       help="产品类型:01=个人理财(默认), 02=公司理财")
        p.add_argument("--json", action="store_true", help="输出原始 JSON")

    p = sub.add_parser("list", help="在售/存续产品列表")
    add_common(p)
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--size", type=int, default=15)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("search", help="关键词搜索产品")
    add_common(p)
    p.add_argument("keyword")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--size", type=int, default=15)
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("detail", help="产品详情")
    add_common(p)
    p.add_argument("code")
    p.set_defaults(func=cmd_detail)

    p = sub.add_parser("nav", help="产品净值/业绩与收益(走势)")
    add_common(p)
    p.add_argument("code")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--size", type=int, default=10)
    p.set_defaults(func=cmd_nav)

    p = sub.add_parser("perf", help="产品业绩与收益(净值/收益率走势,nav 的别名)")
    add_common(p)
    p.add_argument("code")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--size", type=int, default=10)
    p.set_defaults(func=cmd_nav)

    p = sub.add_parser("series", help="产品系列列表")
    add_common(p)
    p.set_defaults(func=cmd_series)

    p = sub.add_parser("companies", help="发行/代销机构列表")
    add_common(p)
    p.set_defaults(func=cmd_companies)

    # ---- 基金频道(公募基金/ETF) ----
    p = sub.add_parser("fund", help="基金频道(公募基金/ETF),子命令: info/nav/holdings/dividends/all")
    fsub = p.add_subparsers(dest="fund_cmd", required=True)

    def add_fund(p2):
        p2.add_argument("code", help="基金代码,如 510330(华夏沪深300ETF)、000051(联接A)")
        p2.add_argument("--json", action="store_true", help="输出原始 JSON")

    p2 = fsub.add_parser("list", help="全量基金列表(可按名称/代码/拼音过滤,分页)")
    p2.add_argument("--keyword", help="过滤关键词(名称/代码/拼音子串)")
    p2.add_argument("--page", type=int, default=1)
    p2.add_argument("--size", type=int, default=20)
    p2.add_argument("--json", action="store_true")
    p2.set_defaults(func=cmd_fund_list)

    p2 = fsub.add_parser("search", help="按关键词搜索基金(名称/代码/拼音)")
    p2.add_argument("keyword")
    p2.add_argument("--limit", type=int, default=20)
    p2.add_argument("--json", action="store_true")
    p2.set_defaults(func=cmd_fund_search)

    p2 = fsub.add_parser("info", help="基金基本信息")
    add_fund(p2)
    p2.set_defaults(func=cmd_fund_info)

    p2 = fsub.add_parser("nav", help="基金净值走势")
    add_fund(p2)
    p2.add_argument("--page", type=int, default=1)
    p2.add_argument("--size", type=int, default=20)
    p2.set_defaults(func=cmd_fund_nav)

    p2 = fsub.add_parser("holdings", help="资产配置与持仓(默认最近季度末)")
    add_fund(p2)
    p2.add_argument("--date", help="报告期日期 YYYYMMDD,默认最近季度末")
    p2.set_defaults(func=cmd_fund_holdings)

    p2 = fsub.add_parser("dividends", help="分红拆分记录")
    add_fund(p2)
    p2.add_argument("--date", help="查询日期 YYYYMMDD")
    p2.set_defaults(func=cmd_fund_dividends)

    p2 = fsub.add_parser("all", help="一键汇总(信息+最新净值+持仓+分红)")
    add_fund(p2)
    p2.add_argument("--date", help="报告期日期 YYYYMMDD")
    p2.set_defaults(func=cmd_fund_all)

    args = parser.parse_args(argv)
    client = CmbWealthClient(channel=getattr(args, "channel", "personal"))
    try:
        args.func(args, client)
    except CmbApiError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
