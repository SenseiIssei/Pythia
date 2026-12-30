# Chartaurus

[English](../../README.md) · [Deutsch](README.de.md) · 简体中文 · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md)

<img src="../img/hero.png" alt="Chartaurus，用于你自己账户的免费交易应用" width="100%">

在一个应用里交易你自己的账户：在 Kraken、Binance、Coinbase、OKX、Bybit 和 Bitvavo 交易加密货币，在 Alpaca 交易美股和 ETF。Chartaurus 在每笔订单之前显示价格、手续费和可能的亏损，并提供通常需要按月付费的工具。它免费、开源，运行在你自己的电脑上，资金和密钥都留在你手里。

**交易可能让你损失投入的全部资金，这里没有任何策略被证明能赚钱。** Chartaurus 不提供建议。开启真实交易之前请先阅读 [SAFETY.md](../../SAFETY.md)。

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="在实时图表旁边买入"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="订单发出前的价格、手续费、止损时的亏损和每项检查"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="扫描器"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="可以连接的账户"></td>
  </tr>
</table>

图片中的订单使用的是练习资金。

## 三步开始

1. 从[最新版本](https://github.com/SenseiIssei/Chartaurus/releases/latest)下载适合你系统的应用并打开。
2. 连接你的交易所或券商。应用会一步步引导你，并检查你的密钥有哪些权限。还没有账户，或者还没准备好？先用练习资金或交易所的模拟账户。
3. 选择市场，输入金额，查看预览，然后确认。真实订单需要先开启真实交易，每次启动后开启一次。

| 平台 | 文件 |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS（Apple 芯片和 Intel） | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` 或 `.rpm` |
| 命令行 | `chartaurus-cli-<version>-<platform>`： `chartaurus` 和无窗口引擎 `pythia-server`，见 [cli/README.md](../../cli/README.md) |

安装包尚未签名。Windows 会询问一次（点“更多信息”，再点“仍要运行”）；在 macOS 上，第一次请右键点击应用并选择“打开”。

## 你可以做什么

- **买入和卖出。** 以美元或欧元下市价单、限价单和止损单，可设止损和目标价，与图表、订单簿和持仓在同一页。点击订单簿中的价格会填好一张限价单。止损单放在交易所，所以 Chartaurus 关闭时也有效。
- **保持掌控。** 你可以设定每笔订单和每天的最高支出。每个页面上的 Stop 按钮会立即停止新的买入，你仍然可以卖出。
- **看懂市场。** 加密货币和永续合约从 1 分钟到 1 天的实时 K 线；使用你自己的免费 Alpaca 密钥，还能看美股和 ETF。画图工具、指标、可命名保存的图表视图、用自己公式画的线、带有自身历史战绩的图表形态、订单簿、市场地图、扫描器、新闻和经济日历。
- **及时收到提醒。** 价格提醒显示在应用里，或发到你的 Telegram、Discord 或 Slack 聊天；用你自己的服务器时，所有设备关机也能收到。Ideas 页面每小时列出值得注意的情况，说明不利因素，并说明其规则在我们的测试中是亏钱的。
- **计划和复盘。** 按你能接受的亏损计算买入数量，用交易日志区分能力和运气，把所有账户放进一个投资组合，并导出报税用的文件。
- **先练习。** 逐根 K 线重演过去的交易日，或用练习资金按实时价格交易。
- **想自动化也可以。** 自动驾驶默认使用练习资金，直到你另作决定，每个都有自己的金额和亏损规则。自动计划可以在你的账户里定期买入、保持配置比例或跟踪止损，每次启动都要你输入一句话确认。网格和阶梯机器人只做练习。
- **带上你的 AI。** 连接交易所自己的工具（MCP），让你的 AI 程序读取 Chartaurus，或询问 Chartaurus 的助手。它们都不能发送订单：它们起草，你确认。

[docs/DAYTRADING.md](../DAYTRADING.md) 把每个工具与付费服务的收费作比较。[docs/CONNECT.md](../CONNECT.md) 说明每家交易所支持什么（两份均为英文）。

## 到目前为止的研究结果

<img src="../img/forward.png" alt="模拟自动驾驶自 2026 年 10 月 15 日以来与 BTC 的收益对比" width="100%">

模拟自动驾驶从 2026 年 10 月 15 日开始运行。这段时间比特币下跌了 44%。主自动驾驶几乎持平，为 +0.3%，因为它的规则让它大部分时间持有现金。两个同时押注部分币上涨、部分币下跌的实验，自 10 月 21 日以来分别上涨 28% 和 21%。两个月远不足以说明这是能力，而且两者都没有通过我们最严格的测试。

<img src="../img/research_funnel.png" alt="随时间累计的尝试次数和每项研究的结论" width="100%">

实验室至今记录了 258 项研究。128 项失败，2 项在运行前就停止了。16 项通过了自己设定的测试，但尚未得到确认；25 项仍在用模拟资金评估；其余 87 项是测量和工具。

<img src="../img/scoreboard.png" alt="已测试策略的样本外夏普比率，与 BTC 和噪声线对比" width="100%">

为什么这么严格？试上几千个想法，总有一些仅凭运气就显得很出色。虚线表示 7,661 个随机策略中最好的那个能达到的水平：夏普比率约 3.33（每单位风险的收益）。我们最好的组合大约在 1 到 1.3 之间，持有比特币为 0.74。细线表示有两个组合会随成交时间，以及用几乎相同的数据重新训练模型而变动多少；其中一个在 1.3 和 1.9 之间跳动。这样的数字证明不了什么，所以它们继续使用练习资金。

<img src="../img/by_year.png" alt="五个仍在运行的组合的逐年夏普比率" width="100%">

每项研究都在第一次运行之前写定，并在计入成本后用它没见过的数据测试。所有结论见 [`research/lab/README.md`](../../research/lab/README.md)，[`scripts/readme_charts.py`](../../scripts/readme_charts.py) 绘制这些图表并注明每个数字的来源。

## 安全

- 全新安装不会发送任何真实订单。你需要为每个账户输入一句话来开启真实交易，每次重启都会再次关闭。
- 每笔手动订单都有预览，只有你的确认才会发送，而且只发送一次。
- 密钥保存在系统钥匙串或服务器环境中，不会写入日志，也不会发送到界面。如果交易所表明某个密钥可以提现，它会被拒绝用于手动真实订单。
- 应用和引擎没有提现、充值或转账功能。
- 真实资金只做买入和卖出，不使用杠杆。股票卖空默认关闭，直到你允许。Polymarket 只读。

完整列表见 [SAFETY.md](../../SAFETY.md)。安全问题请通过 [SECURITY.md](../../SECURITY.md) 报告。

## 它是如何构建的

<img src="../img/architecture.svg" alt="Chartaurus：上方是界面，中间是 Rust 引擎、研究实验室和记录器，下方是市场" width="100%">

Rust 引擎负责交易，上面是桌面应用和网页界面，Python 研究实验室决定引擎可以交易什么。每笔订单之前都有风险管理器把关，带有紧急停止、亏损限制和敞口上限；只要有不清楚的地方，它就拒绝。实验室的组合只有连同证据一起才能进入自动驾驶。

## 面向开发者

构建、服务器、实验室、检查和目录结构见[英文 README](../../README.md#for-developers)。

## 许可证

[MIT](../../LICENSE)。市场数据适用各数据来源的条款。如果 Chartaurus 对你有用，可以在 [GitHub Sponsors](https://github.com/sponsors/SenseiIssei)、[用 PayPal](https://paypal.me/DevMercySF) 或[在 Ko-fi 上支持它](https://ko-fi.com/senseiissei)。
