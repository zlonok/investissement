# Cahier des charges — Backtest COT sur futures financiers

Les règles générales et méthodologiques du projet sont dans `CLAUDE.md` : elles s'appliquent
à tout ce qui suit. Ce cahier des charges étend `docs/SPEC.md` (matières premières) aux futures
financiers.

## Objectif
Appliquer la même démarche (téléchargement, indicateurs, alignement, backtest, rapport) aux
indices actions US, au dollar, aux taux et à deux devises, avec le rapport COT adapté aux
futures financiers.

## 0. Réutilisation du code existant
- Si le pipeline de `docs/SPEC.md` existe déjà, **le rendre paramétrable** (type de rapport,
  groupes de participants, liste de marchés) au lieu de dupliquer le code.
- Les marchés et groupes sont décrits dans un fichier de configuration (ex. `config/markets.yaml`).

## 1. Données COT
- Rapport **Traders in Financial Futures (TFF), futures only**, depuis 2010. Vérifier dans la doc
  ou le code source de `cot_reports` le nom exact du type de rapport et des colonnes.
- Marchés (identifier chacun par son code CFTC et vérifier le libellé exact) :

| Symbole | Marché | Remarque |
|---|---|---|
| ES | S&P 500 (CME) | E-mini, Micro et éventuellement une ligne « consolidée » existent : lister les lignes disponibles, choisir explicitement, consigner le choix dans `DECISIONS.md` |
| NQ | Nasdaq-100 (CME) | Même remarque que ES |
| DX | US Dollar Index (ICE Futures U.S.) | Open interest faible : signaler le niveau d'OI dans le rapport |
| ZN | Treasury Note 10 ans (CBOT) | |
| 6E | Euro FX (CME) | |
| 6J | Yen japonais (CME) | |

- Groupes à extraire pour chaque marché : **Leveraged Funds**, **Asset Manager/Institutional**,
  **Dealer/Intermediary** (long, short, et open interest total).

## 2. Position nette USD reconstruite
En plus du DX, construire une position nette spéculative en dollar à partir des futures de
devises du CME : **6E, 6J, 6B, 6S, 6C, 6A**.
- Pour chaque devise : position nette Leveraged Funds (et séparément Asset Managers) ×
  taille du contrat × cours en USD = exposition notionnelle en USD. **Vérifier les tailles de
  contrat dans les spécifications officielles du CME**, ne pas les supposer.
- Position nette USD = −(somme des expositions notionnelles en devises). Un signe positif veut
  dire long dollar.
- Comparer cette série au positionnement sur le DX (corrélation, divergences) et indiquer
  laquelle semble la plus exploitable.

## 3. Prix
- yfinance : `ES=F`, `NQ=F`, `DX-Y.NYB`, `ZN=F`, `6E=F`, `6J=F` (et les autres devises pour la
  section 2). Si un ticker ne renvoie pas de données fiables, le signaler et proposer une
  alternative (ex. `EURUSD=X`) au lieu de substituer sans le dire.
- Documenter les limites : séries continues avec des sauts au roll ; `DX-Y.NYB` est l'indice et
  non le future.

## 4. Indicateurs (sans look-ahead)
Mêmes indicateurs que la section 4 de `docs/SPEC.md`, pour Leveraged Funds et Asset Managers :
position nette, position nette en % de l'OI, indice COT 26/156 semaines, percentile
156/260 semaines, z-score 156 semaines.

En plus :
- **Variation sur 4 semaines** de la position nette des Asset Managers, exprimée en percentile
  glissant. Sur ES et NQ, les Asset Managers sont structurellement longs : leur niveau absolu
  compte moins que leurs variations.
- Pour la position USD reconstruite : percentile et z-score sur l'exposition notionnelle.

## 5. Biais connu : le basis trade
Une partie des shorts des Leveraged Funds sur les indices actions et surtout sur les Treasuries
correspond à des arbitrages comptant-futures, pas à des paris directionnels. Le COT ne permet pas
de l'isoler directement.
- Calculer la corrélation glissante entre la position nette Leveraged Funds et celle des
  Asset Managers : une forte symétrie (AM longs ≈ LF shorts) suggère un arbitrage.
- Signaler les périodes concernées dans le rapport et en tenir compte dans les conclusions,
  en particulier pour ZN.

## 6. Test
- Rendements futurs à **4, 8, 13 et 26 semaines**, plus le **drawdown maximal** sur chaque horizon.
- Signaux : indicateur **> 90 ou < 10**, et variante **80/20**, par groupe et par marché.
  Tester les deux sens sans présumer (lecture attendue : contrariante pour Leveraged Funds).
- Comparaison systématique avec la référence inconditionnelle ; mêmes statistiques et même
  correction du chevauchement que `docs/SPEC.md`.
- **Variante avec confirmation par le prix** : extrême COT + clôture hebdomadaire au-dessus d'une
  moyenne mobile 30 semaines qui monte (stade 2 de Weinstein), et l'inverse pour le baissier.
- **Robustesse** : sous-périodes 2010-2017 et 2018-aujourd'hui ; sensibilité aux seuils.

## 7. Hypothèses inter-marchés (pré-enregistrées)
Pour limiter le data mining, **seules les trois hypothèses suivantes** sont testées. Les écrire
dans `DECISIONS.md` avec les seuils choisis **avant** de lancer le calcul :
1. Un positionnement extrême des Leveraged Funds sur ZN précède-t-il des rendements anormaux du NQ ?
2. Une forte baisse sur 4 semaines de la position nette des Leveraged Funds sur 6J (débouclage du
   carry trade) précède-t-elle un drawdown du NQ supérieur à la normale ?
3. La position USD reconstruite et le positionnement sur le DX donnent-ils des signaux
   cohérents sur les rendements du DX ?

Toute autre relation repérée en cours de route est seulement mentionnée comme piste, jamais
présentée comme un résultat.

## 8. Livrables
Dans `output/financiers/` :
- `results.csv` : tous les résultats.
- `report.html` autonome (plotly) : par marché, prix + indicateurs avec les zones extrêmes,
  open interest, tableaux des rendements conditionnels vs référence ; une section pour la position
  USD reconstruite ; une section pour les trois hypothèses inter-marchés.
- `conclusions.md` en français : ce que les données montrent, ce qu'elles ne montrent pas, les
  limites (basis trade, faible OI du DX, rolls, taille d'échantillon, choix des seuils).

## Première étape attendue
Lire ce fichier, `docs/SPEC.md` et `CLAUDE.md`, inspecter le code existant s'il y en a, puis
proposer un plan (refactoring éventuel, étapes, choix méthodologiques, hypothèses) **sans écrire
de code**. Attendre validation.
