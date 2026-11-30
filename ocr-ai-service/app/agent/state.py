# -*- coding: utf-8 -*-
"""État partagé par les nœuds de l'agent (LangGraph).

Chaque nœud reçoit l'état complet et renvoie seulement les champs qu'il modifie. Seul l'historique
(`messages`) est conservé d'une question à l'autre par le checkpointer (mémoire de la conversation,
par `thread_id`) ; les autres champs sont remis à zéro à chaque nouvelle question.
L'état ne contient que des données simples (texte, nombres, listes, dictionnaires) : il est
sauvegardé tel quel par le checkpointer.
"""
from typing import Annotated, TypedDict

MAX_HISTORY = 8          # messages gardés en mémoire (4 échanges question / réponse)


def keep_last_messages(left: list | None, right: list | None) -> list:
    """Réducteur de `messages` : ajoute les nouveaux messages et ne garde que les derniers."""
    return ((left or []) + (right or []))[-MAX_HISTORY:]


class AgentState(TypedDict, total=False):
    # mémoire de la conversation : [{"role": "user" | "assistant", "content": "...", "course": {...}}]
    messages: Annotated[list[dict], keep_last_messages]

    # question de l'apprenant
    question: str                 # message brut
    standalone_question: str      # question complète, compréhensible sans l'historique
    lang: str                     # "fr" | "en"
    intent: str                   # cours | catalogue | progression | recommandation | salutation

    # données fournies par le backend (Spring) à chaque question
    courses: list[dict]           # cours PUBLIÉS : {"python_course_id", "course_id", "title"}
    scope_course: dict | None     # cours ouvert par l'apprenant (assistant d'un cours), sinon None
    user: dict                    # apprenant connecté : {"name", "progress": [...]} (vide si inconnu)

    # contexte trouvé par « chercher » ou « outils », utilisé par « rédiger » et « vérifier »
    context: dict                 # {"kind": "course", "python_course_id", "passages": [...]} | {"kind": "data", ...}
    course: dict | None           # cours qui répond
    sources: list[dict]           # passages montrés à l'apprenant
    related: list[dict]           # autres cours qui parlent du sujet

    # rédaction et vérification
    draft: str | None             # réponse brute du modèle
    gen_detail: dict              # détails de la rédaction (statut, durée, erreur)
    attempts: int                 # nombre de rédactions (2 au maximum)

    final: dict | None            # réponse finale envoyée au frontoffice
