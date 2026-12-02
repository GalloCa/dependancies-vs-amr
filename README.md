# L'AMR est-elle plus robuste que la syntaxe face aux reformulations ?

Projet du cours *Syntaxe et Sémantique* (M2 IdL, UGA, 2026).

Auteurs : Mettre nos noms ici 

## Objectif

Comparer deux systèmes de règles qui extraient un triplet **(Agent, Action, Patient)** à partir de phrase en anglais : 
1. **Approche syntaxique** (`spaCy`) : règles de parcours sur les arbres de dépendances syntaxiques (schéma Universal Dependencies).
2. **Approche sémantique** (`AMRlib` + `Penman`) : extraction des rôles argumentaux PropBank (`:ARG0`, `:ARG1`, `:ARG2`) sur des graphes sémantiques *Abstract Meaning Representation* (AMR).

On évalue la cohérence d'invariance des deux systèmes sur des paires de phrases à implication mutuelle présentant une alternance de diathèse actif/passif (ex. *« A girl is playing a flute »* / *« A flute is being played by a girl »*).

> **Note méthodologique :** Ce critère mesure la stabilité du triplet extrait entre deux reformulations (et non la justesse intrinsèque vis-à-vis d'une annotation *gold* manuelle), tout en contrôlant que l'« implication mutuelle » du corpus SICK (annotation NLI) ne garantit pas toujours une paraphrase strictement symétrique.

---

## Installation

```bash
git clone https://github.com/GalloCa/dependancies-vs-amr.git
cd dependancies-vs-amr

python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux : source .venv/bin/activate)
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```
*Versions utilisées* : `spaCy 3.8.18`, `modèle en_core_web_sm 3.8.0`, `amrlib`, `penman`, `smatch 1.0.4`.

---
## Données et sélection des paires

Les expériences s'appuient sur le corpus SICK (Marelli et al. 2014), téléchargé automatiquement (non versionné dans le dépôt):

```
python scripts/download_data.py          # télécharge et crée data/SICK.txt
```

### Protocole de sélection et filtrage (`scripts/build_corpus.py`)

A partir des 9840 paires du corpus SICK, un filtrage déterministe (graine aléatoire = 2026) a été appliqué :

   1. **Implication mutuelle stricte** : conservation des paires annotées `A_entails_B` et `B_entails_A` (1300 paires).
   2. **Alternance actif / passif** : exactement une phrase au passif (`nsubjpass`) et une phrase à la voix active (331 paires).
   3. **Même pivot verbal** : lemme verbal principal identique à l'actif et au passif (307 paires)
   4. **Conservation lexicale** : exclusion des paires présentant un changement de noms, afin d'isoler les transformations purement syntaxiques.
   5. **Catégorisation linguistique et déduplication** :
      - Plafond de 4 paires max par lemme verbal pour éviter qu'un petit nombre de verbes fréquents ne domine le corpus.
      - Filtrage des quasi doublons lexicaux
      - Sélection de 12 structures complexes : coordinations, relatives, compléments prépositionnels.

**Reproductibilité** : Le fichier `selection/corpus.tsv` est versionné et sert de référence fixe pour toutes les expériences. La régénération via `python scripts/build_corpus.py data/SICK.txt 80 selection/corpus.tsv` peut produire un tirage légèrement différent selon la version du modèle `spaCy` installée.

### Caractéristiques du corpus retenu (`selection/corpus.tsv`, $N = 80$ paires)

- Score de similarité sémantique (`relatedness_score`) : moyenne de 4,88 / 5 (min. `4,30`, max. `5,00`, médiane `4,90`).
- Équilibre des voix (`passive_side`) : 38 paires avec le passif en phrase A (47,5 %) et 42 paires avec le passif en phrase B (52,5 %).
- Colonnes exportées : `pair_ID`, `sentence_A`, `sentence_B`, `relatedness_score`, `passive_side`, `verb_lemma`, `categories`.

## Partition du corpus

| Catégorie linguistique (`categories`) | Effectif ($n$) | Part du corpus | Description
| :--- | :---: | :---: | :--- |
| `voix_simple` | 70 | 87.50% | Alternance canonique actif/passif avec complément d'agent explicite (`by`) |
| `rich_structure` | 7 | 8.75% | Structures complexes / passif sans agent explicite en `by` |
| `datif` | 2 | 2.50% | Constructions ditransitives / alternances datives (`to` / `dative`, ex. paire `1607`) |
| `prepositional_object` | 1 | 1.25% | Verbes à complément d'objet prépositionnel (`at`, `on`, `into`, ex. paire `4786`) |

--- 

## Structure du dépôt
```
dependancies-vs-amr/
├── README.md
├── requirements.txt
├── scripts/                  # Scripts du pipeline (version 80 paires)
│   ├── download_data.py      # Téléchargement automatique du corpus SICK
│   ├── build_corpus.py       # Filtrage, catégorisation et constitution de selection/corpus.tsv
│   ├── dependencies.py       # Extracteur syntaxique (spaCy)
│   ├── amr.py                # Extracteur sémantique (AMRlib + Penman)
│   ├── main.py               # Exécution complète et génération des triplets
│   ├── evaluate.py           # Statistiques, Bootstrap, McNemar, Overlap & SMATCH
│   └── visualise_amr.py      # (Optionnel) Dessin HTML des graphes AMR via Graphviz
├── selection/                # Sélection figée des paires de test (corpus.tsv)
├── data/                     # Corpus brut téléchargé (non versionné)
└── output/                   # Sorties générées (triplets, graphes AMR, métriques, erreurs)                  
```
---

## Analyse en dépendances et en AMR

Cette partie lit les paires de phrases de `selection/corpus.tsv`. Pour chaque phrase, elle extrait un triplet (agent, action, patient) de deux façons : avec des règles sur l'arbre de dépendances (spaCy) et avec des règles équivalentes sur le graphe AMR (amrlib + Penman). Les résultats, ainsi que les arbres et les graphes de chaque phrase, sont écrits dans le dossier `output/`.

### Fichiers (`scripts`)

| Fichier | Rôle |
|:---|:---|
| `download_data.py` | télécharge le corpus SICK dans `data/` |
| `build_corpus.py` | regénère une sélection de paires actif/passif à partir de SICK |
| `main.py` | lit le TSV d'entrée, lance les deux analyses et écrit les fichiers de sortie |
| `dependencies.py` | classe `Dependencies` : analyse en dépendances, règles d'extraction, dessin et format Conll de l'arbre |
| `amr.py` | classe `AMR` : analyse AMR et règles d'extraction |
| `visualise_amr.py` | (optionnel) dessine les graphes AMR de `output/graphes_amr.txt` dans une page HTML |

### Installation du modèle AMR

1. Bibliothèques Python (depuis la racine du dépôt) :
   ```bash
   pip install -r requirements.txt
   ```
2. Modèle spaCy :
   ```bash
   python -m spacy download en_core_web_sm
   ```
3. Modèle AMR : on utilise `parse_xfm_bart_base` (environ 500 Mo), plus petit et plus rapide que la version `large`.
   1. Télécharger le fichier `.tar.gz` : https://github.com/bjascob/amrlib-models/releases/download/parse_xfm_bart_base-v0_1_0/model_parse_xfm_bart_base-v0_1_0.tar.gz (sous Windows, le plus simple est de passer par le navigateur).
   2. Trouver le dossier d'installation d'AMRlib :
      ```bash
      pip show amrlib
      ```
      La ligne `Location` donne un chemin ; le dossier d'AMRlib est `<Location>/amrlib`.
   3. Décompresser le modèle dans `<Location>/amrlib/data/` (créer le dossier `data` s'il n'existe pas) :
      ```bash
      tar -xzf model_parse_xfm_bart_base-v0_1_0.tar.gz -C <Location>/amrlib/data
      ```
      La commande `tar` fonctionne aussi dans PowerShell sous Windows 10 et 11.
   4. Renommer le dossier obtenu en `model_stog`. Le fichier `amrlib_meta.json` doit se trouver directement dans `model_stog`.

### Lancement

Depuis le dossier `scripts` :

```bash
cd scripts
python main.py
```

Le fichier d'entrée et le dossier de sortie sont définis en bas de `main.py`. Sans GPU, le parsing AMR est lent : comptez quelques minutes pour les 160 phrases.

### Visualisation des graphes AMR (optionnel)

Le script `visualise_amr.py` dessine les graphes AMR produits par `main.py` et les rassemble dans une page web. Il est séparé de `main.py` car il demande d'installer un programme en plus, Graphviz. Si Graphviz n'est pas installé, `main.py` fonctionne quand même. Les arbres de dépendances, eux, sont dessinés directement par `main.py` (avec displaCy), sans installation supplémentaire.

**Installation** : installer le programme Graphviz : https://graphviz.org/download/
Sous Windows, cocher l'option qui ajoute Graphviz au `PATH` pendant l'installation. Pour vérifier que c'est bon, la commande suivante doit afficher un numéro de version :

```bash
dot -V
```

La bibliothèque Python `graphviz` est déjà dans `requirements.txt`.

**Lancement** : depuis le dossier `scripts`, après avoir lancé `main.py` :

```
python src/select_sick.py data/SICK.txt 60
```

Produit un nouveau fichier `selection/sick_selection_regenerated.tsv` 

## Structure du dépôt

```
README.md
requirements.txt
download_data.py
src/                 scripts (sélection, systèmes spaCy et AMR, évaluation)
selection/           sélection figée des paires de test
data/                corpus téléchargé (non versionné)
results/             sorties des expériences
```

## Résultats 

***A compléter***


## Limites (à compléter)

- Une seule transformation étudiée (alternance actif/passif), sur des phrases courtes.
- Une partie des paires de SICK est construite par transformation automatique de phrases d'origine.
- 60 paires : seuls des écarts nets sont interprétables.
- Les résultats dépendent de la qualité des deux parseurs.

## Référence

Marelli et al. (2014), *A SICK cure for the evaluation of compositional distributional semantic
models*. Corpus : https://zenodo.org/record/2787612 (licence : voir la page du corpus).

spacy et amr pennman (?)
