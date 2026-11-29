# Conclusions — backtest COT sur futures financiers (ES, NQ, DX, ZN, 6E, 6J)

Rapport CFTC Traders in Financial Futures (futures only), entrées de janvier 2010 à fin 2026 (≈ 880 semaines par marché ; 2006-2009 = chauffe des
indicateurs). Groupes testés : Leveraged Funds (LF) et Asset Managers (AM). ES et NQ : E-mini seul (la ligne « Consolidated » n'existe qu'à partir de
juin 2010). Détail des choix : `docs/DECISIONS.md`. Tableaux et graphiques : `output/financiers/report.html` ; résultats : `results.csv`,
`hypotheses.csv`, `usd_reconstruit.csv`.

## Ce que les données montrent
- **Les trois hypothèses inter-marchés pré-enregistrées ne sont pas confirmées.** Sur 28 tests (H1 : 8, H2 : 4, H3 : 16), un seul a p < 0,05
  (Newey-West), pour ≈ 1,4 attendu par hasard ; après correction Benjamini-Hochberg le q minimal est 0,40.
  - **H1** (LF sur ZN extrême → rendements du NQ) : écarts à la référence de ±0,1 à 0,7 point, sans régularité de signe ni d'horizon ; aucun test significatif.
  - **H2** (forte baisse sur 4 semaines des LF sur 6J → drawdown du NQ) : le drawdown moyen après signal est quasi identique à la référence
    (écarts de -0,0 à -1,0 point, à 4-26 semaines) ; 18 à 34 épisodes ; aucun test significatif. Le débouclage du carry trade vu par le COT
    ne précède pas, dans ces données, de drawdown anormal du NQ.
  - **H3** (USD reconstruit vs DX) : voir plus bas.
- **Famille générale (1147 tests : seuils 90/10 et 80/20, sans filtre, période complète)** : 105 ont p < 0,05 (≈ 57 attendus par hasard) ; **un seul
  passe la correction BH** (ES, AM, indice COT 156 sem. bas, 8 semaines ; voir « Piste » ci-dessous). Seuls 10 tests sont significatifs à la fois
  en Newey-West et en observations indépendantes.
- **Pas de stabilité dans le temps** : entre 2010-2017 et 2018+, le signe de l'écart vs référence est identique dans 52 % des cellules, corrélation des
  écarts de 0,05.
- **Position USD reconstruite vs DX : deux mesures différentes du positionnement dollar.** Corrélation des niveaux 0,38, des rangs percentiles
  156 sem. 0,34 ; 33 semaines sur 881 en extrêmes opposés (une série > 80, l'autre < 20). Les signaux 90/10 se recoupent très peu (côté haut : 3 semaines
  communes sur 104 et 114 ; côté bas : 13 sur 101 et 81) ; le signe de l'écart vs référence concorde dans 2 couples sur 8 (25 %). Aucune des deux
  séries n'a de pouvoir prédictif démontré sur les rendements du DX (DX : 1 test à p < 0,05 sur 16, q = 0,40 ; USD reconstruit : 0 sur 16).
  **On ne peut donc pas dire laquelle est la plus exploitable** ; le DX ayant un OI faible (médiane ≈ 49 000 contrats depuis 2010, minimum ≈ 19 000), la
  série reconstruite (six devises, OI bien plus élevé) est plus robuste en principe, mais cela n'est pas démontré par les chiffres.
- **Basis trade** : la corrélation glissante 52 sem. entre position nette LF et AM est ≤ -0,8 dans **54 % des semaines sur ZN** (médiane -0,82 ;
  par ex. 2010-2011, 2012-2013, 2014-2015), contre 0-2 % pour les autres marchés (ES : janvier-mars 2026 seulement). Les positions LF sur ZN sont donc
  très probablement en grande partie des arbitrages comptant-futures et non des paris directionnels.

## Ce que les données ne montrent pas
- **Pas de lecture contrariante systématique pour les Leveraged Funds**, et pas de pouvoir prédictif robuste du positionnement des AM ou de leur variation
  sur 4 semaines (18 cellules sur 192 à p < 0,05, ≈ 10 attendues, sans correction).
- **Pas de gain démontré avec la confirmation par le prix** : « stade 2 » 69 cellules à p < 0,05 sur 888 (≈ 44 attendues) mais 15 sur 886 avec les
  observations indépendantes ; « stade 4 » 107 sur 743 (≈ 37 attendues) mais 24 sur 739. La différence entre les deux tests traduit la fragilité de
  Newey-West avec peu d'épisodes.
- **Les résultats sur ZN ne sont pas interprétables comme du positionnement directionnel** (voir basis trade). Ceux du DX sont à lire avec prudence (OI faible).
- **Drawdown** : l'écart de drawdown vs référence est rapporté pour chaque cellule (colonnes `dd_*`) mais n'est pas intégré à la famille corrigée (hors H2).

## Piste (non pré-enregistrée — à ne pas lire comme un résultat)
- **ES, AM, indice COT 156 sem. < 10, 8 semaines** : rendement moyen +6,6 % contre +1,9 % pour la référence ; 10 épisodes sur 11 positifs (août 2011,
  2015-2016, mars 2020, 2022 : phases de repli violent du marché). Mais : 11 épisodes (9 observations indépendantes), p indépendant = 0,10 (la p-value
  Newey-West de 10⁻⁵ est irréaliste avec si peu de grappes), un drawdown moyen de -3 à -10 % avant le rebond, et c'est le meilleur résultat parmi 1147
  tests non indépendants. À reprendre sur des données hors échantillon si l'on veut aller plus loin.

## Limites
- **Taille d'échantillon** : ≈ 16 ans, 33 épisodes médians par cellule, 20 observations indépendantes en médiane, 119 cellules avec moins de 15 épisodes.
- **Comparaisons multiples** : 31 104 cellules calculées ; la correction BH porte sur 1147 tests (principale) puis 28 (hypothèses) ; les tests sont fortement corrélés.
- **Basis trade** : non isolable via le COT ; critère de corrélation (≤ -0,8, fixé a priori) indicatif, non utilisé comme filtre.
- **DX** : OI faible ; prix `DX-Y.NYB` = indice, alors que le COT porte sur le future ICE (écart non mesuré).
- **Rolls** : séries continues front-month avec sauts au roll, non traités (surtout ZN et devises).
- **Position USD reconstruite** : tailles de contrat recoupées sur cmegroup.com mais **non lues à la source** (pages de spécifications illisibles) ; série non
  normalisée (cours et tailles) ; ne contient que six devises, différentes de la composition du DX.
- **ES/NQ** : E-mini seul, hors Micro (≈ 1,5 % de l'OI récent) ; ligne consolidée inutilisable avant 2010.
- **Chauffe 2006-2009** : écart assumé par rapport au cahier des charges (voir `DECISIONS.md`) ; une seule période de 16 ans avec des régimes particuliers (2020, 2022).
