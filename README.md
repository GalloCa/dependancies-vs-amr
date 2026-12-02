# L'AMR est-elle plus robuste que la syntaxe face aux reformulations ?

Projet du cours *Syntaxe et Sémantique* (M2 IdL, UGA, 2026).  
Auteurs : Yacine Merazga, Darya Zdrelyuk, Caroline Gallo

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

```bash
python visualise_amr.py
```

Le script lit `output/graphes_amr.txt` et écrit `output/graphes_amr_image.html`. Si le message `ExecutableNotFound` apparaît, c'est que le programme Graphviz n'est pas installé ou n'est pas dans le `PATH`.

### Fichiers produits (`output`)

**`output/corpus_output.tsv`** : une ligne par paire de phrases.

   - `pair_id`, `relatedness_score` : identifiant et score de proximité repris de SICK
   - `phr_a` : la phrase A
   - `dep_phr_a` : le triplet complet en dépendances, puis `agent_dep_phr_a`, `action_dep_phr_a`, `patient_dep_phr_a` : ses éléments séparés
   - `amr_phr_a`, `agent_amr_phr_a`, `action_amr_phr_a`, `patient_amr_phr_a` : la même chose en AMR
   - les mêmes colonnes pour la phrase B (`phr_b`, `dep_phr_b`, etc.)

   `None` signifie que les règles n'ont pas trouvé l'élément (par exemple, pas de patient). Attention : relu avec pandas, `None` devient une case vide (`NaN`), et `NaN == NaN` vaut `False`.

**`output/graphes_amr.txt`** : les 160 graphes AMR au format Penman, séparés par une ligne vide. Chaque graphe est précédé d'une ligne `# ::id <pair_ID>_A` (ou `_B`) qui permet de le retrouver, et d'une ligne `# ::snt` avec la phrase. Le fichier peut être relu avec `penman.load(...)`.

**`output/trees_dep_image.html`** : une page web avec, pour chaque phrase, son identifiant, la phrase et le dessin de son arbre de dépendances (displaCy). Elle s'ouvre dans un navigateur.

**`output/trees_dep_text.txt`** : les 160 arbres de dépendances au format Conll. Chaque phrase commence par deux lignes de commentaire, `# sent_id = <pair_ID>_A` (ou `_B`) et `# text = <phrase>`, suivies d'une ligne avec le nom des colonnes, puis d'une ligne par token : position du token, token, lemme, étiquette, gouverneur, position du gouverneur. Les phrases sont séparées par une ligne vide.

**`output/graphes_amr_image.html`** (seulement si on lance `visualise_amr.py`) : une page web avec, pour chaque phrase, son identifiant, la phrase et le dessin de son graphe AMR.

**`output/evaluation_metrics.tsv`** : métriques complètes calculées paire par paire (lexical_overlap, smatch_f1, scores stricts et souples).

**`output/evaluation_summary.tsv`** : tableau récapitulatif des statistiques globales.

**`output/evaluation_failures.tsv`** : sous-ensemble des 21 paires en échec strict pour l'analyse qualitative.


### Règles d'extraction

| Élément | Dépendances | AMR |
|:---|:---:|:---:|
| **Action** | lemme de la racine (`ROOT`) | concept de la racine du graphe |
| **Agent**, actif | enfant `nsubj` de la racine | concept de l'enfant `:ARG0` de la racine |
| **Agent**, passif | enfant `pobj` de l'enfant `agent` | idem (`:ARG0`) |
| **Patient**, actif | enfant `dobj` de la racine | concept de l'enfant `:ARG1` de la racine |
| **Patient**, passif | enfant `nsubjpass` de la racine | idem (`:ARG1`) |
| **Patient**, repli si :`:ARG1` absent | — | concept de l'enfant `:ARG2`, s'il n'y a pas de `:ARG1` |
| **Négation**, option désactivée | enfant `neg` de la racine | attribut `:polarity -` de la racine |
| **Normalisation** | lemmes en minuscules | concepts en minuscules, sans numéro de sens (`play-11` → `play`) |

> Côté `spaCy`, une phrase est traitée comme passive si la racine a un enfant `nsubjpass`. Côté AMR, il n'y a pas de cas particulier pour le passif.

### Options désactivées : négation et `:ARG2`

Deux règles sont écrites dans le code mais désactivées (en commentaire). Pour les activer, il faut enlever les `#` aux endroits marqués `!!! DECOMMENTER ... !!!`.

**`:ARG2` comme patient (AMR seulement).** Le parseur AMR met parfois le patient en `:ARG2` au lieu de `:ARG1` (par exemple *play* avec un instrument). Avec cette option, si le graphe n'a pas de `:ARG1`, l'enfant `:ARG2` est pris comme patient. Les lignes sont dans `amr.py`, méthode `triplet_amr`. Attention : `:ARG2` ne désigne pas le patient pour tous les verbes (pour *give-01*, c'est celui qui reçoit), et cette règle n'existe que côté AMR. Il vaut mieux comparer les résultats avec et sans cette option.

**Négation.** Ajoute un 4ᵉ élément au triplet : `True` si la phrase est négative, `False` sinon. Il faut décommenter dans **les trois fichiers à la fois** :
- `dependencies.py`, méthode `triplet_dep` : la recherche de l'enfant `neg`, et `negation` dans le `return` ;
- `amr.py`, méthode `triplet_amr` : la recherche de `:polarity -`, et `negation` dans le `return` ;
- `main.py` : les quatre colonnes `negation_...` de l'en-tête et les quatre valeurs `[3]` des lignes de données. Vérifier ensuite que chaque morceau de ligne se termine par `\t`, sauf le dernier, qui se termine par `\n`.

Si un seul fichier est modifié, les colonnes du TSV seront décalées, ou le script s'arrêtera avec une `IndexError`.

 ---

## Définitions des métriques

L'évaluation (`scripts/evaluate.py`) compare, pour chaque système, le triplet extrait de la phrase A et celui extrait de la phrase B d'une même paire.

| Métrique | Définition |
| :--- | :--- |
| **Couverture** | le système extrait, pour les deux phrases, au moins une action et un participant (le nœud racine n'est pas un opérateur de coordination `and`). |
| **Invariance stricte** | les deux triplets sont identiques **et complets** (aucun élément `None`, aucun pronom indéfini `someone` / `something` à la place d'un participant). Une paire non couverte est comptée en échec. |
| **Invariance souple** | les deux triplets sont identiques, à une exception près : l'absence d'un participant implicite (ex. disparition de *someone* au passif) est tolérée. Cette règle a été introduite **après** l'examen des échecs : elle est exploratoire. |
| **Tolérance sur les lemmes** | de légères variantes de lemmes sont acceptées dans la comparaison (ex. `ride` / `rid`, `grate` / `grat`). |
| **Overlap lexical** | Jaccard sur les lemmes pleins des deux phrases (vérifie que la paire est bien lexicalement conservée). |
| **SMATCH F1** | similarité des deux graphes AMR (`AMR_A` vs `AMR_B`). |
| **Témoin négatif** | même calcul d'invariance après avoir mélangé au hasard les phrases passives entre paires : mesure le niveau de coïncidence attendu. |


## Résultats et analyse 

L'évaluation automatique (`scripts/evaluate.py`) mesure la capacité des deux systèmes à extraire un triplet (Agent, Action, Patient) identique entre la phrase active et la phrase passive.

1. **Caractérisation globale du corpus et métriques d'invariance**
   - **Overlap lexical moyen (Jaccard sur lemmes pleins)** : 98,54% - IC 95% : [97,0% - 99, 7%]
   - **Score SMATCH F1 moyen (`AMR_A` vs `AMR_B`)** : 90,24 % — IC 95 % : [87,4 % – 92,9 %]  


**Tableau récapitulatif**

| Métrique | spaCy (Syntaxe) | AMRlib (Sémantique) | Ce que ça mesure concrètement |
| :--- | :---: | :---: | :--- |
| *Couverture* | *100,00 %* (80/80) | *93,75 %* (75/80) | Le système trouve au moins une action et un participant dans les deux phrases. |
| *Invariance stricte* | *82,50 %* (66/80) | *77,50 %* (62/80) | Le triplet complet (Agent, Action, Patient) est strictement identique à l'actif et au passif. |
| *Intervalle de confiance (95 %)* | [73,8 % – 90,0 %] | [68,7 % – 86,2 %] | Marge d'incertitude statistique (calculée par bootstrap sur 10 000 tirages). |
| *Invariance stricte (paires couvertes)* | *82,50 %* (66/80) | *82,67 %* (62/75) | Taux de réussite uniquement sur les phrases que le système a réussi à analyser. |
| *Invariance souple* | *93,75 %* (75/80) | *86,25 %* (69/80) | Tolère l'absence d'un participant implicite (ex. disparition de someone au passif). |
| *Témoin négatif (hasard)* | 1,25 % (1/80) | 1,25 % (1/80) | Score obtenu en mélangeant les phrases au hasard (vérifie que les résultats ne sont pas dus au hasard). |

  
> **Remarque sur l'invariance souple AMR.** Pour la paire `4784`, l'AMR place le nœud `and` à la racine des deux graphes : le triplet `(None, 'and', None)` est donc « identique » dans les deux phrases, alors que la couverture est nulle. Cette paire est comptée en succès souple alors qu'aucun triplet n'a été extrait. En la comptant comme un échec, l'invariance souple AMR est de **68/80 = 85,00 %**.


 2. **Analyse croisée**

| Catégorie de paires | Effectif ($n$) | Part du corpus | Overlap lexical | SMATCH F1 |
| :--- | :---: | :---: | :---: | :--- |
| Succès simultané | 59 | 73,75% | 99,2% | 93,1% |
| Succès spaCy seul | 7 | 8,75% | 100% | 79,4% |
| Succès AMRlib seul | 3 | 3,75% | 100% | 95,8% |
| Echec simultané | 11 | 13,75% | 93,9% | 80,4% |


3. **Test statistique (McNemar exact)**

Pour vérifier si l'écart de 5 points entre spaCy (82,50 %) et AMRlib (77,50 %) est réel ou dû à la taille de l'échantillon :
   * *Les deux réussissent* : 59 paires (73,75 %)
   * *spaCy réussit seul* : 7 paires (8,75 %)
   * *AMRlib réussit seul* : 3 paires (3,75 %)
   * *Les deux échouent* : 11 paires (13,75 %)
   * *p-value exacte = 0,3438* ($p \ge 0{,}05$) : **aucune différence significative n'est détectée entre les deux systèmes sur cet échantillon.**
   * *Écart d'invariance stricte spaCy − AMRlib* : +5,0 points, IC 95 % bootstrap approximatif [−2,5 ; +12,5] : l'écart peut aller de nul à nettement favorable à spaCy.

Un test non significatif ne démontre pas l'équivalence : avec seulement 10 paires discordantes (7 contre 3), la puissance du test est très faible.

*Sensibilité sur l'invariance souple* (calcul a posteriori sur `evaluation_metrics.tsv`) :

| Version | spaCy seul | AMRlib seul | p (McNemar exact) | Écart spaCy − AMRlib (IC 95 % bootstrap) |
| :--- | :---: | :---: | :---: | :---: |
| Souple telle que calculée par `evaluate.py` | 8 | 2 | 0,1094 | +7,5 pts [0 ; +15] |
| Souple avec la paire `4784` comptée en échec AMR | 9 | 2 | 0,0654 | — |

Dans les deux cas, la différence reste non significative au seuil de 5 %.

4. **Enseignement principaux** 

   - **Équivalence globale des performances ($p = 0{,}3438$)** : Sur les paires effectivement couvertes, AMRlib atteint 82,67 % d'invariance stricte, soit un niveau quasi identique à spaCy (82,50 %).
   - **Diagnostic par croisement Overlap lexical x SMATCH F1** :
         - Lorsque `spaCy` gagne seul (`DEP=1, AMR=0`), l'overlap lexical est de **100 %**, mais le **SMATCH F1 chute à 79,4 %** : l'échec provient directement de la génération neuronale d'AMRlib (hallucinations lexicales ou nœud de coordination `and`) et non d'une asymétrie du corpus.
         - Lorsque `AMRlib` gagne seul (`DEP=0, AMR=1`), le **SMATCH F1 culmine à 95,8 %** : le graphe sémantique absorbe les restructurations syntaxiques là où les règles locales de surface décrochent.
         - Lorsque les deux systèmes échouent (`DEP=0, AMR=0`), **l'overlap lexical baisse à 93,9 %**, confirmant des asymétries d'information propres aux paires NLI de SICK.
   - **Effet des pronoms indéfinis (`someone`, `something`)** : Le passage à l'invariance souple fait gagner +11,25 pts à spaCy et +8,75 pts à AMRlib, montrant que de nombreux échecs stricts proviennent de l'effacement légitime d'un agent vague à la voix passive.

5. **Typologie des 21 échecs (`output/evaluation_failures.tsv`)**

  - **Pronoms indéfinis (5 paires — `3536`, `3564`, `3626`, `4981`, `5642`)** : résolues par l'invariance souple, mais de deux natures. Pour `3536`, `3564` et `3626`, le pronom disparaît réellement d'une phrase à l'autre (« *Someone is cooking okra* » → « *Okra is being cooked* »). Pour `4981` et `5642`, les triplets sont **identiques** dans les deux phrases : l'échec strict vient de la définition de la métrique, pas d'une incohérence des systèmes.
   - **Coordinations verbales en `and` (5 paires — `391`, `1071`, `4784`, `6515`, `7311`)** : l'opérateur `and` devient le nœud racine du graphe AMR (`(None, 'and', None)`), tandis que spaCy retient parfois un verbe secondaire (`wear` au lieu de `smoke` sur la paire `7311`). Les paires `391` et `7311` ne sont de plus pas de pures alternances actif/passif (le verbe principal change : *sit* / *wear*, *smoke* / *wear*).
   - **Altérations lexicales du décodeur seq2seq AMRlib (6 paires — `2892`, `3080`, `3506`, `4499`, `5401`, `5464`)** : altérations ou troncatures au passif (*broccoli* → `ccoli` sur `3080`, *grass* → `ass` sur `5464`, *weights* → `light` sur `2892`, *skewers* → `spoon` sur `5401`, *patient* → `person` sur `4499`, *diced* → `dine` sur `3506`). Sur `5401`, spaCy perd en plus l'agent en B.
   - **Décrochages syntaxiques de spaCy et paires atypiques (4 paires — `2312`, `3248`, `4786`, `8100`)** :
      - *Alternance instrumentale (`2312`)* : sur « *A camera is being hammered onto the nail by the man* » vs « *The man is hammering a nail with a camera* », spaCy inverse le patient (`camera` vs `nail`), alors qu'AMR reconstruit fidèlement (`'man', 'hammer', 'nail'`).
      - *Ambiguïté participiale (`3248`)* : spaCy étiquette `boiling` comme adjectif dans « *A woman is boiling eggs* » (`('woman', 'be', None)`), tandis qu'AMR extrait `('woman', 'boil', 'egg')`.
      - *Objet prépositionnel et lemmatisation (`4786`)* : sur « *A woman is riding on an elephant* », spaCy ne capture pas le complément introduit par `on` et lemmatise *riding* en `rid`. Ce lemme erroné apparaît dans 4 paires (`4786`, `5561`, `5835`, `8093`) ; il est neutralisé par la tolérance sur les lemmes dans les trois dernières. L'AMR projette directement `elephant` sur `:ARG1`.
      - *Paire non symétrique (`8100`)* : *mud* est agent en A (« *Mud is covering…* ») et complément en B (« *…is being covered in mud* ») : ce n'est pas une vraie alternance de voix.
   - **Alternance dative (1 paire — `1607`)** : les deux systèmes extraient `('man','feed','snake')` en A et `('man','feed','mouse')` en B. Ils sont cohérents avec la structure de la phrase, mais le critère « même triplet » n'est pas défini pour une alternance dative, qui change l'objet direct.


---

## Limites et perspectives 

- **Cohérence et non justesse** : la métrique mesure la stabilité du triplet, pas sa correction. Un triplet faux mais identique dans les deux phrases est compté comme un succès. Une annotation *gold* manuelle sur un sous-échantillon permettrait de quantifier ce cas.
- **Transformation unique** : l'étude se concentre sur l'alternance actif/passif sur des phrases descriptives courtes issues de SICK (dont une partie est construite par transformation automatique).
- **Paires non canoniques** : quelques paires ne sont pas de pures alternances actif/passif (`391`, `7311`, `8100`) ou relèvent d'une alternance dative (`1607`). Elles échouent par construction ; une analyse de sensibilité sur $N = 76$ est recommandée.
- **Taille de l'échantillon ($N = 80$)** : permet une analyse qualitative exhaustive et des tendances claires, mais limite la puissance statistique pour détecter de faibles écarts (7 contre 3 paires discordantes en strict).
- **Biais de sélection** : le filtrage s'appuie sur `nsubjpass` de spaCy (étapes 2 et 3), ce qui peut surestimer la robustesse de spaCy.
- **Comparaison d'outils, pas de formalismes** : les résultats portent sur `en_core_web_sm` et `parse_xfm_bart_base`, deux modèles de taille réduite. Les altérations lexicales viennent du décodeur BART et non du formalisme AMR lui-même. Un test avec des modèles plus grands (`en_core_web_trf`, `parse_xfm_bart_large`) permettrait de vérifier si les conclusions tiennent.
- **Invariance souple exploratoire** : cette règle a été définie après observation des échecs ; elle ne doit pas être lue comme un résultat confirmatoire.
- **Perspectives** : déplier systématiquement les branches `:op1` et `:op2` lorsque la racine AMR est un nœud `and`, et étendre l'évaluation à d'autres transformations.

---

## Références

* **Corpus SICK** : Marelli, M., Menini, S., Baroni, M., Bentivogli, L., Bernardi, R., & Zamparelli, R. (2014). A SICK cure for the evaluation of compositional distributional semantic models. In Proceedings of LREC 2014. [Lien Zenodo](https://zenodo.org/records/2787612)
* **AMR (Abstract Meaning Representation)** : Banarescu, L., Bonial, C., Hermjakob, U., Knight, K., O'Gorman, T., & Palmer, M. (2013). Abstract Meaning Representation for Sembanking. In Proceedings of the 7th Linguistic Annotation Workshop. 
* **SMATCH** : Cai, S., & Knight, K. (2013). Smatch: an Evaluation Metric for Semantic Feature Structures. In Proceedings of ACL 2013.
* **spaCy** : Honnibal, M., & Montani, I. (2017). spaCy 2: Natural language understanding with Bloom embeddings, convolutional neural networks and incremental parsing. [spacy.io](https://spacy.io/).
* **Penman & AMRlib** :
   - Bibliothèque Python Penman : Goodman (2020), [Penman: An AMR Library](https://github.com/goodmami/penman).
   - Bibliothèque AMRlib : [amrlib documentation](https://github.com/bjascob/amrlib).