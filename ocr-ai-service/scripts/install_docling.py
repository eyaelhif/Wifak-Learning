# -*- coding: utf-8 -*-
"""Installe dans .venv une version de Docling COMPATIBLE avec le service.

Pourquoi : les versions récentes de Docling déclarent des champs « computed_field
deprecated » que pydantic 2.9 ne sait pas construire (AttributeError:
force_full_page_ocr), et pydantic ne peut pas monter au-delà de 2.9 sans casser
le chatbot (llama-index-core 0.12.3 exige pydantic < 2.10).

Ce script (une seule fois, avec Internet) :
  1. liste les versions de Docling publiées ;
  2. cherche (par dichotomie, en ne téléchargeant que le code de Docling,
     quelques centaines de Ko par essai) la version la plus récente SANS ce
     type de champ ;
  3. retire Docling 2.145 et installe cette version, en FIGEANT les paquets du
     service (pydantic 2.9.2, FastAPI, LlamaIndex, OpenCV 4.10, Paddle, numpy) ;
  4. remet OpenCV 4.10 (contrib) et lance scripts.check_env.

    .venv\\Scripts\\python -m scripts.install_docling              (version vérifiée, 2.125.0)
    .venv\\Scripts\\python -m scripts.install_docling --chercher   (cherche la plus récente compatible)
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import zipfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
LOG = ROOT / "models" / "install_docling.log"
PINNED = "2.125.0"  # version vérifiée avec pydantic 2.9.2 (requirements-docling.txt)
_DEPRECATED_COMPUTED = re.compile(r"@computed_field\(\s*(?:#[^\n]*)?\s*deprecated\s*=", re.S)


def log(msg: str) -> None:
    print(msg, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(msg + "\n")


def pip(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    cmd = [PY, "-m", "pip", *args, "--disable-pip-version-check"]
    log("$ pip " + " ".join(args))
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        log(res.stdout[-3000:] + "\n" + res.stderr[-3000:])
        if check:
            raise SystemExit(f"Échec de : pip {' '.join(args)}")
    return res


def versions() -> list[tuple[int, ...]]:
    out = pip("index", "versions", "docling").stdout
    m = re.search(r"Available versions:\s*(.+)", out)
    if not m:
        raise SystemExit("Impossible de lister les versions de Docling :\n" + out)
    vs = []
    for v in m.group(1).split(","):
        v = v.strip()
        if re.fullmatch(r"2\.\d+\.\d+", v):
            vs.append(tuple(int(x) for x in v.split(".")))
    return sorted(vs)


def _wheel_source(pkg: str, ver: str, tmp: Path) -> tuple[str | None, list[str]]:
    """Code de pipeline_options.py et dépendances du paquet `pkg==ver`."""
    d = tmp / f"{pkg}-{ver}"
    d.mkdir(exist_ok=True)
    pip("download", f"{pkg}=={ver}", "--no-deps", "--only-binary=:all:", "-d", str(d), "-q")
    wheels = list(d.glob("*.whl"))
    if not wheels:
        return None, []
    with zipfile.ZipFile(wheels[0]) as z:
        src = None
        for name in z.namelist():
            if name.endswith("docling/datamodel/pipeline_options.py"):
                src = z.read(name).decode("utf-8", "replace")
        meta = next((n for n in z.namelist() if n.endswith(".dist-info/METADATA")), None)
        reqs = []
        if meta:
            reqs = [ln.split(":", 1)[1].strip() for ln in z.read(meta).decode("utf-8", "replace").splitlines()
                    if ln.startswith("Requires-Dist:")]
    return src, reqs


def compatible(ver: str, tmp: Path) -> bool:
    src, reqs = _wheel_source("docling", ver, tmp)
    if src is None:
        # Versions récentes : le code est dans « docling-slim ».
        if any(r.startswith("docling-slim") for r in reqs):
            src, _ = _wheel_source("docling-slim", ver, tmp)
    if src is None:
        log(f"  {ver} : code introuvable, version ignorée")
        return False
    ok = not _DEPRECATED_COMPUTED.search(src)
    log(f"  {ver} : {'compatible' if ok else 'incompatible (computed_field deprecated)'}")
    return ok


def main() -> int:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("", encoding="utf-8")
    if "--chercher" not in sys.argv:
        # Par défaut : la version déjà vérifiée (requirements-docling.txt).
        return install(PINNED)
    vs = versions()
    log(f"{len(vs)} versions de Docling 2.x publiées ({'.'.join(map(str, vs[0]))} … {'.'.join(map(str, vs[-1]))})")
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        lo, hi, best = 0, len(vs) - 1, None
        # Dichotomie : les versions anciennes sont compatibles, les récentes non.
        while lo <= hi:
            mid = (lo + hi) // 2
            v = ".".join(map(str, vs[mid]))
            if compatible(v, tmp):
                best, lo = v, mid + 1
            else:
                hi = mid - 1
    if not best:
        log("Aucune version compatible trouvée.")
        return 2
    return install(best)


def install(best: str) -> int:
    log(f"\nVersion retenue : docling=={best}")

    # Paquets du service figés pendant l'installation.
    keep = ["pydantic", "fastapi", "starlette", "llama-index-core", "numpy", "paddlepaddle", "paddleocr",
            "paddlex", "PyMuPDF", "scikit-learn", "langgraph", "langchain-core"]
    lines = ["pydantic==2.9.2", "opencv-python-headless==4.10.0.84", "opencv-contrib-python==4.10.0.84",
             "opencv-python==4.10.0.84"]
    for name in keep:
        try:
            if name != "pydantic":
                lines.append(f"{name}=={metadata.version(name)}")
        except metadata.PackageNotFoundError:
            pass
    constraints = ROOT / "models" / "docling_constraints.txt"
    constraints.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log("Contraintes : " + ", ".join(lines))

    pip("uninstall", "-y", "docling", "docling-slim", check=False)
    pip("install", f"docling=={best}", "-c", str(constraints))
    # OpenCV : une seule version de cv2 (4.10 contrib, celle de l'OCR).
    pip("uninstall", "-y", "opencv-python-headless", check=False)
    pip("install", "--force-reinstall", "--no-deps", "opencv-contrib-python==4.10.0.84")
    log("\nInstallation terminée. Vérification de l'environnement :")
    res = subprocess.run([PY, "-m", "scripts.check_env"], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    log(res.stdout[-4000:] + res.stderr[-2000:])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
