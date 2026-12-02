"""Module evaluate : évalue le pipeline de comparaison de paires de phrases
(phr_a / phr_b) en deux systèmes : dépendances (spaCy) et AMR (amrlib).
Il mesure si chaque système extrait le même triplet (agent, action, patient)
pour les deux phrases d'une paire (invariance), puis compare les deux systèmes
avec un test statistique.

Métriques calculées :
    - overlap lexical : indice de Jaccard sur les lemmes de mots pleins
    - SMATCH F1 : similarité entre les graphes AMR de A et de B
    - couverture, invariance stricte et invariance souple, pour dep et amr
    - témoin négatif : taux d'accord obtenu par hasard (B permuté)
    - test de McNemar exact entre dep et amr (invariance stricte)

Entrées :
    tsv_path     : TSV du pipeline (colonnes phr_a, phr_b, pair_id et
                   agent/action/patient_{dep|amr}_phr_{a|b})
    amr_txt_path : fichier graphes_amr.txt (optionnel, cherché automatiquement)

Sorties (dossier output/) : evaluation_failures.tsv, evaluation_metrics.tsv,
evaluation_summary.tsv

Utilisation : python evaluate.py [corpus.tsv] [graphes_amr.txt]
"""

# Modules
import os
import sys
import numpy as np
import pandas as pd
from scipy.stats import binomtest

try:
    import spacy
except ImportError:
    spacy = None

try:
    # Évite le conflit de nom avec notre propre fichier scripts/amr.py
    _saved_path = list(sys.path)
    sys.path = [p for p in sys.path if "site-packages" in p or "dist-packages" in p]
    import amr as _smatch_amr  # précharge le amr.py interne de smatch
    import smatch
    sys.path = _saved_path
except ImportError:
    sys.path = _saved_path
    smatch = None

# Pronoms indéfinis traités comme "absence d'information" par clean_val
PRONOMS_VAGUE = {"someone", "somebody", "anyone", "anybody", "something"} 

def norm(lemma):
    """Normalise un lemme pour comparer deux formes proches."""
    if not isinstance(lemma, str):
        return lemma
    lemma = lemma.lower().strip()
    return lemma[:-1] if lemma.endswith("e") and len(lemma) > 3 else lemma


def clean_val(val):
    """Nettoie une valeur de triplet lue dans le TSV.

    Reçoit une valeur (str, None ou NaN) ; renvoie la valeur en minuscules et
    sans espaces, ou None si elle est vide, NaN, "none", "null" ou un pronom
    indéfini de PRONOMS_VAGUE (someone, something...). Ces pronoms n'apportent
    pas d'information, donc on les traite comme une omission, ce qui permet
    l'invariance souple.
    """
    if pd.isna(val) or str(val).strip().lower() in ("none", "null", ""):
        return None
    v = str(val).strip().lower()
    return None if v in PRONOMS_VAGUE else v


def ic(arr, n_boot=10000):
    """Calcule un intervalle de confiance à 95 % par bootstrap."""
    arr = np.asarray(arr, dtype = float)
    if len(arr) == 0 :
        return 0.0, 0.0
    rng = np.random.default_rng(42)
    means = [
        np.mean(rng.choice(arr, size=len(arr), replace=True))
        for _ in range(n_boot)
    ]
    return np.percentile(means, 2.5) * 100, np.percentile(means, 97.5) * 100


def overlap_lexical(sent_a, sent_b, nlp):
    """Mesure le recouvrement lexical entre deux phrases (indice de Jaccard)."""
    if pd.isna(sent_a) or pd.isna(sent_b) : 
        return np.nan
    lemmas_a = {
        norm(t.lemma_.lower())
        for t in nlp(str(sent_a))
        if not t.is_punct and not t.is_space and not t.is_stop and t.pos_ not in {"AUX", "DET", "PRON", "ADP", "CCONJ", "SCONJ", "PART"}
    }
    lemmas_b = {
        norm(t.lemma_.lower())
        for t in nlp(str(sent_b))
        if not t.is_punct and not t.is_space and not t.is_stop and t.pos_ not in {"AUX", "DET", "PRON", "ADP", "CCONJ", "SCONJ", "PART"}
    }
    if not lemmas_a or not lemmas_b :
        return 0.0
    return len(lemmas_a & lemmas_b) / len(lemmas_a | lemmas_b)


def find_amr_file(explicit_path=None):
    """Pour localiser automatiquement le fichier graphes_amr.txt"""
    if explicit_path and os.path.exists(explicit_path) : 
        return explicit_path
    for candidate in ["output/graphes_amr.txt", "graphes_amr.txt"]:
        if os.path.exists(candidate) : 
            return candidate
    return None

def load_amr_graphs(amr_txt_path):
    """Parse les graphes amr et retourne un dict {pair_id: {'A': graph_str, 'B': graph_str}}"""
    graphs = {}
    if not amr_txt_path or not os.path.exists(amr_txt_path) :
        return graphs
    with open(amr_txt_path, 'r', encoding="utf-8") as f :
        content = f.read().strip()

    for bloc in content.split("\n\n") : 
        lines = [line.strip() for line in bloc.strip().splitlines() if line.strip()]
        pair_id = None
        side = None 
        graph_lines = []

        for line in lines : 
            if line.startswith("# ::id"):
                id_brute = line.replace("# ::id", "").strip()
                if "_" in id_brute : 
                    pid_str, side = id_brute.rsplit("_", 1)
                    pair_id = int(pid_str) if pid_str.isdigit() else pid_str
            elif line.startswith("#"):
                continue
            else : 
                graph_lines.append(line)

        if pair_id is not None and side in ("A", "B") and graph_lines:
            graphs.setdefault(pair_id, {})[side] = " ".join(graph_lines)
    
    return graphs

def smatch_f1(amr_a, amr_b):
    """Calcule le score F1 SMATCH entre deux graphes AMR prédits (smatch 1.0.4).
    
    Reçoit deux graphes AMR au format texte (str) ; renvoie un float entre 0 et 1
    (proportion de triplets du graphe alignés au mieux entre les deux).
    Renvoie NaN si smatch n'est pas installé, si un graphe est manquant ou si
    SMATCH plante (l'erreur n'est affichée qu'une seule fois), et 0.0 si un
    graphe est vide après nettoyage. Le cache interne de smatch est vidé entre
    deux paires pour éviter que les résultats ne se mélangent.
    """
    if smatch is None or not amr_a or not amr_b or pd.isna(amr_a) or pd.isna(amr_b):
        return np.nan

    grp1 = " ".join(str(amr_a).split())
    grp2 = " ".join(str(amr_b).split())
    if not grp1 or not grp2:
        return 0.0

    try:
        # Réinitialise le cache interne de smatch 1.0.4 entre deux paires
        if hasattr(smatch, "match_triple_dict"):
            smatch.match_triple_dict.clear()

        best_match, test_triples, gold_triples = smatch.get_amr_match(grp1, grp2)
        _, _, f1 = smatch.compute_f(best_match, test_triples, gold_triples)
        return float(f1)
    except Exception as e:
        if not getattr(smatch_f1, "_warned", False):
            print(f"[Debug SMATCH] Erreur : {e}")
            smatch_f1._warned = True
        return np.nan


def evaluate_pipeline(tsv_path, amr_txt_path=None):
    """ Évalue le pipeline complet et exporte les résultats.

    Reçoit le chemin du TSV du pipeline (str) et, en option, celui du fichier
    de graphes AMR (str) ; ne renvoie rien (affiche le rapport et écrit trois
    fichiers dans output/). Lève FileNotFoundError si le TSV n'existe pas.

    Étapes :
        1. overlap lexical (si spaCy et en_core_web_sm sont disponibles)
        2. SMATCH F1 entre AMR_A et AMR_B (si smatch et le fichier de graphes
           sont disponibles)
        3. pour dep puis amr : couverture, invariance stricte, invariance
           souple et témoin négatif
        4. analyse croisée selon que dep et/ou amr réussissent
        5. test de McNemar exact sur l'invariance stricte
        6. exports : échecs, métriques par paire, résumé global

    """
    if not os.path.exists(tsv_path):
        raise FileNotFoundError(f"Fichier introuvable : {tsv_path}")
    
    df = pd.read_csv(tsv_path, sep="\t")
    n = len(df)
    if n == 0:
        print("Le fichier TSV est vide")
        return

    print(f"=== Évaluation du pipeline sur {n} paires ({tsv_path}) ===\n")
    
    # Overlap lexical 
    has_overlap = False
    if "phr_a" in df.columns and "phr_b" in df.columns:
        if spacy is not None:
            try:
                nlp = spacy.load("en_core_web_sm")
                df["lexical_overlap"] = [
                    overlap_lexical(r["phr_a"], r["phr_b"], nlp)
                    for _, r in df.iterrows()
                ]
                ovl_vals = df["lexical_overlap"].dropna().values
                if len(ovl_vals) > 0 : 
                    ovl_bas, ovl_haut = ic(ovl_vals)
                    print(
                        f"Overlap lexical (Jaccard) : {np.mean(ovl_vals)*100:.2f}%"
                        f"-- IC 95% : [{ovl_bas:.1f}% - {ovl_haut:.1f}%]"
                    )
                    has_overlap = True
            except OSError : 
                print("Attention le modèle spaCy 'en_core_web_sm' est absent : overlap lexical ignoré.")
        else : 
            print("Attention module space non installé : overlap lexical ignoré.")

    # SMATCH F1 entre deux graphes AMR_A et AMR_B
    amr_path = find_amr_file(amr_txt_path)
    has_smatch = False
    if amr_path and "pair_id" in df.columns :
        if smatch is not None :
            amr_dict = load_amr_graphs(amr_path)
            smatch_scores = []
            for _, r in df.iterrows() :
                pid = r["pair_id"]
                pair_graphs = amr_dict.get(pid, {})
                smatch_scores.append(
                    smatch_f1(pair_graphs.get("A"), pair_graphs.get("B"))
                )
            df["smatch_f1"] = smatch_scores
            sm_vals = df["smatch_f1"].dropna().values
            if len(sm_vals) > 0 : 
                sm_bas, sm_haut = ic(sm_vals)
                print(
                    f" SMATCH F1 (AMR_A vs AMR_B) : {np.mean(sm_vals)*100:.2f}%"
                    f"-- IC 95% : [{sm_bas:.1f}% - {sm_haut:.1f}%] "
                    f"(source : {amr_path}, {len(sm_vals)}/{n} paires)"
                )
                has_smatch = True
        else : 
            print("Attention, le module 'smatch' n'est pas installé : SMATCH ignoré")
        
    else :
        print("Attention, le fichier 'graphes_amr.txt' non trouvé : SMATCH ignoré")
    
    if has_overlap or has_smatch :
        print()

    # Métriques d'invariance sur les triplets (Agent, Action, Patient)
    for sys_name in ["dep", "amr"]:
        strict_matches = []
        soft_matches = []
        couverture = []
        triplets_a = []
        triplets_b = []

        for _, r in df.iterrows():
            agt_a = clean_val(r[f"agent_{sys_name}_phr_a"])
            act_a = norm(clean_val(r[f"action_{sys_name}_phr_a"]))
            pat_a = clean_val(r[f"patient_{sys_name}_phr_a"])

            agt_b = clean_val(r[f"agent_{sys_name}_phr_b"])
            act_b = norm(clean_val(r[f"action_{sys_name}_phr_b"]))
            pat_b = clean_val(r[f"patient_{sys_name}_phr_b"])

            triplets_a.append((agt_a, act_a, pat_a))
            triplets_b.append((agt_b, act_b, pat_b))

            # Couverture = aune action + au moins un argument trouvés  des deux côtés (A et B)
            couv = (act_a is not None and (agt_a is not None or pat_a is not None)) and (
                act_b is not None and (agt_b is not None or pat_b is not None)
            )
            couverture.append(1 if couv else 0)

            # Invariance stricte = triplets identiques, aucun None (agent, action et patient présents)
            strict = (
                (agt_a == agt_b)
                and (act_a == act_b)
                and (pat_a == pat_b)
                and all(x is not None for x in [agt_a, act_a, pat_a])
            )
            strict_matches.append(1 if strict else 0)

            # Invariance souple = même action ; agent et patient égaux, sauf si l'un des deux côtés est None
            soft = (
                (act_a is not None and act_a == act_b)
                and (agt_a is None or agt_b is None or agt_a == agt_b)
                and (pat_a is None or pat_b is None or pat_a == pat_b)
            )
            soft_matches.append(1 if soft else 0)

        df[f"{sys_name}_couv"] = couverture
        df[f"{sys_name}_strict"] = strict_matches
        df[f"{sys_name}_soft"] = soft_matches

        # Cohérence stricte parmi les paires couvertes
        strict_on_cov = [s for s, c in zip(strict_matches, couverture) if c == 1]
        cov_count = sum(couverture)
        strict_cov_rate = (np.mean(strict_on_cov) * 100) if cov_count > 0 else 0.0

        # Témoin négatif on compare chaque A à un B tiré au hasard (permutation) :
        #   le taux obtenu est le niveau de "coïncidence" qu'il faut dépasser pour que
        #   les scores d'invariance aient un sens
        rng = np.random.default_rng(42)
        perm_idx = rng.permutation(n)
        neg_matches = [
            1
            if (
                triplets_a[i] == triplets_b[perm_idx[i]]
                and all(x is not None for x in triplets_a[i])
            )
            else 0
            for i in range(n)
        ]

        ic_bas, ic_haut = ic(strict_matches)
        label = "spaCy (syntaxe)" if sys_name == "dep" else "AMRlib (sémantique)"

        print(f"--- {label} ---")
        print(f"  Couverture                : {np.mean(couverture)*100:.2f}% ({cov_count}/{n})")
        print(
            f"  Invariance stricte        : {np.mean(strict_matches)*100:.2f}% "
            f"({sum(strict_matches)}/{n}) -- IC 95% : [{ic_bas:.1f}% - {ic_haut:.1f}%]"
        )
        print(
            f"  Inv. stricte / couvertes  : {strict_cov_rate:.2f}% "
            f"({sum(strict_on_cov)}/{cov_count})"
        )
        print(f"  Invariance souple         : {np.mean(soft_matches)*100:.2f}% ({sum(soft_matches)}/{n})")
        print(f"  Témoin négatif (hasard)   : {np.mean(neg_matches)*100:.2f}% ({sum(neg_matches)}/{n})\n")

    if has_overlap or has_smatch : 
        print("=== Analyse croisée (Overlap lexical & SMATCH F1) ===")
        for label_grp, cond in [
            ("Succès simultané (DEP=1, AMR=1)", (df["dep_strict"] == 1) & (df["amr_strict"] == 1)),
            ("Succès DEP seul  (DEP=1, AMR=0)", (df["dep_strict"] == 1) & (df["amr_strict"] == 0)),
            ("Succès AMR seul  (DEP=0, AMR=1)", (df["dep_strict"] == 0) & (df["amr_strict"] == 1)),
            ("Échec simultané  (DEP=0, AMR=0)", (df["dep_strict"] == 0) & (df["amr_strict"] == 0)),
        ]:
            sub = df[cond]
            if len(sub) > 0 :
                parts = []
                if has_overlap :
                    parts.append(f"Overlap: {sub['lexical_overlap'].mean()*100:.1f}%")
                if has_smatch:
                    parts.append(f"SMATCH F1: {sub['smatch_f1'].mean()*100:.1f}%")
                print(f"  {label_grp} (n={len(sub):2d}) -> {' | '.join(parts)}")
        print()
  

    # McNemar : on ne regarde que les paires discordantes (dep seul / amr seul).
    # Si les deux systèmes étaient équivalents, chaque cas discordant serait
    # pile ou face (p = 0,5) --> test binomial exact bilatéral
    print("=== Test statistique de McNemar exact (Invariance stricte) ===")
    both_ok = int(((df["dep_strict"] == 1) & (df["amr_strict"] == 1)).sum())
    dep_only = int(((df["dep_strict"] == 1) & (df["amr_strict"] == 0)).sum())
    amr_only = int(((df["dep_strict"] == 0) & (df["amr_strict"] == 1)).sum())
    both_ko = int(((df["dep_strict"] == 0) & (df["amr_strict"] == 0)).sum())

    n_discordant = dep_only + amr_only
    p_val = binomtest(dep_only, n=n_discordant, p=0.5, alternative="two-sided").pvalue if n_discordant > 0 else 1.0

    print(f"  Succès simultané (DEP=1, AMR=1) : {both_ok}")
    print(f"  Succès DEP seul  (DEP=1, AMR=0) : {dep_only}")
    print(f"  Succès AMR seul  (DEP=0, AMR=1) : {amr_only}")
    print(f"  Échec simultané  (DEP=0, AMR=0) : {both_ko}")
    print(f"  Paires discordantes (b + c)     : {n_discordant}")
    print(f"  p-value exacte (McNemar)        : {p_val:.4f}")
    if p_val < 0.05:
        print("  -> Différence statistiquement significative (p < 0.05).\n")
    else:
        print("  -> Différence non significative statistiquement (p >= 0.05).\n")

    # Export des paires en échec pour l'analyse qualitative
    failures = df[(df["dep_strict"] == 0) | (df["amr_strict"] == 0)]
    fail_path = "output/evaluation_failures.tsv"
    failures.to_csv(fail_path, sep="\t", index=False)
    print(f"=== Analyse qualitative ===")
    print(f"  {len(failures)} paires en échec (DEP et/ou AMR) exportées dans : {fail_path}")

    # Export des différentes métriques
    path_metrics = "output/evaluation_metrics.tsv"
    df.to_csv(path_metrics, sep="\t", index=False)
    print(f" Métrique détaillées par paire exportées dans : {path_metrics}")

    summary_rows = [
        {"metrique": "n_paires", "valeur": n},
        {"metrique": "overlap_lexical_moy_pct", "valeur": round(df["lexical_overlap"].mean() * 100, 2) if has_overlap else None},
        {"metrique": "smatch_f1_moy_pct", "valeur": round(df["smatch_f1"].mean() * 100, 2) if has_smatch else None},
        {"metrique": "dep_couverture_pct", "valeur": round(df["dep_couv"].mean() * 100, 2)},
        {"metrique": "dep_invariance_stricte_pct", "valeur": round(df["dep_strict"].mean() * 100, 2)},
        {"metrique": "dep_invariance_souple_pct", "valeur": round(df["dep_soft"].mean() * 100, 2)},
        {"metrique": "amr_couverture_pct", "valeur": round(df["amr_couv"].mean() * 100, 2)},
        {"metrique": "amr_invariance_stricte_pct", "valeur": round(df["amr_strict"].mean() * 100, 2)},
        {"metrique": "amr_invariance_souple_pct", "valeur": round(df["amr_soft"].mean() * 100, 2)},
        {"metrique": "mcnemar_succes_commun", "valeur": both_ok},
        {"metrique": "mcnemar_dep_seul", "valeur": dep_only},
        {"metrique": "mcnemar_amr_seul", "valeur": amr_only},
        {"metrique": "mcnemar_echec_commun", "valeur": both_ko},
        {"metrique": "mcnemar_p_value", "valeur": round(p_val, 4)},
    ]
    summary_path = "output/evaluation_summary.tsv"
    pd.DataFrame(summary_rows).to_csv(summary_path, sep="\t", index=False)
    print(f" Résumé statistique global exporté dans : {summary_path}")

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "output/corpus_output.tsv"
    amr_file = sys.argv[2] if len(sys.argv) > 2 else None
    evaluate_pipeline(path, amr_file)