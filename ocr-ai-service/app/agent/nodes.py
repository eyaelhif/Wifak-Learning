# -*- coding: utf-8 -*-
"""Les 5 nœuds de l'agent : comprendre -> chercher | outils -> rédiger -> vérifier.

Les nœuds réutilisent le chatbot du projet (app/chat/course_chatbot.py) : recherche des passages
(RAG), consignes du modèle, appel à Ollama et vérification des réponses. L'agent ajoute la mémoire
de la conversation, l'aiguillage selon l'intention, des outils (catalogue, progression,
recommandation) et une boucle : une réponse non fondée sur le cours est rédigée une 2e fois, puis,
si elle échoue encore, l'agent ne l'affiche pas et renvoie l'apprenant aux passages du cours.
"""
import functools
import json
import re
import unicodedata
import threading
import time
from pathlib import Path

from app.chat import course_chatbot as cb

MAX_ATTEMPTS = 2

# ── réponses en direct : chaque exécution du graphe a son récepteur d'événements ──────────────
# (le nœud peut s'exécuter dans un autre fil que la requête : le récepteur est retrouvé par
# l'identifiant de l'exécution, transmis dans la configuration de LangGraph)
_SINKS: dict = {}
_SINKS_LOCK = threading.Lock()


def register_sink(run_id: str, sink) -> None:
    with _SINKS_LOCK:
        _SINKS[run_id] = sink


def unregister_sink(run_id: str) -> None:
    with _SINKS_LOCK:
        _SINKS.pop(run_id, None)


def with_sink(node):
    """Rend le récepteur de l'exécution actif pendant le nœud (cb._emit l'utilise)."""
    @functools.wraps(node)
    def wrapper(self, state, config=None):
        run_id = ((config or {}).get("configurable") or {}).get("run_id")
        sink = _SINKS.get(run_id) if run_id else None
        previous = getattr(cb._SINK, "fn", None)
        cb._SINK.fn = sink or previous
        try:
            return node(self, state, config)
        finally:
            cb._SINK.fn = previous
    return wrapper


# ── intentions (règles : rapides et sûres ; le modèle n'est pas appelé pour aiguiller) ────────
_GREETING = re.compile(r"(?i)^\W*(?:bonjour|bonsoir|salut|coucou|hello|hi|hey|merci(?:\s+beaucoup)?|"
                       r"thanks?(?:\s+you)?|ok(?:ay)?|d'accord|super|parfait|au revoir|bye)\W*$")
# Message qui accuse réception (« ok j'ai compris », « d'accord merci », « c'est clair », « 👍 ») :
# tous ses mots viennent de ce vocabulaire et au moins un exprime l'accord ou le remerciement.
# Sans cette règle, il était pris pour une relance et l'assistant résumait la conversation.
_ACK_CORE = {"ok", "okay", "oki", "okk", "merci", "mercii", "merciii", "thanks", "thank", "thx", "compris", "accord",
             "daccord", "clair", "parfait", "super", "top", "cool", "genial", "excellent", "bien", "vois", "marche",
             "entendu", "note", "recu", "vu", "great", "nice", "alright", "got", "understood", "perfect", "bravo",
             "impeccable", "nickel", "oui", "yes", "yep", "ouais", "revoir", "bye", "ciao"}
_ACK_WORDS = _ACK_CORE | {
    "j", "ai", "je", "tu", "t", "c", "cest", "est", "d", "l", "a", "ca", "cela", "tout", "bon", "bonne", "tres",
    "trop", "vraiment", "beaucoup", "bcp", "pour", "ton", "ta", "tes", "votre", "vos", "aide", "explication",
    "explications", "reponse", "reponses", "ah", "oh", "eh", "bah", "ben", "alors", "donc", "et", "maintenant",
    "mieux", "plus", "journee", "soiree", "au", "salut", "you", "it", "so", "much", "very", "i", "see", "now",
    "lot", "that", "s", "makes", "sense"}


def _is_acknowledgement(question: str) -> bool:
    q = unicodedata.normalize("NFKD", question.lower())
    q = "".join(ch for ch in q if not unicodedata.combining(ch))
    if not q.strip() or "?" in q:
        return False
    words = re.findall(r"[^\W\d_]+", q)
    if not words:                                   # emoji seul (« 👍 ») ; pas une ponctuation seule
        return not re.fullmatch(r"[\s.!…,;:]*", q)
    return len(words) <= 10 and all(w in _ACK_WORDS for w in words) and any(w in _ACK_CORE for w in words)


_PROGRESS_Q = re.compile(r"(?i)o[uù]\s+en\s+suis[- ]je|\bma\s+progression|\bmon\s+avancement|\bmes\s+cours\b|"
                         r"\bmes\s+(?:scores?|résultats|resultats|notes|points)\b|\bmon\s+score|"
                         r"(?:ai[- ]je|j'ai|j’ai)\s+(?:déjà\s+|deja\s+)?(?:terminé|termine|fini|commencé|commence|suivi)|"
                         r"combien\s+de\s+(?:cours|points)\s+(?:ai[- ]je|j'ai)|my\s+progress|my\s+courses")
_RECO_Q = re.compile(r"(?i)(?:que|quoi|qu'est[- ]ce\s+que)\s+(?:dois[- ]je|devrais[- ]je|je\s+dois|je\s+devrais)\s+"
                     r"(?:réviser|reviser|revoir|étudier|etudier|travailler|apprendre)|recommand|conseill|"
                     r"par\s+quoi\s+commencer|quel\s+cours\s+(?:suivre|choisir|commencer|faire)|"
                     r"mes\s+points\s+faibles|(?:à|a)\s+revoir|réviser\s+en\s+priorité|what\s+should\s+i\s+(?:study|review)")
# relance qui dépend de la conversation (« et ses inconvénients ? », « pourquoi ? », « explique plus »)
_CONTINUATION = re.compile(r"(?i)^\s*(?:et|mais|alors|donc|and)\b|^\s*(?:pourquoi|comment|why|how)\s*\??\s*$|"
                           r"\b(?:plus de détails|davantage|explique mieux|développe|developpe|un exemple|"
                           r"autre exemple)\b")
_PRONOUN = re.compile(r"(?i)\b(?:il|elle|ils|elles|ses|son|sa|leur|leurs|cet|cette|ces|ça|ca|cela|celui|celle|"
                      r"ceux|lui|eux|its|it|they|them|this|that)\b")
# « qu'est-ce que », « est-ce », « c'est », « ce que » : pas des pronoms qui renvoient à la conversation
_NOT_PRONOUN = re.compile(r"(?i)qu.est[- ]ce|est[- ]ce|c.est|\bce\s+(?:que|qui|qu)|n.est[- ]ce")
# mots trop généraux pour désigner un sujet (« ses avantages », « un exemple »)
_GENERIC = {"exemple", "definition", "role", "fonctionnement", "difference", "utilisation", "utilite", "principe",
            "detail", "explication", "plus", "autre", "aussi", "encore", "partie", "chose", "cas", "point"}

_MESSAGES = {
    "greeting": {"fr": "Bonjour ! Pose-moi une question sur les cours de la plateforme, ta progression ou "
                       "ce que tu devrais réviser.",
                 "en": "Hello! Ask me about the platform's courses, your progress or what to review."},
    "thanks": {"fr": "Avec plaisir ! N'hésite pas si tu as une autre question sur les cours.",
               "en": "You're welcome! Ask me anything else about the courses."},
    "ack": {"fr": "Parfait ! Si tu as une autre question sur ce cours ou sur un autre, je suis là.",
            "en": "Great! If you have another question about this course or another one, just ask."},
    "bye": {"fr": "À bientôt ! Bonne révision.",
            "en": "See you soon! Happy studying."},
    "not_found": {"fr": "Je ne trouve pas cette information dans les cours de la plateforme.",
                  "en": "I cannot find this information in the platform's courses."},
    "not_found_course": {"fr": "Je ne trouve pas cette information dans ce cours.",
                         "en": "I cannot find this information in this course."},
    "failed": {"fr": "Je n'ai pas pu formuler une réponse fiable à partir du cours. Voici les passages qui en parlent :",
               "en": "I could not write a reliable answer from the course. Here are the passages about it:"},
    "unavailable": {"fr": "Le modèle de rédaction est indisponible pour le moment. Voici les passages du cours "
                          "qui en parlent :",
                    "en": "The answer model is unavailable right now. Here are the course passages about it:"},
    "failed_data": {"fr": "Je n'ai pas pu formuler une réponse fiable à partir de tes données. Consulte la page "
                          "« Progression » pour le détail de tes cours.",
                    "en": "I could not write a reliable answer from your data. See the Progress page for details."},
    "anonymous": {"fr": "Je ne sais pas qui tu es : connecte-toi pour que je puisse consulter ta progression.",
                  "en": "Please sign in so that I can look at your progress."},
    "no_progress": {"fr": "Tu n'as encore commencé aucun cours. Ouvre un cours du catalogue pour commencer !",
                    "en": "You have not started any course yet."},
}


def _msg(key: str, lang: str) -> str:
    return _MESSAGES[key].get(lang, _MESSAGES[key]["fr"])


class AgentNodes:
    """Nœuds du graphe. `chatbot` : le CourseChatbot du service (mêmes index, mêmes réglages)."""

    def __init__(self, chatbot: "cb.CourseChatbot"):
        self.bot = chatbot

    # ── fin d'un tour : réponse finale + mémoire de la conversation ─────────────────────────
    @staticmethod
    def _finish(state: dict, answer: str, mode: str, found: bool, *, course: dict | None = None,
                sources: list | None = None, related: list | None = None, detail: dict | None = None) -> dict:
        final = {"question": state.get("question", ""), "answer": answer, "found": found, "mode": mode,
                 "intent": state.get("intent"), "course": course, "sources": sources or [],
                 "related": related or [], "detail": detail or {}}
        memory = [{"role": "user", "content": state.get("standalone_question") or state.get("question", "")},
                  {"role": "assistant", "content": answer[:800], "course": course}]
        return {"final": final, "messages": memory}

    # ════════════════════════════════════════════════════════════════════════════════════
    # 1. COMPRENDRE : question complète (avec l'historique) + intention
    # ════════════════════════════════════════════════════════════════════════════════════
    @with_sink
    def comprendre(self, state: dict, config=None) -> dict:
        question = (state.get("question") or "").strip()
        lang = cb.question_language(question)
        out: dict = {"lang": lang, "standalone_question": question}
        if _GREETING.search(question) or _is_acknowledgement(question):
            out["intent"] = "salutation"
            if re.search(r"(?i)merci|thank|thx", question):
                key = "thanks"
            elif re.search(r"(?i)\b(?:bonjour|bonsoir|salut|coucou|hello|hi|hey)\b", question):
                key = "greeting"
            elif re.search(r"(?i)au revoir|bye|bonne (?:journ|soir)|ciao", question):
                key = "bye"
            else:
                key = "ack"
            out.update(self._finish({**state, **out}, _msg(key, lang), "info", True))
            return out
        history = state.get("messages") or []
        self_contained = any(r.search(question) for r in (_PROGRESS_Q, _RECO_Q, cb._CATALOG_Q))
        if history and not self_contained and self._is_follow_up(question, history):
            out["standalone_question"] = self._rewrite(question, history, lang)
        q = out["standalone_question"]
        if _PROGRESS_Q.search(q):
            out["intent"] = "progression"
        elif _RECO_Q.search(q):
            out["intent"] = "recommandation"
        elif cb._CATALOG_Q.search(q):
            out["intent"] = "catalogue"
        else:
            out["intent"] = "cours"
        cb._emit({"type": "status", "intent": out["intent"], "question": q})
        return out

    @staticmethod
    def _subject_terms(text: str) -> set:
        """Mots qui désignent le SUJET (« hdfs », « docker ») : sans mots généraux ni synonymes
        (« avantages », « inconvénients », « exemple »)."""
        return {t for t in cb._terms(text) if len(t) >= 3 and t not in cb._SYNONYMS and t not in _GENERIC}

    def _is_follow_up(self, question: str, history: list[dict]) -> bool:
        """Relance qui dépend de la conversation (« et ses inconvénients ? », « pourquoi ? ») ?
        Une question qui nomme un NOUVEAU sujet (« Qu'est-ce que HDFS ? » après Docker) n'en est pas une."""
        if _CONTINUATION.search(question):
            return True
        subject = self._subject_terms(question)
        said = set()
        for m in history[-4:]:
            said |= set(cb._terms(m.get("content", "")))
        new_subject = bool(subject - said)
        if new_subject:
            return False
        pronoun = bool(_PRONOUN.search(_NOT_PRONOUN.sub(" ", question)))
        return pronoun or not subject

    def _rewrite(self, question: str, history: list[dict], lang: str) -> str:
        """« et ses inconvénients ? » + historique -> « Quels sont les inconvénients de Docker ? »
        Petit appel au modèle (réponse courte) ; s'il échoue, la question précédente est ajoutée
        entre parenthèses, ce qui suffit à la recherche des passages."""
        last_user = next((m["content"] for m in reversed(history) if m.get("role") == "user"), "")
        lines = []
        for m in history[-4:]:
            who = "Apprenant" if m.get("role") == "user" else "Assistant"
            lines.append(f"{who} : {m.get('content', '')[:300]}")
        system = ("Tu reformules la dernière question d'un apprenant pour qu'elle soit compréhensible SANS la "
                  "conversation : remplace les pronoms (il, ses, ça…) par ce qu'ils désignent. N'ajoute rien "
                  "d'autre et ne réponds pas à la question. Écris seulement la question reformulée, sur une ligne.")
        user = "Conversation :\n" + "\n".join(lines) + f"\n\nDernière question : {question}\nQuestion reformulée :"
        try:
            import httpx
            base = getattr(self.bot.settings, "ollama_base_url", "http://localhost:11434").rstrip("/")
            r = httpx.post(f"{base}/api/generate", timeout=min(self.bot.timeout, 60), json={
                "model": self.bot.model, "system": system, "prompt": user, "stream": False,
                "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 60}})
            if r.status_code < 400:
                text = (r.json().get("response") or "").strip().splitlines()
                text = text[0].strip(" «»\"'") if text else ""
                if 3 <= len(text) <= 300:
                    return text
        except Exception:  # noqa: BLE001  (Ollama indisponible : reformulation simple)
            pass
        return f"{question} ({last_user})" if last_user else question

    def after_comprendre(self, state: dict) -> str:
        if state.get("final"):
            return "__end__"
        return "chercher" if state.get("intent") == "cours" else "outils"

    # ════════════════════════════════════════════════════════════════════════════════════
    # 2. CHERCHER : le cours qui répond et ses passages (RAG du projet)
    # ════════════════════════════════════════════════════════════════════════════════════
    @with_sink
    def chercher(self, state: dict, config=None) -> dict:
        q = state.get("standalone_question") or state.get("question", "")
        lang = state.get("lang") or "fr"
        scope = state.get("scope_course")
        courses = [scope] if scope else list(state.get("courses") or [])
        not_found = _msg("not_found_course" if scope else "not_found", lang)
        cands = self.bot.rank_courses(q, courses) if courses else []
        if not cands:
            return self._finish(state, not_found, "not_found", False)

        # cours d'une question sur le cours entier (« pourquoi suivre le cours de Docker ? »)
        overview = None
        if cb._OVERVIEW_Q.search(q):
            named = max(cands, key=lambda x: (x["title_match"], x["score"]))
            if named["title_match"] < 0.5:
                named = self.bot._central_course(cands, q, lang) or named
            if named["title_match"] >= 0.5 or named.get("central") or scope:
                overview = named

        # relance : le cours de la réponse précédente passe en premier
        previous = next((m.get("course") for m in reversed(state.get("messages") or [])
                         if m.get("role") == "assistant" and m.get("course")), None)
        if previous and q != state.get("question"):
            cands.sort(key=lambda x: x["course"].get("python_course_id") != previous.get("python_course_id"))

        def link(x: dict) -> dict:
            return {"course_id": x["course"].get("course_id"), "python_course_id": x["course"]["python_course_id"],
                    "title": x["course"]["title"]}

        chosen, context, gray = None, [], False
        if overview is not None:
            picks = self.bot.overview_passages(overview["idx"])
            if picks:
                chosen, context = overview, [(p, 1.0) for p in picks]
        if chosen is None:
            for rank, x in enumerate(cands[:2]):
                if not (x["strict"] or (rank == 0 and (x["gray"] or x["title_match"] >= 0.5))):
                    break
                ctx, _, info = self.bot.course_context(x["idx"], q, lang)
                if ctx and (info.get("in_course") or info.get("gray")):
                    chosen, context, gray = x, ctx, not info.get("in_course")
                    break
        if chosen is None:
            return self._finish(state, not_found, "not_found", False)

        course = link(chosen)
        cb._emit({"type": "course", "course": course})
        # sources = passages donnés au modèle, dans le même ordre : [n] dans sa réponse = n-ième source
        sources = [{**self.bot._source(p, sc), "course_id": course["course_id"], "course_title": course["title"]}
                   for p, sc in context]
        # autres cours qui parlent du sujet (un même PDF publié plusieurs fois n'est proposé qu'une fois)
        seen_docs = {chosen["idx"].filename or course["python_course_id"]}
        related = []
        for o in cands:
            doc = o["idx"].filename or o["course"]["python_course_id"]
            if o is not chosen and o["strict"] and doc not in seen_docs:
                seen_docs.add(doc)
                related.append(link(o))
        return {"course": course, "sources": sources, "related": related[:3],
                "context": {"kind": "course", "python_course_id": course["python_course_id"],
                            "passages": [p.idx for p, _ in context],
                            # zone grise : la question ne passe pas la garde stricte (le modèle décide, et
                            # la réponse doit reprendre les mots de la question)
                            "gray": gray}}

    def after_context(self, state: dict) -> str:
        return "__end__" if state.get("final") else "rediger"

    # ════════════════════════════════════════════════════════════════════════════════════
    # 3. OUTILS : catalogue, progression, recommandation
    # ════════════════════════════════════════════════════════════════════════════════════
    @with_sink
    def outils(self, state: dict, config=None) -> dict:
        intent = state.get("intent")
        if intent == "catalogue":
            return self._tool_catalogue(state)
        if intent == "progression":
            return self._tool_progression(state)
        return self._tool_recommandation(state)

    def _tool_catalogue(self, state: dict) -> dict:
        """Liste des cours publiés, ou des cours qui parlent d'un sujet (données : pas de rédaction)."""
        q = state.get("standalone_question") or state.get("question", "")
        result = self.bot.ask_all(q, list(state.get("courses") or []))
        return self._finish(state, result["answer"], "catalog" if result["found"] else "not_found",
                            result["found"], related=result.get("related"))

    def _progress(self, state: dict) -> list[dict] | None:
        user = state.get("user") or {}
        if not user.get("identified"):
            return None
        return list(user.get("progress") or [])

    def _tool_progression(self, state: dict) -> dict:
        lang = state.get("lang") or "fr"
        progress = self._progress(state)
        if progress is None:
            return self._finish(state, _msg("anonymous", lang), "info", False)
        if not progress:
            return self._finish(state, _msg("no_progress", lang), "info", True)
        lines = [self._progress_line(p) for p in progress[:12]]
        return {"context": {"kind": "data", "task": "progression", "lines": lines}}

    @staticmethod
    def _progress_line(p: dict) -> str:
        parts = [f"Cours « {p.get('title') or 'sans titre'} » : progression {int(p.get('progress') or 0)} %",
                 "terminé" if p.get("completed") else "pas encore terminé"]
        if p.get("quiz_total"):
            parts.append(f"quiz : {p.get('quiz_correct') or 0} bonne(s) réponse(s) sur {p['quiz_total']} questions "
                         f"({p.get('quiz_answered') or 0} répondue(s))")
        if p.get("time_spent_seconds"):
            parts.append(f"temps passé : {max(1, round(p['time_spent_seconds'] / 60))} min")
        if p.get("last_accessed"):
            parts.append(f"dernière visite : {str(p['last_accessed'])[:10]}")
        return ", ".join(parts)

    def _tool_recommandation(self, state: dict) -> dict:
        """Données pour conseiller l'apprenant : questions ratées aux quiz (avec la bonne réponse),
        cours commencés mais pas terminés, cours publiés pas encore ouverts."""
        lang = state.get("lang") or "fr"
        progress = self._progress(state)
        if progress is None:
            return self._finish(state, _msg("anonymous", lang), "info", False)
        lines = []
        for p in progress:
            missed = self._missed_questions(p)
            if missed:
                lines.append(f"Cours « {p.get('title')} » : questions ratées au quiz : "
                             + " ; ".join(f"« {q} » (bonne réponse : {a})" for q, a in missed[:4]))
            if not p.get("completed"):
                lines.append(f"Cours « {p.get('title')} » : commencé, progression {int(p.get('progress') or 0)} %, "
                             "pas encore terminé")
        started = {str(p.get("course_id")) for p in progress}
        fresh = [c.get("title") for c in state.get("courses") or [] if str(c.get("course_id")) not in started]
        if fresh:
            lines.append("Cours publiés pas encore commencés : " + ", ".join(f"« {t} »" for t in fresh[:6]))
        if not lines:
            return self._finish(state, _msg("no_progress", lang), "info", True)
        return {"context": {"kind": "data", "task": "recommandation", "lines": lines[:12]}}

    def _missed_questions(self, p: dict) -> list[tuple[str, str]]:
        """Questions du quiz IA auxquelles l'apprenant a mal répondu (quiz lu dans l'analyse du cours)."""
        answers = p.get("quiz_answers") or {}
        pid = p.get("python_course_id")
        if not answers or not pid:
            return []
        try:
            path = Path(self.bot.results_dir) / f"{pid}.json"
            quiz = json.loads(path.read_text(encoding="utf-8")).get("quiz") or []
        except (OSError, ValueError):
            return []
        missed = []
        for key, given in answers.items():
            try:
                q = quiz[int(key)]
            except (ValueError, IndexError, TypeError):
                continue
            if given != q.get("correct_answer"):
                missed.append((q.get("question", ""), q.get("correct_answer", "")))
        return missed

    # ════════════════════════════════════════════════════════════════════════════════════
    # 4. RÉDIGER : le modèle local écrit la réponse (en direct)
    # ════════════════════════════════════════════════════════════════════════════════════
    @with_sink
    def rediger(self, state: dict, config=None) -> dict:
        attempts = int(state.get("attempts") or 0) + 1
        system, user, texts, hits, src_lang = self._prompt(state, strict=attempts > 1)
        text, detail = self.bot.generate(system, user, texts, hits, src_lang)
        return {"draft": text, "gen_detail": detail, "attempts": attempts}

    def _prompt(self, state: dict, strict: bool = False):
        """(consignes, demande, textes des extraits, passages, langue des extraits)."""
        q = state.get("standalone_question") or state.get("question", "")
        lang = state.get("lang") or "fr"
        ctx = state.get("context") or {}
        if ctx.get("kind") == "course":
            idx = cb.load_index(ctx["python_course_id"], self.bot.results_dir)
            hits = [(idx.passages[i], 1.0) for i in ctx.get("passages", []) if 0 <= i < len(idx.passages)]
            system, user, texts = self.bot.course_prompt(idx, q, hits, lang, strict=strict)
            return system, user, texts, hits, idx.language
        lines = ctx.get("lines") or []
        name = (state.get("user") or {}).get("name") or ""
        task = ("conseille-lui quoi réviser ou quel cours suivre ensuite (1 à 3 conseils concrets, en citant les "
                "cours et les questions des données)") if ctx.get("task") == "recommandation" else \
               "résume sa progression (cours terminés, en cours, résultats aux quiz)"
        system = (f"Tu es l'assistant de la plateforme Wifak Learning. Tu parles à l'apprenant{' ' + name if name else ''} "
                  "en le tutoyant.\nRègles :\n"
                  "1. Utilise UNIQUEMENT les données fournies ; n'invente aucun cours, chiffre ou résultat.\n"
                  f"2. À partir de ces données, {task}.\n"
                  "3. Termine chaque phrase ou ligne par le numéro de la donnée utilisée entre crochets, par exemple [1].\n"
                  + ("4. Reprends les termes des données presque mot pour mot.\n" if strict else "")
                  + f"Réponds en {'français' if lang == 'fr' else 'anglais'}, en 2 à 6 phrases ou lignes de liste.")
        user = ("Données de l'apprenant :\n" + "\n".join(f"[{i}] {l}" for i, l in enumerate(lines, 1))
                + f"\n\nQuestion : {q}\nRéponse :")
        return system, user, lines, None, "fr"

    # ════════════════════════════════════════════════════════════════════════════════════
    # 5. VÉRIFIER : réponse fondée ? sinon 2e rédaction, puis échec honnête avec les sources
    # ════════════════════════════════════════════════════════════════════════════════════
    @with_sink
    def verifier(self, state: dict, config=None) -> dict:
        lang = state.get("lang") or "fr"
        detail = dict(state.get("gen_detail") or {})
        draft = state.get("draft")
        course, sources, related = state.get("course"), state.get("sources") or [], state.get("related") or []
        is_data = (state.get("context") or {}).get("kind") == "data"
        if draft is None:                              # modèle indisponible (déjà réessayé dans generate)
            if is_data:
                return self._finish(state, _msg("failed_data", lang), "failed", False, detail=detail)
            return self._finish(state, _msg("unavailable", lang), "failed", False, course=course,
                                sources=sources, related=related, detail=detail)
        _, _, texts, hits, src_lang = self._prompt(state)
        answer, checked = self.bot.check(draft, texts, hits, lang, src_lang, detail)
        checked["attempts"] = state.get("attempts")
        ctx = state.get("context") or {}
        if answer is not None and ctx.get("kind") == "course" and answer != cb.NOT_FOUND.get(lang) \
                and not self._on_topic(state, answer, strict=bool(ctx.get("gray"))):
            # réponse fondée sur les extraits mais hors sujet (« capitale » / « Capitalise », ou le cours
            # de la question précédente pour une question sur un nouveau sujet)
            checked["llm_status"] = "off_topic"
            return self._finish(state, _msg("not_found_course" if state.get("scope_course") else "not_found", lang),
                                "not_found", False, detail=checked)
        if answer is None:
            if int(state.get("attempts") or 0) < MAX_ATTEMPTS:
                return {"gen_detail": checked}          # -> rédiger à nouveau (consignes plus strictes)
            if is_data:
                return self._finish(state, _msg("failed_data", lang), "failed", False, detail=checked)
            return self._finish(state, _msg("failed", lang), "failed", False, course=course,
                                sources=sources, related=related, detail=checked)
        if answer == cb.NOT_FOUND.get(lang):           # le modèle juge que les extraits ne répondent pas
            return self._finish(state, _msg("not_found_course" if state.get("scope_course") else "not_found", lang),
                                "not_found", False, detail=checked)
        # sources citées dans la réponse en premier
        cited = [c - 1 for c in checked.get("cited", []) if 0 < c <= len(sources)]
        ordered = [sources[i] for i in cited] + [s for i, s in enumerate(sources) if i not in cited]
        return self._finish(state, answer, "llm", True, course=course, sources=ordered, related=related,
                            detail=checked)

    def _on_topic(self, state: dict, answer: str, strict: bool) -> bool:
        """La réponse parle-t-elle du sujet de la question ?
        - zone grise (`strict`) : au moins la moitié des mots de la question, mots entiers ;
        - sinon : au moins un mot du SUJET (« hdfs ») dans la réponse ou dans ses passages (même racine)."""
        q = state.get("question", "")
        if strict:
            q = state.get("standalone_question") or q
            terms = {t for t in cb._terms(q) if len(t) >= 3}
            if not terms:
                return True
            return len(terms & set(cb._terms(answer))) >= max(1, len(terms) / 2)
        subject = self._subject_terms(q)
        if not subject:                 # relance sans sujet propre (« et ses inconvénients ? »)
            return True
        said = set(cb._terms(answer))
        for src in state.get("sources") or []:
            said |= set(cb._terms(f"{src.get('title') or ''} {src.get('content') or ''}"))
        stems = {t[:5] for t in said}
        return any(t in said or t[:5] in stems for t in subject)

    def after_verifier(self, state: dict) -> str:
        return "__end__" if state.get("final") else "rediger"
