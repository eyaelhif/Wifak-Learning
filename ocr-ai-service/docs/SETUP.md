# Installation et demarrage

## 1. Installation locale Windows

Installer Tesseract OCR avec les langues francais et anglais.

Installer Poppler puis ajouter le dossier `bin` au `PATH`.

## 2. Environnement Python

```powershell
cd <dossier du projet>\ocr-ai-service
py -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Version de Python testée : 3.12 (Windows).

### 2 bis. Document du lecteur de cours (Docling) — recommandé

Le lecteur de cours du frontoffice utilise un document hiérarchique construit par
Docling + PyMuPDF. Sans Docling, le service fonctionne quand même (la chaîne OCR
actuelle construit le document), mais avec moins de fidélité (tableaux et code
gardés en images).

```powershell
.\.venv\Scripts\python -m scripts.install_docling     # Docling 2.125 compatible, sans toucher aux autres paquets
.\.venv\Scripts\python -m scripts.prepare_docling     # modèles dans models\docling (une seule fois, avec Internet)
.\.venv\Scripts\python -m scripts.check_env           # 13 vérifications réussies attendues
```

Versions et explications : `requirements-docling.txt`. Ensuite, aucun accès à
Internet n'est nécessaire pour traiter un cours.

### 2 ter. Reproduire exactement l'environnement testé

`requirements-lock.txt` liste toutes les versions installées sur le PC de
développement (y compris PaddleOCR, LlamaIndex, Docling) :

```powershell
.\.venv\Scripts\python -m pip install -r requirements-lock.txt
.\.venv\Scripts\python -m scripts.check_env
```

Points d'attention :
- `pydantic` est figé à 2.9.2 (chatbot LlamaIndex 0.12.3 : < 2.10 ; Docling : > 2.7) ;
- un seul OpenCV doit fournir `cv2` : `opencv-python` / `opencv-contrib-python` 4.10.0.84,
  pas `opencv-python-headless` (installé par Docling, retiré par `install_docling`).

### 2 quater. Tests

```powershell
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest tests/test_course_document.py tests/test_ocr_headings.py -q
```

Si `python` ou `py` pointe vers une installation Windows Store cassee, installer Python depuis python.org puis rouvrir le terminal.

## 3. Demarrer l'API

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
```

Documentation Swagger:

```text
http://localhost:8001/docs
```

Healthcheck:

```text
http://localhost:8001/api/v1/health
```

## 4. Test rapide avec curl

```powershell
curl.exe -X POST "http://localhost:8001/api/v1/courses/analyze" `
  -F "file=@C:\chemin\cours.pdf" `
  -F "source_course_id=1" `
  -F "created_by=admin"
```

## 5. Demarrage Docker

```powershell
docker compose up --build
```
