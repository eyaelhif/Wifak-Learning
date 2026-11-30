# -*- coding: utf-8 -*-
"""Vérifie que l'environnement .venv fait tourner TOUT le service (outil de dev).

    .venv\\Scripts\\python -m scripts.check_env
"""
import importlib
import sys
import traceback
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CHECKS = [
    ("pydantic", "import pydantic; print(pydantic.VERSION)"),
    ("pydantic-settings / config", "from app.core.config import settings; print(settings.app_name if hasattr(settings,'app_name') else 'ok')"),
    ("FastAPI : application complète", "from app.main import app; print(len(app.routes), 'routes')"),
    ("OpenCV", "import cv2; print(cv2.__version__)"),
    ("PyMuPDF", "import fitz; print(fitz.VersionBind)"),
    ("Tesseract", "import pytesseract; from app.core.config import settings;"
                  " pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd or 'tesseract';"
                  " print(pytesseract.get_tesseract_version())"),
    ("PaddleOCR (import)", "import paddleocr; print(getattr(paddleocr, '__version__', 'ok'))"),
    ("LlamaIndex (chatbot)", "import llama_index.core; print(llama_index.core.__version__)"),
    ("LangGraph (agent)", "import langgraph; print('ok')"),
    ("scikit-learn", "import sklearn; print(sklearn.__version__)"),
    ("Docling : options", "from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractCliOcrOptions;"
                          " PdfPipelineOptions(); print('ok')"),
    ("Docling : convertisseur", "from docling.document_converter import DocumentConverter; print('ok')"),
    ("Docling : téléchargeur", "from docling.utils.model_downloader import download_models; print('ok')"),
]

ok = 0
lines = []
for name, code in CHECKS:
    try:
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            exec(code, {})
        lines.append(f"[OK]    {name:32s} {buf.getvalue().strip()}")
        print(lines[-1])
        ok += 1
    except Exception as exc:  # noqa: BLE001
        last = traceback.format_exc().strip().splitlines()[-1]
        lines.append(f"[ECHEC] {name:32s} {last[:300]}")
        print(lines[-1])
lines.append(f"{ok}/{len(CHECKS)} vérifications réussies")
print("\n" + lines[-1])
out = Path(__file__).resolve().parents[1] / "models" / "check_env.txt"
out.write_text("\n".join(lines), encoding="utf-8")
