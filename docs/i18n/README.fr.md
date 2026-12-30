# Chartaurus

[English](../../README.md) · [Deutsch](README.de.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · Français · [Português](README.pt-BR.md)

<img src="../img/hero.png" alt="Chartaurus, une app de trading gratuite pour vos propres comptes" width="100%">

Tradez sur vos propres comptes depuis une seule app : cryptos chez Kraken, Binance, Coinbase, OKX, Bybit et Bitvavo, actions et ETF américains chez Alpaca. Chartaurus affiche le prix, les frais et la perte possible avant chaque ordre, et apporte les outils qui coûtent d'habitude un abonnement mensuel. L'app est gratuite et open source, elle tourne sur votre propre ordinateur, et votre argent et vos clés restent chez vous.

**Le trading peut vous coûter tout ce que vous y mettez, et aucune stratégie présente ici n'est connue pour gagner de l'argent.** Chartaurus ne donne aucun conseil. Lisez [SAFETY.md](../../SAFETY.md) avant d'activer le trading réel.

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="Acheter à côté du graphique en direct"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="Prix, frais, perte au stop et chaque vérification avant l'envoi d'un ordre"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="Le scanner"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="Les comptes que vous pouvez connecter"></td>
  </tr>
</table>

Les ordres sur ces images utilisent de l'argent d'entraînement.

## Démarrer en trois étapes

1. Téléchargez l'app pour votre système depuis la [dernière version](https://github.com/SenseiIssei/Chartaurus/releases/latest) et ouvrez-la.
2. Connectez votre plateforme ou votre courtier. L'app vous guide et vérifie ce que votre clé a le droit de faire. Pas encore de compte, ou pas encore prêt ? Commencez avec l'argent d'entraînement ou le compte démo d'une plateforme.
3. Choisissez un marché, saisissez un montant, regardez l'aperçu et confirmez. Pour des ordres réels, activez d'abord le trading réel, une fois après chaque démarrage.

| Plateforme | Fichier |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS (Apple silicon et Intel) | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` ou `.rpm` |
| Ligne de commande | `chartaurus-cli-<version>-<platform>` : `chartaurus` et le moteur sans fenêtre `pythia-server`, voir [cli/README.md](../../cli/README.md) |

Les versions ne sont pas encore signées. Windows demande une fois (Informations complémentaires, puis Exécuter quand même) ; sur macOS, faites un clic droit sur l'application et choisissez Ouvrir la première fois.

## Ce que vous pouvez faire

- **Acheter et vendre.** Ordres au marché, à cours limité et stop en dollars ou en euros, avec stop-loss et objectif, sur une seule page avec le graphique, le carnet d'ordres et vos positions. Un clic sur un prix du carnet remplit un ordre à cours limité. Les stops sont déposés sur la plateforme : ils agissent donc aussi quand Chartaurus est fermé.
- **Garder le contrôle.** Vous fixez le maximum dépensé par ordre et par jour. Le bouton Stop présent sur chaque page arrête aussitôt les nouveaux achats, et vous pouvez toujours vendre.
- **Lire le marché.** Bougies en direct de 1 minute à 1 jour pour les cryptos, les perpétuels et, avec votre propre clé Alpaca gratuite, les actions et ETF américains. Outils de dessin, indicateurs et vues du graphique enregistrées sous un nom, lignes issues de vos propres formules, figures chartistes avec leur propre bilan, carnet d'ordres, carte du marché, scanner, actualités et calendrier économique.
- **Être prévenu.** Alertes de prix dans l'app ou dans votre chat Telegram, Discord ou Slack, et avec votre propre serveur même quand tous vos appareils sont éteints. La page Ideas liste chaque heure ce qui sort du lot, dit ce qui parle contre, et que ses règles ont perdu de l'argent dans notre test.
- **Préparer et faire le bilan.** Combien acheter pour la perte que vous acceptez, un journal de trading qui distingue le talent de la chance, tous les comptes dans un seul portefeuille et des fichiers pour votre déclaration d'impôts.
- **S'entraîner d'abord.** Tradez des journées passées bougie par bougie, ou les prix en direct avec de l'argent d'entraînement.
- **Automatiser, si vous voulez.** Les autopilotes utilisent de l'argent d'entraînement jusqu'à ce que vous en décidiez autrement, chacun avec son montant et sa règle de perte. Les plans automatiques achètent à intervalles réguliers, maintiennent une répartition ou font suivre un stop dans votre compte ; vous confirmez chaque démarrage en tapant une phrase. Les bots de grille et de paliers ne font que s'entraîner.
- **Amener votre IA.** Connectez les outils d'une plateforme (MCP), laissez votre programme d'IA lire Chartaurus ou interrogez l'assistant de Chartaurus. Aucun ne peut envoyer un ordre : ils préparent, vous confirmez.

[docs/DAYTRADING.md](../DAYTRADING.md) compare chaque outil à ce que les services payants en demandent. [docs/CONNECT.md](../CONNECT.md) indique ce qui fonctionne sur chaque plateforme (les deux en anglais).

## Ce que la recherche a trouvé jusqu'ici

<img src="../img/forward.png" alt="Rendement des autopilotes papier depuis le 15 octobre 2026 face au BTC" width="100%">

Les autopilotes papier tournent depuis le 15 octobre 2026. Le Bitcoin a perdu 44 % pendant cette période. L'autopilote principal est presque stable à +0,3 %, car ses règles l'ont gardé en liquidités la plupart du temps. Deux expériences qui misent à la fois sur la hausse de certaines cryptos et la baisse d'autres gagnent 28 % et 21 % depuis le 21 octobre. Deux mois, c'est bien trop court pour parler de talent, et toutes deux ont échoué à notre test le plus strict.

<img src="../img/research_funnel.png" alt="Essais comptés au fil du temps et verdict de chaque étude" width="100%">

Le laboratoire a documenté 258 études à ce jour. 128 ont échoué et 2 ont été arrêtées avant d'être lancées. 16 ont réussi le test qu'elles s'étaient fixé mais ne sont pas encore confirmées, 25 sont encore jugées sur papier, et les 87 autres sont des mesures et des outils.

<img src="../img/scoreboard.png" alt="Sharpe hors échantillon des stratégies testées face au BTC et à la barre de bruit" width="100%">

Pourquoi tant de rigueur ? Avec des milliers d'idées, certaines paraîtront brillantes par pure chance. La ligne pointillée montre ce qu'atteindrait la meilleure de 7 661 stratégies aléatoires : un Sharpe d'environ 3,33 (rendement par unité de risque). Nos meilleurs portefeuilles se situent à peu près entre 1 et 1,3, la détention de Bitcoin à 0,74. Les lignes fines montrent de combien deux portefeuilles bougent selon le moment d'exécution et quand leur modèle est réentraîné sur des données pratiquement identiques ; l'un saute entre 1,3 et 1,9. Un tel chiffre ne prouve rien, et c'est pourquoi ils restent en argent fictif.

<img src="../img/by_year.png" alt="Sharpe par année de cinq portefeuilles encore actifs" width="100%">

Chaque étude est écrite avant son premier lancement et testée, coûts compris, sur des données qu'elle n'a pas vues. Tous les verdicts sont dans [`research/lab/README.md`](../../research/lab/README.md), et [`scripts/readme_charts.py`](../../scripts/readme_charts.py) dessine ces graphiques et cite la source de chaque chiffre.

## Sécurité

- Une installation neuve n'envoie aucun ordre réel. Vous activez le trading réel compte par compte en tapant une phrase, et chaque redémarrage le désactive.
- Chaque ordre manuel a un aperçu, et seule votre confirmation l'envoie, une seule fois.
- Les clés sont dans le trousseau du système ou dans l'environnement du serveur. Elles ne sont jamais journalisées ni envoyées à l'interface. Une clé autorisée à retirer des fonds est refusée pour les ordres réels manuels, quand la plateforme l'indique.
- L'app et le moteur n'ont aucune fonction de retrait, de dépôt ou de transfert.
- Avec de l'argent réel, on achète et on vend, sans effet de levier. La vente à découvert d'actions est désactivée jusqu'à ce que vous l'autorisiez. Polymarket est en lecture seule.

La liste complète est dans [SAFETY.md](../../SAFETY.md). Les problèmes de sécurité passent par [SECURITY.md](../../SECURITY.md).

## Comment c'est construit

<img src="../img/architecture.svg" alt="Chartaurus : l'interface en haut, le moteur Rust, le laboratoire et l'enregistreur, les marchés en bas" width="100%">

Un moteur en Rust passe les ordres, une application de bureau et une interface web sont posées dessus, et un laboratoire en Python décide de ce que le moteur peut négocier. Le gestionnaire de risques se tient devant chaque ordre, avec un arrêt d'urgence, des limites de perte et des plafonds d'exposition ; si quelque chose n'est pas clair, il refuse. Un portefeuille du laboratoire n'arrive dans un autopilote qu'avec ses preuves.

## Pour les développeurs

Compilation, serveur, laboratoire, vérifications et structure des dossiers sont dans le [README anglais](../../README.md#for-developers).

## Licence

[MIT](../../LICENSE). Les données de marché sont soumises aux conditions de chaque source. Si Chartaurus vous est utile, vous pouvez le soutenir sur [GitHub Sponsors](https://github.com/sponsors/SenseiIssei), [avec PayPal](https://paypal.me/DevMercySF) ou [sur Ko-fi](https://ko-fi.com/senseiissei).
