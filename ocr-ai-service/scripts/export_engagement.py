# -*- coding: utf-8 -*-
"""Export des traces RÉELLES d'engagement (table learning_events) pour l'évaluation des profils.

    .venv\\Scripts\\python -m scripts.export_engagement

- Les séances du jeu de démonstration (« demo-… ») sont exclues : seules les traces de vrais comptes sont exportées.
- Les identifiants d'apprenants sont PSEUDONYMISÉS (800001, 800002…) : le fichier ne contient ni nom ni
  identifiant de la plateforme. La table de correspondance n'est pas écrite.
- Sortie : data/engagement/reel_export.csv (dossier ignoré par git). Ne pas partager ce fichier hors du poste.
"""
from __future__ import annotations

import json
from pathlib import Path

from app.engagement.events import from_mysql

OUT = Path("data/engagement/reel_export.csv")


def main() -> None:
    ev = from_mysql()
    real = ev[~ev["session_id"].astype(str).str.startswith("demo-")].copy()
    pseudo = {u: 800_001 + i for i, u in enumerate(sorted(real["user_id"].unique()))}
    real["user_id"] = real["user_id"].map(pseudo)
    # identifiant de séance réécrit aussi (il contient parfois l'identifiant de l'apprenant)
    sess = {s: f"reel-{i:05d}" for i, s in enumerate(real["session_id"].unique())}
    real["session_id"] = real["session_id"].map(sess)
    real["meta"] = real["meta"].map(lambda m: json.dumps(m, ensure_ascii=False))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    real.to_csv(OUT, index=False)
    per_user = real.groupby("user_id")["session_id"].nunique()
    print(f"Export : {OUT}")
    print(f"  {len(real)} événements, {real['session_id'].nunique()} séances, {len(per_user)} apprenants réels, "
          f"{real['course_id'].nunique()} cours")
    print(f"  séances par apprenant : {sorted(per_user.tolist(), reverse=True)}")
    print(f"  (séances de démonstration exclues : {ev['session_id'].astype(str).str.startswith('demo-').groupby(ev['session_id']).first().sum()})")


if __name__ == "__main__":
    main()
