# Pythia: neue Strategie-Ideen, Runde 2 (Stand 01.12.2026)

Rein lesend erstellt, als Fortsetzung von `2026-12-01-new-edge-ideas.md` (Runde 1 samt Nachtrag). Abgeglichen mit der Studientabelle in `research/lab/README.md` und den Ergebnissen unter `results/`. Ziel: 5 bis 8 neue Ideen, die bei 50 bis 100 EUR in eigenen Wallets laufen können, vollautomatisch.

**Ergebnis vorweg:** Fünf Ideen überstehen die Filter. Eine sechste und weitere Kandidaten sind am Ende unter "Geprüft und verworfen" mit Grund aufgeführt. Mehr als fünf wären nur mit Ideen gegangen, die der Lab schon getestet hat oder die die Kostenregel brechen.

## Harte Filter (für jede Idee geprüft)

1. Nicht schon getestet, aufgezeichnet oder verworfen (anderer Mechanismus oder anderer Handelsplatz und Kostenweg mit Begründung ist erlaubt).
2. Kosten je Order höchstens 0,1 % all-in bei 10 USD, höchstens etwa 10 Orders im Monat für das ganze Buch oder eine klare Begründung.
3. Keine Daten oder Zugänge gegen Nutzungsbedingungen, kein VPN, nichts für Wohnsitz DE Gesperrtes, keine KYC- oder Steuerumgehung.
4. Daten für einen historischen oder Vorwärtstest frei und erlaubt.

## Was ich heute selbst nachgemessen habe (öffentliche HL-Info-API, 01.12.2026, etwa 10:50 UTC)

Die Info-API (`https://api.hyperliquid.xyz/info`) ist öffentlich und dokumentiert, der Lab nutzt sie schon (`lab.collect.hyperliquid`, `lab.collect.hip3`).
- `perpDexs`: 10 Builder-Dexes (`xyz`, `flx`, `vntl`, `hyna`, `km`, `abcd`, `cash`, `para`, `mkts`, `io`), 179 aktive HIP-3-Märkte. Fast alle mit `growthMode: enabled` und `deployerFeeScale` 1,0.
- Auf `xyz` gibt es gehebelte ETFs als Perps: `SOXL`, `SOXS`, `TQQQ`, `KORU` (dazu `MUU`, auf `io` auch `NVDL`). Beste Geld/Brief-Spanne: SOXL 0,5 bps, SOXS 1,5 bps, KORU 3,1 bps, TQQQ 7,9 bps, XYZ100 0,4 bps. Funding der letzten 30 Tage aufs Jahr gerechnet: SOXL +11,6 % (Shorts erhalten), SOXS -19,9 % (Shorts zahlen; nur 8 Tage Historie, Markt seit 24.11.2026), TQQQ +25,4 %, KORU +8,8 %.
- 24 Basiswerte werden auf zwei Dexes zugleich gehandelt (z. B. NVDA, GOOGL, SKHX, MU auf `xyz` und `io`; AVGO, CRWD, NET auf `xyz` und `para`). Das aktuelle Stunden-Funding aufs Jahr gerechnet weicht teils stark ab: SKHX `xyz` 5,5 % gegen `io` 88 %, NVDA 5,5 % gegen 28 %, CRWD 71 % gegen 22 %. Das sind Momentaufnahmen, keine Mittelwerte. `fundingHistory` liefert für HIP-3-Märkte die ganze Historie seit Listing (z. B. `xyz:NVDA` ab Nov. 2025, `io:*` erst ab Nov. 2026).
- `outcomeMeta`: 323 Outcome-Kontrakte (HIP-4). Kanonisch und täglich wiederkehrend: Binaries "über Zielpreis um 06:00 UTC" für BTC, ETH, SOL und HYPE. Der BTC-Kontrakt für den 02.12. stand bei 0,776 Geld / 0,791 Brief, also etwa 1,9 % Spanne. Dazu viele Sport- und Ereignismärkte anderer Deployer (für uns tabu, siehe unten). Kerzen für Outcomes liefert `candleSnapshot` nicht, abgerechnete Ergebnisse liefert `settledOutcome`.
- Spot-Stablecoin-Paare auf HL: u. a. `USDT0/USDC`, `FEUSD/USDC`.

## Kostenrahmen bei 10 USD

- HL Perps Basisstufe: 1,5 bps Maker, 4,5 bps Taker. HIP-3 im Growth Mode: "cuts all-in fees by at least 90%", Taker etwa 0,45 bis 0,9 bps ([HL Fees](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees)).
- HL Spot: 4 bps Maker, 7 bps Taker; Stable-Paare (zwei Quote-Assets) "80% lower", also etwa 0,8 und 1,4 bps (gleiche Quelle).
- Outcome-Märkte: Gebühr nur beim Schließen oder bei der Abrechnung, nicht beim Eröffnen; Maker ohne Rebate; Satz laut API-Doku `userSpotCrossRate` bzw. `userSpotAddRate` auf `px * sz` ([Chainstack HIP-4](https://docs.chainstack.com/docs/hyperliquid-hip4-outcome-markets-trading)).
- Keine Fixgebühr je Order. Alle fünf Ideen bleiben je Order unter 0,1 %, solange die Spanne des Marktes unter etwa 10 bps liegt. Das ist bei jeder Idee als Bedingung in den Test geschrieben.

## Rangliste nach Erwartungswert für diesen Eigentümer

### 1. Zerfall gehebelter ETFs abschöpfen: SOXL und SOXS gleichzeitig short auf HIP-3

**Mechanismus:** Ein 3x-ETF stellt jeden Tag neu auf das Dreifache ein. Über mehrere Tage verliert er dadurch gegenüber dem Dreifachen des Index einen Betrag, der mit der realisierten Varianz wächst (Volatilitätsabschlag, für Hebel beta etwa beta(beta-1)/2 mal Varianz, plus Kostenquote und Finanzierung). Das gilt für den Bull- und den Bear-ETF. Wer beide gleich gewichtet short hält, ist gegen die Richtung grob neutral und verdient den Zerfall beider. Die Prämie wird dafür bezahlt, die Gegenseite des täglichen Rebalancings zu sein, also Volatilität zu verkaufen.

**Unterschied zu bisher:** Der Lab hat keinen Test auf gehebelte ETFs (`grep` auf SOXL, TQQQ, "leveraged etf" in README und Ergebnissen: nur Symbollisten in `daytrade_dt1`). `btc_vrp` (Optionen auf BTC verkaufen) ist ein anderer Markt und ein anderer Weg (Optionsprämie, nicht Rebalancing-Zerfall). Neu ist vor allem der Kostenweg: An der Börse scheitert die Idee für Privatleute an Leihgebühren und Shortverfügbarkeit, auf HIP-3 kostet der Short nur Gebühren unter 1 bp plus Funding.

**Belege:** Die Formel steht in der Literatur seit Avellaneda und Zhang (SIAM J. Financial Math. 2010, [Volltext](https://epubs.siam.org/doi/pdf/10.1137/090760805), von hier nicht lesbar). Geöffnet und gelesen habe ich die aktuelle Herleitung in [arXiv 2506.19200](https://arxiv.org/html/2506.19200v1), Gleichung 2.10 und Remark 2.1: "volatility, jumps and expenses act as a drag on the LETF". Eigene Messung heute: SOXL und SOXS liegen beide auf `xyz` mit Spannen von 0,5 und 1,5 bps.
**Gegenbeleg, ernst zu nehmen:** Das Funding ist genau der Ort, an dem der Markt den Zerfall einpreisen kann. In den ersten 8 Tagen hat ein Short auf SOXS 19,9 % im Jahr gezahlt und auf SOXL 11,6 % erhalten. Netto kostete das Paar also etwa 4 % im Jahr. Ob der Zerfall (bei Halbleitern mit etwa 40 bis 50 % Volatilität grob 15 bis 30 % im Jahr auf jedes Bein) das übertrifft, ist die eigentliche Frage.

**Daten (frei, erlaubt):** Tageskurse SOXL und SOXS über Alpacas Marktdaten (der Lab hat einen Schlüssel, Nutzung für eigene Analyse erlaubt), Ausweichquelle der bestehende Yahoo-Pfad aus `overnight`. Funding und Spannen auf HIP-3: `fundingHistory` und die laufende C3-Aufzeichnung (`free/hip3/ctx.parquet`).

**Kosten bei 10 USD:** Je Order etwa 0,45 bis 0,9 bps Gebühr plus halbe Spanne 0,25 bis 0,8 bps, also unter 2 bps. Monatliches Zurückstellen auf gleiche Gewichte: 2 Orders im Monat, mit Band (nur wenn ein Bein mehr als 25 % vom Ziel abweicht) eher 1. Dazu das Funding als laufende Kosten.

**Test (historisch, dann Vorwärts), Bestehensregel vorab:**
- Historisch: Short SOXL und Short SOXS je 25 USD auf ein Kapital von 100 USD (1x pro Bein), Rückstellung monatlich auf gleiche Dollarbeträge, Kosten 2 bps je Order. Funding in drei Stufen abgezogen: 0 %, 5 % und 10 % netto im Jahr auf die Summe beider Beine. In-Sample 2016 bis 2020, Validierung 2021 bis heute.
- **Bestanden, wenn** in der Validierung bei 5 % Funding die Rendite auf das Kapital über 8 % im Jahr liegt, der Sharpe über 0,8, der größte Rückgang unter 25 %, mindestens 4 von 6 Jahren positiv sind und es bei 10 % Funding noch über 0 bleibt. Zweiter, vorab gezählter Versuch: TQQQ short gegen 3x XYZ100 long (gleiches Kapital, gleiche Regeln). Beide Versuche ins R5-Register.
- Vorwärts (nur wenn historisch bestanden): 60 Tage Papier mit echten HIP-3-Marks und echtem Funding aus C3. **Weiter, wenn** das tatsächlich gezahlte Netto-Funding unter der Hälfte des historisch gemessenen Zerfalls bleibt und die Abweichung Perp-Mark zu ETF-Schlusskurs im 95. Perzentil unter 1 % liegt.

**Hauptrisiko:** Ein starker Trend in eine Richtung. Steigen Halbleiter in einem Monat um 30 %, verliert der SOXL-Short fast 90 % seines Einsatzes, der SOXS-Short gewinnt höchstens etwa 60 %. Das monatliche Zurückstellen begrenzt das nur teilweise. Dazu kommen das Orakel des Deployers (trade.xyz) außerhalb der US-Handelszeiten und die Möglichkeit, dass das Funding den Zerfall vollständig auffrisst.

### 2. Gleicher Basiswert, zwei HIP-3-Dexes: Funding-Abstand mit Kleinstgröße einsammeln

**Mechanismus:** Mehrere Deployer listen denselben Basiswert (heute 24 Paare). Jeder Markt hat sein eigenes Funding und ein OI-Limit. Auf kleinen Dexes treiben wenige Händler das Funding hoch, große Arbitrageure kommen wegen der OI-Grenzen und der geringen Tiefe nicht hinein. Ein Kleinstkonto kann den teuren Markt shorten und den billigen kaufen, beide Beine auf demselben Handelsplatz mit Gebühren unter 1 bp. Die Prämie ist Funding für das Bereitstellen von Gegenseite in einem kapazitätsbegrenzten Markt. Genau hier hat ein Konto mit 10-USD-Orders einen Vorteil, den Fonds nicht nutzen können.

**Unterschied zu bisher:** T11 (`hl_funding_t11`) war HL-Hauptdex gegen Binance, zwei Handelsplätze, mit Transfers und angenommenen halben Spannen von 8 % im Jahr. `funding_carry` und `carry` waren Querschnitt bzw. Spot gegen Perp auf Binance/Kraken. Hier liegen beide Beine auf HL, gleicher Basiswert, verschiedene Builder-Dexes, und die Kapazitätsgrenze ist der Grund für die Rendite. C3 zeichnet diese Daten auf, beurteilt aber nur Haltekosten von Index und Gold, nicht den Abstand zwischen Dexes.

**Belege:** Nur eigene Messung (siehe oben, Momentaufnahme: SKHX 5,5 % gegen 88 %, NVDA 5,5 % gegen 28 %, GOOGL 17 % gegen 36 %). Spannen auf beiden Seiten von SKHX unter 1 bp. Analog zeigt T11, dass ein Funding-Abstand real sein kann und sich schließt, sobald Kapital kommt. Papiere zu HIP-3 gibt es nicht. Die Belege sind damit dünn, das Signal aber direkt messbar.

**Daten (frei, erlaubt):** `fundingHistory` je HIP-3-Markt (Seiten zu 500 Einträgen, ganze Historie), `candleSnapshot` für Marks, laufend die C3-Tabelle mit Funding, Premium, Orakel, Mark, Impact-Preisen und OI je Stunde.

**Kosten bei 10 USD:** 4 Orders je Trade (2 rein, 2 raus), je etwa 1 bis 3 bps inklusive halber Spanne. Höchstens 2 Trades gleichzeitig, also etwa 8 Orders im Monat.

**Test, Bestehensregel vorab:**
- Historisch (soweit die Daten reichen, für `xyz` gegen `para` und `flx` länger als für `io`): Einstieg, wenn der 7-Tage-Mittelwert des Funding-Abstands über 30 % im Jahr liegt, beide Spannen unter 5 bps, OI des kleineren Marktes über 100.000 USD. Short auf dem teuren, Long auf dem billigen Markt, je 10 USD. Ausstieg, wenn der Abstand im 24-Stunden-Mittel unter 5 % fällt oder nach 14 Tagen. Kosten aus den tatsächlichen Gebühren plus halber Spanne aus C3, Marks beider Märkte stündlich, so dass ein Auseinanderlaufen der Orakel als Verlust zählt.
- Vorwärts mit C3: 60 Tage ab heute, gleiche Regel auf Papier.
- **Bestanden, wenn** historisch und vorwärts zusammen mindestens 20 Trades vorliegen, der mittlere Nettoertrag je Trade nach Kosten und Mark-Abweichung über 30 bps liegt, die t-Statistik über 2 ist, beide Hälften positiv sind und kein Trade mehr als 3 % des eingesetzten Betrags verliert.

**Hauptrisiko:** Die beiden Märkte haben verschiedene Orakel und Deployer. Läuft ein Orakel weg (Wochenende, Handelsstopp, Kapitalmaßnahme beim Basiswert), sind die Beine nicht mehr abgesichert. HIP-3-Positionen werden je Dex getrennt besichert, eine Seite kann also liquidiert werden, während die andere im Gewinn steht. Ein Deployer kann einen Markt abschalten.

### 3. Ruhende Kaufaufträge auf Stablecoins unter dem Peg ("Versicherung gegen Depeg-Panik")

**Mechanismus:** Bei Panik um einen soliden Stablecoin (USDC im März 2023 nach SVB, USDe am 10.10.2025 auf einer Börse, FDUSD im April 2025) fällt der Kurs kurz deutlich unter 1, weil Verkäufer sofort raus wollen und Arbitrageure mit Rücknahme erst Stunden bis Tage später liefern. Ein Kauf zu 0,97 oder 0,95, der wieder auf 1 zurückläuft, ist eine Prämie für das Stellen von Liquidität in der Panik. Kleine Order werden in dünnen Büchern zuerst gefüllt.

**Unterschied zu S1 und F1 (Stink Bids auf BTC, ETH, SOL):** Anderer Basiswert und anderes Risiko. Bei S1 wird auf eine Rückkehr nach einer Liquidationskaskade gesetzt, hier auf die Rückkehr zum Rücknahmewert 1. Der Ausfall ist binär (UST 2022 kam nie zurück), deshalb ist der Test anders aufgebaut. Kein Lab-Ergebnis zu Depegs (nur ein Satz in `smallaccount_s2` zu Aufschlägen bei xStocks).

**Belege:** Lyons und Viswanath-Natraj messen für Tether eine Halbwertszeit der Abweichungen von etwa 3 Tagen ([NBER w27136](https://www.nber.org/system/files/working_papers/w27136/w27136.pdf), Angabe aus der Suchzusammenfassung, nicht im Volltext geprüft). Geöffnet: Mohanty und Krishnamachari ([arXiv 2601.18991](https://arxiv.org/html/2601.18991v1)) untersuchen USDC März 2023 (Erholung binnen etwa einem halben Tag), USDT Mai 2022 (unter 3 Stunden) und eine Binance-Verwerfung von USDT im Juli 2023 (empirische Halbwertszeit 30,7 Stunden). Die Gegenbeispiele sind ebenso klar: UST/USTC im Mai 2022 auf fast 0.

**Daten (frei, erlaubt):** Binance 1-Minuten-Kerzen über data.binance.vision (von hier geprüft, HTTP 200): `USDCUSDT` 2023-03, `TUSDUSDT`, `BUSDUSDT`, `USDPUSDT`, `USTUSDT` 2022-05, `USTCUSDT`, `FDUSDUSDT` 2025-04, `USDEUSDT` 2025-10. Für den Vorwärtstest HL-Spot (`USDT0/USDC`, `FEUSD/USDC`) aus der Info-API.

**Kosten bei 10 USD:** Stable-Paar auf HL: Maker etwa 0,8 bps, Taker etwa 1,4 bps. Orders ruhen, Füllungen gibt es wenige im Jahr. Zum Stellen und Nachziehen der Order reichen etwa 2 bis 4 Aktionen im Monat. Die eigentlichen Kosten sind das gebundene Kapital: 20 bis 30 USD liegen ungenutzt als Sicherheit für die Gebote, statt im HLP 11 % im Jahr (H1) zu verdienen.

**Test (historisch), Bestehensregel vorab:**
- Auf jedem Stablecoin-Paar oben ab Beginn der Daten: Gebote bei 0,985, 0,97 und 0,95, je 10 USD. Gefüllt nur, wenn das Minutentief mindestens 0,1 % unter dem Gebot liegt. Ausstieg mit einer Verkaufsorder bei 0,997 oder nach 30 Tagen zum Schlusskurs, was zuerst kommt. Kosten 2 bps je Seite. UST/USTC wird mitgerechnet, ohne Stop.
- **Bestanden, wenn** es mindestens 8 Füllungen aus mindestens 5 verschiedenen Ereignissen gibt, die Summe aller Ergebnisse inklusive UST positiv ist, sie auch ohne das beste Einzelereignis positiv bleibt und der Ertrag auf das gebundene Kapital (30 USD je Coin über die ganze Zeit) im Jahr über 5 % liegt. Sonst ist es schlechter als das Parken im HLP.
- Danach Vorwärts auf HL nur auf Papier, live erst nach Jakobs Ja, und nur für Stablecoins mit Rücknahme durch einen regulierten Emittenten (USDC, USDT0) oder klarer Besicherung.

**Hauptrisiko:** Ein echter Ausfall (Emittent pleite, Brücke gehackt, bei USDT0 die LayerZero-Brücke). Dann ist der Einsatz weg. Deshalb höchstens 10 USD je Stufe, und das Ergebnis ist eine Versicherungsprämie mit seltenen großen Verlusten. Zweites Risiko: Auf HL selbst gibt es in einer Panik eventuell gar keine Füllung, weil die Bücher anders aussehen als bei Binance.

### 4. Earnings-Prämie über HIP-3-Einzelaktien statt über den Broker

**Mechanismus:** Aktien steigen im Mittel in den Tagen vor und um ihre Quartalszahlen stärker als sonst (Prämie für Ankündigungsrisiko, Frazzini und Lamont 2007, Barber u. a. 2013). Der Termin ist vorab bekannt, also ein Ereignis mit festem Kalender.

**Unterschied zu `earnings_premium`:** Der Lab hat die Prämie gefunden ("there before costs"), aber an den Kosten gescheitert. Wörtlich aus `results/earnings_premium.md`: "What would change this: a cost below about 2 bps a side on both legs". Auf HIP-3 kostet eine Seite heute etwa 0,45 bis 0,9 bps Gebühr plus 0,2 bis 3 bps halbe Spanne. Das ist genau der Kostenweg, der damals fehlte. Neu ist also der Handelsplatz, nicht der Mechanismus.

**Belege:** Der Lab-Test selbst: vor Kosten alle 6 Varianten positiv, IR 0,24 bis 0,79, etwa 6 % im Jahr über dem Gleichgewicht ab 2016 (`results/earnings_premium.md`). Die Originalpapiere habe ich nicht geöffnet, ich verweise auf die Zitate im Lab-Ergebnis.
**Gegenbelege:** HIP-3 listet vor allem große, bekannte Werte (etwa 40 US-Einzelaktien auf `xyz`), die Prämie ist bei Großwerten schwächer. Longs zahlen Funding, meist mindestens etwa 5,5 % im Jahr, bei beliebten Namen mehr (GOOGL heute 17 %). Für 6 Tage Haltedauer sind das etwa 9 bis 30 bps.

**Daten (frei, erlaubt):** Die erwarteten Termine baut der Lab schon aus 8-K Item 2.02 von SEC EDGAR (öffentlich, mit User-Agent erlaubt), Kurse wie in `earnings_premium`. Funding und Spannen je Name aus C3.

**Kosten bei 10 USD:** Je Order unter 4 bps all-in, wenn nur Namen mit Spanne unter 5 bps gehandelt werden. Höchstens 2 Ereignisse im Monat, mit Absicherung über einen Short auf `xyz:SP500` 4 Orders je Ereignis, also etwa 8 im Monat. In der Berichtssaison gibt es mehr Kandidaten als Plätze, dann gewinnt der Name mit der kleinsten Spanne.

**Test, Bestehensregel vorab:**
- Historisch: den bestehenden Code von `earnings_premium` mit der Variante "5 Sitzungen vor, 1 nach" (die einzige, die vorab gewählt wird) nur auf die Namen laufen lassen, die heute auf `xyz` gelistet sind (Survivor-Fehler wird ausgewiesen), Kosten 2 bps je Seite plus Funding von 8 % im Jahr auf das Long-Bein, Absicherung mit SPY zu 1 bp je Seite. Höchstens 2 Ereignisse gleichzeitig.
- **Bestanden, wenn** ab 2016 im Mittel netto mehr als 20 bps je Ereignis bleiben, die t-Statistik über 2 liegt, beide Hälften (2016 bis 2020, 2021 bis heute) positiv sind und es bei doppelten Kosten über 0 bleibt.
- Vorwärts (nur danach): eine Berichtssaison auf Papier mit echten HIP-3-Marks. **Weiter, wenn** die gemessene Spanne der gehandelten Namen im Median unter 3 bps liegt und der Perp-Mark zum Ereignis höchstens 0,5 % vom Aktienkurs nach Eröffnung abweicht.

**Hauptrisiko:** Zahlen kommen meist nach Börsenschluss. Dann bestimmt das Orakel des Deployers außerhalb der Handelszeit, zu welchem Preis abgerechnet und liquidiert wird. Ein Sprung von 10 bis 20 % bei einem Einzelnamen trifft eine 10-USD-Position voll. Die Prämie ist klein, ein paar schlechte Ereignisse fressen ein Jahr.

### 5. Tägliche BTC-Binaries auf HL (HIP-4) als Maker gegen die Longshot-Verzerrung

**Mechanismus:** HL hat seit Mai 2026 Outcome-Märkte. Kanonisch gibt es jeden Tag Binaries für BTC, ETH, SOL und HYPE, die um 06:00 UTC gegen den HL-Mark abgerechnet werden ([HIP-4 Doku](https://hyperliquid.gitbook.io/hyperliquid-docs/hyperliquid-improvement-proposals-hips/hip-4-outcome-markets), [Chainstack](https://docs.chainstack.com/docs/hyperliquid-hip4-outcome-markets-trading)). In Prognosemärkten zahlen Käufer billiger Außenseiter-Kontrakte systematisch zu viel, und Maker verdienen mehr als Taker. Wer mit einem guten Volatilitätsmodell (der Lab hat `vol_1h` mit 11,8 % besserem QLIKE) Kurse stellt, die nur bei klarer Fehlbewertung gefüllt werden, verkauft eine überteuerte Versicherung.

**Unterschied zu bisher:** `polymarket` (Y4) war Papier auf Polymarket, das für DE gesperrt ist. `btc_vrp` war Optionsverkauf auf 30 Tage über Deribit-Daten. Hier geht es um einen anderen Handelsplatz (HL selbst, kein zusätzliches Konto), einen anderen Horizont (1 Tag) und um Maker-Kurse statt Taker. HIP-4 ist in keiner Lab-Studie.

**Belege:** Bürgi, Deng und Whelan, "Makers and Takers: The Economics of the Kalshi Prediction Market" (über 300.000 Kontrakte): Longshot-Verzerrung, billige Kontrakte gewinnen seltener als zum Ausgleich nötig, teure bringen kleine positive Renditen, Maker schneiden besser ab als Taker ([RePEc, CEPR DP 20631](https://ideas.repec.org/p/cpr/ceprdp/20631.html)). Das ist Kalshi mit vielen Ereignisarten, nicht HL und nicht nur Kursmärkte. Für HL selbst gibt es keine Studie. Eigene Messung heute: Spanne beim BTC-Kontrakt etwa 1,5 Cent, für Taker also viel zu teuer, für Maker die Gelegenheit.

**Daten (frei, erlaubt):** Nur vorwärts: `outcomeMeta`, `l2Book` und `recentTrades` je Kontrakt, `settledOutcome` nach der Abrechnung. Eine freie Historie der Kurse gibt es nicht (Kerzen leer; das HL-S3-Archiv kostet Abrufgebühren).

**Kosten bei 10 USD:** Eröffnung als Maker gebührenfrei, Gebühr erst bei Abrechnung bzw. Schließen, Spot-Satz auf `px * sz` (unter 7 bps des eingesetzten Betrags). Nur Maker-Orders, keine Taker, sonst bricht die Spanne die Kostenregel. Höchstens 10 Füllungen im Monat (eine ruhende Order je Tag auf einem der vier Coins, Füllung nur bei Fehlbewertung).

**Test (nur vorwärts, Papier), Bestehensregel vorab:**
- Ab Start alle 15 Minuten Buch und Trades der vier täglichen Binaries aufzeichnen, dazu die Abrechnung. Modellwahrscheinlichkeit aus HL-Mark, Zielpreis, Restzeit und der Volatilitätsprognose des Lab (lognormal, kein Drift).
- Papierregel: Eine Maker-Order auf der Seite, auf der das Buch mindestens 5 Prozentpunkte von der Modellwahrscheinlichkeit abweicht, zum Modellwert minus 3 Punkte. Gefüllt nur, wenn ein aufgezeichneter Trade durch den Preis läuft. Halten bis zur Abrechnung.
- Zusätzlich Kalibrierung: Treffer je Preisband (0 bis 0,15, 0,15 bis 0,85, 0,85 bis 1) gegen den Mittelkurs 6 Stunden vor Abrechnung.
- **Bestanden nach 90 Tagen, wenn** mindestens 40 Papierfüllungen vorliegen, der mittlere Nettoertrag je Füllung über 2 Cent je Kontrakt liegt, die t-Statistik über 2 ist und das Ergebnis in beiden Hälften positiv ist. Sonst Ende.

**Hauptrisiko:** Adverse Selektion: Gefüllt wird man, wenn jemand mit schnellerer Information (Kurs bewegt sich gerade) den Kontrakt nimmt. Dazu Recht: Binäre Optionen dürfen in der EU Privatkunden nicht vermarktet werden. Wie bei den Perps richtet sich das an Anbieter, nicht an Nutzer, aber das ist **nicht geprüft** und vor jedem Echtgeld zu klären. Sport- und Ereignismärkte auf HIP-4 sind Glücksspiel ohne deutsche Erlaubnis und bleiben ausgeschlossen.

## Geprüft und verworfen (nicht testen)

- **Optionsverfall bei Deribit (Umkehr um 08:00 UTC):** Es gibt ein frisches Papier (Weiss u. a., Finance Research Letters 2026, Rückgang vor und Umkehr nach dem Verfall bei hohem Open Interest, [Zusammenfassung](https://www.securities.io/bitcoin-options-expiration-spot-price-reversals/)), aber ohne Größe in bps, und `market_structure_i1` hat die Fenster "expiry 24h before/after" am Monatsverfall schon geprüft und verworfen. Zu nah an I1, Effekt vermutlich kleiner als 9 bps Round Trip.
- **USDC auf HyperCore verleihen (natives Lending seit 18.09.2026):** Etwa 3 bis 5 % im Jahr, Basiszins 5 % unter 80 % Auslastung, 10 % behält das Protokoll ([HL Portfolio Margin](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/portfolio-margin), [CryptoSlate](https://cryptoslate.com/hyperliquid-opens-native-lending-as-hype-hits-new-ath-above-90/)). Der Zins auf freies USDC setzt Portfolio Margin voraus, und das verlangt mehr als 10.000 USD Kontowert oder 5 Mio. USD Volumen. Für 50 bis 100 EUR nicht erreichbar, und unter dem HLP aus H1.
- **HYPE staken:** Etwa 2,37 % im Jahr bei 400 Mio. gestakten HYPE, 7 Tage Auszahlungssperre ([HL Staking](https://hyperliquid.gitbook.io/hyperliquid-docs/hypercore/staking)). Ungesichert ist es eine HYPE-Wette, gesichert mit einem Perp-Short ist es Idee 9 aus Runde 1 plus 2 %. Kein eigener Test.
- **Overnight-Drift über HIP-3-Index-Perps:** Fällt gegen die Ordergrenze (etwa 40 Orders im Monat) und `overnight` (X7 A) zeigt, dass die doppelte Spanne jede Nacht den Großteil frisst. Auch bei 0,4 bps Spanne bleibt das Funding für 17 Stunden je Nacht.
- **BVIV-Perp (BTC-Volatilitätsindex auf `mkts`) short:** Ein Perp auf den Spot-Index hat keinen Rollertrag wie VIX-Futures, die Volatilitätsprämie war in `btc_vrp` 2026 bei etwa 0.
- **Kraken-Futures mit festem Verfall gegen Spot (Cash-and-Carry):** Das Spot-Bein kostet bei Kraken für ein neues Konto 25 bis 40 bps und mehr (`kraken_fee_s1`), über der Kostenregel.
- **Neue Ideen auf Kalshi oder Polymarket:** Für DE gesperrt bzw. nur Papier.

## Empfohlene Reihenfolge

1. Idee 1 historisch (ein Tag Arbeit, Daten liegen frei vor). Funding-Stufen ehrlich abziehen.
2. Idee 2: `fundingHistory` aller 24 Doppelpaare einmal ziehen und die Regel darauf anwenden, parallel läuft C3 schon. Kaum Mehraufwand.
3. Idee 3 historisch auf Binance-1m (ein halber Tag).
4. Idee 4 nur, wenn 1 oder 2 eine HIP-3-Ausführung ohnehin nötig machen, denn sie teilt deren Orakel- und Funding-Risiko.
5. Idee 5 als reine Aufzeichnung starten (passiv, keine Order), Urteil nach 90 Tagen, Rechtsfrage vorher klären.

Jeder Versuch kommt vor dem ersten Rechnen in R5s Register. Bei 50 bis 100 EUR ist auch ein bestandener Test in Euro wenig wert (10 % im Jahr sind 5 bis 10 EUR). Der Nutzen liegt darin, eine Regel zu finden, die mit dem Kapital wachsen kann, ohne an Kapazität zu scheitern. Die Ideen 2, 3 und 5 werden mit mehr Kapital eher schlechter, die Idee 1 skaliert am besten.

## Quellen, die ich geöffnet habe

- HL Fees: https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees
- HL Staking: https://hyperliquid.gitbook.io/hyperliquid-docs/hypercore/staking
- HL Portfolio Margin: https://hyperliquid.gitbook.io/hyperliquid-docs/trading/portfolio-margin
- HIP-4 Outcome Markets: https://hyperliquid.gitbook.io/hyperliquid-docs/hyperliquid-improvement-proposals-hips/hip-4-outcome-markets
- Chainstack, HIP-4 via API: https://docs.chainstack.com/docs/hyperliquid-hip4-outcome-markets-trading
- Coin Metrics, State of the Network 368 (HIP-4, USDC auf HL): https://coinmetrics.substack.com/p/state-of-the-network-issue-368
- CryptoSlate zum nativen Lending: https://cryptoslate.com/hyperliquid-opens-native-lending-as-hype-hits-new-ath-above-90/
- Bürgi/Deng/Whelan, Kalshi: https://ideas.repec.org/p/cpr/ceprdp/20631.html
- Mohanty/Krishnamachari, Depeg-Erholung: https://arxiv.org/html/2601.18991v1
- LETF-Herleitung: https://arxiv.org/html/2506.19200v1
- Deribit-Verfall (Zusammenfassung des FRL-Papiers): https://www.securities.io/bitcoin-options-expiration-spot-price-reversals/
- HL Info-API (eigene Abfragen): https://api.hyperliquid.xyz/info (`perpDexs`, `metaAndAssetCtxs`, `fundingHistory`, `l2Book`, `candleSnapshot`, `outcomeMeta`, `settledOutcome`, `spotMetaAndAssetCtxs`)
- Binance-Daten (Verfügbarkeit geprüft): https://data.binance.vision/data/spot/monthly/klines/
- Nicht im Volltext gelesen, nur zitiert: Avellaneda/Zhang SIAM 2010, Lyons/Viswanath-Natraj NBER w27136.
