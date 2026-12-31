<!-- Written by scripts/readme.ts from docs/readme/sv.json. Change it there. -->
<div>

# Chartaurus

**Handla med dina egna konton i en app. Och se vad det kan kosta dig innan du bekräftar.**

Chartaurus kopplar upp sig mot din börs eller mäklare: Kraken, Binance, Coinbase, OKX, Bybit och Bitvavo för kryptomynt, Alpaca för amerikanska aktier. Före varje order ser du priset, avgiften och den möjliga förlusten.

Gratis och öppen källkod. Ingen prenumeration och ingen reklam. Det körs på din egen dator, och dina pengar och nycklar stannar hos dig.

**[Ladda ner](https://github.com/SenseiIssei/Chartaurus/releases/latest)** · [Nyheter](../../CHANGELOG.md)

<sub>[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Português (Portugal)](README.pt-PT.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Tiếng Việt](README.vi.md) · [Bahasa Indonesia](README.id.md) · [Bahasa Melayu](README.ms.md) · [Filipino](README.fil.md) · [ไทย](README.th.md) · [हिन्दी](README.hi.md) · [বাংলা](README.bn.md) · [मराठी](README.mr.md) · [தமிழ்](README.ta.md) · [తెలుగు](README.te.md) · [اردو](README.ur.md) · [العربية](README.ar.md) · [فارسی](README.fa.md) · [עברית](README.he.md) · **Svenska** · [Norsk bokmål](README.nb.md) · [Dansk](README.da.md) · [Suomi](README.fi.md) · [Eesti](README.et.md) · [Latviešu](README.lv.md) · [Lietuvių](README.lt.md) · [Čeština](README.cs.md) · [Slovenčina](README.sk.md) · [Slovenščina](README.sl.md) · [Magyar](README.hu.md) · [Română](README.ro.md) · [Български](README.bg.md) · [Hrvatski](README.hr.md) · [Srpski (latinica)](README.sr-Latn.md) · [Српски (ћирилица)](README.sr-Cyrl.md) · [Ελληνικά](README.el.md) · [Català](README.ca.md)</sub>

<img src="../img/hero.png" alt="Chartaurus, en gratis tradingapp för dina egna konton" width="100%">

> Handel kan kosta dig allt du sätter in. Ingen strategi här är känd för att tjäna pengar, och Chartaurus ger inga råd. Läs [SAFETY.md](../../SAFETY.md) innan du slår på riktig handel.

## Vad du kan göra med det

**Köpa och sälja**<br>
Marknads-, limit- och stoporder med stop-loss och upp till tre mål, precis bredvid diagrammet. Stoppar ligger hos börsen och fungerar även när Chartaurus är stängt. Flera mål fungerar bara medan det körs.

**Läsa marknaden**<br>
Diagram över mynt, aktier, valutor och guld, ritverktyg, egna formler, diagrammönster, orderbok, marknadskarta, skanner, nyheter och kalender.

**Skriv dina egna regler**<br>
Indikatorer och strategier i ett litet skriptspråk som också läser många Pine-skript. Testa dem på tidigare priser, med riktiga kostnader.

**Öva först**<br>
Handla gamla dagar ljus för ljus, eller aktuella priser med övningspengar. Där kan inget gå förlorat.

**Få besked**<br>
Prislarm i appen, eller i Telegram, Discord och Slack.

**Planera och se tillbaka**<br>
Hur mycket du ska köpa för den förlust du accepterar, en handelsdagbok, alla konton i en portfölj och filer till deklarationen.

**Fråga en AI om båda sidor**<br>
En AI letar efter skäl att köpa, en efter skäl emot, en efter riskerna. Det körs med din egen nyckel eller med en modell på din dator. Appen håller räkningen på hur ofta de hade rätt, och ingen av dem kan skicka en order.

**Automatisera, om du vill**<br>
Autopiloter startar med övningspengar. För riktiga pengar måste du själv skriva en fras.

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="Ett köp bredvid diagrammet i realtid"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="Pris, avgift och förlust innan en order går iväg"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="Skannern"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="Kontona du kan koppla"></td>
  </tr>
</table>

<sub>Ordrarna på de här bilderna använder övningspengar.</sub>

## Kom igång i tre steg

1. Ladda ner appen för Windows, macOS eller Linux och öppna den.
2. Koppla din börs eller mäklare, eller börja med övningspengar.
3. Välj en marknad, ange ett belopp, titta på förhandsvisningen och bekräfta.

Appen är inte signerad än, så Windows och macOS visar en varning. I Windows väljer du ”Mer information” och sedan ”Kör ändå”. I macOS högerklickar du på appen och väljer ”Öppna”.

## Så hålls dina pengar säkra

- En ny installation skickar ingen riktig order. Du slår själv på riktig handel, och varje omstart stänger av den igen.
- Ingen order för hand går iväg utan en förhandsvisning och din bekräftelse.
- Dina nycklar stannar i datorns nyckelring. Appen kan inte ta ut pengar.
- Du bestämmer hur mycket du högst lägger per order och per dag. Stop-knappen på varje sida stoppar nya köp direkt.

## Vad vår forskning säger

Vi har testat tusentals idéer på gamla priser, med kostnader. Ingen av dem har visat sig tjäna pengar på ett pålitligt sätt, och det säger vi öppet. Testerna och alla misslyckanden finns i [docs/RESEARCH.md](../RESEARCH.md).

## Språk

Appen talar 48 språk. Du väljer ditt vid första starten eller under Inställningar. Har du hittat ett fel i en översättning? [Berätta för mig på GitHub.](https://github.com/SenseiIssei/Chartaurus/issues/new)

## Mer

[Alla verktyg](../DAYTRADING.md) · [Vad som fungerar på vilken börs](../CONNECT.md) · [Säkerhet](../../SAFETY.md) · [Forskning](../RESEARCH.md) · [Bygg det själv](../BUILDING.md) · [MIT-licens](../../LICENSE) · [GitHub Sponsors](https://github.com/sponsors/SenseiIssei) · [PayPal](https://paypal.me/DevMercySF) · [Ko-fi](https://ko-fi.com/senseiissei)

</div>
