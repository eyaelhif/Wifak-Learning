# -*- coding: utf-8 -*-
"""Mesure de l'OCR : taux d'erreur par caractère (CER) et par mot (WER).

Problème : pour mesurer un OCR, il faut le texte EXACT de chaque page (la « vérité »).
Le recopier à la main est long. Astuce utilisée ici : les PDF NUMÉRIQUES déjà importés sur
la plateforme contiennent leur texte exact (couche texte). On rend chaque page en image, on
la passe dans la MÊME chaîne OCR que les pages scannées (prétraitement OpenCV + Tesseract,
OCRService._ocr_image), et on compare le résultat au texte exact.

Trois conditions :
  1. « image nette »  : la page rendue à 300 dpi, sans défaut (borne haute) ;
  2. « scan simulé »  : 200 dpi, légère rotation, flou, bruit, compression JPEG, niveaux de gris
                         (imite un scanner de bureau ; ce n'est PAS un vrai scan) ;
  3. « scan simulé + correction LLM » (option --llm) : la sortie 2 corrigée par Ollama,
                         comme sur la plateforme quand la confiance est < 95 %.

Métriques (texte normalisé : Unicode NFKC, espaces et guillemets uniformisés) :
  - CER = distance d'édition (caractères) / longueur du texte exact — sensible à l'ORDRE de
    lecture : une diapositive en colonnes lue dans un autre ordre gonfle le CER ;
  - WER = la même chose sur les mots ;
  - rappel / précision des mots (sans tenir compte de l'ordre) : part des mots du texte exact
    retrouvés, part des mots lus qui existent vraiment.
Intervalles de confiance à 95 % par bootstrap sur les DOCUMENTS.

    python -m app.evaluation.ocr_eval                       # 2 conditions, jusqu'à 60 pages
    python -m app.evaluation.ocr_eval --llm --max-pages 30  # + correction LLM (lent)
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import random
import re
import time
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "models" / "ocr"
MAX_CHARS = 3000          # texte comparé par page (au-delà : coupé, pour garder un calcul rapide)


# --------------------------------------------------------------------------- texte
_QUOTES = str.maketrans({"’": "'", "‘": "'", "`": "'", "“": '"', "”": '"', "«": '"', "»": '"',
                         "–": "-", "—": "-", "‐": "-", "‑": "-", "•": " ", "▪": " ", "►": " ", " ": " "})


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "").translate(_QUOTES)
    t = re.sub(r"-\n(\w)", r"\1", t)              # mot coupé en fin de ligne
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def edit_distance(a, b) -> int:
    """Distance de Levenshtein, ligne par ligne avec numpy (exacte).
    row[j] = min(prev[j] + 1, prev[j-1] + coût, row[j-1] + 1) ; le dernier terme se calcule
    d'un coup : row = minimum.accumulate(tmp - j) + j."""
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    if isinstance(b, str):
        bb = np.frombuffer(b.encode("utf-32-le"), dtype=np.uint32)
    else:
        voc = {w: i for i, w in enumerate(set(a) | set(b))}
        bb = np.array([voc[w] for w in b], dtype=np.uint32)
        a = [voc[w] for w in a]
    idx = np.arange(len(bb) + 1)
    prev = idx.copy()
    for i, ca in enumerate(a, 1):
        ca = ord(ca) if isinstance(ca, str) else ca
        cost = (bb != ca).astype(np.int64)
        tmp = np.empty_like(prev)
        tmp[0] = i
        tmp[1:] = np.minimum(prev[1:] + 1, prev[:-1] + cost)
        prev = np.minimum.accumulate(tmp - idx) + idx
    return int(prev[-1])


def page_scores(reference: str, hypothesis: str) -> dict:
    ref, hyp = normalize(reference)[:MAX_CHARS], normalize(hypothesis)[:int(MAX_CHARS * 1.5)]
    rw, hw = words(ref), words(hyp)
    cer = edit_distance(ref, hyp) / max(len(ref), 1)
    wer = edit_distance(rw, hw) / max(len(rw), 1)
    cr, ch = Counter(rw), Counter(hw)
    common = sum((cr & ch).values())
    return {"cer": min(cer, 1.5), "wer": min(wer, 1.5), "rappel_mots": common / max(len(rw), 1),
            "precision_mots": common / max(len(hw), 1), "n_car": len(ref), "n_mots": len(rw)}


# --------------------------------------------------------------------------- scan simulé
def simulate_scan(image: Image.Image, rng: random.Random) -> Image.Image:
    """Dégradations d'un scanner de bureau : 200 dpi, rotation ±1,2°, flou, bruit, JPEG q=55."""
    img = image.convert("L")
    w, h = img.size
    img = img.resize((int(w * 2 / 3), int(h * 2 / 3)), Image.BILINEAR)          # 300 -> 200 dpi
    img = img.rotate(rng.uniform(-1.2, 1.2), resample=Image.BILINEAR, expand=False, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.4, 0.9)))
    arr = np.asarray(img, dtype=np.float32)
    arr = arr * rng.uniform(0.85, 0.95) + rng.uniform(5, 20)                      # contraste, papier gris
    arr += np.random.default_rng(rng.randrange(1 << 30)).normal(0, 8, arr.shape)  # grain
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=55)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


# --------------------------------------------------------------------------- pages
def find_pdfs(upload_dir: Path, results_dir: Path) -> list[tuple[str, Path]]:
    """Un PDF par nom de fichier d'origine (les mêmes cours ont parfois été importés plusieurs fois)."""
    names = {}
    for f in results_dir.glob("*.json"):
        try:
            meta = json.loads(f.read_text(encoding="utf-8")).get("metadata") or {}
        except Exception:  # noqa: BLE001
            continue
        if meta.get("filename"):
            names[f.stem] = meta["filename"]
    out, seen = [], set()
    for pdf in sorted(upload_dir.glob("*/*.pdf")):
        name = names.get(pdf.parent.name, pdf.parent.name)
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append((name, pdf))
    return out


def sample_pages(pdfs, max_pages: int, per_doc: int, seed: int):
    """Pages avec une vraie couche texte (≥ 200 caractères), au plus `per_doc` par document."""
    import fitz
    rng = random.Random(seed)
    chosen = []
    for name, path in pdfs:
        try:
            doc = fitz.open(path)
        except Exception:  # noqa: BLE001
            continue
        ok = [i for i in range(len(doc)) if len(normalize(doc[i].get_text("text"))) >= 200]
        for i in sorted(rng.sample(ok, min(per_doc, len(ok)))):
            chosen.append((name, path, i))
        doc.close()
    rng.shuffle(chosen)
    return chosen[:max_pages]


def bootstrap_mean(values: np.ndarray, groups: np.ndarray, n: int = 2000, seed: int = 0):
    rng = np.random.default_rng(seed)
    keys = np.unique(groups)
    by = {k: values[groups == k] for k in keys}
    means = []
    for _ in range(n):
        pick = rng.choice(keys, size=len(keys), replace=True)
        means.append(np.concatenate([by[k] for k in pick]).mean())
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def run(max_pages: int, per_doc: int, use_llm: bool, seed: int) -> dict:
    import fitz
    from app.core.config import settings
    from app.services.ocr_service import OCRService

    t0 = time.time()
    ocr = OCRService()
    improver = None
    if use_llm:
        from app.services.ocr_improver_service import OcrTextImproverService
        improver = OcrTextImproverService()
    pdfs = find_pdfs(ROOT / settings.upload_dir, ROOT / settings.results_dir)
    pages = sample_pages(pdfs, max_pages, per_doc, seed)
    print(f"{len(pdfs)} PDF distincts, {len(pages)} pages tirées au hasard", flush=True)
    if not pages:
        raise SystemExit("Aucune page avec une couche texte trouvée dans storage/uploads : importez d'abord des PDF.")
    rng = random.Random(seed)
    rows = []
    for k, (name, path, i) in enumerate(pages, 1):
        doc = fitz.open(path)
        page = doc[i]
        reference = page.get_text("text")
        clean_img = ocr._render_page(page, settings.pdf_dpi)
        doc.close()
        text_clean, conf_clean = ocr._ocr_image(clean_img, i + 1)
        scan_img = simulate_scan(clean_img, rng)
        text_scan, conf_scan = ocr._ocr_image(scan_img, i + 1)
        row = {"document": name, "page": i + 1, "confiance_nette": round(conf_clean, 1),
               "confiance_scan": round(conf_scan, 1)}
        for cond, text in (("nette", text_clean), ("scan", text_scan)):
            for m, v in page_scores(reference, text).items():
                row[f"{m}_{cond}"] = v
        if improver is not None:
            fixed = asyncio.run(improver.improve(text_scan)) or text_scan
            for m, v in page_scores(reference, fixed).items():
                row[f"{m}_llm"] = v
        rows.append(row)
        print(f"  [{k}/{len(pages)}] {name[:40]} p.{i + 1} : CER nette {row['cer_nette']:.3f}, "
              f"scan {row['cer_scan']:.3f}" + (f", LLM {row['cer_llm']:.3f}" if improver else ""), flush=True)

    conds = [("nette", "Image nette (300 dpi)"), ("scan", "Scan simulé")] + \
            ([("llm", "Scan simulé + correction LLM")] if improver else [])
    groups = np.array([r["document"] for r in rows])
    summary = {}
    for c, label in conds:
        summary[c] = {"label": label}
        for m in ("cer", "wer", "rappel_mots", "precision_mots"):
            v = np.array([r[f"{m}_{c}"] for r in rows], dtype=float)
            summary[c][m] = float(v.mean())
            summary[c][m + "_mediane"] = float(np.median(v))
            summary[c][m + "_ic"] = bootstrap_mean(v, groups)
    res = {"date": datetime.now().isoformat(timespec="seconds"), "n_pages": len(rows),
           "n_documents": int(len(set(groups))), "langues": settings.tesseract_langs, "dpi": settings.pdf_dpi,
           "llm": settings.ollama_model if improver else None, "resultats": summary,
           "duree_s": round(time.time() - t0, 1)}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(OUT_DIR / "pages.csv", "w", encoding="utf-8-sig") as f:
        cols = list(rows[0].keys()) if rows else []
        f.write(";".join(cols) + "\n")
        for r in rows:
            f.write(";".join(str(round(r[c], 4)) if isinstance(r[c], float) else str(r[c]).replace(";", ",")
                             for c in cols) + "\n")
    (OUT_DIR / "report.md").write_text(report(res, rows), encoding="utf-8")
    print(f"terminé en {res['duree_s']} s -> {OUT_DIR / 'report.md'}")
    return res


def _p(x):
    return f"{100 * x:.1f} %".replace(".", ",")


def report(res: dict, rows: list) -> str:
    S = res["resultats"]
    L = ["# Mesure de l'OCR (Tesseract + prétraitement OpenCV)", "",
         f"Généré le {res['date'][:16].replace('T', ' ')} · {res['n_pages']} pages de {res['n_documents']} documents · "
         f"langues {res['langues']} · {res['dpi']} dpi", "",
         "Vérité : le texte exact des PDF numériques de la plateforme (couche texte). Chaque page est rendue en image "
         "puis lue par la même chaîne OCR que les pages scannées. Le « scan simulé » ajoute les défauts d'un scanner "
         "(200 dpi, rotation, flou, bruit, JPEG) : ce n'est pas un vrai scan.", "",
         "| Condition | CER [IC 95 %] | WER [IC 95 %] | Mots retrouvés | Mots lus corrects |",
         "|---|---|---|---|---|"]
    for c in S.values():
        L.append(f"| {c['label']} | {_p(c['cer'])} [{_p(c['cer_ic'][0])} ; {_p(c['cer_ic'][1])}] | "
                 f"{_p(c['wer'])} [{_p(c['wer_ic'][0])} ; {_p(c['wer_ic'][1])}] | {_p(c['rappel_mots'])} | "
                 f"{_p(c['precision_mots'])} |")
    L += ["", "Médianes (une page typique) : " + " · ".join(
        f"{c['label']} CER {_p(c['cer_mediane'])}" for c in S.values()) + ".", "",
          "## Comment lire", "",
          "- CER 2 % = environ 2 caractères faux sur 100. Il dépend de l'ordre de lecture : sur une diapositive à "
          "plusieurs blocs, un ordre différent du PDF compte comme des erreurs alors que les mots sont justes. "
          "« Mots retrouvés » ne dépend pas de l'ordre.",
          "- Sur la plateforme, un PDF numérique n'utilise PAS l'OCR (texte exact lu directement) : ces chiffres "
          "concernent les pages scannées et les images.", "",
          "## Pages les plus difficiles (scan simulé)", "", "| Document | Page | CER scan | Mots retrouvés |", "|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: -r["cer_scan"])[:5]:
        L.append(f"| {r['document'][:50]} | {r['page']} | {_p(r['cer_scan'])} | {_p(r['rappel_mots_scan'])} |")
    L += ["", "Détail par page : `models/ocr/pages.csv`.", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--max-pages", type=int, default=60)
    ap.add_argument("--per-doc", type=int, default=3)
    ap.add_argument("--llm", action="store_true", help="ajoute la correction par le LLM (Ollama doit tourner)")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    run(a.max_pages, a.per_doc, a.llm, a.seed)


if __name__ == "__main__":
    main()
