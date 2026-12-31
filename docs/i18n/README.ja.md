<!-- Written by scripts/readme.ts from docs/readme/ja.json. Change it there. -->
<div>

# Chartaurus

**自分の口座を1つのアプリで取引できます。確定する前に、いくら失う可能性があるかを確認できます。**

Chartaurus はあなたの取引所や証券会社につながります。暗号資産は Kraken、Binance、Coinbase、OKX、Bybit、Bitvavo、米国株は Alpaca に対応しています。どの注文でも、出す前に価格、手数料、想定される損失が表示されます。

無料のオープンソースです。サブスクも広告もありません。あなた自身のパソコンで動き、お金もキーもあなたの手元に残ります。

**[ダウンロード](https://github.com/SenseiIssei/Chartaurus/releases/latest)** · [新着情報](../../CHANGELOG.md)

<sub>[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Português (Portugal)](README.pt-PT.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · **日本語** · [한국어](README.ko.md) · [Tiếng Việt](README.vi.md) · [Bahasa Indonesia](README.id.md) · [Bahasa Melayu](README.ms.md) · [Filipino](README.fil.md) · [ไทย](README.th.md) · [हिन्दी](README.hi.md) · [বাংলা](README.bn.md) · [मराठी](README.mr.md) · [தமிழ்](README.ta.md) · [తెలుగు](README.te.md) · [اردو](README.ur.md) · [العربية](README.ar.md) · [فارسی](README.fa.md) · [עברית](README.he.md) · [Svenska](README.sv.md) · [Norsk bokmål](README.nb.md) · [Dansk](README.da.md) · [Suomi](README.fi.md) · [Eesti](README.et.md) · [Latviešu](README.lv.md) · [Lietuvių](README.lt.md) · [Čeština](README.cs.md) · [Slovenčina](README.sk.md) · [Slovenščina](README.sl.md) · [Magyar](README.hu.md) · [Română](README.ro.md) · [Български](README.bg.md) · [Hrvatski](README.hr.md) · [Srpski (latinica)](README.sr-Latn.md) · [Српски (ћирилица)](README.sr-Cyrl.md) · [Ελληνικά](README.el.md) · [Català](README.ca.md)</sub>

<img src="../img/hero.png" alt="Chartaurus、自分の口座で使う無料の取引アプリ" width="100%">

> 取引では、入れたお金をすべて失うことがあります。ここには、儲かると分かっている戦略は1つもありません。Chartaurus は助言もしません。実際のお金での取引をオンにする前に、[SAFETY.md](../../SAFETY.md)を読んでください。

## できること

**売買する**<br>
成行、指値、逆指値の注文を、損切りと最大3つの利確目標を付けて、チャートのすぐ横から出せます。損切り注文は取引所に置かれるので、Chartaurus を閉じていても働きます。複数の目標は、アプリが動いている間だけ働きます。

**相場を読む**<br>
コイン、株、通貨、金のチャート、描画ツール、自分で作る数式、チャートパターン、板情報、マーケットマップ、スキャナー、ニュース、カレンダー。

**自分のルールを書く**<br>
小さなスクリプト言語で書くインジケーターと戦略。多くのPineスクリプトも読み込めます。実際のコストを含めて、過去の価格でテストできます。

**まず練習する**<br>
過去の日々をローソク足1本ずつ進めて取引するか、現在の価格を使って練習用資金で取引します。そこでは何も失いません。

**知らせてもらう**<br>
価格アラートはアプリ内、または Telegram、Discord、Slack で受け取れます。

**計画して振り返る**<br>
受け入れられる損失額から買う量を計算できます。取引日誌、全口座をまとめたポートフォリオ、確定申告用のファイルもあります。

**AIに賛否の両方を聞く**<br>
1つのAIは買う理由を、1つは買わない理由を、1つはリスクを探します。あなた自身のキーか、あなたのパソコン上のモデルで動きます。アプリは当たった回数を記録します。どのAIも注文を送ることはできません。

**望むなら自動化**<br>
オートパイロットは練習用資金から始まります。本物のお金を使うには、あなたが決まった文を自分で入力する必要があります。

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="リアルタイムチャートの横で買う"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="注文を出す前に表示される価格、手数料、損失"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="スキャナー"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="接続できる口座"></td>
  </tr>
</table>

<sub>画像の中の注文は練習用資金を使っています。</sub>

## 3ステップで始める

1. Windows、macOS、Linux 用のアプリをダウンロードして開きます。
2. 取引所や証券会社を接続するか、練習用資金で始めます。
3. 銘柄を選び、数量を入力し、プレビューを見て確定します。

このアプリはまだ署名されていないため、Windows と macOS は警告を表示します。Windows では「詳細情報」を選んでから「実行」を選びます。macOS ではアプリを右クリックして「開く」を選びます。

## お金を守る仕組み

- インストールしたばかりの状態では、実際の注文は一切送られません。実際の取引はあなたが自分でオンにします。再起動するたびに、またオフに戻ります。
- 手動の注文は、プレビューとあなたの確認なしには出ません。
- キーはお使いのパソコンのキーチェーンに保管されます。このアプリは出金できません。
- 1回の注文と1日に使う上限はあなたが決めます。どの画面にもある停止ボタンで、新しい買い注文をすぐに止められます。

## 調査で分かったこと

何千ものアイデアを、コストを含めて過去の価格で検証しました。安定して儲かると証明されたものは1つもなく、それを隠さずお伝えします。検証内容とすべての失敗は[docs/RESEARCH.md](../RESEARCH.md)にまとめています。

## 言語

このアプリは 48 の言語に対応しています。初回起動時か設定で選べます。翻訳の間違いを見つけましたか？[GitHub で教えてください。](https://github.com/SenseiIssei/Chartaurus/issues/new)

## その他

[すべてのツール](../DAYTRADING.md) · [取引所ごとの対応状況](../CONNECT.md) · [安全について](../../SAFETY.md) · [調査](../RESEARCH.md) · [自分でビルドする](../BUILDING.md) · [MIT ライセンス](../../LICENSE) · [GitHub Sponsors](https://github.com/sponsors/SenseiIssei) · [PayPal](https://paypal.me/DevMercySF) · [Ko-fi](https://ko-fi.com/senseiissei)

</div>
