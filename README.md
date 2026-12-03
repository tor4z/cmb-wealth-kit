# cmb-wealth-kit — 招商银行理财产品/基金查询工具(CLI + MCP)

> ⚠️ **非官方工具,与招商银行及其子公司无任何关联。** 数据来自招商银行官网
> 公开披露信息,仅供个人学习参考,不构成投资建议。理财非存款、产品有风险、
> 投资须谨慎。

查询招商银行官网**公开披露**的产品数据,覆盖两大频道:

- **理财频道**:产品列表/关键词搜索、产品详情、业绩与收益(净值/收益率走势)、
  产品系列、发行/代销机构、信息披露文档(说明书 PDF 等)
- **基金频道**:公募基金/ETF 基本信息、净值走势、资产配置与前十大持仓、分红拆分
  (如华夏沪深300ETF 510330、联接基金 000051)

- **纯 Python,零第三方依赖**(理财频道 SM4 国密签名为内置纯 Python 实现,
  基金频道无需鉴权;不依赖 Chrome、不依赖任何 pip 包)
- **CLI 直接可用**,也可以作为库导入
- **内置 MCP 服务器**(stdio 传输,10 个工具),Claude Desktop / Cursor /
  DeepSeek Harness 等 AI 客户端可直接调用

数据接口:
- 理财频道 `https://cfweb.paas.cmbchina.com/api/**`(官网理财频道前端所用公开 JSON 接口)
- 基金频道 `https://fund.cmbchina.com/api/v1/**`(基金超市公开 JSON 接口)

接口均无官方文档,若前端更新导致失效,请提 Issue。

## 目录结构

```
├── cmb_wealth.py        # 核心库:理财(SM4 签名)+ 基金两个频道的客户端 + CLI
├── cmb_mcp_server.py    # MCP 服务器(stdio,10 个工具),供其他 AI 调用
├── test_mcp_client.py   # 用官方 mcp SDK 验证服务器协议兼容性(可选)
├── dsh-bundle/          # DeepSeek Harness 接入用配置型 bundle(模板)
├── LICENSE              # MIT
└── README.md
```

环境要求:Python 3.8+,仅标准库。

## 一、命令行用法

```bash
# 理财频道
python3 cmb_wealth.py list                        # 在售产品列表(第一页)
python3 cmb_wealth.py list --page 2 --size 30     # 翻页
python3 cmb_wealth.py list --type 02              # 公司理财产品
python3 cmb_wealth.py search 招睿                  # 关键词搜索
python3 cmb_wealth.py detail 103198                # 产品详情
python3 cmb_wealth.py nav 620091X                  # 业绩与收益(自营:期次收益+客户收益率历史)
python3 cmb_wealth.py nav MS030121                 # 业绩与收益(代销:每日净值/七日年化走势)
python3 cmb_wealth.py perf 98045 --channel corporate  # nav 的别名
python3 cmb_wealth.py series                       # 产品系列
python3 cmb_wealth.py companies                    # 发行/代销机构
python3 cmb_wealth.py list --json                  # 任意命令加 --json 输出原始 JSON

# 基金频道(公募基金/ETF)
python3 cmb_wealth.py fund list --keyword 白酒    # 全量基金列表(约3万只)
python3 cmb_wealth.py fund search 沪深300         # 关键词搜索基金(名称→代码)
python3 cmb_wealth.py fund all 510330              # 华夏沪深300ETF 汇总(信息+净值+持仓+分红)
python3 cmb_wealth.py fund nav 000051 --size 20    # 基金净值走势
python3 cmb_wealth.py fund holdings 510330         # 资产配置+前十大持仓(默认最近季度末)
python3 cmb_wealth.py fund dividends 510330        # 分红拆分记录
```

## 业绩与收益查询(`nav` / `perf`)

接口会自动区分两类产品,返回对应数据:

| 产品类型 | 数据内容 | 示例代码 |
|---|---|---|
| 代销理财子公司产品(净值型) | 每日单位/累计净值、七日年化、万份收益、近1月/3月/6月/1年收益率(完整走势) | `MS030121` 天天增利、`6938A` 天添金 |
| 招商银行自营产品(期次收益型) | 各期次的起息日/到期日/业绩比较基准/实际收益率,以及客户收益率历史 | `620091X` 聚益生金、`98045` 聚益生金公司款 |

说明:

- 部分封闭式/私募产品无公开数据,返回空列表属正常
- 朝朝宝等现金管理类产品不在理财频道产品库中,本工具暂不覆盖

## 基金频道(`fund`,公募基金/ETF)

招行基金超市公开接口,无鉴权。覆盖手机银行"基金"频道里的产品,
如华夏沪深300ETF(510330)及其联接基金(000051):

```bash
python3 cmb_wealth.py fund list --keyword 白酒  # 全量基金列表(约3万只,可过滤/分页)
python3 cmb_wealth.py fund search 沪深300     # 按名称/代码/拼音搜索基金
python3 cmb_wealth.py fund all 510330          # 一键汇总:信息+最新净值+持仓+分红
python3 cmb_wealth.py fund info 510330         # 基金基本信息
python3 cmb_wealth.py fund nav 000051 --size 20   # 净值走势(最新在前)
python3 cmb_wealth.py fund holdings 510330     # 资产配置+前十大持仓(默认最近季度末)
python3 cmb_wealth.py fund holdings 510330 --date 20260630   # 指定报告期
python3 cmb_wealth.py fund dividends 510330    # 分红拆分记录
```

> 注意:ETF 与联接基金是"基金"不是"理财产品",因此理财频道的 `search`
> 搜不到它们,请用 `fund search` 按名称搜索、`fund` 系列命令按代码查询。
> 搜索接口来自天天基金公开搜索(仅做名称→代码映射),详情数据仍以招行基金频道为准。

## 作为库导入:

```python
from cmb_wealth import CmbWealthClient
c = CmbWealthClient(channel="personal")
r = c.search_products("招睿", page=1, size=15)   # {total, items}
d = c.product_detail("103198")
```

## 二、MCP 服务器(供 AI 调用)

服务器实现标准 [Model Context Protocol](https://modelcontextprotocol.io)
(stdio 传输),已用官方 `mcp` SDK(协议版本 2025-06-18)通过兼容性测试。

| 工具名 | 功能 | 关键参数 |
|---|---|---|
| `cmb_product_list` | 产品列表/关键词搜索(分页) | keyword, prd_type(01个人/02公司), page, page_size |
| `cmb_product_detail` | 按代码查详情 | code(如 103198、620091X) |
| `cmb_product_nav` | 业绩与收益(净值/收益率走势,自动区分代销与自营产品) | code, page, page_size |
| `cmb_product_series` | 产品系列列表 | main_type(01/02) |
| `cmb_companies` | 发行/代销机构 | com_type(01/02) |
| `cmb_product_documents` | 信息披露文档(说明书等) | code, info_type(A=说明书) |
| `cmb_fund_list` | 全量基金列表(过滤/分页) | keyword, page, page_size |
| `cmb_fund_search` | 基金关键词搜索(名称→代码) | keyword, limit |
| `cmb_fund_info` | 基金基本信息(公募/ETF) | fund_code(如 510330) |
| `cmb_fund_nav` | 基金净值走势 | fund_code, page, page_size |
| `cmb_fund_holdings` | 基金资产配置与前十大持仓 | fund_code, date(默认最近季度末) |
| `cmb_fund_dividends` | 基金分红拆分 | fund_code, date |

返回 `{"ok": true, "data": {...}}` 的 JSON 文本;失败时
`{"ok": false, "error": "..."}` 且 `isError=true`。

手动冒烟测试:

```bash
printf '%s\n' \
 '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"t","version":"1"}}}' \
 '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
 '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
 '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"cmb_product_list","arguments":{"keyword":"招睿","page_size":3}}}' \
 | python3 cmb_mcp_server.py
```

## 三、接入 DeepSeek Harness

`dsh-bundle/` 是配置型 bundle(通过 stdio 在本机启动 MCP 服务器)。
**先编辑 `dsh-bundle/cordis.patch.yml`,把 `<ABSOLUTE_PATH_TO_REPO>`
替换为本仓库在你机器上的绝对路径**,然后在插件管理里安装该目录
(或由智能体执行 `plugin_manager` 的 `install_bundle` 动作)。

安装后,DSH 智能体可调用 `mcp__cmb-wealth__cmb_product_list` 等工具。

## 四、接入其他 AI 客户端

以本仓库克隆到 `/path/to/cmb-wealth-kit` 为例:

### Claude Desktop(`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "cmb-wealth": {
      "command": "python3",
      "args": ["/path/to/cmb-wealth-kit/cmb_mcp_server.py"],
      "cwd": "/path/to/cmb-wealth-kit"
    }
  }
}
```

### Cursor(项目根目录 `.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "cmb-wealth": {
      "command": "python3",
      "args": ["/path/to/cmb-wealth-kit/cmb_mcp_server.py"],
      "cwd": "/path/to/cmb-wealth-kit"
    }
  }
}
```

其他支持 MCP 的客户端配置同理(stdio 类型)。

## 五、实现说明

- **签名算法**:`signature = base64(SM4-ECB-PKCS7(key, appId + "|" + timespan_ms))`,
  见 `cmb_wealth.py` 中的 `make_signature()` 与 SM4 实现(GB/T 32907)
- **请求头**:`appId` / `timespan` / `signature` / `X-B3-BusinessId`
  (个人理财 `LB502215022970`,公司理财 `LB502215022971`)
- **限频建议**:请控制请求频率(客户端提供 `polite_delay` 参数),
  在调用方做结果缓存,净值按日更新即可

## License

[MIT](LICENSE) © 2026 tor4z
