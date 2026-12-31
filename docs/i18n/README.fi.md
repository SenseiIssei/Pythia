<!-- Written by scripts/readme.ts from docs/readme/fi.json. Change it there. -->
<div>

# Chartaurus

**Käy kauppaa omilla tileilläsi yhdestä sovelluksesta. Ja näe ennen vahvistamista, mitä se voi sinulle maksaa.**

Chartaurus yhdistää pörssiisi tai välittäjääsi: Kraken, Binance, Coinbase, OKX, Bybit ja Bitvavo kryptovaluutoille, Alpaca Yhdysvaltain osakkeille. Ennen jokaista toimeksiantoa näet hinnan, kulun ja mahdollisen tappion.

Ilmainen ja avointa lähdekoodia. Ei tilausmaksua eikä mainoksia. Se toimii omalla tietokoneellasi, ja rahasi ja avaimesi pysyvät sinulla.

**[Lataa](https://github.com/SenseiIssei/Chartaurus/releases/latest)** · [Uutta](../../CHANGELOG.md)

<sub>[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Português (Portugal)](README.pt-PT.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Tiếng Việt](README.vi.md) · [Bahasa Indonesia](README.id.md) · [Bahasa Melayu](README.ms.md) · [Filipino](README.fil.md) · [ไทย](README.th.md) · [हिन्दी](README.hi.md) · [বাংলা](README.bn.md) · [मराठी](README.mr.md) · [தமிழ்](README.ta.md) · [తెలుగు](README.te.md) · [اردو](README.ur.md) · [العربية](README.ar.md) · [فارسی](README.fa.md) · [עברית](README.he.md) · [Svenska](README.sv.md) · [Norsk bokmål](README.nb.md) · [Dansk](README.da.md) · **Suomi** · [Eesti](README.et.md) · [Latviešu](README.lv.md) · [Lietuvių](README.lt.md) · [Čeština](README.cs.md) · [Slovenčina](README.sk.md) · [Slovenščina](README.sl.md) · [Magyar](README.hu.md) · [Română](README.ro.md) · [Български](README.bg.md) · [Hrvatski](README.hr.md) · [Srpski (latinica)](README.sr-Latn.md) · [Српски (ћирилица)](README.sr-Cyrl.md) · [Ελληνικά](README.el.md) · [Català](README.ca.md)</sub>

<img src="../img/hero.png" alt="Chartaurus, ilmainen kaupankäyntisovellus omille tileillesi" width="100%">

> Kaupankäynnissä voit menettää kaiken, mitä siihen laitat. Yhdenkään täällä olevan strategian ei tiedetä tuottavan rahaa, eikä Chartaurus anna neuvoja. Lue [SAFETY.md](../../SAFETY.md) ennen kuin kytket oikean kaupankäynnin päälle.

## Mitä sillä voi tehdä

**Osta ja myy**<br>
Markkina-, raja- ja stop-toimeksiannot, joissa on stop-loss ja enintään kolme tavoitetta, suoraan kaavion vieressä. Stopit ovat pörssissä ja toimivat myös, kun Chartaurus on suljettu. Useat tavoitteet toimivat vain, kun se on käynnissä.

**Lue markkinaa**<br>
Kolikoiden, osakkeiden, valuuttojen ja kullan kaaviot, piirtotyökalut, omat kaavasi, kaaviokuviot, tarjouskirja, markkinakartta, skanneri, uutiset ja kalenteri.

**Kirjoita omat sääntösi**<br>
Indikaattorit ja strategiat pienellä skriptikielellä, joka lukee myös monia Pine-skriptejä. Testaa niitä menneillä hinnoilla, todellisilla kuluilla.

**Harjoittele ensin**<br>
Käy kauppaa menneillä päivillä kynttilä kerrallaan tai reaaliaikaisilla hinnoilla harjoitusrahalla. Siinä ei voi menettää mitään.

**Saa ilmoitus**<br>
Hintahälytykset sovelluksessa tai Telegramissa, Discordissa ja Slackissa.

**Suunnittele ja katso taaksepäin**<br>
Paljonko ostaa hyväksymäsi tappion mukaan, kaupankäyntipäiväkirja, kaikki tilit yhdessä salkussa ja tiedostot veroilmoitusta varten.

**Kysy tekoälyltä molemmat puolet**<br>
Yksi tekoäly etsii syitä ostaa, yksi syitä sitä vastaan, yksi riskejä. Se toimii omalla avaimellasi tai omalla tietokoneellasi olevalla mallilla. Sovellus pitää lukua siitä, kuinka usein ne olivat oikeassa, eikä yksikään niistä voi lähettää toimeksiantoa.

**Automatisoi, jos haluat**<br>
Autopilotit aloittavat harjoitusrahalla. Oikeaan rahaan tarvitaan itse kirjoittamasi lause.

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="Osto reaaliaikaisen kaavion vieressä"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="Hinta, kulu ja tappio ennen kuin toimeksianto lähtee"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="Skanneri"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="Tilit, jotka voit yhdistää"></td>
  </tr>
</table>

<sub>Näiden kuvien toimeksiannot käyttävät harjoitusrahaa.</sub>

## Alkuun kolmella askeleella

1. Lataa sovellus Windowsille, macOS:lle tai Linuxille ja avaa se.
2. Yhdistä pörssisi tai välittäjäsi, tai aloita harjoitusrahalla.
3. Valitse markkina, syötä summa, katso esikatselu ja vahvista.

Sovellusta ei ole vielä allekirjoitettu, joten Windows ja macOS näyttävät varoituksen. Valitse Windowsissa ”Lisätietoja” ja sitten ”Suorita silti”. Napsauta macOS:ssä sovellusta hiiren oikealla painikkeella ja valitse ”Avaa”.

## Näin rahasi pysyvät turvassa

- Tuore asennus ei lähetä yhtään oikeaa toimeksiantoa. Kytket oikean kaupankäynnin päälle itse, ja jokainen uudelleenkäynnistys kytkee sen taas pois.
- Yksikään käsin tehty toimeksianto ei lähde ilman esikatselua ja vahvistustasi.
- Avaimesi pysyvät tietokoneesi avainnipussa. Sovellus ei voi nostaa rahaa.
- Määräät, paljonko enintään käytät toimeksiantoa ja päivää kohti. Joka sivulla oleva Stop-painike pysäyttää uudet ostot heti.

## Mitä tutkimuksemme sanoo

Testasimme tuhansia ideoita menneillä hinnoilla, kulut mukaan lukien. Yhdenkään ei ole osoitettu tuottavan rahaa luotettavasti, ja sanomme sen avoimesti. Testit ja jokainen epäonnistuminen löytyvät kohdasta [docs/RESEARCH.md](../RESEARCH.md).

## Kielet

Sovellus puhuu 48 kieltä. Valitset omasi ensimmäisellä käynnistyksellä tai asetuksissa. Löysitkö virheen käännöksestä? [Kerro minulle GitHubissa.](https://github.com/SenseiIssei/Chartaurus/issues/new)

## Lisää

[Kaikki työkalut](../DAYTRADING.md) · [Mikä toimii missäkin pörssissä](../CONNECT.md) · [Turvallisuus](../../SAFETY.md) · [Tutkimus](../RESEARCH.md) · [Käännä itse](../BUILDING.md) · [MIT-lisenssi](../../LICENSE) · [GitHub Sponsors](https://github.com/sponsors/SenseiIssei) · [PayPal](https://paypal.me/DevMercySF) · [Ko-fi](https://ko-fi.com/senseiissei)

</div>
