# Chartaurus

[English](../../README.md) · Deutsch · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md)

<img src="../img/hero.png" alt="Chartaurus, eine kostenlose Trading-App für deine eigenen Konten" width="100%">

Handle deine eigenen Konten aus einer App: Coins bei Kraken, Binance, Coinbase, OKX, Bybit und Bitvavo, US-Aktien und ETFs bei Alpaca. Chartaurus zeigt vor jeder Order den Preis, die Gebühr und den möglichen Verlust und bringt Werkzeuge mit, die sonst jeden Monat Geld kosten. Es ist kostenlos und quelloffen, läuft auf deinem eigenen Rechner, und dein Geld und deine Schlüssel bleiben bei dir.

**Beim Handeln kannst du alles verlieren, was du einsetzt, und von keiner Strategie hier ist bekannt, dass sie Geld verdient.** Chartaurus gibt keine Ratschläge. Lies [SAFETY.md](../../SAFETY.md), bevor du den echten Handel einschaltest.

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="Kaufen direkt neben dem Live-Chart"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="Preis, Gebühr, Verlust am Stopp und jede Prüfung, bevor eine Order rausgeht"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="Der Scanner"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="Die Konten, die du verbinden kannst"></td>
  </tr>
</table>

Die Orders auf diesen Bildern laufen mit Übungsgeld.

## In drei Schritten starten

1. Lade die App für dein System aus dem [neuesten Release](https://github.com/SenseiIssei/Chartaurus/releases/latest) und öffne sie.
2. Verbinde deine Börse oder deinen Broker. Die App führt dich hindurch und prüft, was dein Schlüssel darf. Noch kein Konto, oder noch nicht so weit? Fang mit Übungsgeld oder dem Demokonto einer Börse an.
3. Wähle einen Markt, gib einen Betrag ein, sieh dir die Vorschau an und bestätige. Für echte Orders schaltest du vorher den echten Handel ein, einmal nach jedem Start.

| Plattform | Datei |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS (Apple Silicon und Intel) | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` oder `.rpm` |
| Kommandozeile | `chartaurus-cli-<version>-<platform>`: `chartaurus` und die Engine ohne Fenster `pythia-server`, siehe [cli/README.md](../../cli/README.md) |

Die Builds sind noch nicht signiert. Windows fragt einmal nach (Weitere Informationen, dann Trotzdem ausführen); unter macOS die App beim ersten Mal mit Rechtsklick und Öffnen starten.

## Was du damit machen kannst

- **Kaufen und verkaufen.** Market-, Limit- und Stop-Orders in Dollar oder Euro, mit Stop-Loss und Ziel, auf einer Seite mit Chart, Orderbuch und deinen Positionen. Ein Klick auf einen Preis im Orderbuch füllt eine Limit-Order aus. Stopps liegen bei der Börse und wirken deshalb auch, wenn Chartaurus geschlossen ist.
- **Die Kontrolle behalten.** Du legst fest, wie viel du je Order und je Tag höchstens ausgibst. Der Stop-Knopf auf jeder Seite hält neue Käufe sofort an, verkaufen kannst du weiterhin.
- **Den Markt lesen.** Live-Kerzen von 1 Minute bis 1 Tag für Coins, Perps und, mit deinem eigenen kostenlosen Alpaca-Schlüssel, US-Aktien und ETFs. Zeichenwerkzeuge, Indikatoren und Chart-Ansichten, die du unter einem Namen speicherst, Linien aus eigenen Formeln, Chartmuster mit ihrer eigenen Trefferbilanz, Orderbuch, Marktkarte, Scanner, Nachrichten und der Wirtschaftskalender.
- **Bescheid bekommen.** Preisalarme in der App oder in deinem Telegram-, Discord- oder Slack-Chat, mit einem eigenen Server auch dann, wenn alle Geräte aus sind. Die Seite Ideas listet jede Stunde, was auffällt, nennt, was dagegen spricht, und sagt offen, dass ihre Regeln in unserem Test Geld verloren haben.
- **Planen und zurückschauen.** Wie viel du kaufen kannst, wenn du nur einen bestimmten Verlust hinnimmst, ein Handelstagebuch, das Können von Glück trennt, alle Konten in einem Portfolio und Dateien für die Steuererklärung.
- **Erst üben.** Handle vergangene Tage Kerze für Kerze nach oder echte Preise mit Übungsgeld.
- **Automatisieren, wenn du willst.** Autopiloten laufen mit Übungsgeld, bis du etwas anderes entscheidest, jeder mit eigenem Betrag und eigener Verlustregel. Auto-Pläne kaufen in deinem Konto nach Zeitplan, halten eine Mischung oder ziehen einen Stopp nach; jeden Start bestätigst du mit einem getippten Satz. Grid- und Stufen-Bots üben nur.
- **Deine KI mitbringen.** Verbinde die Werkzeuge einer Börse (MCP), lass dein KI-Programm in Chartaurus lesen oder frag den Assistenten von Chartaurus. Keiner davon kann eine Order senden: Sie entwerfen, du bestätigst.

[docs/DAYTRADING.md](../DAYTRADING.md) vergleicht jedes Werkzeug mit dem, was Bezahldienste dafür verlangen. [docs/CONNECT.md](../CONNECT.md) sagt, was bei welcher Börse geht (beide auf Englisch).

## Was die Forschung bisher ergeben hat

<img src="../img/forward.png" alt="Rendite der Papier-Autopiloten seit dem 15. Oktober 2026 im Vergleich zu BTC" width="100%">

Die Papier-Autopiloten laufen seit dem 15. Oktober 2026. Bitcoin hat in dieser Zeit 44 % verloren. Der Hauptautopilot steht mit +0,3 % fast unverändert, weil seine Regeln ihn die meiste Zeit in Bargeld gehalten haben. Zwei Experimente, die auf steigende und zugleich auf fallende Coins setzen, liegen seit dem 21. Oktober 28 % und 21 % im Plus. Zwei Monate sind viel zu kurz, um das Können zu nennen, und beide haben unseren strengsten Test nicht bestanden.

<img src="../img/research_funnel.png" alt="Gezählte Versuche über die Zeit und das Urteil jeder Studie" width="100%">

Das Labor hat bisher 258 Studien aufgeschrieben. 128 sind gescheitert, 2 wurden vor dem Lauf gestoppt. 16 haben ihren selbst gesetzten Test bestanden, sind aber noch nicht bestätigt, 25 werden noch auf Papier beurteilt, und die übrigen 87 sind Messungen und Werkzeuge.

<img src="../img/scoreboard.png" alt="Sharpe außerhalb der Stichprobe für die getesteten Strategien, mit BTC und der Zufallsgrenze" width="100%">

Warum so streng? Wer Tausende Ideen ausprobiert, findet allein durch Glück ein paar, die glänzend aussehen. Die gestrichelte Linie zeigt, was die beste von 7.661 Zufallsstrategien erreichen würde: eine Sharpe von etwa 3,33 (Ertrag je Einheit Risiko). Unsere besten Bücher liegen etwa zwischen 1 und 1,3, das Halten von Bitcoin bei 0,74. Die dünnen Linien zeigen, wie weit zwei Bücher springen, je nach Zeitpunkt der Ausführung und wenn ihr Modell mit praktisch denselben Daten neu trainiert wird; eines springt zwischen 1,3 und 1,9. So eine Zahl beweist nichts, deshalb bleiben sie beim Übungsgeld.

<img src="../img/by_year.png" alt="Sharpe je Jahr für fünf Bücher, die noch laufen" width="100%">

Jede Studie wird vor ihrem ersten Lauf festgeschrieben und nach Kosten an Daten getestet, die sie nicht kennt. Alle Urteile stehen in [`research/lab/README.md`](../../research/lab/README.md), und [`scripts/readme_charts.py`](../../scripts/readme_charts.py) zeichnet diese Grafiken und nennt die Quelle jeder Zahl.

## Sicherheit

- Eine frische Installation sendet keine echte Order. Du schaltest den echten Handel je Konto mit einem getippten Satz ein, und jeder Neustart schaltet ihn wieder aus.
- Jede Order von Hand hat eine Vorschau, und nur deine Bestätigung sendet sie, genau einmal.
- Schlüssel liegen im Schlüsselbund des Systems oder in der Umgebung des Servers. Sie werden nie protokolliert und nie an die Oberfläche geschickt. Ein Schlüssel, der auszahlen darf, wird für echte Orders von Hand abgelehnt, sofern die Börse das mitteilt.
- App und Engine können nichts auszahlen, einzahlen oder überweisen.
- Mit echtem Geld wird gekauft und verkauft, ohne Hebel. Leerverkäufe von Aktien sind aus, bis du sie erlaubst. Polymarket wird nur gelesen.

Die vollständige Liste steht in [SAFETY.md](../../SAFETY.md). Sicherheitslücken bitte über [SECURITY.md](../../SECURITY.md) melden.

## Wie es gebaut ist

<img src="../img/architecture.svg" alt="Chartaurus: oben die Oberfläche, darunter die Rust-Engine, Labor und Recorder, unten die Märkte" width="100%">

Eine Rust-Engine handelt, darüber sitzen eine Desktop-App und eine Web-Oberfläche, und ein Forschungslabor in Python entscheidet, was die Engine handeln darf. Vor jeder Order steht der Risikomanager mit Not-Aus, Verlustgrenzen und Obergrenzen; ist etwas unklar, lehnt er ab. Ein Buch aus dem Labor kommt nur zusammen mit seinen Belegen zu einem Autopiloten.

## Für Entwickler

Bauen, Server, Labor, Prüfungen und Ordnerstruktur stehen in der [englischen README](../../README.md#for-developers).

## Lizenz

[MIT](../../LICENSE). Für die Marktdaten gelten die Bedingungen der jeweiligen Quelle. Wenn dir Chartaurus nützt, kannst du es über [GitHub Sponsors](https://github.com/sponsors/SenseiIssei), [mit PayPal](https://paypal.me/DevMercySF) oder [auf Ko-fi](https://ko-fi.com/senseiissei) unterstützen.
