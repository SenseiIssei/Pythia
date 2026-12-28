# Chartaurus

[English](../../README.md) · [Deutsch](README.de.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · Français · [Português](README.pt-BR.md)

<img src="../img/hero.png" alt="Chartaurus, un cockpit de trading qui commence avec de l'argent fictif et compte chaque essai" width="100%">

Essayez des idées de trading sur de vrais marchés sans risquer un centime. Chartaurus vous donne un compte d'entraînement, des autopilotes qui l'utilisent pour vous et un laboratoire ouvert qui montre quelles idées ont tenu et lesquelles non. C'est gratuit, cela tourne sur votre ordinateur et aucune inscription n'est nécessaire.

**Aucune stratégie présente ici n'est connue pour gagner de l'argent.** La plupart des idées testées ont échoué, et vous pouvez toutes les lire. Lisez [SAFETY.md](../../SAFETY.md) avant de connecter un vrai compte.

<table>
  <tr>
    <td width="50%"><img src="../img/app-home.png" alt="Écran d'accueil"></td>
    <td width="50%"><img src="../img/app-autopilot.png" alt="Un autopilote avec de l'argent fictif"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-research.png" alt="Chaque portefeuille papier et chaque étude avec son verdict"></td>
    <td width="50%"><img src="../img/app-realmoney.png" alt="La page qui dit si de l'argent réel est engagé"></td>
  </tr>
</table>

Accueil et Autopilot montrent des données d'exemple. Research montre nos propres portefeuilles papier au 22 décembre 2026.

## Démarrer en trois étapes

1. Téléchargez l'application pour votre système depuis la [dernière version](https://github.com/SenseiIssei/Chartaurus/releases/latest) et ouvrez-la.
2. Suivez la courte visite, puis choisissez un montant fictif et le niveau de prudence de l'autopilote.
3. Regardez-le négocier aux vrais prix, à côté de ce qu'aurait donné la simple détention de Bitcoin.

| Plateforme | Fichier |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS (Apple silicon et Intel) | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` ou `.rpm` |
| Ligne de commande | `chartaurus-cli-<version>-<platform>` : `pythia` et le moteur sans fenêtre `pythia-server`, voir [cli/README.md](../../cli/README.md) |

Les versions ne sont pas encore signées. Windows demande une fois (Informations complémentaires, puis Exécuter quand même) ; sur macOS, faites un clic droit sur l'application et choisissez Ouvrir la première fois.

## Ce que vous pouvez faire

- **Lancer des autopilotes.** Chacun gère son propre montant jusqu'à ce que vous l'arrêtiez ou que sa règle de perte se déclenche. Faites-en tourner plusieurs et comparez-les.
- **Voir ce qui marche et ce qui ne marche pas.** La page Research liste chaque étude avec un verdict en mots simples, les échecs aussi clairement que les réussites. Reliée à un serveur qui fait tourner le laboratoire, elle montre aussi où en sont les portefeuilles papier.
- **Suivre les marchés.** Crypto, actions américaines et ETF, avec des prévisions vérifiées ensuite face à la réalité.
- **Être prévenu.** Les alertes arrivent sur Telegram ou sur n'importe quel webhook, en anglais ou en allemand.
- **Savoir quand c'est réel.** Une page dit si de l'argent réel est engagé, combien il peut perdre au maximum et comment l'arrêter. Tout commence avec de l'argent fictif, et vous seul pouvez changer cela.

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

- Une installation neuve ne négocie rien de réel. Les autopilotes démarrent sur papier ou sur le compte de démonstration d'une plateforme.
- Le trading réel exige vos propres clés et une confirmation tapée pour chaque plateforme. Rien ne s'active tout seul.
- Les clés sont dans le trousseau du système ou dans l'environnement du serveur. Elles ne sont jamais journalisées ni envoyées à l'interface.
- L'application et le moteur ne peuvent ni retirer, ni déposer, ni transférer. Donnez aux clés API le seul droit de négocier.
- Avec de l'argent réel, la crypto au comptant est seulement achetée, et la vente à découvert d'actions est désactivée tant que vous ne l'autorisez pas. Le compte d'entraînement peut simuler des positions courtes. Polymarket est en lecture seule.

La liste complète est dans [SAFETY.md](../../SAFETY.md). Les problèmes de sécurité passent par [SECURITY.md](../../SECURITY.md).

## Comment c'est construit

<img src="../img/architecture.svg" alt="Chartaurus : l'interface en haut, le moteur Rust, le laboratoire et l'enregistreur, les marchés en bas" width="100%">

Un moteur en Rust passe les ordres, une application de bureau et une interface web sont posées dessus, et un laboratoire en Python décide de ce que le moteur peut négocier. Le gestionnaire de risques se tient devant chaque ordre, avec un arrêt d'urgence, des limites de perte et des plafonds d'exposition ; si quelque chose n'est pas clair, il refuse. Un portefeuille du laboratoire n'arrive dans un autopilote qu'avec ses preuves.

## Pour les développeurs

Compilation, serveur, laboratoire, vérifications et structure des dossiers sont dans le [README anglais](../../README.md#for-developers).

## Licence

[MIT](../../LICENSE). Les données de marché sont soumises aux conditions de chaque source. Si Chartaurus vous est utile, vous pouvez [le soutenir sur Ko-fi](https://ko-fi.com/senseiissei).
