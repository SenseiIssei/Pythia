# Chartaurus

[English](../../README.md) · [Deutsch](README.de.md) · 简体中文 · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md)

<img src="../img/hero.png" alt="Chartaurus，从练习资金开始、记录每一次尝试的交易驾驶舱" width="100%">

在真实市场上试验交易想法，不用冒一分钱的风险。Chartaurus 给你一个练习账户、替你交易的自动驾驶，以及一个开放的研究实验室，告诉你哪些想法站得住、哪些站不住。它免费，在你自己的电脑上运行，不需要注册账号。

**这里没有任何已知能赚钱的策略。** 我们测试的大多数想法都失败了，每一个你都可以查看。连接真实账户之前，请先阅读 [SAFETY.md](../../SAFETY.md)。

<table>
  <tr>
    <td width="50%"><img src="../img/app-home.png" alt="主页"></td>
    <td width="50%"><img src="../img/app-autopilot.png" alt="使用练习资金的自动驾驶"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-research.png" alt="每个模拟组合和每项研究及其结论"></td>
    <td width="50%"><img src="../img/app-realmoney.png" alt="显示是否有真实资金在交易的页面"></td>
  </tr>
</table>

Home 和 Autopilot 显示的是示例数据。Research 显示的是我们自己的模拟组合在 2026 年 12 月 22 日的情况。

## 三步开始

1. 从[最新版本](https://github.com/SenseiIssei/Chartaurus/releases/latest)下载适合你系统的应用并打开。
2. 看完简短的引导，然后选择练习资金的数额，以及自动驾驶应该多谨慎。
3. 看它按真实价格交易，并与单纯持有比特币的结果对比。

| 平台 | 文件 |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS（Apple 芯片和 Intel） | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` 或 `.rpm` |
| 命令行 | `chartaurus-cli-<version>-<platform>`： `pythia` 和无窗口引擎 `pythia-server`，见 [cli/README.md](../../cli/README.md) |

安装包尚未签名。Windows 会询问一次（点“更多信息”，再点“仍要运行”）；在 macOS 上，第一次请右键点击应用并选择“打开”。

## 你可以做什么

- **运行自动驾驶。** 每个都用自己的一笔资金交易，直到你停止它或触发亏损规则。可以同时运行多个并进行比较。
- **看清什么有效、什么无效。** Research 页面用通俗的话列出每项研究的结论，失败和成功一样公开。连接到运行实验室的服务器后，还会显示模拟组合当前的表现。
- **关注市场。** 加密货币、美股和 ETF，预测之后会与真实结果核对。
- **及时收到通知。** 提醒可发送到 Telegram 或任意 webhook，支持英文和德文。
- **知道什么时候是真的。** 有一个页面告诉你是否有真实资金在交易、最多会亏多少、怎样停止。一切都从练习资金开始，只有你能改变这一点。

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

- 全新安装不会进行任何真实交易。自动驾驶从模拟账户或交易所的演示账户开始。
- 真实交易需要你自己的密钥，并且每个交易场所都要输入确认。没有任何东西会自行启用。
- 密钥保存在系统钥匙串或服务器的环境中，不会写入日志，也不会发送到界面。
- 应用和引擎没有提现、充值或转账功能。请只给 API 密钥交易权限。
- 使用真实资金时，加密货币现货只买入，股票做空默认关闭，直到你允许。练习账户可以模拟做空。Polymarket 仅可读取。

完整列表见 [SAFETY.md](../../SAFETY.md)。安全问题请通过 [SECURITY.md](../../SECURITY.md) 报告。

## 它是如何构建的

<img src="../img/architecture.svg" alt="Chartaurus：上方是界面，中间是 Rust 引擎、研究实验室和记录器，下方是市场" width="100%">

Rust 引擎负责交易，上面是桌面应用和网页界面，Python 研究实验室决定引擎可以交易什么。每笔订单之前都有风险管理器把关，带有紧急停止、亏损限制和敞口上限；只要有不清楚的地方，它就拒绝。实验室的组合只有连同证据一起才能进入自动驾驶。

## 面向开发者

构建、服务器、实验室、检查和目录结构见[英文 README](../../README.md#for-developers)。

## 许可证

[MIT](../../LICENSE)。市场数据适用各数据来源的条款。如果 Chartaurus 对你有用，可以[在 Ko-fi 上支持它](https://ko-fi.com/senseiissei)。
