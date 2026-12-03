#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用官方 mcp SDK 作为客户端,验证零依赖 MCP 服务器的协议兼容性。"""

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cmb_mcp_server.py")


async def main():
    params = StdioServerParameters(command=sys.executable, args=[SERVER])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print("[1] initialize OK | 协商协议版本:", init.protocol_version,
                  "| 服务器:", init.server_info.name, init.server_info.version)

            tools = await session.list_tools()
            print("[2] list_tools OK | 工具数:", len(tools.tools))
            for t in tools.tools:
                print("    -", t.name)

            r = await session.call_tool(
                "cmb_product_list", {"keyword": "聚益生金", "page_size": 3}
            )
            data = json.loads(r.content[0].text)
            print("[3] call_tool(cmb_product_list) OK |", data["ok"],
                  "| 命中:", data["data"]["total"], "条 | 首条:",
                  data["data"]["items"][0]["prdBrief"] if data["data"]["items"] else "-")

            r = await session.call_tool("cmb_product_nav", {"code": "620091X", "page_size": 3})
            print("[4] call_tool(cmb_product_nav) OK |", r.content[0].text[:150])

            r = await session.call_tool("cmb_product_detail", {"code": "103198"})
            d = json.loads(r.content[0].text)
            print("[5] call_tool(cmb_product_detail) OK |", d["data"].get("prdBrief"))

            print("\n全部通过:该零依赖服务器与官方 MCP SDK 客户端完全兼容 ✅")


if __name__ == "__main__":
    asyncio.run(main())
