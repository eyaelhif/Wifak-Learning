import asyncio
from datetime import datetime
from fastapi import UploadFile

from app.core.config import settings
from app.core.logging import logger
from app.core.storage import analysis_path, load_json, save_json
from app.chat.course_chatbot import CourseChatbot, stream_events
from app.schemas.course import (AskAllResponse, AskAllSource, AskResponse, CourseAnalysisResponse, CourseLink,
                                CourseRef, SearchResponse, TextBlock)
from app.services.file_service import FileService
from app.services.keyword_service import KeywordService
from app.services.ocr_service import OCRService
from app.services.ocr_improver_service import OcrTextImproverService
from app.services import progress_tracker
from app.services.quiz_service import QuizGenerator
from app.services.structure_analyzer import CourseStructureAnalyzer, choose_course_title
from app.services.summary_service import SummaryGenerator
from app.services.vector_store_service import VectorStoreService


class CourseAnalysisService:
    def __init__(self) -> None:
        self.file_service = FileService()
        self.ocr_service = OCRService()
        self.ocr_improver = OcrTextImproverService()
        self.structure_analyzer = CourseStructureAnalyzer()
        self.keyword_service = KeywordService()
        self.summary_generator = SummaryGenerator()
        self.quiz_generator = QuizGenerator()
        self.vector_store = VectorStoreService()
        # Chatbot du cours : répond uniquement à partir de l'analyse du cours (app/chat/course_chatbot.py)
        self.chatbot = CourseChatbot(results_dir=settings.results_dir)

    async def analyze_upload(
        self,
        file: UploadFile,
        source_course_id: str | None = None,
        created_by: str | None = None,
        job_id: str | None = None,
        course_title: str | None = None,
    ) -> CourseAnalysisResponse:
        # Suivi de progression (affiché dans le backoffice pendant l'analyse).
        progress_tracker.start(job_id)
        token = progress_tracker.current_job.set(job_id)
        try:
            response = await self._analyze_upload(file, source_course_id, created_by, job_id, course_title)
        except Exception as exc:
            progress_tracker.fail(job_id, str(exc))
            raise
        finally:
            progress_tracker.current_job.reset(token)
        progress_tracker.finish(job_id)
        return response

    @staticmethod
    async def _in_thread(func, *args, **kwargs):
        """Exécute un traitement long HORS de la boucle asyncio.

        Sans cela, l'OCR et la génération (calculs synchrones) bloquaient tout
        le service pendant l'analyse : impossible de répondre aux demandes de
        progression du backoffice. Le contexte (tâche en cours) est transmis.
        """
        return await asyncio.to_thread(func, *args, **kwargs)

    @staticmethod
    async def _async_in_thread(coro_func, *args):
        """Exécute une coroutine (qui contient aussi du calcul synchrone) dans
        un thread dédié, avec sa propre boucle, pour ne pas bloquer le service."""
        return await asyncio.to_thread(lambda: asyncio.run(coro_func(*args)))

    async def _analyze_upload(
        self,
        file: UploadFile,
        source_course_id: str | None,
        created_by: str | None,
        job_id: str | None,
        course_title: str | None = None,
    ) -> CourseAnalysisResponse:
        course_id, file_path = await self.file_service.save_upload(file)
        progress_tracker.update(job_id, "ocr", 0.0, "Lecture du document...")
        document = await self._in_thread(self.ocr_service.extract_document, file_path, file.content_type or "",
                                         True)
        progress_tracker.update(job_id, "ocr", 1.0, f"Document lu ({len(document.pages)} page(s)).",
                                page=len(document.pages), pages=len(document.pages))

        confidence = self._average_confidence(document.pages)

        # ── Amélioration du texte OCR par IA (Ollama) ──
        analysis_text = document.cleaned_text
        ocr_improved = False
        # On n'améliore PAS un texte déjà exact (couche texte native des PDF, dont
        # la confiance ~99). Le modèle risquerait de paraphraser et de perdre du
        # contenu. L'amélioration ne sert qu'aux textes issus de l'OCR.
        needs_improvement = confidence < 95.0
        if settings.enable_ocr_improvement and needs_improvement:
            logger.info("ocr_improvement_start", course_id=course_id)
            progress_tracker.update(job_id, "analysis", 0.05, "Amélioration du texte OCR par l'IA...")
            improved = await self._async_in_thread(self.ocr_improver.improve, document.cleaned_text)
            if improved and improved != document.cleaned_text:
                document.improved_text = improved
                analysis_text = improved
                ocr_improved = True
                logger.info("ocr_improvement_applied", course_id=course_id)
            else:
                logger.info("ocr_improvement_skipped", course_id=course_id)

        progress_tracker.update(job_id, "analysis", 0.15, "Détection des chapitres et de la structure du cours...")
        structure = await self._async_in_thread(self.structure_analyzer.analyze, analysis_text, document.pages)
        # Titre du cours : celui saisi par le créateur (backoffice) prime sur la ligne détectée dans le PDF.
        detected_title = structure.get("title")
        structure["title"] = choose_course_title(course_title, detected_title, file.filename)
        progress_tracker.update(job_id, "analysis", 0.4, "Mise en forme du cours (titres, sections, tableaux)...")
        course_document = await self._in_thread(self._build_document, file_path, document.pages,
                                                course_id, structure["title"], document.pdf_facts)
        document.pdf_facts = None
        progress_tracker.update(job_id, "analysis", 0.45, "Extraction des mots-clés et des résumés...")
        # Mots-clés propres au cours : s'appuient sur les titres et définitions détectés.
        keywords = await self._in_thread(self.keyword_service.extract, analysis_text, 15, structure)
        progress_tracker.update(job_id, "analysis", 0.5, "Rédaction du résumé du cours...")
        # Un seul passage : résumé structuré (chapitre par chapitre) + « En bref » tiré de ce résumé.
        short_summary, detailed_summary = await self._in_thread(
            self.summary_generator.summarize, analysis_text, structure, keywords
        )
        progress_tracker.update(job_id, "analysis", 0.75, "Génération du quiz...")
        quiz = await self._in_thread(
            self.quiz_generator.generate,
            keywords,
            structure["important_concepts"],
            analysis_text,
            structured_content=structure["structured_content"],
            language=document.language,
            course_id=course_id,
            source_file=file.filename,
        )

        progress_tracker.update(job_id, "publish", 0.1, "Indexation du cours pour l'assistant IA...")
        vector_indexed = await self._in_thread(self._index_course_safely, course_id, document.cleaned_text)
        progress_tracker.update(job_id, "publish", 0.8, "Enregistrement de l'analyse...")
        response = CourseAnalysisResponse(
            course_id=course_id,
            source_course_id=source_course_id,
            status="COMPLETED",
            title=structure["title"],
            language=document.language,
            confidence=confidence,
            short_summary=short_summary,
            detailed_summary=detailed_summary,
            keywords=keywords,
            chapters=structure["chapters"],
            definitions=structure["definitions"],
            lists=structure["lists"],
            tables=structure["tables"],
            examples=structure["examples"],
            important_concepts=structure["important_concepts"],
            quiz=quiz,
            structured_content=structure["structured_content"],
            document=course_document,
            metadata={
                "filename": file.filename,
                "detected_title": detected_title,
                "stored_file": str(file_path),
                "created_by": created_by,
                "pages": len(document.pages),
                "ocr_engine": "tesseract",
                "vector_indexed": vector_indexed,
                "ocr_improved": ocr_improved,
                "ocr_improve_model": settings.ollama_model if ocr_improved else None,
            },
            created_at=datetime.utcnow(),
        )
        save_json(analysis_path(course_id), response.model_dump(mode="json"))
        return response

    @staticmethod
    def _build_document(file_path, pages, course_id: str, title: str, facts=None):
        """Document hiérarchique du lecteur ; ne bloque jamais l'analyse.
        `facts` : faits PyMuPDF relevés pendant l'extraction (pas de 2e lecture)."""
        try:
            from app.services.course_document import CourseDocumentBuilder

            return CourseDocumentBuilder().build(file_path, pages, course_id, title, facts=facts)
        except Exception as exc:  # noqa: BLE001
            logger.warning("course_document_failed", course_id=course_id, error=str(exc))
            if facts is not None:
                facts.close()
            return None

    def get_analysis(self, course_id: str) -> CourseAnalysisResponse:
        payload = load_json(analysis_path(course_id))
        return CourseAnalysisResponse(**payload)

    def search(self, course_id: str, query: str, top_k: int = 5) -> SearchResponse:
        # recherche dans les passages du cours (RAG LlamaIndex si actif, sinon BM25 + n-grammes)
        results = [TextBlock(**src) for src in self.chatbot.search(course_id, query, top_k)]
        return SearchResponse(course_id=course_id, query=query, results=results)

    def ask(self, course_id: str, question: str, top_k: int = 5) -> AskResponse:
        # réponse fondée UNIQUEMENT sur le cours (Ollama local vérifié, sinon phrases exactes du cours)
        # nombre de passages : celui choisi par l'optimisation du RAG (models/rag/rag_config.json)
        result = self.chatbot.ask(course_id, question)
        logger.info("course_chat", course_id=course_id, mode=result.mode, found=result.found,
                    seconds=result.seconds, llm_status=result.detail.get("llm_status"),
                    llm_error=result.detail.get("llm_error"), retrieval=result.detail.get("retrieval"))
        return AskResponse(course_id=course_id, question=question, answer=result.answer,
                           sources=[TextBlock(**src) for src in result.sources])

    def ask_all(self, question: str, courses: list[CourseRef], top_k: int | None = None) -> AskAllResponse:
        # assistant du catalogue : le cours le plus pertinent parmi les cours PUBLIÉS répond
        # (même chatbot vérifié que pour un seul cours ; voir CourseChatbot.ask_all)
        result = self.chatbot.ask_all(question, [c.model_dump() for c in courses], top_k)
        detail = result.get("detail") or {}
        logger.info("platform_chat", courses=len(courses), mode=result["mode"], found=result["found"],
                    course=result.get("course_title"), seconds=result["seconds"],
                    llm_status=detail.get("llm_status"), llm_error=detail.get("llm_error"), tried=detail.get("tried"),
                    ranking=[(r["title"], r["score"]) for r in detail.get("ranking", [])[:3]])
        course = None
        if result.get("python_course_id"):
            course = CourseLink(course_id=result.get("course_id"), python_course_id=result["python_course_id"],
                                title=result.get("course_title"))
        return AskAllResponse(question=question, answer=result["answer"], found=result["found"],
                              mode=result["mode"], course=course,
                              sources=[AskAllSource(**src) for src in result["sources"]],
                              related=[CourseLink(**c) for c in result["related"]])

    # ── réponses en direct (le texte s'affiche au fur et à mesure qu'il est rédigé) ──
    def ask_stream(self, course_id: str, question: str, top_k: int = 5):
        """Mêmes réponses que `ask`, envoyées en NDJSON pendant leur rédaction (voir stream_events)."""
        return stream_events(lambda: self.ask(course_id, question, top_k).model_dump(mode="json"))

    def ask_all_stream(self, question: str, courses: list[CourseRef], top_k: int | None = None):
        """Mêmes réponses que `ask_all`, envoyées en NDJSON pendant leur rédaction."""
        return stream_events(lambda: self.ask_all(question, courses, top_k).model_dump(mode="json"))

    def _average_confidence(self, pages: list[object]) -> float:
        values = [getattr(page, "confidence", 0.0) for page in pages]
        return round(sum(values) / len(values), 2) if values else 0.0

    def _index_course_safely(self, course_id: str, text: str) -> bool:
        if not settings.enable_vector_index:
            return False

        try:
            self.vector_store.index_course(course_id, text)
            return True
        except Exception as exc:
            logger.warning("vector_indexing_failed", course_id=course_id, error=str(exc))
            return False
