# CLAUDE.md — cot-backtest

Projet : tester empiriquement si le positionnement COT (CFTC) a un pouvoir prédictif sur les
rendements futurs de marchés à terme (matières premières et futures financiers). La rigueur
méthodologique prime sur un résultat flatteur.

Cahiers des charges :
- `docs/SPEC.md` : matières premières (rapport Disaggregated).
- `docs/SPEC_financiers.md` : indices actions, dollar, taux, devises (rapport TFF).

Les choix méthodologiques pris en cours de route sont consignés dans `docs/DECISIONS.md`.

## Langue
- Échanges, commentaires de haut niveau et rapports (`output/conclusions.md`) : français.
- Noms de variables, fonctions et fichiers : anglais.

## Stack et commandes
- Python 3, venv local dans `.venv/`, dépendances dans `requirements.txt`.
- Données COT : bibliothèque `cot_reports`. Prix : `yfinance`. Graphiques : `plotly`.
- Cache des données brutes en parquet dans `data/raw/` ; ne pas re-télécharger si présent.
- Lancer tout le pipeline : `python -m src.run_all`
- Lancer les tests : `python -m pytest tests/`

## Structure
- `src/` code, `tests/` tests, `data/raw/` brut, `data/processed/` transformé, `output/` livrables.
- Fonctions courtes et commentées ; un module par étape (download, indicators, align, backtest, report).

## Règles méthodologiques non négociables
1. **Aucun look-ahead.** Tout indicateur glissant n'utilise que des données disponibles à la date
   du signal. Un test unitaire doit le prouver et rester vert.
2. **Alignement temporel COT.** Positions arrêtées le mardi, publiées le vendredi après-midi (US).
   Le signal n'est exploitable qu'à la première clôture APRÈS publication. Gérer les décalages
   (jours fériés, shutdown).
3. **Toujours comparer à la référence inconditionnelle** (rendement moyen de toutes les semaines).
4. **Rendements qui se chevauchent** : ne jamais présenter de significativité naïve
   (Newey-West ou observations non chevauchantes) ; compter les épisodes distincts.
5. **Ne pas deviner les API ni les noms de colonnes** : vérifier dans la doc ou le code source de
   la bibliothèque.
6. **Si une donnée ou une API se comporte de façon inattendue, s'arrêter et le signaler** plutôt
   que contourner silencieusement.
7. Les conclusions ne doivent jamais être plus fortes que ce que les chiffres permettent ;
   distinguer ce qui est montré, ce qui ne l'est pas, et ce qui reste incertain.

## Façon de travailler
- Proposer un plan avant toute implémentation importante et attendre validation.
- Consigner chaque choix méthodologique (seuils, fenêtres, traitement des rolls…) dans
  `docs/DECISIONS.md` avec date et justification.
