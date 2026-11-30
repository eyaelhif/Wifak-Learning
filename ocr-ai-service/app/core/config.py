from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "Wifak OCR AI Service"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8001
    log_level: str = "INFO"

    upload_dir: Path = Path("storage/uploads")
    results_dir: Path = Path("storage/results")
    vector_dir: Path = Path("storage/vectorstores")
    max_upload_size_mb: int = 50

    tesseract_cmd: str | None = Field(default=None)
    tesseract_langs: str = "fra+eng"
    pdf_dpi: int = 300
    poppler_path: str | None = Field(default=None)

    # ── OCR / extraction de texte ──
    # Privilégier la couche texte native des PDF numériques (diapositives exportées)
    # au lieu de l'OCR : c'est exact à 100% et sans erreur de reconnaissance.
    prefer_pdf_text_layer: bool = True
    # Nombre minimal de caractères "propres" sur une page pour considérer que la
    # couche texte native est exploitable (sinon on bascule sur l'OCR image).
    min_chars_for_text_layer: int = 60
    # Segmentation de page Tesseract : 3 = automatique (mieux pour diapositives
    # multi-colonnes que 6 qui suppose un bloc de texte uniforme).
    tesseract_psm: int = 3
    # Moteur de lecture des pages SANS couche texte (scans, photos, captures) :
    # "tesseract" ou "paddle" (PaddleOCR, à installer : pip install paddlepaddle paddleocr).
    # La détection des titres, du texte, des figures et des logos est la même pour les deux.
    ocr_engine: str = "tesseract"
    # Langue des modèles PaddleOCR ("fr" = alphabet latin avec accents).
    paddle_lang: str = "fr"
    # Modèle de détection des lignes de PaddleOCR ("mobile" : ~20 s/page sur ce PC ;
    # le modèle "server" par défaut de PaddleOCR prend plusieurs minutes par page).
    paddle_det_model: str = "PP-OCRv5_mobile_det"
    # Mise en page PaddleOCR (PP-DocLayout) en plus de la lecture : étiquette titres,
    # texte, images, tableaux, en-têtes. Facultatif (≈6 s/page), voir
    # models/ocr/comparaison_moteurs.md pour les mesures.
    ocr_layout: bool = False
    # Titres des PDF numériques (OCR 4) : un caractère de code seul sur sa ligne
    # (« } », « ) », « ; ») n'est pas une puce ; un intitulé en ITALIQUE un peu
    # plus grand que le texte est un sous-titre et n'est plus collé au paragraphe
    # qui le suit. False = comportement précédent (comparaison avant/après).
    title_fixes_v2: bool = True
    # Pages scannées (OCR 5) : page tournée redressée (détection d'orientation
    # Tesseract, seulement si la lecture est mauvaise) et texte clair sur un
    # encadré / bandeau foncé relu en négatif.
    # False = comportement précédent (comparaison avant/après).
    ocr_scan_fixes: bool = True
    # Pages scannées (OCR 6, app/services/ocr/template_mask.py) : logo et décors répétés dans les
    # coins de la majorité des pages (et puce colorée devant le titre) effacés avant la lecture ;
    # puces « • » repérées dans l'image (ou lues « * », « + », « e ») ; rangée de logos en bas de
    # page écartée. False = comportement précédent (comparaison avant/après).
    ocr_template_mask: bool = True
    # Mauvaises réponses du quiz : proximité de SENS entre la bonne réponse et les termes du cours
    # (« ollama » = modèle d'embeddings du chatbot via Ollama, « spacy » = vecteurs de mots locaux,
    # « off » = seulement la ressemblance des lettres, comportement d'origine). Secours automatique
    # ollama -> spacy -> off si Ollama ne répond pas.
    # Type de connaissance (app/ml/rules.py) : indices précisés de la grille v2.1 (procédures, deux-points).
    # False = indices de la version 1 (comparaison avant / après).
    type_rules_v2: bool = True
    # Classificateur du type : « rules » (règles ci-dessus, comportement d'origine) ou « hybrid » (règles +
    # régression logistique, models/knowledge_type_hybrid/model.joblib, entraîné par
    # app/ml/train_type_hybrid.py). Si le fichier hybride manque : retour automatique aux règles.
    type_classifier: str = "rules"
    quiz_distractors_semantic: str = "ollama"
    quiz_distractors_embed_model: str = "paraphrase-multilingual"
    # ── Document hiérarchique du lecteur de cours (Docling + PyMuPDF) ──
    # Docling n'est utilisé que si ses modèles sont déjà dans ce dossier
    # (préparés une fois par `python -m scripts.prepare_docling`) ; aucun
    # téléchargement pendant le traitement. Sinon : chaîne actuelle.
    docling_enabled: bool = True
    docling_artifacts_path: str = "models/docling"
    # OCR des zones scannées par Tesseract dans Docling.
    docling_ocr: bool = False
    paddle_layout_model: str = "PP-DocLayout_plus-L"
    # Taille minimale (octets) d'une image raster embarquée pour être extraite.
    min_image_bytes: int = 1500
    # ── Filtrage "image importante" vs "image décorative" ──────────────────
    # Critère PRINCIPAL : la taille à laquelle l'image est réellement AFFICHÉE
    # sur la page (en points PDF), et non sa définition en pixels. C'est le
    # seul signal fiable d'importance : une icône de 300x300 px affichée en
    # 14x14 pt reste une décoration, tandis qu'une capture d'écran de 200x150
    # px étirée sur un quart de diapositive est une vraie figure de cours.
    # Filtrer sur les pixels source (seul critère jusqu'ici) se trompait donc
    # dans les DEUX sens.
    #
    # Côté minimal (largeur ET hauteur) de la zone d'affichage, en points.
    # 48 pt ≈ 1,7 cm : en dessous, c'est une puce, un pictogramme, une pastille
    # ou un filet décoratif, jamais une figure porteuse de contenu.
    min_image_render_pt: float = 48.0
    # Part minimale de la surface de la page occupée par l'image affichée.
    # 1,2 % d'une diapositive 960x540 ≈ 6 200 pt² (ex. 90x70 pt). Écarte les
    # petits éléments de gabarit qui passeraient le seuil précédent de justesse.
    min_image_page_ratio: float = 0.012
    # Rapport d'aspect maximal (longueur / largeur) : au-delà, il s'agit d'un
    # filet, d'un bandeau ou d'une barre de séparation, pas d'une illustration.
    max_image_aspect_ratio: float = 10.0
    # Recadrage des schémas VECTORIELS (formes dessinées). Désactivé par défaut :
    # sur les diapositives, cela capture surtout des décors et produit des images
    # sans rapport. Les vrais schémas sont des images raster déjà extraites.
    extract_vector_diagrams: bool = False
    # Formules mathématiques : l'OCR/couche texte les restitue mal. On les
    # détecte (polices mathématiques / symboles) et on les recadre en IMAGE que
    # l'on rattache à la section, avec un repère [Formule] dans le texte.
    extract_math_as_image: bool = True
    # Encadrés / callouts colorés (ex: une boîte rouge contenant titre + puces +
    # formule) : on recadre TOUTE la boîte en une seule image et on retire son
    # texte interne du flux (sinon la boîte serait coupée : moitié image / moitié
    # texte). Le texte reste lisible car il est dans l'image, telle quelle.
    extract_boxed_figures: bool = True
    # Diapositives ANNOTÉES DE FLÈCHES : une capture d'écran commentée par des
    # libellés reliés par des flèches ("Lancer un build ->" pointant sur un
    # menu). Séparer ces libellés de l'illustration leur fait perdre tout sens,
    # puisque c'est la flèche — que ni le texte ni l'image extraite ne peuvent
    # restituer — qui dit à QUOI chaque libellé se rapporte. La zone annotée
    # entière (illustration + flèches + libellés) est donc recadrée en UNE
    # SEULE image, et son texte retiré du flux puisqu'il est déjà dans l'image.
    group_arrow_annotations: bool = True
    # Nombre minimal de flèches sur la page pour déclencher ce regroupement :
    # une seule forme diagonale peut n'être qu'un décor, deux ou plus
    # caractérisent une véritable planche annotée.
    min_arrows_for_annotation: int = 2
    # Encadrés à BORDURE SEULE (contour dessiné, sans remplissage coloré) : un
    # cadre noir simple contenant une remarque/définition/attention. Sans ce
    # détecteur, seules les boîtes à fond coloré étaient reconnues ; un cadre
    # neutre (très courant dans les cours "texte") était totalement ignoré.
    detect_bordered_boxes: bool = True
    # Détection des VRAIS tableaux via les traits de grille dessinés (lignes
    # horizontales ET verticales qui se croisent), et non via un indice
    # textuel (mot "tableau" ou caractère "|") qui ne capte aucun tableau PDF
    # réel. Le tableau entier est recadré en image pour ne perdre aucune
    # cellule ni alignement (règle : ne jamais inventer/simplifier un tableau
    # complexe, l'extraire tel quel).
    extract_grid_tables: bool = True

    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    qa_model: str = "deepset/xlm-roberta-base-squad2"
    device: str = "cpu"
    enable_transformers: bool = False
    enable_keybert: bool = False
    enable_vector_index: bool = False

    # ── Ollama (amélioration texte OCR par IA) ──
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:latest"   # même valeur que le .env (Llama 3.2, 3B)
    ollama_timeout: int = 120
    enable_ocr_improvement: bool = False
    ocr_improve_max_chunk: int = 3000
    # Structure du cours : par défaut reconstruction déterministe (fidèle, slide
    # par slide). Mettre à True pour laisser le LLM déduire la structure (plus
    # lent et sujet à la sur-synthèse / hallucination).
    use_llm_structure: bool = False
    # Taille de la fenêtre de contexte du modèle. La valeur par défaut d'Ollama
    # (2048) tronque SILENCIEUSEMENT les longs textes en entrée => perte de
    # paragraphes et de points importants. On l'augmente fortement.
    ollama_num_ctx: int = 8192
    # Nombre max de tokens générés. La valeur par défaut d'Ollama (128) coupe les
    # résumés/quiz et casse le JSON de structure => la 1re cause de sur-synthèse.
    ollama_num_predict: int = 4096

    # ── Chatbot du cours (app/chat/course_chatbot.py) ──
    # Réponses UNIQUEMENT à partir du cours choisi. Avec Ollama : réponse rédigée à partir des
    # passages retrouvés, puis vérifiée (sinon phrases exactes du cours). False = extractif seul.
    chat_use_llm: bool = True
    chat_model: str | None = None      # modèle Ollama du chatbot (défaut : ollama_model)
    chat_timeout: int = 150            # secondes ; au-delà -> réponse extractive (réponses plus longues, processeur lent)
    # RAG vectoriel LlamaIndex (embeddings Ollama sauvegardés dans vector_dir) : auto = actif si
    # llama-index-core est installé ; off = recherche lexicale seule. Réglage : models/rag/rag_config.json
    chat_rag: str = "auto"
    chat_embed_model: str | None = None   # remplace le modèle d'embeddings choisi par optimize_rag
    chat_cpu: bool = False             # True = Ollama sur le processeur (auto si la carte graphique manque de mémoire)
    chat_top_k: int = 0                # passages donnés au modèle (0 = choisi par optimize_rag, sinon 4)
    # Quiz : reformulation des énoncés par le modèle local, CONTRÔLÉE (app/quiz/quality.py) ;
    # false = énoncés des gabarits seulement (analyse plus rapide)
    quiz_rewrite_llm: bool = True
    quiz_rewrite_timeout: int = 45     # secondes par énoncé ; au premier échec, Ollama n'est plus appelé
    # Engagement des apprenants : base MySQL de la plateforme (table learning_events)
    # ex. ENGAGEMENT_DB_URL=mysql://root:@localhost:3306/nom_de_la_base   (pip install pymysql)
    engagement_db_url: str | None = None

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
