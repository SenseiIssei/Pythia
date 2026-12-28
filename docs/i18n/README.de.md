# Chartaurus

[English](../../README.md) · Deutsch · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md)

<img src="../img/hero.png" alt="Chartaurus, ein Trading-Cockpit, das mit Übungsgeld anfängt und jeden Versuch zählt" width="100%">

Probiere Handelsideen an echten Märkten aus, ohne einen Cent zu riskieren. Chartaurus gibt dir ein Übungskonto, Autopiloten, die damit für dich handeln, und ein offenes Forschungslabor, das zeigt, welche Ideen gehalten haben und welche nicht. Es ist kostenlos, läuft auf deinem eigenen Rechner und braucht kein Benutzerkonto.

**Von keiner Strategie hier ist bekannt, dass sie Geld verdient.** Die meisten Ideen, die wir getestet haben, sind gescheitert, und du kannst jede einzelne nachlesen. Lies [SAFETY.md](../../SAFETY.md), bevor du ein echtes Konto verbindest.

<table>
  <tr>
    <td width="50%"><img src="../img/app-home.png" alt="Startseite"></td>
    <td width="50%"><img src="../img/app-autopilot.png" alt="Ein Autopilot mit Übungsgeld"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-research.png" alt="Jedes Papierbuch und jede Studie mit Urteil"></td>
    <td width="50%"><img src="../img/app-realmoney.png" alt="Die Seite, die sagt, ob echtes Geld handelt"></td>
  </tr>
</table>

Startseite und Autopilot zeigen Beispieldaten. Die Forschungsseite zeigt unsere eigenen Papierbücher am 22. Dezember 2026.

## In drei Schritten starten

1. Lade die App für dein System aus dem [neuesten Release](https://github.com/SenseiIssei/Chartaurus/releases/latest) und öffne sie.
2. Mach die kurze Tour, wähle dann einen Betrag Übungsgeld und wie vorsichtig der Autopilot sein soll.
3. Sieh zu, wie er zu echten Preisen handelt, direkt neben dem, was einfaches Halten von Bitcoin gebracht hätte.

| Plattform | Datei |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS (Apple Silicon und Intel) | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` oder `.rpm` |
| Kommandozeile | `chartaurus-cli-<version>-<platform>`: `pythia` und die Engine ohne Fenster `pythia-server`, siehe [cli/README.md](../../cli/README.md) |

Die Builds sind noch nicht signiert. Windows fragt einmal nach (Weitere Informationen, dann Trotzdem ausführen); unter macOS die App beim ersten Mal mit Rechtsklick und Öffnen starten.

## Was du damit machen kannst

- **Autopiloten laufen lassen.** Jeder handelt seinen eigenen Betrag, bis du ihn stoppst oder seine Verlustregel greift. Lass mehrere nebeneinander laufen und vergleiche sie.
- **Sehen, was klappt und was nicht.** Die Forschungsseite listet jede Studie mit einem Urteil in einfachen Worten, Fehlschläge genauso offen wie Erfolge. Verbunden mit einem Server, auf dem das Labor läuft, zeigt sie auch, wie die Papierbücher gerade stehen.
- **Die Märkte verfolgen.** Krypto, US-Aktien und ETFs, mit Vorhersagen, die später an der Wirklichkeit geprüft werden.
- **Bescheid bekommen, wenn etwas passiert.** Meldungen gehen an Telegram oder einen beliebigen Webhook, auf Deutsch oder Englisch.
- **Wissen, wann es ernst ist.** Eine Seite sagt, ob echtes Geld handelt, wie viel es höchstens verlieren kann und wie du es stoppst. Alles beginnt mit Übungsgeld, und nur du kannst das ändern.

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

- Eine frische Installation handelt nichts Echtes. Autopiloten starten auf Papier oder auf dem Demokonto einer Börse.
- Echter Handel braucht deine eigenen Schlüssel und je Handelsplatz eine eingetippte Bestätigung. Nichts schaltet sich selbst scharf.
- Schlüssel liegen im Schlüsselbund des Systems oder in der Umgebung des Servers. Sie werden nie protokolliert und nie an die Oberfläche geschickt.
- App und Engine können nichts auszahlen, einzahlen oder überweisen. Gib API-Schlüsseln nur das Recht zu handeln.
- Mit echtem Geld wird Krypto am Spotmarkt nur gekauft, und Leerverkäufe von Aktien sind aus, bis du sie erlaubst. Das Übungskonto kann Shorts simulieren. Polymarket wird nur gelesen.

Die vollständige Liste steht in [SAFETY.md](../../SAFETY.md). Sicherheitslücken bitte über [SECURITY.md](../../SECURITY.md) melden.

## Wie es gebaut ist

<img src="../img/architecture.svg" alt="Chartaurus: oben die Oberfläche, darunter die Rust-Engine, Labor und Recorder, unten die Märkte" width="100%">

Eine Rust-Engine handelt, darüber sitzen eine Desktop-App und eine Web-Oberfläche, und ein Forschungslabor in Python entscheidet, was die Engine handeln darf. Vor jeder Order steht der Risikomanager mit Not-Aus, Verlustgrenzen und Obergrenzen; ist etwas unklar, lehnt er ab. Ein Buch aus dem Labor kommt nur zusammen mit seinen Belegen zu einem Autopiloten.

## Für Entwickler

Bauen, Server, Labor, Prüfungen und Ordnerstruktur stehen in der [englischen README](../../README.md#for-developers).

## Lizenz

[MIT](../../LICENSE). Für die Marktdaten gelten die Bedingungen der jeweiligen Quelle. Wenn dir Chartaurus nützt, kannst du es [auf Ko-fi unterstützen](https://ko-fi.com/senseiissei).
