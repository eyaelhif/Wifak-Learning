# -*- coding: utf-8 -*-
"""Non-régression du quiz : compare deux mesures de scripts.audit_quiz (questions validées ET choisies).

Seul le CONTENU du quiz est comparé (questions générées, rejets, validées, choisies ; et les rejetées
quand les deux mesures les ont enregistrées). Les conditions (date, moteur de sens, modèles Ollama,
empreinte du module, entrées) ne font pas partie de la comparaison mais sont SIGNALÉES quand elles
diffèrent : deux exécutions faites dans des conditions différentes ne sont pas comparables sans le dire.

    .venv\\Scripts\\python -m scripts.compare_audit apres_pc apres_C_pc
Code de sortie : 0 = identiques, 1 = différents.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data" / "quiz_eval"
CONTENT = ("name", "generated", "valid", "rejections", "valid_items", "chosen")


def canonical(course: dict, with_rejected: bool) -> dict:
    out = {k: course.get(k) for k in CONTENT}
    if with_rejected:
        out["rejected_items"] = course.get("rejected_items")
    return out


def conditions_diff(a: dict, b: dict) -> list[str]:
    """Différences de conditions (rien n'est comparé si une mesure ancienne ne les a pas enregistrées)."""
    notes = []
    ma, mb = a.get("manifest") or {}, b.get("manifest") or {}
    if not ma or not mb:
        notes.append("conditions non enregistrées dans au moins une mesure (mesure antérieure à l'étape 0)")
    else:
        for key, label in (("empreinte_module", "version du module"), ("empreinte_entrees", "cours d'entrée"),
                           ("semantic_impose", "moteur de sens imposé")):
            if ma.get(key) != mb.get(key):
                notes.append(f"{label} différent(e) : {ma.get(key)} / {mb.get(key)}")
        if (ma.get("reglages") or {}) != (mb.get("reglages") or {}):
            notes.append(f"réglages différents : {ma.get('reglages')} / {mb.get('reglages')}")
        oa, ob = (ma.get("ollama") or {}).get("modeles"), (mb.get("ollama") or {}).get("modeles")
        if oa != ob:
            notes.append(f"modèles Ollama différents : {oa} / {ob}")
    for ca, cb in zip(a["courses"], b["courses"]):
        ea, eb = (ca.get("conditions") or {}).get("semantic_engine"), (cb.get("conditions") or {}).get("semantic_engine")
        if ea and eb and ea != eb:
            notes.append(f"moteur de sens différent pour {ca['name']} : {ea} / {eb}")
    return notes


def compare(a: dict, b: dict) -> tuple[bool, list[str]]:
    with_rej = all("rejected_items" in c for c in a["courses"] + b["courses"])
    lines = []
    if [c["name"] for c in a["courses"]] != [c["name"] for c in b["courses"]]:
        return False, ["cours différents : comparaison impossible"]
    same = True
    for ca, cb in zip(a["courses"], b["courses"]):
        if json.dumps(canonical(ca, with_rej), sort_keys=True) != json.dumps(canonical(cb, with_rej), sort_keys=True):
            same = False
            qa = {q["question_id"]: q for q in ca["valid_items"]}
            qb = {q["question_id"]: q for q in cb["valid_items"]}
            lines.append(f"DIFFÉRENT : {ca['name']} — disparues {sorted(set(qa) - set(qb))}, nouvelles "
                         f"{sorted(set(qb) - set(qa))}, modifiées {[k for k in set(qa) & set(qb) if qa[k] != qb[k]]}")
    return same, lines


def main() -> None:
    a, b = (json.loads((ROOT / f"audit_{t}.json").read_text(encoding="utf-8")) for t in sys.argv[1:3])
    same, lines = compare(a, b)
    notes = conditions_diff(a, b)
    for n in notes:
        print("CONDITIONS :", n)
    if same:
        print(f"IDENTIQUES : {len(a['courses'])} cours, {sum(len(c['valid_items']) for c in a['courses'])} questions "
              f"validées, {sum(len(c['chosen']) for c in a['courses'])} choisies"
              + ("" if all("rejected_items" in c for c in a["courses"] + b["courses"]) else
                 " (rejetées non comparées : absentes d'une mesure)"))
        return
    print("\n".join(lines))
    sys.exit(1)


if __name__ == "__main__":
    main()
