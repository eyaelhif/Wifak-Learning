import hashlib
import json
import random
import re
import sys
from collections import Counter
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


def _same_stem(a: dict, b: dict) -> bool:
    ta = set(re.findall(r"\w{3,}", str(a.get("question", "")).lower()))
    tb = set(re.findall(r"\w{3,}", str(b.get("question", "")).lower()))
    # phrases du cours seulement (trous, affirmations) : « À quoi sert « Actions pré-build » ? » et
    # « … post-build » sont deux notions différentes malgré un énoncé court presque identique
    if a.get("template") != b.get("template") or not str(a.get("template", "")).startswith(
            ("cloze", "statement", "true_false")):
        return False
    return min(len(ta), len(tb)) >= 6 and len(ta & tb) >= 0.8 * min(len(ta), len(tb))


def _gives_away(a: dict, b: dict) -> bool:
    """L'énoncé de `a` contient la bonne réponse de `b` (une mauvaise réponse proposée ailleurs ne trahit rien)."""
    if b.get("template") in ("true_false", "order_steps") or a.get("template") == "order_steps":
        return False                            # « Remettez dans l'ordre les étapes de « … Jenkins » » : un intitulé
    ans = " ".join(str(b.get("answer", "")).lower().split())
    if len(ans) < 4:
        return False
    return re.search(rf"(?<!\w){re.escape(ans)}(?!\w)", str(a.get("question", "")).lower()) is not None


def _same_knowledge(a: dict, b: dict, strict: bool = True) -> bool:
    if a.get("sentence_id") and a.get("sentence_id") == b.get("sentence_id"):
        return True
    if _gives_away(a, b) or _gives_away(b, a):
        return True
    ca = " ".join(str(a.get("concept") or "").lower().split())
    return strict and bool(ca) and ca == " ".join(str(b.get("concept") or "").lower().split()) \
        and a.get("section_id") == b.get("section_id")


def _norm_answer(q: dict) -> str:
    if q.get("template") in ("true_false", "order_steps"):
        return f"q:{q.get('question_id')}"      # « Vrai », « B → A → C » : réponses communes à plusieurs questions
    return " ".join(str(q.get("answer", "")).lower().split())


def _block_dict(b) -> dict:
    if hasattr(b, "model_dump"):
        return b.model_dump()
    return dict(b) if not isinstance(b, dict) else b


def _page_number(value) -> int | None:
    """Page source d'une question (entier) ou None si absente ou illisible."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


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
                    # difficulté la moins représentée d'abord (quiz équilibré), à priorité égale
                    level = Counter(c.get("difficulty") for c in chosen)
                    for q in sorted(by_page[p], key=lambda q: (q.get("priority") == "secondary",
                                                               bool(q["validation"]["warnings"]),
                                                               level[q.get("difficulty")])):
                        # jamais deux fois la même bonne réponse (« Ukraine » ×3 sur un premier essai)
                        if any(_norm_answer(c) == _norm_answer(q) for c in chosen):
                            continue
                        # une même connaissance n'est évaluée qu'une fois : même phrase source, même notion
                        # (tant que les plafonds ne sont pas levés), ou une question qui donne la réponse d'une autre
                        if any(_same_knowledge(c, q, strict=tpl_cap < limit) for c in chosen):
                            continue
                        # Quiz 1 : deux énoncés presque identiques (« Ann1 uses positive label _____ of the
                        # time » / « Ann2 … ») ne vont pas dans le même quiz
                        if any(_same_stem(c, q) for c in chosen):
                            continue
                        if sum(1 for c in chosen if c["template"] == q["template"]) < tpl_cap:
                            chosen.append(q)
                            by_page[p].remove(q)
                            progress = True
                            break
            if len(chosen) >= limit:
                break
        chosen = QuizGenerator._diversify(chosen[:limit], ordered)
        return sorted(chosen[:limit], key=page_of)

    @staticmethod
    def _diversify(chosen: list[dict], ordered: list[dict], swaps: int = 2) -> list[dict]:
        """Types de questions variés : si un type rare et valide (remettre dans l'ordre, vrai / faux,
        avantages / inconvénients, association) n'est pas dans le quiz, il remplace la dernière question
        du type le plus représenté (au moins 3 fois). Les questions remplaçantes sont déjà validées :
        la qualité ne baisse pas, seule la variété augmente."""
        rare = ("order_steps", "true_false", "evaluation_", "association_")
        for _ in range(swaps):
            used = Counter(c["template"] for c in chosen)
            top, n = used.most_common(1)[0] if used else (None, 0)
            if n < 3:
                break
            extra = next((q for q in ordered if q not in chosen and q["template"].startswith(rare)
                          and not any(c["template"].startswith(q["template"].split("_")[0]) for c in chosen)
                          and not any(_norm_answer(c) == _norm_answer(q) or _same_knowledge(c, q) for c in chosen)),
                         None)
            if extra is None:
                break
            out = max((i for i, c in enumerate(chosen) if c["template"] == top))
            chosen = chosen[:out] + chosen[out + 1:] + [extra]
        return chosen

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
        from app.quiz import quality as qa
        from app.quiz.validator import check_question
        classified = CoursePredictor.load().classify(analysis)
        sentences = classified.get("sentences", [])
        course_words = qa.course_word_counts([x.get("text") or "" for x in sentences])
        valid, report = validate_quiz(generate_questions(classified, analysis["structured_content"]),
                                      course_words=course_words, n_sentences=len(sentences))
        # sauvegardes (classification, banque complète + relecture HTML) : ne bloquent jamais l'analyse,
        # et l'échec de l'une n'empêche pas l'autre
        for save in (lambda: _write_outputs(classified, _DS_OUT),
                     lambda: write_quiz_outputs(classified, valid, report, _DS_OUT)):
            try:
                save()
            except Exception as e:  # noqa: BLE001
                logger.warning("ds_quiz_save_failed", error=str(e))

        pool = self._pick_spread(valid, limit)
        # reformulation des énoncés par le modèle local, contrôlée (quality.StemRewriter) : gardée
        # seulement si les termes entre guillemets, la réponse et le sens sont conservés
        rewriter = qa.StemRewriter(settings)
        served = []
        for q in pool:
            r = rewriter.rewrite(q)
            if r.get("rewritten"):
                # la version reformulée repasse TOUS les contrôles (et la vérification de sens) ; sinon
                # on garde l'énoncé d'origine
                errors, _w = check_question(r, course_words, len(sentences))
                if errors or not qa.rewrite_ok(q["question"], r["question"], q.get("answer", ""),
                                               q.get("language") or "fr"):
                    r = q
                    rewriter.stats["refusée (contrôles)"] += 1
            served.append(r)
        pool = served
        logger.info("quiz_stems", course_id=course_id, **dict(rewriter.stats))
        try:  # questions RÉELLEMENT servies (énoncés éventuellement reformulés), à côté de la banque
            cid = classified.get("course_id") or "course"
            (_DS_OUT / f"{cid}_quiz_served.json").write_text(json.dumps(
                [{k: q.get(k) for k in ("question_id", "template", "question", "question_template", "rewritten",
                                        "options", "answer", "sentence_id", "page")} for q in pool],
                ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            logger.warning("ds_quiz_served_save_failed", error=str(e))
        return [QuizQuestion(question=q["question"].replace("\n", " "), options=q["options"],
                             correct_answer=q["answer"], explanation=q["explanation"],
                             difficulty=(q.get("difficulty") or "medium").lower(),
                             concept=qa.short_section(q.get("section_title") or "") or q.get("concept") or None,
                             page=_page_number(q.get("page")))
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
        from app.quiz import quality as qa
        kept = [it for it in kept if not qa.noise_reason(it.get("question", "")) and qa.weak_answer(it["answer"]) is None
                and len(str(it.get("question", "")).split()) <= qa.MAX_STEM_WORDS]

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
        """Dernier recours (aucun autre moteur n'a produit de question). Mêmes règles de formulation
        que le module principal : phrase propre et courte, vraie notion comme réponse, sinon rien."""
        from app.quiz import quality as qa
        concepts = [c for c in dict.fromkeys([*important_concepts, *keywords]) if qa.weak_answer(c) is None]
        questions: list[QuizQuestion] = []
        lang = "fr" if re.search(r"(?i)\b(?:le|la|les|des|est|une)\b", text[:2000]) else "en"

        for concept in concepts:
            if len(questions) >= limit:
                break
            answer_sentence = self._sentence_for_concept(text, concept)
            if not answer_sentence:
                continue
            distractors = [item for item in concepts if item != concept][:12]
            random.shuffle(distractors)
            options = [concept, *distractors[:3]]
            random.shuffle(options)
            desc = re.sub(rf"(?i)(?<!\w){re.escape(concept)}s?(?!\w)", "…", answer_sentence).rstrip(" .")
            if len(desc.split()) > qa.MAX_QUOTE_WORDS or qa.noise_reason(desc) or "…" not in desc:
                continue                        # phrase trop longue, bruitée, ou qui ne cite pas le concept
            stem = qa.pick(lang, "def", concept).format(d=desc)
            questions.append(
                QuizQuestion(
                    question=stem,
                    options=options,
                    correct_answer=concept,
                    explanation=answer_sentence,
                    difficulty="medium",
                )
            )

        return questions

    def _sentence_for_concept(self, text: str, concept: str) -> str | None:
        lower = concept.lower()
        # mise en forme retirée (« ## Principes », « **Mot** ») avant de découper en phrases
        clean = re.sub(r"#{1,6}\s|\*\*|__|`", " ", text.replace("\n", " "))
        clean = re.sub(r"\s+", " ", clean)
        sentences = [sentence.strip() for sentence in clean.split(".") if len(sentence.strip()) > 40]
        for sentence in sentences:
            if lower in sentence.lower():
                return f"{sentence}."
        return None
