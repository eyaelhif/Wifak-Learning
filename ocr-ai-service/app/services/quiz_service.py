import hashlib
import json
import random
import sys
from pathlib import Path

import httpx
import structlog

from app.schemas.course import QuizQuestion
from app.core.config import settings

logger = structlog.get_logger()

# ── Générateur extractif (100 % local, sans LLM) ───────────────────────────
# Les modules vivent dans ocr-ai-service/ml/quiz_qg. On ajoute ce dossier au
# sys.path pour pouvoir les importer (ils s'importent entre eux par nom plat).
_QG_DIR = Path(__file__).resolve().parents[2] / "ml" / "quiz_qg"
if str(_QG_DIR) not in sys.path:
    sys.path.insert(0, str(_QG_DIR))

# Modèles lourds (embeddings + CamemBERT) chargés UNE SEULE FOIS par process.
_DISTRACTOR_GEN = None
_VALIDATOR = None


def _get_distractor_gen():
    global _DISTRACTOR_GEN
    if _DISTRACTOR_GEN is None:
        from distractors import DistractorGenerator
        _DISTRACTOR_GEN = DistractorGenerator(device="cpu")
    return _DISTRACTOR_GEN


def _get_validator():
    global _VALIDATOR
    if _VALIDATOR is None:
        from validate import QuizValidator
        _VALIDATOR = QuizValidator(device="cpu")
    return _VALIDATOR


SYSTEM_PROMPT = """\
Tu es un enseignant concepteur de quiz. À partir du cours fourni, génère un QCM pédagogique de 8 à 10 questions de révision à choix multiples en français.
Chaque question doit posséder 4 options de réponse (l'une d'elles doit être la bonne réponse), une réponse correcte et une explication claire du choix.

Retourne uniquement le résultat sous la forme d'un tableau JSON d'objets respectant précisément cette structure :
[
  {
    "question": "Texte de la question ?",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct_answer": "Option A", // Doit correspondre exactement à l'une des options
    "explanation": "Explication pédagogique complète.",
    "difficulty": "medium"
  }
]

Retourne uniquement le tableau JSON valide, sans aucune phrase d'accompagnement.\
"""


_DS_OUT = Path(__file__).resolve().parents[2] / "data" / "processed"


def _norm_answer(q: dict) -> str:
    return " ".join(str(q.get("answer", "")).lower().split())


def _block_dict(b) -> dict:
    if hasattr(b, "model_dump"):
        return b.model_dump()
    return dict(b) if not isinstance(b, dict) else b


class QuizGenerator:
    def generate(self, keywords: list[str], important_concepts: list[str], text: str, limit: int = 8, *,
                 structured_content: list | None = None, language: str | None = None,
                 course_id: str | None = None, source_file: str | None = None) -> list[QuizQuestion]:
        """Moteurs, dans l'ordre :
        1. module Data Science (classification des phrases + gabarits par type + validation),
           si `structured_content` est fourni et que les modèles sont entraînés ;
        2. extractif local (textes à trous), pour compléter s'il manque des questions ;
        3. repli historique (concept ↔ phrase).
        Chaque moteur est optionnel : une erreur ou une dépendance absente fait passer au suivant."""
        questions: list[QuizQuestion] = []
        if structured_content:
            try:
                questions = self._generate_via_ds(structured_content, language, course_id, source_file, limit)
                logger.info("ds_quiz_generated", course_id=course_id, n=len(questions))
            except Exception as e:  # noqa: BLE001
                logger.warning("ds_quiz_generation_failed_falling_back", error=str(e))
        # Qualité avant quantité : les moteurs historiques ne servent plus que de secours quand le
        # module DS ne produit AUCUNE question (erreur, document sans contenu exploitable). Mélanger
        # leurs questions à celles du module donnait des questions illisibles
        # (« Complétez : ## _____ analysis Social data… », retour utilisateur).
        if questions:
            return questions[:limit]

        # Moteur extractif local (ancré, sans hallucination) : complète.
        try:
            extra = self._generate_via_extractive(text, keywords, important_concepts, limit)
            questions = self._merge(questions, extra, limit)
            if questions:
                if len(questions) >= limit:
                    return questions
            else:
                logger.warning("extractive_quiz_empty_falling_back")
        except Exception as e:  # noqa: BLE001
            logger.warning("extractive_quiz_generation_failed_falling_back", error=str(e))

        return self._merge(questions, self._generate_fallback(keywords, important_concepts, text, limit), limit)

    @staticmethod
    def _merge(first: list[QuizQuestion], extra: list[QuizQuestion], limit: int) -> list[QuizQuestion]:
        seen = {q.question.strip().lower() for q in first} | {q.correct_answer.strip().lower() for q in first}
        out = list(first)
        for q in extra:
            if len(out) >= limit:
                break
            if q.question.strip().lower() in seen or q.correct_answer.strip().lower() in seen:
                continue
            seen |= {q.question.strip().lower(), q.correct_answer.strip().lower()}
            out.append(q)
        return out

    @staticmethod
    def _pick_spread(valid: list[dict], limit: int, per_page: int = 2, per_template: int = 3) -> list[dict]:
        """Choisit `limit` questions variées et réparties sur tout le cours :
        - d'abord les questions issues des phrases IMPORTANT, puis les secondaires ;
        - d'abord celles sans avertissement ;
        - tour de rôle entre les pages, au plus `per_page` par page et `per_template` par gabarit ;
        - si ce n'est pas possible, les plafonds sont levés un par un (gabarit, puis page)."""
        def page_of(q):
            # documents sans pages (Word, PowerPoint, anciennes analyses) : la SECTION sert d'unité de répartition
            page = str(q.get("page") or "")
            return int(page) if page.isdigit() else 100000 + int(hashlib.md5(str(q.get("section_id")).encode())
                                                                 .hexdigest()[:6], 16)

        ordered = sorted(valid, key=lambda q: (q.get("priority") == "secondary",
                                               bool(q["validation"]["warnings"]), page_of(q)))
        chosen: list[dict] = []
        # plafond par page jamais levé au-delà de 3 : mieux vaut un quiz plus court qu'un quiz
        # répétitif (premier test : 5 questions sur 8 venaient de la même diapositive)
        for page_cap, tpl_cap in ((per_page, per_template), (per_page, limit), (3, limit)):
            by_page: dict[int, list[dict]] = {}
            for q in ordered:
                if q not in chosen:
                    by_page.setdefault(page_of(q), []).append(q)
            progress = True
            while len(chosen) < limit and progress:
                progress = False
                for p in sorted(by_page, key=lambda p: (min(ordered.index(q) for q in by_page[p]) if by_page[p] else 1e9)):
                    if len(chosen) >= limit:
                        break
                    if sum(1 for c in chosen if page_of(c) == p) >= page_cap:
                        continue
                    for q in by_page[p]:
                        # jamais deux fois la même bonne réponse (« Ukraine » ×3 sur un premier essai)
                        if any(_norm_answer(c) == _norm_answer(q) for c in chosen):
                            continue
                        if sum(1 for c in chosen if c["template"] == q["template"]) < tpl_cap:
                            chosen.append(q)
                            by_page[p].remove(q)
                            progress = True
                            break
            if len(chosen) >= limit:
                break
        return sorted(chosen[:limit], key=page_of)

    # ── Module Data Science (phases 7 à 9) ─────────────────────────────────
    def _generate_via_ds(self, structured_content: list, language: str | None, course_id: str | None,
                         source_file: str | None, limit: int) -> list[QuizQuestion]:
        """Classe les phrases du cours (importance, type, difficulté, concept), génère les
        questions par gabarit avec des distracteurs du même cours, les valide, puis choisit
        `limit` questions réparties sur tout le cours. La banque complète est sauvegardée
        dans data/processed/<course_id>_quiz.json (réutilisée par le quiz adaptatif)."""
        from app.ml.predictor import CoursePredictor, _write_outputs
        from app.quiz.question_generator import generate_questions
        from app.quiz.validator import validate_quiz, write_quiz_outputs

        analysis = {"course_id": course_id or "course", "title": source_file or "", "language": language or "",
                    "structured_content": [_block_dict(b) for b in structured_content],
                    "metadata": {"filename": source_file or ""}}
        classified = CoursePredictor.load().classify(analysis)
        valid, report = validate_quiz(generate_questions(classified, analysis["structured_content"]))
        try:  # sauvegarde (banque complète + relecture HTML) : ne doit jamais bloquer l'analyse
            _write_outputs(classified, _DS_OUT)
            write_quiz_outputs(classified, valid, report, _DS_OUT)
        except Exception as e:  # noqa: BLE001
            logger.warning("ds_quiz_save_failed", error=str(e))

        pool = self._pick_spread(valid, limit)
        return [QuizQuestion(question=q["question"].replace("\n", " "), options=q["options"],
                             correct_answer=q["answer"], explanation=q["explanation"],
                             difficulty=(q.get("difficulty") or "medium").lower())
                for q in pool]

    # ── Génération extractive : texte à trous + factuelles, ancrées ────────
    def _generate_via_extractive(
        self, text: str, keywords: list[str], important_concepts: list[str], limit: int = 8
    ) -> list[QuizQuestion]:
        from extractive_qg import generate_items
        from build_quiz import split_passages, build_pool
        from qg_infer import select_answers

        passages = split_passages(text)
        if not passages:
            return []

        # Réservoir de distracteurs = termes-clés du cours (extraits) + ceux que
        # l'appli fournit déjà (keywords / concepts importants).
        dg = _get_distractor_gen()
        pool = build_pool(passages, select_answers)
        pool = list(dict.fromkeys([*pool, *important_concepts, *keywords]))
        dg.set_pool(pool)

        # Génère les items ancrés, ajoute les distracteurs.
        raw: list[dict] = []
        for p in passages:
            for it in generate_items(p, per_sentence=1):
                it["distractors"] = dg.generate(it["answer"], it["context"], n=3)
                raw.append(it)

        # Validation : dédup + distracteurs sains (answerability sautée : les
        # questions extractives sont ancrées par construction).
        kept = _get_validator().filter_quiz(raw)

        questions: list[QuizQuestion] = []
        for it in kept[:limit]:
            options = [it["answer"], *(it.get("distractors") or [])]
            random.shuffle(options)
            questions.append(
                QuizQuestion(
                    question=it["question"],
                    options=options,
                    correct_answer=it["answer"],
                    explanation=f"D'après le cours : « {it['context'].strip()} »",
                    difficulty="medium",
                )
            )
        return questions

    def _generate_via_ollama(self, text: str) -> list[QuizQuestion]:
        url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"
        payload = {
            "model": settings.ollama_model,
            "system": SYSTEM_PROMPT,
            "prompt": f"Génère un quiz sur le cours suivant :\n\"\"\"\n{text}\n\"\"\"",
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.5,
                "num_ctx": settings.ollama_num_ctx,
                "num_predict": settings.ollama_num_predict,
            }
        }

        with httpx.Client(timeout=float(settings.ollama_timeout)) as client:
            res = client.post(url, json=payload)
            res.raise_for_status()
            data = res.json()
            quiz_text = data.get("response", "").strip()

            items = json.loads(quiz_text)
            questions = []
            for item in items:
                # Ensure correct_answer is in options
                options = item.get("options", [])
                correct = item.get("correct_answer", "")
                if correct not in options and options:
                    options[0] = correct

                questions.append(QuizQuestion(
                    question=item.get("question", "Question de cours"),
                    options=options,
                    correct_answer=correct,
                    explanation=item.get("explanation", "Bonne réponse."),
                    difficulty=item.get("difficulty", "medium")
                ))
            return questions

    def _generate_fallback(self, keywords: list[str], important_concepts: list[str], text: str, limit: int = 8) -> list[QuizQuestion]:
        concepts = list(dict.fromkeys([*important_concepts, *keywords]))
        questions: list[QuizQuestion] = []

        for concept in concepts[:limit]:
            answer_sentence = self._sentence_for_concept(text, concept)
            if not answer_sentence:
                continue
            distractors = [item for item in concepts if item != concept][:12]
            random.shuffle(distractors)
            options = [concept, *distractors[:3]]
            random.shuffle(options)
            questions.append(
                QuizQuestion(
                    question=f"Quel concept correspond le mieux a cette explication : {answer_sentence[:180]} ?",
                    options=options,
                    correct_answer=concept,
                    explanation=answer_sentence,
                    difficulty="medium",
                )
            )

        return questions

    def _sentence_for_concept(self, text: str, concept: str) -> str | None:
        lower = concept.lower()
        sentences = [sentence.strip() for sentence in text.replace("\n", " ").split(".") if len(sentence.strip()) > 40]
        for sentence in sentences:
            if lower in sentence.lower():
                return f"{sentence}."
        return None
