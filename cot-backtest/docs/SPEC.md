# Cahier des charges — Backtest du positionnement COT

Les règles générales et méthodologiques du projet sont dans `CLAUDE.md` : elles s'appliquent
à tout ce qui suit.

## Objectif
Construire un projet Python reproductible qui télécharge les données COT gratuites de la CFTC
avec `cot_reports`, les aligne avec les prix, calcule plusieurs indicateurs de positionnement et
mesure les rendements futurs conditionnels aux extrêmes.

## 1. Environnement
- Créer le venv, `requirements.txt` et la structure de dossiers décrite dans `CLAUDE.md`.
- Créer `docs/DECISIONS.md` (vide au départ, avec un en-tête).

## 2. Données COT
- Rapport **Disaggregated, futures only**, depuis 2010.
- Marchés : **Cuivre, Or, Argent (COMEX)**. Les identifier par leur code CFTC et vérifier que le
  nom du marché correspond (attention aux contrats mini ou aux marchés renommés).
- Pour chaque marché et chaque semaine : open interest ; positions long/short de
  **Managed Money** et de **Producer/Merchant/Processor/User**.

## 3. Prix
- Prix journaliers via yfinance : `HG=F`, `GC=F`, `SI=F`.
- Documenter la limite : séries continues du front-month, avec des sauts au roll.

## 4. Indicateurs (sans look-ahead)
- Position nette = long − short, pour Managed Money et Producer/Merchant.
- Position nette en % de l'open interest.
- Indice COT classique (min/max) sur 26 et 156 semaines.
- Rang percentile glissant sur 156 et 260 semaines.
- Z-score glissant sur 156 semaines.

## 5. Alignement temporel
- Utiliser la date de publication réelle si disponible, sinon mardi + 3 jours ; entrée au premier
  jour de bourse suivant la publication (voir règle 2 de `CLAUDE.md`).
- Test unitaire prouvant l'absence de look-ahead.

## 6. Test
- Rendements futurs à **4, 8, 13 et 26 semaines**.
- Signaux : indicateur **> 90 ou < 10**, et variante **80/20**, par groupe et par marché.
  Lecture attendue : contrariante pour Managed Money, dans le même sens pour Producer/Merchant.
  Tester les deux sens sans présumer.
- Comparaison systématique avec la référence inconditionnelle.
- Statistiques : nombre d'observations, nombre d'épisodes distincts (semaines consécutives en
  signal regroupées), moyenne, médiane, taux de réussite, écart vs référence ; significativité
  corrigée du chevauchement (expliquer le choix dans `DECISIONS.md`).
- **Variante avec confirmation par le prix** : extrême COT + clôture hebdomadaire au-dessus d'une
  moyenne mobile 30 semaines qui monte (stade 2 de Weinstein), et l'inverse pour le baissier.
- **Robustesse** : sous-périodes 2010-2017 et 2018-aujourd'hui ; sensibilité aux seuils.

## 7. Livrables
- `output/results.csv` : tous les résultats.
- `output/report.html` autonome (plotly) : pour chaque marché, prix + indicateur avec les zones
  extrêmes, tableaux des rendements conditionnels et comparaison avec la référence.
- `output/conclusions.md` en français : ce que les données montrent, ce qu'elles ne montrent pas,
  et les limites (taille d'échantillon, biais de choix des seuils, data mining, rolls).

## Première étape attendue
Lire ce fichier et `CLAUDE.md`, puis proposer un plan (structure, étapes, choix
méthodologiques, hypothèses) **sans écrire de code**. Attendre validation.
