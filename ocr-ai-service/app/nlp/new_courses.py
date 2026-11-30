# -*- coding: utf-8 -*-
"""Round 6 — AJOUT DE NOUVEAUX COURS (plus de données pour le modèle d'importance).

Pourquoi : le modèle d'importance n'a appris que sur 11 cours ; la courbe d'apprentissage monte encore
(F1 0,58 avec 20 % des données -> 0,64 avec 100 %) et le hold-out ne contient que 28 phrases IMPORTANT
(F1 instable). On ajoute des COURS ENTIERS déjà analysés par la plateforme (storage/results).

Répartition du travail (fixée AVANT l'annotation) :
  - cours de TEST (TEST_COURSES, ~200 phrases) : annotés UNIQUEMENT par l'annotatrice humaine, en
    aveugle. Ils ne servent jamais à l'entraînement : l'ancien et le nouveau modèle y sont comparés
    sur exactement les mêmes phrases ;
  - cours d'ENTRAÎNEMENT (~1 400 phrases) : pré-annotés par une IA (Claude, annotateur
    `ai-claude-v6`) avec la grille v2.1 (docs/ANNOTATION_GUIDELINES_fr.md), comme l'annotation
    v2.1 du début du projet ;
  - VÉRIFICATION humaine en aveugle (comme le round 4) : toutes les phrases que l'IA a marquées
    IMPORTANT (la classe rare, où le bruit pèse le plus) + 35 phrases NON_IMPORTANT tirées au hasard
    (témoins). Le label humain remplace celui de l'IA, et l'accord IA / humaine (κ) est mesuré.

    python -m app.nlp.new_courses prepare          # liste des phrases (une seule fois ; --force pour refaire)
    python -m app.nlp.new_courses tool             # outil d'annotation COURT : test + vérification
    python -m app.nlp.new_courses merge            # lit annotation_v6_human.csv (data/datasets ou Téléchargements)
    python -m app.nlp.new_courses backup           # copie le modèle actuel avant le réentraînement
    python -m app.nlp.new_courses compare          # ancien vs nouveau sur le test fixe
    python -m app.nlp.new_courses restore          # remet l'ancien modèle si le nouveau est moins bon
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from app.nlp.annotation_tool import build_annotation_html
from app.nlp.build_dataset import _norm_key, _rows_for_course, select_analyses
from app.nlp.dataset_schema import read_dataset, write_csv

DATA = Path("data/datasets")
RESULTS = Path("storage/results")
BASE = DATA / "annotation_v2_2_labeled.csv"          # données d'entraînement actuelles (round 4)
TODO = DATA / "annotation_v6_todo.csv"               # phrases des nouveaux cours, à annoter
TOOL = DATA / "annotation_tool_v6.html"                # outil complet (toutes les phrases)
SHORT_TOOL = DATA / "annotation_tool_v6_court.html"    # outil court : test + vérification
AI_LABELS = DATA / "annotation_v6_ia.csv"              # pré-annotation IA des cours d'entraînement
VERIF = DATA / "verification_v6.json"                  # phrases IA soumises à la vérification humaine
AI_ANNOTATOR = "ai-claude-v6"
N_CONTROLS = 35
EXPORT = "annotation_v6_human.csv"                    # nom du fichier exporté par l'outil
OUT_TRAIN = DATA / "annotation_v3_labeled.csv"
OUT_TEST = DATA / "test_cours_v6.csv"
MODELS = Path("models")
CURRENT = MODELS / "importance"
OLD = MODELS / "importance_avant_v6"                  # copie de l'ancien modèle (avant ce round)
REPORT = CURRENT / "comparaison_v6.md"
ANNOTATOR = "human-v6"
# pas des cours (documents RH, livre d'exercices sans texte exploitable, captures d'écran)
EXCLUDE = ["Privacy", "DUE", "Hand-Picked", "Capture d"]
# test fixe : 3 cours de domaines différents, dont 1 EN (choisis avant l'annotation)
TEST_COURSES = ["Chap2_Hadoop", "1.Langage SQL", "DeepLearningIntro"]
LABELS = ["IMPORTANT", "NON_IMPORTANT"]


def _is_test(source_file: str, test: list[str]) -> bool:
    return any(t.lower() in (source_file or "").lower() for t in test)


# ── 1. préparation ─────────────────────────────────────────────────────────────
def prepare(test: list[str], exclude: list[str], force: bool = False) -> None:
    if TODO.exists() and TOOL.exists() and not force:
        # ne JAMAIS régénérer en cours d'annotation : les identifiants des phrases changeraient
        print(f"[prepare] déjà prêt : {TOOL} (--force pour tout refaire)")
        return
    done = {r["source_file"] for r in read_dataset(BASE)}
    known = {_norm_key(r["text"]) for r in read_dataset(BASE)}
    analyses = select_analyses(sorted(RESULTS.rglob("*.json")), False, exclude)
    rows, per_doc = [], []
    # cours de TEST en premier : ils doivent être annotés en entier, même si le reste ne l'est pas
    for d in sorted(analyses, key=lambda d: (not _is_test(d["_source_file"], test), d["_source_file"])):
        if d["_source_file"] in done:
            continue
        doc = [r for r in _rows_for_course(d) if _norm_key(r["text"]) not in known]
        for r in doc:
            known.add(_norm_key(r["text"]))           # même phrase dans 2 cours : annotée une seule fois
        if doc:
            rows += doc
            per_doc.append((d["_source_file"], len(doc), d.get("language") or "?",
                            "TEST" if _is_test(d["_source_file"], test) else "entraînement"))
    if not rows:
        raise SystemExit("Aucun nouveau cours : tous les cours analysés sont déjà dans le dataset.")
    write_csv(rows, TODO)
    build_annotation_html(rows, TOOL, title="Annotation des nouveaux cours (round 6)",
                          storage_key="wifak_annotation_v6", export_name=EXPORT,
                          hide_suggestions=True, annotator=ANNOTATOR, ask_difficulty=False)
    print("\nNouveaux cours à annoter :")
    for name, n, lang, role in per_doc:
        print(f"  {role:13s} {n:4d} phrases  [{lang}]  {name}")
    print(f"\n  total : {len(rows)} phrases -> {TODO}")
    print(f"  outil : {TOOL}  (exporte {EXPORT}, à mettre dans data\\datasets\\)")
    if not any(role == "TEST" for *_, role in per_doc):
        print("  ATTENTION : aucun cours de test trouvé, vérifie TEST_COURSES / --test")


# ── 1 bis. outil court : test (humain) + vérification des labels IA ─────────────
def short_tool(test: list[str]) -> None:
    if not AI_LABELS.exists():
        raise SystemExit(f"{AI_LABELS} absent : pré-annotation IA introuvable")
    todo = read_dataset(TODO)
    ai = {r["row_id"]: r for r in read_dataset(AI_LABELS)}
    by_doc = defaultdict(list)
    for r in todo:
        by_doc[r["source_file"]].append(r)
    test_rows = [r for r in todo if _is_test(r["source_file"], test)]
    train_ids = [r["row_id"] for r in todo if not _is_test(r["source_file"], test) and r["row_id"] in ai]
    imp = [i for i in train_ids if ai[i]["importance"] == "IMPORTANT"]
    rng = random.Random(61)
    controls = rng.sample([i for i in train_ids if ai[i]["importance"] != "IMPORTANT"
                           and str(ai[i].get("is_title") or todo_title(todo, i)) != "1"], N_CONTROLS)
    verif = imp + controls
    rng.shuffle(verif)                                 # ordre mélangé : impossible de deviner le label IA
    pos = {r["row_id"]: (r["source_file"], k) for f, rows in by_doc.items() for k, r in enumerate(rows)}
    picked = []
    for i in verif:
        f, k = pos[i]
        r = dict(by_doc[f][k])
        r["ctx_prev"] = by_doc[f][k - 1]["text"] if k > 0 else ""
        r["ctx_next"] = by_doc[f][k + 1]["text"] if k + 1 < len(by_doc[f]) else ""
        picked.append(r)
    VERIF.write_text(json.dumps({"important_ia": imp, "temoins": controls}, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    # même clé de stockage que l'outil complet : ce qui est déjà annoté (mêmes row_id) est repris
    build_annotation_html(test_rows + picked, SHORT_TOOL, title="Annotation round 6 — test + vérification",
                          storage_key="wifak_annotation_v6", export_name=EXPORT,
                          hide_suggestions=True, annotator=ANNOTATOR, ask_difficulty=False)
    print(f"[tool] {len(test_rows)} phrases des cours de TEST (en premier, à faire en entier)")
    print(f"[tool] puis {len(picked)} phrases à vérifier ({len(imp)} marquées IMPORTANT par l'IA + "
          f"{len(controls)} témoins), sans voir le label de l'IA")
    print(f"[tool] total {len(test_rows) + len(picked)} phrases -> {SHORT_TOOL}")


def todo_title(todo: list[dict], rid: str) -> str:
    return next((r.get("is_title", "") for r in todo if r["row_id"] == rid), "")


# ── 2. fusion ──────────────────────────────────────────────────────────────────
def _find_export() -> Path:
    for p in (DATA / EXPORT, Path(os.path.expanduser("~")) / "Downloads" / EXPORT):
        if p.exists():
            return p
    raise SystemExit(f"Export introuvable : clique sur « Exporter le CSV » dans l'outil, "
                     f"puis mets {EXPORT} dans {DATA}.")


def _tokens(text: str) -> set:
    return set(_norm_key(text).split())


def merge(test: list[str]) -> None:
    from app.nlp.validation import cohen_kappa, confusion, interpret
    src = _find_export()
    todo = read_dataset(TODO)
    human = {h["row_id"]: h for h in read_dataset(src) if (h.get("importance") or "").strip() in LABELS}
    ai = {r["row_id"]: r for r in read_dataset(AI_LABELS)} if AI_LABELS.exists() else {}

    def labelled(r: dict, lab: dict, who: str) -> dict:
        r = dict(r)
        r["importance"] = lab["importance"]
        r["knowledge_type"] = lab.get("knowledge_type", "") if lab["importance"] == "IMPORTANT" else ""
        r["concept"] = lab.get("concept", "")
        r["annotator"] = who
        return r

    test_rows, new_train, coverage = [], [], defaultdict(lambda: [0, 0])
    for r in todo:
        is_test = _is_test(r["source_file"], test)
        coverage[r["source_file"]][1] += 1
        if r["row_id"] in human:
            coverage[r["source_file"]][0] += 1
            (test_rows if is_test else new_train).append(labelled(r, human[r["row_id"]], ANNOTATOR))
        elif not is_test and r["row_id"] in ai:      # le test n'utilise JAMAIS un label IA
            coverage[r["source_file"]][0] += 1
            new_train.append(labelled(r, ai[r["row_id"]], AI_ANNOTATOR))
    print(f"[merge] export humain : {src} ({len(human)} phrases)")
    for f, (a, n) in sorted(coverage.items(), key=lambda kv: (not _is_test(kv[0], test), kv[0])):
        flag = "TEST " if _is_test(f, test) else "train"
        warn = "" if a == n else ("   <- incomplet" + (" : le test doit être COMPLET" if flag == "TEST " else ""))
        print(f"  {flag} {a:4d}/{n:<4d} {f}{warn}")

    # pas de fuite : phrases identiques OU presque identiques (≥ 80 % de mots communs) à une phrase du test
    test_keys = {_norm_key(r["text"]) for r in test_rows}
    test_toks = [_tokens(r["text"]) for r in test_rows]
    def near_test(text: str) -> bool:
        t = _tokens(text)
        return len(t) >= 4 and any(len(t & u) >= 0.8 * max(len(t), len(u)) for u in test_toks)
    train, seen, leak = [], set(), 0
    for r in read_dataset(BASE) + new_train:
        k = _norm_key(r["text"])
        if k in test_keys or near_test(r["text"]):
            leak += 1
            continue
        if k and k not in seen:
            seen.add(k)
            train.append(r)
    write_csv(train, OUT_TRAIN)
    write_csv(test_rows, OUT_TEST)
    dist = lambda rows: dict(Counter(r["importance"] for r in rows))
    who = Counter(r.get("annotator") for r in new_train)
    print(f"\n[merge] entraînement : {len(train)} phrases ({len({r['source_file'] for r in train})} cours) "
          f"{dist(train)} -> {OUT_TRAIN}")
    print(f"         dont nouveaux cours : {dict(who)}")
    print(f"[merge] test fixe    : {len(test_rows)} phrases ({len({r['source_file'] for r in test_rows})} cours) "
          f"{dist(test_rows)} -> {OUT_TEST}")
    if leak:
        print(f"[merge] {leak} phrase(s) identique(s) ou presque à une phrase du test retirée(s) de l'entraînement")

    # accord IA / humaine sur la vérification (échantillon NON aléatoire : IMPORTANT IA + témoins)
    if VERIF.exists() and ai:
        v = json.loads(VERIF.read_text(encoding="utf-8"))
        lines = ["# Round 6 — vérification humaine de la pré-annotation IA", ""]
        pairs = []
        for group, ids in (("IA = IMPORTANT", v["important_ia"]), ("témoins (IA = NON)", v["temoins"])):
            sub = [(ai[i]["importance"], human[i]["importance"]) for i in ids if i in human]
            pairs += sub
            if sub:
                same = sum(a == b for a, b in sub)
                lines.append(f"- {group} : {len(sub)} vérifiées sur {len(ids)}, label IA confirmé {same} "
                             f"({100 * same / len(sub):.0f} %), corrigé {len(sub) - same}")
        if pairs:
            k = cohen_kappa([a for a, _ in pairs], [b for _, b in pairs])
            lines += ["", f"κ IA / humaine sur ces phrases : {k:.3f} ({interpret(k)}) — échantillon choisi "
                          "(toutes les IMPORTANT de l'IA + témoins), pas un échantillon aléatoire.", "",
                      confusion([a for a, _ in pairs], [b for _, b in pairs], LABELS),
                      "", "Les labels humains remplacent ceux de l'IA dans les données d'entraînement."]
            (DATA / "verification_report_v6.md").write_text("\n".join(lines), encoding="utf-8")
            print("\n" + "\n".join(lines))


# ── 3. sauvegarde / restauration du modèle ─────────────────────────────────────
def backup() -> None:
    if OLD.exists():
        print(f"[backup] {OLD} existe déjà : on garde cette copie (modèle d'AVANT le round 6)")
        return
    shutil.copytree(CURRENT, OLD)
    print(f"[backup] {CURRENT} -> {OLD}")


def restore() -> None:
    if not OLD.exists():
        raise SystemExit(f"Pas de copie {OLD}")
    for f in ("model.joblib", "metadata.json"):
        shutil.copy2(OLD / f, CURRENT / f)
    print(f"[restore] ancien modèle remis dans {CURRENT} (redémarre le service IA)")


# ── 4. comparaison sur le test fixe ────────────────────────────────────────────
def _scores(model, rows) -> list[float]:
    k = list(model.classes_).index("IMPORTANT")
    return [float(p[k]) for p in model.predict_proba(rows)]


def _evaluate(model, rows) -> dict:
    from sklearn.metrics import average_precision_score, roc_auc_score
    from app.ml.evaluation import compute_metrics
    y = [r["importance"] for r in rows]
    m = compute_metrics(y, list(model.predict(rows)), LABELS)
    s = _scores(model, rows)
    yb = [int(v == "IMPORTANT") for v in y]
    m["roc_auc"] = float(roc_auc_score(yb, s)) if 0 < sum(yb) < len(yb) else float("nan")
    m["avg_precision"] = float(average_precision_score(yb, s)) if sum(yb) else float("nan")
    by_doc = defaultdict(list)
    for r, sc in zip(rows, s):
        by_doc[r["source_file"]].append((sc, r["importance"] == "IMPORTANT"))
    for k in (5, 10):
        m[f"p@{k}"] = sum(sum(t for _, t in sorted(v, key=lambda x: -x[0])[:k]) / min(k, len(v))
                          for v in by_doc.values()) / len(by_doc)
    return m


def _bootstrap_diff(old, new, rows, n: int = 1000, seed: int = 7) -> tuple[float, float]:
    """IC 95 % de (F1 macro nouveau - ancien), en rééchantillonnant les COURS puis les phrases."""
    from sklearn.metrics import f1_score
    y = [r["importance"] for r in rows]
    po, pn = list(old.predict(rows)), list(new.predict(rows))
    docs = defaultdict(list)
    for i, r in enumerate(rows):
        docs[r["source_file"]].append(i)
    names = list(docs)
    rng, diffs = random.Random(seed), []
    for _ in range(n):
        idx = [i for d in (rng.choice(names) for _ in names) for i in rng.choices(docs[d], k=len(docs[d]))]
        yy = [y[i] for i in idx]
        if len(set(yy)) < 2:
            continue
        f = lambda p: f1_score(yy, [p[i] for i in idx], labels=LABELS, average="macro", zero_division=0)
        diffs.append(f(pn) - f(po))
    diffs.sort()
    return diffs[int(0.025 * len(diffs))], diffs[int(0.975 * len(diffs)) - 1]


def compare() -> None:
    import joblib
    if not OUT_TEST.exists():
        raise SystemExit(f"{OUT_TEST} absent : lance d'abord « merge »")
    if not OLD.exists():
        raise SystemExit(f"{OLD} absent : lance « backup » AVANT le réentraînement")
    rows = [r for r in read_dataset(OUT_TEST) if r.get("importance") in LABELS]
    old, new = joblib.load(OLD / "model.joblib"), joblib.load(CURRENT / "model.joblib")
    mo, mn = _evaluate(old, rows), _evaluate(new, rows)
    lo, hi = _bootstrap_diff(old, new, rows)
    meta_o = json.loads((OLD / "metadata.json").read_text(encoding="utf-8"))
    meta_n = json.loads((CURRENT / "metadata.json").read_text(encoding="utf-8"))
    imp = lambda m, k: m["per_class"]["IMPORTANT"][k]
    lines = [
        "# Round 6 — nouveaux cours : ancien vs nouveau modèle sur le MÊME test", "",
        f"Test fixe : **{len(rows)} phrases** de {len({r['source_file'] for r in rows})} cours jamais vus par "
        f"aucun des deux modèles ({', '.join(sorted({r['source_file'] for r in rows}))}), dont "
        f"{sum(r['importance'] == 'IMPORTANT' for r in rows)} IMPORTANT.", "",
        f"- ancien : `{meta_o.get('model')}` entraîné sur {meta_o['data']['n_train_total']} phrases",
        f"- nouveau : `{meta_n.get('model')}` entraîné sur {meta_n['data']['n_train_total']} phrases", "",
        "| Mesure | Ancien | Nouveau | Écart |", "|---|---|---|---|"]
    for label, a, b in [("F1 macro", mo["macro_f1"], mn["macro_f1"]),
                        ("F1 IMPORTANT", imp(mo, "f1"), imp(mn, "f1")),
                        ("Précision IMPORTANT", imp(mo, "precision"), imp(mn, "precision")),
                        ("Rappel IMPORTANT", imp(mo, "recall"), imp(mn, "recall")),
                        ("κ de Cohen", mo["kappa"], mn["kappa"]),
                        ("AUC ROC", mo["roc_auc"], mn["roc_auc"]),
                        ("Précision moyenne (AP)", mo["avg_precision"], mn["avg_precision"]),
                        ("Précision des 5 premières / cours", mo["p@5"], mn["p@5"]),
                        ("Précision des 10 premières / cours", mo["p@10"], mn["p@10"])]:
        lines.append(f"| {label} | {a:.3f} | {b:.3f} | {b - a:+.3f} |")
    better = lo > 0
    worse = hi < 0
    verdict = ("le nouveau modèle est **meilleur** (l'intervalle ne contient pas 0)" if better else
               "le nouveau modèle est **moins bon** : `python -m app.nlp.new_courses restore`" if worse else
               "écart **non significatif** (l'intervalle contient 0) : plus de cours ou de phrases de test aideraient")
    lines += ["", f"Écart de F1 macro, intervalle de confiance à 95 % (bootstrap par cours) : "
                  f"[{lo:+.3f} ; {hi:+.3f}] — {verdict}.", "",
              "Matrices de confusion (lignes = réel IMPORTANT / NON, colonnes = prédit) : "
              f"ancien {mo['confusion']}, nouveau {mn['confusion']}."]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"\n[compare] rapport -> {REPORT}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Round 6 : ajout de nouveaux cours annotés.")
    ap.add_argument("step", choices=["prepare", "tool", "merge", "backup", "compare", "restore"])
    ap.add_argument("--test", default=",".join(TEST_COURSES),
                    help="cours de test (morceaux du nom de fichier, séparés par des virgules)")
    ap.add_argument("--exclude", default=",".join(EXCLUDE))
    ap.add_argument("--force", action="store_true", help="prepare : refaire la liste des phrases")
    a = ap.parse_args()
    test = [x.strip() for x in a.test.split(",") if x.strip()]
    if a.step == "prepare":
        prepare(test, [x.strip() for x in a.exclude.split(",") if x.strip()], a.force)
    elif a.step == "tool":
        short_tool(test)
    elif a.step == "merge":
        merge(test)
    elif a.step == "backup":
        backup()
    elif a.step == "compare":
        compare()
    else:
        restore()


if __name__ == "__main__":
    main()
