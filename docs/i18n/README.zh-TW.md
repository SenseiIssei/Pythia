<!-- Written by scripts/readme.ts from docs/readme/zh-TW.json. Change it there. -->
<div>

# Chartaurus

**用一個應用程式交易你自己的帳戶。在確認之前，就能看到這筆交易可能讓你付出多少代價。**

Chartaurus 連接你的交易所或券商：加密貨幣支援 Kraken、Binance、Coinbase、OKX、Bybit 和 Bitvavo，美股支援 Alpaca。每次下單前，你都會看到價格、手續費和可能的虧損。

免費且開放原始碼。沒有訂閱，也沒有廣告。它在你自己的電腦上執行，你的錢和你的金鑰都留在你手上。

**[下載](https://github.com/SenseiIssei/Chartaurus/releases/latest)** · [最新變更](../../CHANGELOG.md)

<sub>[English](../../README.md) · [简体中文](README.zh-CN.md) · **繁體中文** · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Português (Portugal)](README.pt-PT.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Tiếng Việt](README.vi.md) · [Bahasa Indonesia](README.id.md) · [Bahasa Melayu](README.ms.md) · [Filipino](README.fil.md) · [ไทย](README.th.md) · [हिन्दी](README.hi.md) · [বাংলা](README.bn.md) · [मराठी](README.mr.md) · [தமிழ்](README.ta.md) · [తెలుగు](README.te.md) · [اردو](README.ur.md) · [العربية](README.ar.md) · [فارسی](README.fa.md) · [עברית](README.he.md) · [Svenska](README.sv.md) · [Norsk bokmål](README.nb.md) · [Dansk](README.da.md) · [Suomi](README.fi.md) · [Eesti](README.et.md) · [Latviešu](README.lv.md) · [Lietuvių](README.lt.md) · [Čeština](README.cs.md) · [Slovenčina](README.sk.md) · [Slovenščina](README.sl.md) · [Magyar](README.hu.md) · [Română](README.ro.md) · [Български](README.bg.md) · [Hrvatski](README.hr.md) · [Srpski (latinica)](README.sr-Latn.md) · [Српски (ћирилица)](README.sr-Cyrl.md) · [Ελληνικά](README.el.md) · [Català](README.ca.md)</sub>

<img src="../img/hero.png" alt="Chartaurus，給你自己帳戶用的免費交易應用程式" width="100%">

> 交易可能讓你賠掉投入的所有資金。這裡沒有任何一種策略被證實能賺錢，Chartaurus 也不提供任何建議。開啟真實交易之前，請先閱讀[SAFETY.md](../../SAFETY.md)。

## 你可以用它做什麼

**買進和賣出**<br>
市價單、限價單和停損單，可設停損和最多三個停利目標，就在圖表旁邊下單。停損單掛在交易所，Chartaurus 關閉時一樣有效。多個目標只有在它執行時才有效。

**看行情**<br>
幣、股票、外匯和黃金的圖表、繪圖工具、你自己的公式、圖表型態、委託簿、市場地圖、掃描器、新聞和行事曆。

**寫下你自己的規則**<br>
用一種小型腳本語言撰寫指標和策略，它也能讀取許多 Pine 腳本。用過去的價格測試，並計入實際成本。

**先練習**<br>
一根一根 K 線重播過去的行情來交易，或用練習資金照即時價格交易。在那裡不會賠掉任何錢。

**收到通知**<br>
價格警示可以在應用程式裡收到，也可以傳到 Telegram、Discord 和 Slack。

**規劃和回顧**<br>
依照你能接受的虧損算出該買多少，還有交易日誌、把所有帳戶集中在一起的投資組合，以及報稅用的檔案。

**請 AI 正反兩面都講**<br>
一個 AI 找買進的理由，一個找反對買進的理由，一個找風險。它用你自己的金鑰或你電腦上的模型執行。應用程式會記錄它們判斷正確的次數，而且它們都不能送出掛單。

**想自動化也可以**<br>
自動交易一開始用的是練習資金。要用真錢，必須由你親手輸入一段確認字句。

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="在即時圖表旁邊買進"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="訂單送出前先顯示價格、手續費和虧損"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="掃描器"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="可以連接的帳戶"></td>
  </tr>
</table>

<sub>這些圖片裡的訂單用的是練習資金。</sub>

## 三步驟開始

1. 下載適用於 Windows、macOS 或 Linux 的應用程式並打開。
2. 連接你的交易所或券商，或先用練習資金開始。
3. 挑一個市場，輸入數量，看過預覽後確認。

這個應用程式還沒有簽章，所以 Windows 和 macOS 會顯示警告。在 Windows 上點「其他資訊」，再點「仍要執行」。在 macOS 上按右鍵點應用程式，選擇「打開」。

## 你的錢如何保持安全

- 剛安裝好的應用程式不會送出任何真實訂單。真實交易要由你自己開啟，每次重新啟動後都會再次關閉。
- 任何手動訂單，都要先經過預覽和你的確認才會送出。
- 你的金鑰保存在你電腦的鑰匙圈裡。這個應用程式無法提領資金。
- 每筆訂單和每天最多花多少由你設定。每一頁上的停止按鈕都能立刻停止新的買單。

## 我們的研究結果

我們用過去的價格測試了數千個點子，成本也算在內。沒有任何一個被證實能穩定賺錢，這點我們公開說明。測試和每一次失敗都記錄在[docs/RESEARCH.md](../RESEARCH.md)裡。

## 語言

這個應用程式支援 48 種語言。第一次啟動時或在設定裡選擇你的語言。發現翻譯有錯嗎？[到 GitHub 告訴我。](https://github.com/SenseiIssei/Chartaurus/issues/new)

## 更多

[所有工具](../DAYTRADING.md) · [各交易所支援哪些功能](../CONNECT.md) · [安全說明](../../SAFETY.md) · [研究紀錄](../RESEARCH.md) · [自行建置](../BUILDING.md) · [MIT 授權](../../LICENSE) · [GitHub Sponsors](https://github.com/sponsors/SenseiIssei) · [PayPal](https://paypal.me/DevMercySF) · [Ko-fi](https://ko-fi.com/senseiissei)

</div>
