#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
招商银行理财产品查询 MCP 服务器(零第三方依赖)

实现 Model Context Protocol(MCP)stdio 传输,供 Claude Desktop / Cursor /
DeepSeek Harness 等 AI 客户端直接调用招行理财产品公开数据接口。

本文件仅依赖 Python 标准库(JSON-RPC 2.0 over stdio),业务逻辑复用同目录的
cmb_wealth.py。启动方式(由 AI 客户端自动执行):

    python3 cmb_mcp_server.py

测试方式(手动):

    printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"t","version":"1"}}}\n' | python3 cmb_mcp_server.py

暴露的工具(tools):
    理财频道:
    cmb_product_list       产品列表/关键词搜索(分页,支持个人/公司理财)
    cmb_product_detail     按产品代码查询详情
    cmb_product_nav        按产品代码查询业绩与收益(净值/收益率走势)
    cmb_product_series     产品系列列表
    cmb_companies          发行/代销机构列表
    cmb_product_documents  产品信息披露文档(说明书等,含 PDF 链接)
    基金频道(公募基金/ETF):
    cmb_fund_list          全量基金列表(可过滤/分页)
    cmb_fund_search        基金关键词搜索(名称→代码)
    cmb_fund_nav           基金净值走势
    cmb_fund_holdings      基金资产配置与持仓
    cmb_fund_dividends     基金分红拆分记录
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cmb_wealth import CmbWealthClient, CmbFundClient, CmbApiError, _latest_quarter_end  # noqa: E402

SERVER_NAME = "cmb-wealth"
SERVER_VERSION = "1.0.0"
KNOWN_PROTOCOL_VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]

_DISCLAIMER = "数据为招商银行官网公开披露信息,仅供个人参考,不构成投资建议。"

TOOLS = [
    {
        "name": "cmb_product_list",
        "description": (
            "查询招商银行在售/存续理财产品列表,支持关键词搜索与分页。"
            "返回产品代码、简称、风险等级、期限、投资性质、管理人等信息。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "可选关键词,按产品名称/简称模糊搜索;留空返回全部在售产品",
                },
                "prd_type": {
                    "type": "string",
                    "enum": ["01", "02"],
                    "default": "01",
                    "description": "产品类型:01=个人理财产品(默认),02=公司理财产品",
                },
                "page": {"type": "integer", "minimum": 1, "default": 1, "description": "页码,从 1 开始"},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 50, "default": 15, "description": "每页条数,最大 50"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_product_detail",
        "description": (
            "按产品代码查询理财产品详情:全称、系列、风险等级、期限、业绩比较基准、"
            "募集起止日期、到期日、起购金额、登记编码等。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "产品代码,如 103198、620091X"},
            },
            "required": ["code"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_product_nav",
        "description": (
            "按产品代码查询理财产品的业绩与收益信息(含走势),分页返回。自动区分两类产品:\n"
            "1) 代销理财子公司产品:每日单位/累计净值、七日年化、万份收益、近1月/3月/6月/1年收益率;\n"
            "2) 招商银行自营产品:各期次的业绩比较基准与实际收益率,以及客户收益率历史。\n"
            "部分封闭式/私募产品无公开数据,此时 items 为空列表。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "产品代码,如 620091X(自营)、MS030121(代销)"},
                "page": {"type": "integer", "minimum": 1, "default": 1, "description": "页码"},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10, "description": "每页条数"},
            },
            "required": ["code"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_product_series",
        "description": (
            "查询理财产品系列列表(如招睿系列、聚益生金、安盈象等),可用于按系列浏览产品。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "main_type": {
                    "type": "string",
                    "enum": ["01", "02"],
                    "default": "01",
                    "description": "01=个人理财系列(默认),02=公司理财系列",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_companies",
        "description": (
            "查询理财产品发行/代销机构列表(招商银行自营及招银理财、兴银理财等理财子公司)。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "com_type": {
                    "type": "string",
                    "enum": ["01", "02"],
                    "default": "01",
                    "description": "01=个人理财产品机构(默认),02=公司理财产品机构",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_product_documents",
        "description": (
            "按产品代码查询信息披露文档(如产品说明书),返回文档标题与 PDF 下载链接。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "产品代码"},
                "info_type": {
                    "type": "string",
                    "enum": ["A", "B", "C", "D"],
                    "default": "A",
                    "description": "文档类型:A=产品说明书(默认),其余类型见官网",
                },
            },
            "required": ["code"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_fund_list",
        "description": (
            "查询全量公募基金列表(约 3 万只,含场内/场外),支持按名称/代码/拼音缩写过滤与分页。"
            "列表数据来自天天基金公开列表文件(仅用于浏览与名称→代码映射),"
            "详情数据仍以招商银行基金频道为准(用 cmb_fund_info / cmb_fund_nav 按代码查询)。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "可选过滤关键词(名称/代码/拼音子串),留空返回全部"},
                "page": {"type": "integer", "minimum": 1, "default": 1, "description": "页码"},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20, "description": "每页条数"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_fund_search",
        "description": (
            "按关键词搜索公募基金(名称/代码/拼音缩写),返回候选基金代码、名称、类型、基金公司。"
            "用于把基金名称转换为 6 位基金代码;搜索结果来自天天基金公开搜索接口,"
            "详情数据仍以招商银行基金频道为准(可用 cmb_fund_info / cmb_fund_nav 按代码查询)。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "基金名称关键词,如 沪深300、华夏、白酒"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20, "description": "最多返回条数"},
            },
            "required": ["keyword"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_fund_info",
        "description": (
            "按基金代码查询公募基金/ETF 基本信息(名称、类型、成立日期、投资目标、规模、费率)。"
            "基金代码示例:510330(华夏沪深300ETF)、000051(华夏沪深300ETF联接A)。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fund_code": {"type": "string", "description": "6 位基金代码"},
            },
            "required": ["fund_code"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_fund_nav",
        "description": (
            "按基金代码查询公募基金/ETF 净值走势(分页,最新在前):净值日期、单位/累计净值、涨跌幅、日收益率。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fund_code": {"type": "string", "description": "6 位基金代码"},
                "page": {"type": "integer", "minimum": 1, "default": 1, "description": "页码"},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20, "description": "每页条数"},
            },
            "required": ["fund_code"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_fund_holdings",
        "description": (
            "按基金代码查询公募基金/ETF 的资产配置与持仓:资产类别占比、前十大股票持仓、前五大债券持仓。"
            "date 为报告期日期(YYYYMMDD),不传默认使用最近一个季度末。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fund_code": {"type": "string", "description": "6 位基金代码"},
                "date": {"type": "string", "description": "报告期日期 YYYYMMDD,如 20260930;默认最近季度末"},
            },
            "required": ["fund_code"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cmb_fund_dividends",
        "description": (
            "按基金代码查询公募基金/ETF 的分红拆分记录(分红日期、每份分红金额、累计分红)。"
            f"{_DISCLAIMER}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fund_code": {"type": "string", "description": "6 位基金代码"},
                "date": {"type": "string", "description": "查询日期 YYYYMMDD,可选"},
            },
            "required": ["fund_code"],
            "additionalProperties": False,
        },
    },
]


def _list_fields(p):
    """从产品原始字段中提取对 AI 有用的子集,减少输出体积。"""
    return {
        "prdCode": p.get("prdCode"),
        "prdBrief": p.get("prdBrief"),
        "risk": p.get("risk"),
        "term": p.get("term"),
        "style": p.get("style"),
        "currency": p.get("currency"),
        "initMoney": p.get("initMoney"),
        "status": p.get("status"),
        "beginDate": p.get("beginDate"),
        "endDate": p.get("endDate"),
        "comNam": p.get("comNam"),
        "rateDes": p.get("rateDes"),
        "regCode": p.get("regCode"),
    }


def _channel_for(type_code):
    """产品类型映射到招行频道:01=个人理财,02=公司理财。"""
    return "corporate" if str(type_code) == "02" else "personal"


def call_tool(name, arguments):
    args = arguments or {}

    if name == "cmb_product_list":
        prd_type = args.get("prd_type") or "01"
        client = CmbWealthClient(channel=_channel_for(prd_type))
        r = client.list_products(
            keyword=args.get("keyword") or "",
            prd_type=prd_type,
            page=int(args.get("page") or 1),
            size=min(int(args.get("page_size") or 15), 50),
        )
        return {
            "total": r["total"],
            "page": int(args.get("page") or 1),
            "items": [_list_fields(p) for p in r["items"]],
        }

    if name == "cmb_product_detail":
        client = CmbWealthClient(channel="personal")
        d = client.product_detail(args["code"])
        if not d:
            raise CmbApiError("未查询到该产品,请确认产品代码")
        return d

    if name == "cmb_product_nav":
        client = CmbWealthClient(channel="personal")
        return client.product_nav(
            args["code"],
            page=int(args.get("page") or 1),
            size=min(int(args.get("page_size") or 10), 50),
        )

    if name == "cmb_product_series":
        main_type = args.get("main_type") or "01"
        client = CmbWealthClient(channel=_channel_for(main_type))
        return [
            {"typeCode": s.get("typeCode"), "typeName": s.get("typeName")}
            for s in client.series(main_type=main_type)
        ]

    if name == "cmb_companies":
        com_type = args.get("com_type") or "01"
        client = CmbWealthClient(channel=_channel_for(com_type))
        return [
            {"comCod": c.get("comCod"), "comNam": c.get("comNam")}
            for c in client.companies(com_type=com_type)
        ]

    if name == "cmb_product_documents":
        client = CmbWealthClient(channel="personal")
        d = client.product_documents(args["code"], info_type=args.get("info_type") or "A")
        if not d:
            raise CmbApiError("未查询到该产品的披露文档")
        return d

    # ---- 基金频道 ----
    f = CmbFundClient()
    if name == "cmb_fund_list":
        return f.fund_list(
            keyword=args.get("keyword"),
            page=int(args.get("page") or 1),
            size=min(int(args.get("page_size") or 20), 50),
        )

    if name == "cmb_fund_search":
        return f.search(args["keyword"], limit=min(int(args.get("limit") or 20), 50))

    if name == "cmb_fund_info":
        info = f.overview(args["fund_code"])
        if not info:
            raise CmbApiError("未查询到该基金,请确认基金代码")
        return info

    if name == "cmb_fund_nav":
        return f.nav(
            args["fund_code"],
            page=int(args.get("page") or 1),
            size=min(int(args.get("page_size") or 20), 50),
        )

    if name == "cmb_fund_holdings":
        date = args.get("date") or _latest_quarter_end()
        return {
            "date": date,
            "allocation": f.allocation(args["fund_code"], date),
            "stockHoldings": f.stock_holdings(args["fund_code"], date),
            "bondHoldings": f.bond_holdings(args["fund_code"], date),
        }

    if name == "cmb_fund_dividends":
        return f.dividends(args["fund_code"], args.get("date"))

    raise CmbApiError(f"未知工具: {name}")


def _tool_result(name, arguments):
    try:
        data = call_tool(name, arguments)
        text = json.dumps({"ok": True, "data": data}, ensure_ascii=False, separators=(",", ":"))
        return {"content": [{"type": "text", "text": text}], "isError": False}
    except CmbApiError as e:
        text = json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)
        return {"content": [{"type": "text", "text": text}], "isError": True}
    except Exception as e:  # noqa: BLE001
        text = json.dumps({"ok": False, "error": f"服务器内部错误: {e}"}, ensure_ascii=False)
        return {"content": [{"type": "text", "text": text}], "isError": True}


def handle_request(msg):
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    def ok(result):
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def err(code, message):
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        requested = params.get("protocolVersion", "2024-11-05")
        version = requested if requested in KNOWN_PROTOCOL_VERSIONS else KNOWN_PROTOCOL_VERSIONS[0]
        return ok({
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": f"招商银行理财产品查询工具。{_DISCLAIMER}",
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        return ok(_tool_result(params.get("name"), params.get("arguments")))
    if method in ("resources/list", "resourceTemplates/list"):
        return ok({"resources": []}) if method == "resources/list" else ok({"resourceTemplates": []})
    if method == "prompts/list":
        return ok({"prompts": []})
    return err(-32601, f"Method not found: {method}")


def serve_stdio():
    """stdio 传输:每行一条 JSON-RPC 消息;请求有 id 才需要响应。"""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if msg.get("id") is None and "method" in msg:
            continue  # 通知(如 notifications/initialized),无需响应
        response = handle_request(msg)
        sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    serve_stdio()
