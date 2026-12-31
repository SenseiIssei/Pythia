<!-- Written by scripts/readme.ts from docs/readme/et.json. Change it there. -->
<div>

# Chartaurus

**Kauple oma kontodega ühest rakendusest. Ja näe enne kinnitamist, mida see võib sulle maksma minna.**

Chartaurus ühendub sinu börsi või maakleriga: Kraken, Binance, Coinbase, OKX, Bybit ja Bitvavo krüptorahade jaoks, Alpaca USA aktsiate jaoks. Enne iga orderit näed hinda, tasu ja võimalikku kahju.

Tasuta ja avatud lähtekoodiga. Ei tellimust ega reklaame. See töötab sinu enda arvutis ning sinu raha ja võtmed jäävad sinu kätte.

**[Laadi alla](https://github.com/SenseiIssei/Chartaurus/releases/latest)** · [Mis on uut](../../CHANGELOG.md)

<sub>[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Português (Portugal)](README.pt-PT.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Tiếng Việt](README.vi.md) · [Bahasa Indonesia](README.id.md) · [Bahasa Melayu](README.ms.md) · [Filipino](README.fil.md) · [ไทย](README.th.md) · [हिन्दी](README.hi.md) · [বাংলা](README.bn.md) · [मराठी](README.mr.md) · [தமிழ்](README.ta.md) · [తెలుగు](README.te.md) · [اردو](README.ur.md) · [العربية](README.ar.md) · [فارسی](README.fa.md) · [עברית](README.he.md) · [Svenska](README.sv.md) · [Norsk bokmål](README.nb.md) · [Dansk](README.da.md) · [Suomi](README.fi.md) · **Eesti** · [Latviešu](README.lv.md) · [Lietuvių](README.lt.md) · [Čeština](README.cs.md) · [Slovenčina](README.sk.md) · [Slovenščina](README.sl.md) · [Magyar](README.hu.md) · [Română](README.ro.md) · [Български](README.bg.md) · [Hrvatski](README.hr.md) · [Srpski (latinica)](README.sr-Latn.md) · [Српски (ћирилица)](README.sr-Cyrl.md) · [Ελληνικά](README.el.md) · [Català](README.ca.md)</sub>

<img src="../img/hero.png" alt="Chartaurus, tasuta kauplemisrakendus sinu enda kontodele" width="100%">

> Kauplemisel võid kaotada kõik, mis sa sisse paned. Ühegi siinse strateegia kohta pole teada, et see teeniks raha, ja Chartaurus ei anna nõu. Loe [SAFETY.md](../../SAFETY.md) enne, kui lülitad päris kauplemise sisse.

## Mida sellega teha saab

**Osta ja müü**<br>
Turu-, limiit- ja stop-orderid koos stop-lossi ja kuni kolme sihiga, otse graafiku kõrval. Stopid on börsil ja töötavad ka siis, kui Chartaurus on suletud. Mitu sihti töötavad ainult siis, kui see töötab.

**Loe turgu**<br>
Müntide, aktsiate, valuutade ja kulla graafikud, joonistamise tööriistad, sinu enda valemid, graafikumustrid, orderiraamat, turukaart, skanner, uudised ja kalender.

**Kirjuta oma reeglid**<br>
Indikaatorid ja strateegiad väikeses skriptikeeles, mis loeb ka paljusid Pine'i skripte. Testi neid varasematel hindadel, päris kuludega.

**Harjuta enne**<br>
Kauple möödunud päevi küünal küünla haaval või reaalajas hindadega harjutusraha eest. Seal ei saa midagi kaotada.

**Saa teada**<br>
Hinnateated rakenduses või Telegramis, Discordis ja Slackis.

**Planeeri ja vaata tagasi**<br>
Kui palju osta vastavalt kahjule, millega lepid, kauplemispäevik, kõik kontod ühes portfellis ja failid tuludeklaratsiooni jaoks.

**Küsi AI-lt mõlemat poolt**<br>
Üks AI otsib põhjusi osta, teine põhjusi selle vastu, kolmas riske. See töötab sinu enda võtmega või sinu arvutis oleva mudeliga. Rakendus peab arvet, kui sageli neil õigus oli, ja ükski neist ei saa korraldust saata.

**Automatiseeri, kui tahad**<br>
Autopiloodid alustavad harjutusrahaga. Päris raha jaoks pead ise ühe fraasi trükkima.

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="Ostmine reaalajas graafiku kõrval"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="Hind, tasu ja kahju enne orderi teele minekut"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="Skanner"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="Kontod, mida saad ühendada"></td>
  </tr>
</table>

<sub>Nende piltide orderid kasutavad harjutusraha.</sub>

## Alusta kolme sammuga

1. Laadi alla rakendus Windowsile, macOS-ile või Linuxile ja ava see.
2. Ühenda oma börs või maakler või alusta harjutusrahaga.
3. Vali turg, sisesta summa, vaata eelvaadet ja kinnita.

Rakendus pole veel allkirjastatud, seetõttu näitavad Windows ja macOS hoiatust. Windowsis vali „Lisateave“ ja siis „Käivita siiski“. macOS-is paremklõpsa rakendusel ja vali „Open“.

## Kuidas su raha on kaitstud

- Värske paigaldus ei saada ühtegi päris orderit. Päris kauplemise lülitad sisse ise ja iga taaskäivitus lülitab selle jälle välja.
- Ükski käsitsi tehtud order ei lähe teele ilma eelvaate ja sinu kinnituseta.
- Sinu võtmed jäävad sinu arvuti võtmehoidjasse. Rakendus ei saa raha välja võtta.
- Sina määrad, kui palju kõige rohkem kulutad orderi ja päeva kohta. Igal lehel olev nupp Stop peatab uued ostud kohe.

## Mida meie uurimistöö ütleb

Katsetasime tuhandeid ideid möödunud hindadel, koos kuludega. Ühegi puhul pole tõestatud, et see teeniks usaldusväärselt raha, ja me ütleme seda ausalt. Katsed ja kõik läbikukkumised on kirjas siin: [docs/RESEARCH.md](../RESEARCH.md).

## Keeled

Rakendus räägib 48 keeles. Oma keele valid esimesel käivitamisel või seadetes. Kas leidsid tõlkes vea? [Anna mulle GitHubis teada.](https://github.com/SenseiIssei/Chartaurus/issues/new)

## Veel

[Kõik tööriistad](../DAYTRADING.md) · [Mis millisel börsil töötab](../CONNECT.md) · [Turvalisus](../../SAFETY.md) · [Uurimistöö](../RESEARCH.md) · [Ehita ise](../BUILDING.md) · [MIT litsents](../../LICENSE) · [GitHub Sponsors](https://github.com/sponsors/SenseiIssei) · [PayPal](https://paypal.me/DevMercySF) · [Ko-fi](https://ko-fi.com/senseiissei)

</div>
