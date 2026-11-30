# -*- coding: utf-8 -*-
"""Préparation HORS LIGNE de Docling (à lancer UNE seule fois, avec Internet).

Télécharge dans `models/docling` (réglage DOCLING_ARTIFACTS_PATH) uniquement les
modèles utilisés par Wifak Learning : mise en page (titres, paragraphes, listes,
images, ordre de lecture) et structure des tableaux. Ensuite, le service
n'accède plus jamais à Internet pour Docling : il impose HF_HUB_OFFLINE=1 et
refuse d'utiliser Docling si les modèles ne sont pas déjà présents.

    .venv\\Scripts\\python -m scripts.prepare_docling
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    from app.core.config import settings

    target = Path(getattr(settings, "docling_artifacts_path", None) or "models/docling")
    if not target.is_absolute():
        target = ROOT / target
    target.mkdir(parents=True, exist_ok=True)
    try:
        from docling.utils.model_downloader import download_models
    except ImportError:
        print("Docling n'est pas installé : .venv\\Scripts\\python -m pip install docling")
        return 1
    options = dict(output_dir=target, progress=True, with_layout=True, with_tableformer=True,
                   with_code_formula=False, with_picture_classifier=False, with_easyocr=False,
                   with_rapidocr=False)
    log = ROOT / "models" / "docling_prepare.log"
    try:
        try:
            download_models(**options)
        except TypeError:
            # Versions de Docling aux options différentes : on garde l'essentiel.
            download_models(output_dir=target, progress=True)
    except Exception as exc:  # noqa: BLE001
        import traceback
        log.write_text(traceback.format_exc(), encoding="utf-8")
        print(f"ÉCHEC du téléchargement : {type(exc).__name__}: {exc}")
        print(f"Détail complet : {log}")
        return 2
    files = [f for f in target.rglob("*") if f.is_file()]
    log.write_text(f"OK {len(files)} fichiers\n" + "\n".join(str(f.relative_to(target)) for f in files),
                   encoding="utf-8")
    if not files:
        print("ÉCHEC : aucun fichier téléchargé.")
        return 2
    print(f"Modèles Docling prêts dans : {target}")
    for item in sorted(target.iterdir()):
        print("  -", item.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
