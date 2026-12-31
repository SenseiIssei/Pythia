<!-- Written by scripts/readme.ts from docs/readme/zh-CN.json. Change it there. -->
<div>

# Chartaurus

**在一个应用里交易你自己的账户。确认之前，就能看到这一单可能让你付出多少代价。**

Chartaurus 连接你的交易所或券商：加密货币支持 Kraken、Binance、Coinbase、OKX、Bybit 和 Bitvavo，美股支持 Alpaca。每次下单前，你都能看到价格、手续费和可能的亏损。

免费开源。没有订阅，也没有广告。它运行在你自己的电脑上，你的钱和你的密钥都在你自己手里。

**[下载](https://github.com/SenseiIssei/Chartaurus/releases/latest)** · [更新内容](../../CHANGELOG.md)

<sub>[English](../../README.md) · **简体中文** · [繁體中文](README.zh-TW.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Português (Portugal)](README.pt-PT.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Tiếng Việt](README.vi.md) · [Bahasa Indonesia](README.id.md) · [Bahasa Melayu](README.ms.md) · [Filipino](README.fil.md) · [ไทย](README.th.md) · [हिन्दी](README.hi.md) · [বাংলা](README.bn.md) · [मराठी](README.mr.md) · [தமிழ்](README.ta.md) · [తెలుగు](README.te.md) · [اردو](README.ur.md) · [العربية](README.ar.md) · [فارسی](README.fa.md) · [עברית](README.he.md) · [Svenska](README.sv.md) · [Norsk bokmål](README.nb.md) · [Dansk](README.da.md) · [Suomi](README.fi.md) · [Eesti](README.et.md) · [Latviešu](README.lv.md) · [Lietuvių](README.lt.md) · [Čeština](README.cs.md) · [Slovenčina](README.sk.md) · [Slovenščina](README.sl.md) · [Magyar](README.hu.md) · [Română](README.ro.md) · [Български](README.bg.md) · [Hrvatski](README.hr.md) · [Srpski (latinica)](README.sr-Latn.md) · [Српски (ћирилица)](README.sr-Cyrl.md) · [Ελληνικά](README.el.md) · [Català](README.ca.md)</sub>

<img src="../img/hero.png" alt="Chartaurus，一款用于你自己账户的免费交易应用" width="100%">

> 交易可能让你亏掉投入的全部资金。这里没有任何一种策略被证明能赚钱，Chartaurus 也不提供任何建议。开启真实交易之前，请先阅读[SAFETY.md](../../SAFETY.md)。

## 你可以用它做什么

**买入和卖出**<br>
市价单、限价单和止损单，可带止损和最多三个止盈目标，就在图表旁边下单。止损单挂在交易所，Chartaurus 关闭时也照样有效。多个目标只有在它运行时才有效。

**看行情**<br>
币、股票、外汇和黄金的图表、画线工具、你自己的公式、图表形态、订单簿、市场地图、扫描器、新闻和日历。

**编写你自己的规则**<br>
用一种小型脚本语言编写指标和策略，它也能读取许多 Pine 脚本。在过去的价格上测试，并计入真实成本。

**先练习**<br>
一根一根 K 线地回放过去的行情做交易，或者用模拟资金按实时价格交易。在那里不会亏掉任何钱。

**收到提醒**<br>
价格提醒可以在应用里收到，也可以发到 Telegram、Discord 和 Slack。

**做计划和复盘**<br>
按你能接受的亏损算出该买多少，还有交易日志、把所有账户汇总在一起的投资组合，以及用于报税的文件。

**让 AI 正反两面都讲**<br>
一个 AI 找买入的理由，一个找反对买入的理由，一个找风险。它使用你自己的密钥或你电脑上的模型运行。应用会记录它们判断正确的次数，而且它们都不能发送订单。

**想自动化也可以**<br>
自动交易一开始用的是模拟资金。要用真钱，必须由你亲手输入一句确认短语。

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="在实时图表旁边买入"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="订单发出前显示价格、手续费和亏损"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="扫描器"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="可以连接的账户"></td>
  </tr>
</table>

<sub>这些图片里的订单用的是模拟资金。</sub>

## 三步开始

1. 下载适用于 Windows、macOS 或 Linux 的应用并打开。
2. 连接你的交易所或券商，或者先用模拟资金开始。
3. 选一个市场，输入数量，看一下预览，然后确认。

这个应用还没有签名，所以 Windows 和 macOS 会显示警告。在 Windows 上点“更多信息”，再点“仍要运行”。在 macOS 上右键点按应用，选择“打开”。

## 你的钱怎样保持安全

- 刚安装好的应用不会发出任何真实订单。真实交易要由你自己开启，每次重启后它都会重新关闭。
- 任何手动订单，都要先经过预览和你的确认才会发出。
- 你的密钥保存在你电脑的钥匙串里。这个应用无法提现。
- 每笔订单和每天最多花多少钱由你设定。每个页面上的停止按钮都能立刻停止新的买入。

## 我们的研究结论

我们用过去的价格测试了数千个想法，成本也算在内。没有一个被证明能稳定赚钱，这一点我们公开说明。测试和每一次失败都记录在[docs/RESEARCH.md](../RESEARCH.md)里。

## 语言

这个应用支持 48 种语言。第一次启动时或在设置里选择你的语言。发现翻译有错误？[在 GitHub 上告诉我。](https://github.com/SenseiIssei/Chartaurus/issues/new)

## 更多

[全部工具](../DAYTRADING.md) · [各交易所支持哪些功能](../CONNECT.md) · [安全说明](../../SAFETY.md) · [研究记录](../RESEARCH.md) · [自己构建](../BUILDING.md) · [MIT 许可证](../../LICENSE) · [GitHub Sponsors](https://github.com/sponsors/SenseiIssei) · [PayPal](https://paypal.me/DevMercySF) · [Ko-fi](https://ko-fi.com/senseiissei)

</div>
