# -*- coding: utf-8 -*-
"""Agent conversationnel des cours, construit avec LangGraph.

    START -> comprendre -+-> chercher -+-> rediger -> verifier -+-> END (réponse vérifiée)
                         |             |      ^                 |
                         +-> outils ---+      +--- 2e essai ----+-> END (échec : message + sources)
                         +-> END (salutation)     (cours non trouvé, catalogue, pas de données : END)

- comprendre : question complète grâce à la mémoire (« et ses inconvénients ? ») + intention ;
- chercher   : le cours qui répond et ses passages (RAG du projet, garde hors cours) ;
- outils     : catalogue des cours, progression de l'apprenant, recommandation (quiz ratés) ;
- rediger    : le modèle local (Ollama) rédige, en direct ;
- verifier   : la réponse doit venir des extraits (mots, nombres, citations) ; sinon 2e rédaction
               plus stricte, puis échec honnête (aucune réponse inventée n'est affichée).

Mémoire : le checkpointer de LangGraph garde l'historique de chaque conversation (`thread_id`) ;
dans un fichier SQLite si `langgraph-checkpoint-sqlite` est installé, sinon en mémoire.

Schéma du graphe (rapport) :  python -m app.agent.graph
"""
import time
import uuid
from pathlib import Path

from app.agent.nodes import AgentNodes, register_sink, unregister_sink
from app.agent.state import AgentState
from app.chat import course_chatbot as cb

INSTALL_HINT = 'LangGraph n\'est pas installé : dans ocr-ai-service, lance  .venv\\Scripts\\pip install "langgraph>=0.2.20,<0.3"'


def _checkpointer(db_path: Path | None = None):
    """Mémoire des conversations : SQLite (gardée après un redémarrage) si disponible, sinon RAM."""
    if db_path is not None:
        try:
            import sqlite3
            from langgraph.checkpoint.sqlite import SqliteSaver
            db_path.parent.mkdir(parents=True, exist_ok=True)
            return SqliteSaver(sqlite3.connect(str(db_path), check_same_thread=False))
        except ImportError:
            pass
    try:
        from langgraph.checkpoint.memory import MemorySaver
    except ImportError:                     # versions récentes
        from langgraph.checkpoint.memory import InMemorySaver as MemorySaver
    return MemorySaver()


def build_graph(chatbot: "cb.CourseChatbot", checkpointer=None):
    from langgraph.graph import END, START, StateGraph
    nodes = AgentNodes(chatbot)
    g = StateGraph(AgentState)
    g.add_node("comprendre", nodes.comprendre)
    g.add_node("chercher", nodes.chercher)
    g.add_node("outils", nodes.outils)
    g.add_node("rediger", nodes.rediger)
    g.add_node("verifier", nodes.verifier)

    g.add_edge(START, "comprendre")
    g.add_conditional_edges("comprendre", nodes.after_comprendre,
                            {"chercher": "chercher", "outils": "outils", "__end__": END})
    g.add_conditional_edges("chercher", nodes.after_context, {"rediger": "rediger", "__end__": END})
    g.add_conditional_edges("outils", nodes.after_context, {"rediger": "rediger", "__end__": END})
    g.add_edge("rediger", "verifier")
    g.add_conditional_edges("verifier", nodes.after_verifier, {"rediger": "rediger", "__end__": END})
    return g.compile(checkpointer=checkpointer)


class CourseAgent:
    """Point d'entrée de l'agent (utilisé par la route /api/v1/agent/chat)."""

    def __init__(self, chatbot: "cb.CourseChatbot", memory_path: Path | None = None):
        self.chatbot = chatbot
        self.graph = build_graph(chatbot, _checkpointer(memory_path))

    def run(self, message: str, thread_id: str, courses: list[dict], scope_course: dict | None = None,
            user: dict | None = None) -> dict:
        t0 = time.time()
        run_id = uuid.uuid4().hex
        # récepteur des événements en direct (stream_events) : retrouvé par les nœuds grâce à run_id
        register_sink(run_id, getattr(cb._SINK, "fn", None))
        try:
            state_in = {
                # champs remis à zéro à chaque question ; `messages` (mémoire) n'est pas fourni : il est
                # relu par le checkpointer pour ce thread_id
                "question": message, "standalone_question": "", "lang": "fr", "intent": "",
                "courses": courses, "scope_course": scope_course, "user": user or {},
                "context": {}, "course": None, "sources": [], "related": [],
                "draft": None, "gen_detail": {}, "attempts": 0, "final": None,
            }
            config = {"configurable": {"thread_id": thread_id, "run_id": run_id}, "recursion_limit": 12}
            out = self.graph.invoke(state_in, config=config)
        finally:
            unregister_sink(run_id)
        final = dict(out.get("final") or {})
        final["standalone_question"] = out.get("standalone_question")
        final["seconds"] = round(time.time() - t0, 2)
        final["thread_id"] = thread_id
        return final

    def mermaid(self) -> str:
        return self.graph.get_graph().draw_mermaid()


def main() -> None:
    """Affiche le schéma Mermaid du graphe et l'enregistre dans docs/agent_graph.mmd."""
    from app.core.config import settings
    agent = CourseAgent(cb.CourseChatbot(results_dir=settings.results_dir, use_llm=False))
    text = agent.mermaid()
    out = Path("docs") / "agent_graph.mmd"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
