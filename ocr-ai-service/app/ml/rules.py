# -*- coding: utf-8 -*-
"""Règles expertes de la grille d'annotation v2.1, sous forme de classifieur.

La grille définit le type de connaissance par des tests ORDONNÉS avec un indice
explicite dans la phrase ou dans le titre de section. Ce module code ces tests à la
main. Il sert :
  - de baseline aux modèles supervisés (Phase 5) ;
  - de modèle déployé si la validation croisée montre qu'il fait mieux qu'eux
    (c'est le cas avec les 245 exemples actuels, voir models/knowledge_type/report.md).

`GridRuleTypeClassifier` a la même interface qu'un modèle scikit-learn (fit / predict),
il est enregistré avec joblib comme les autres : le prédicteur (Phase 7) le charge
sans savoir s'il s'agit de règles ou d'un modèle appris.
"""
from __future__ import annotations

import re

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin

try:
    from app.nlp.feature_extraction import CUES, SECTION_CUES
    from app.nlp.preprocessing import preprocess
except Exception:  # noqa: BLE001
    from feature_extraction import CUES, SECTION_CUES  # type: ignore
    from preprocessing import preprocess  # type: ignore

FINE_LABELS = ["DEFINITION", "FACT", "PROCESS", "COMPARISON", "ADVANTAGE", "DISADVANTAGE", "APPLICATION"]

# ── Grille v2.1, version 2 (audit du quiz, novembre 2026) ─────────────────────────────────────
# Mesuré sur les phrases d'entraînement typées : la version 1 ne reconnaissait que 14 procédures sur 104,
# et la règle « deux-points dans les 40 premiers caractères » classait en DEFINITION 51 phrases qui n'en
# étaient pas (« Étape 2 : … », « drawback : … », « Léger : … » sous « Avantages »). L'ORDRE des tests de
# la grille ne change pas ; seuls leurs indices sont précisés, comme le demande la grille elle-même :
#   test 1 « X : explication » seulement si X est une notion (pas une étiquette, un mot évaluatif, un
#          nom d'étape) et pas dans une partie « Avantages / Limites » (qualité en étiquette -> tests 4-5) ;
#          « X est un / sont des » seulement en tête de phrase (le « sont » d'une phrase quelconque ne
#          définit rien : « Toutes les étapes du build sont gérées… ») ;
#   test 3 consigne à exécuter : la phrase COMMENCE par une action (infinitif, impératif), ou est une
#          étape numérotée dont le contenu est une action (« 3/Assign a category… »).
# Les indices du modèle supervisé (app/nlp/feature_extraction.CUES) ne sont PAS modifiés : le modèle
# d'importance entraîné les utilise tels quels.
_EN_ACTIONS = {"use", "run", "install", "create", "define", "compute", "add", "open", "click", "select", "set",
               "stop", "start", "apply", "choose", "build", "deploy", "configure", "write", "check", "assign",
               "highlight", "search", "measure", "combine", "consider", "store", "replace", "compare", "train",
               "update", "initialize", "initialise", "repeat", "calculate", "iterate", "evaluate", "collect",
               "split", "load", "save", "send", "fetch", "push", "pull", "commit", "compile", "launch", "remove",
               "clean", "prepare", "validate", "analyse", "analyze", "sort", "merge", "normalize", "tokenize",
               "filter", "predict", "encode", "find", "keep", "take", "go", "make", "put", "learn", "fine-tune",
               "maximize", "minimize", "optimize", "identify", "determine", "specify", "verify", "test", "connect"}
_NOT_VERB = {"premier", "dernier", "entier", "leur", "notre", "votre", "autre", "entre", "contre", "pour",
             "cluster", "docker", "master", "serveur", "dossier", "fichier", "cahier", "papier", "clavier",
             "métier", "plaisir", "avenir", "désir", "loisir", "noir", "soir", "miroir", "espoir", "titre",
             "filtre", "centre", "ordre", "nombre", "membre", "chiffre", "livre", "libre", "propre", "lettre",
             "paramètre", "registre", "container", "conteneur", "manager", "worker", "user", "owner", "layer",
             "mètre", "fenêtre", "maître", "autre", "notre", "votre", "quatre", "cadre", "chapitre", "genre",
             "matière", "manière", "première", "dernière", "frontière", "carrière", "lumière", "barrière",
             "router", "server", "player", "parser", "header", "footer", "folder", "number", "computer",
             "transformer", "encoder", "decoder", "tracker", "jobtracker", "tasktracker", "reducer", "mapper",
             "scheduler", "monitor", "after", "never", "other", "under", "over", "however", "together", "either",
             "whether", "rather", "sinistre", "ministre", "siècle", "spectre", "théâtre", "désastre", "monstre",
             "partir", "plusieurs", "leurs", "former", "sauf"}
_STEP_PREFIX = re.compile(r"^\s*(?:[-•▪►➢o*]\s*)?(?:(?:étape|step|phase)\s*\d{1,2}\s*[:.)/-]?|\d{1,2}\s*[.)/-])\s*", re.I)
_DEF_HEAD_COPULA = re.compile(r"^\s*(?:(?:le|la|les|l['’]|un|une|the|an?)\s+)?[\w'’()\-/ ]{1,40}?\s+"
                              r"(?:est une?|sont des|désigne|consiste en|signifie|is an?|are (?:a|an|the)|means|"
                              r"refers to|is defined as)\s", re.I)
_LABEL_HEAD = re.compile(r"(?i)^\s*(?:(?:étape|step|phase|partie|part|atelier|lab|tp|td|exercice|exercise|question|"
                         r"task|chapitre|chapter|module|niveau|level)\s*#?\d*|ex\d*|exemples?|examples?|note|nb|"
                         r"remarques?|attention|important|rappel|reminder|objectifs?|goals?|résultats?|results?|"
                         r"conclusion|contexte?|context|input|output|data|données|sortie|entrée|"
                         r"avantages?|advantages?|inconvénients?|disadvantages?|drawbacks?|limites?|limitations?|"
                         r"problèmes?|problems?|risques?|risks?|bénéfices?|benefits?|intérêts?)\s*$")


def starts_with_action(text: str) -> bool:
    """La phrase commence-t-elle par une consigne (infinitif « Créer… », impératif « Use… ») ?"""
    body = _STEP_PREFIX.sub("", text or "")
    if re.match(r"^\s*[\w'’-]+(?:\s+[\w'’-]+){0,3}\s*:", body):
        return False                        # « Léger : … », « Configuration : … » : une étiquette, pas une consigne
    words = re.findall(r"[A-Za-zÀ-ÿ'’-]+", body)
    if not words:
        return False
    w = words[0].lower()
    if w in ("se", "s'", "s’", "to", "ne", "n'") and len(words) > 1:
        w = words[1].lower()
    w = re.sub(r"^[sln]['’]", "", w)
    if w in _EN_ACTIONS:
        return not (len(words) > 1 and words[1].lower() in ("of", "de", "du", "des", "cases", "case"))
    return (len(w) >= 5 and w.endswith(("er", "ir", "re")) and w not in _NOT_VERB
            and words[0][:1].isupper())


def _colon_definition(t: str, sec: str) -> bool:
    colon = t.find(":")
    if not 0 < colon <= 40:
        return False
    head, rest = t[:colon].strip(), t[colon + 1:].strip()
    if not head or len(head.split()) > 5 or _LABEL_HEAD.match(head) or CUES["cue_advantage"].fullmatch(head) \
            or CUES["cue_disadvantage"].fullmatch(head):
        return False                        # étiquette (« Étape 2 », « Exemple », « drawback ») : pas une notion
    if SECTION_CUES["sec_advantage"].search(sec) or SECTION_CUES["sec_disadvantage"].search(sec):
        return False                        # « Léger : … » sous « Avantages » : qualité en étiquette (tests 4-5)
    return not starts_with_action(rest)     # « Lancer : docker run … » : une consigne (test 3)


def _rules_v2() -> bool:
    try:
        from app.core.config import settings
        return bool(getattr(settings, "type_rules_v2", True))
    except Exception:  # noqa: BLE001  (outils hors service : version 2 par défaut)
        return True


def rule_type(row: dict) -> str:
    """Tests de la grille v2.1, dans l'ordre ; renvoie un label fin (7 classes).
    Réglage `type_rules_v2` = False : indices de la version 1 (comparaison avant / après)."""
    raw = row.get("text", "") or ""
    t = preprocess(raw, row.get("language", "")).clean
    sec = row.get("section_title", "") or ""
    if not _rules_v2():
        colon = t.find(":")
        definition = CUES["cue_definition"].search(t) or (0 < colon <= 40)
        process = CUES["cue_process"].search(t)
    else:
        definition = _DEF_HEAD_COPULA.match(t) or _colon_definition(t, sec)
        after_label = t.split(":", 1)[1] if 0 < t.find(":") <= 40 else ""
        process = CUES["cue_process"].search(t) or starts_with_action(raw) or starts_with_action(t) \
            or starts_with_action(after_label)      # « Étape 2 : Lancer le build », « Exercice : Créer… »
    if definition or SECTION_CUES["sec_definition"].search(sec):
        return "DEFINITION"
    if CUES["cue_comparison"].search(t):
        return "COMPARISON"
    if process:
        return "PROCESS"
    if CUES["cue_disadvantage"].search(t) or SECTION_CUES["sec_disadvantage"].search(sec):
        return "DISADVANTAGE"
    if CUES["cue_advantage"].search(t) or SECTION_CUES["sec_advantage"].search(sec):
        return "ADVANTAGE"
    if CUES["cue_application"].search(t) or SECTION_CUES["sec_application"].search(sec):
        return "APPLICATION"
    return "FACT"


def evaluation_polarity(row: dict) -> str:
    """Pour une phrase EVALUATION : ADVANTAGE ou DISADVANTAGE d'après les indices
    (utilisé par la génération de questions, Phase 8)."""
    fine = rule_type(row)
    return fine if fine in ("ADVANTAGE", "DISADVANTAGE") else "EVALUATION"


class GridRuleTypeClassifier(BaseEstimator, ClassifierMixin):
    """Classifieur à règles (aucun apprentissage). `scheme` regroupe les labels fins."""

    def __init__(self, scheme: dict | None = None):
        self.scheme = scheme

    def fit(self, X, y=None):
        self.classes_ = np.array(sorted(set((self.scheme or {}).values()) or FINE_LABELS))
        return self

    def predict(self, X):
        sch = self.scheme or {}
        fine = [rule_type(r) for r in X]            # une seule évaluation des règles par phrase
        return np.array([sch.get(f, f) for f in fine])


# ── Décision détaillée (classificateur hybride, novembre 2026) ───────────────────────────────
# `rule_type` ci-dessus n'est PAS modifié. `rule_decision` refait les mêmes tests, dans le même ordre,
# et renvoie en plus : l'identifiant du test qui a décidé, les autres tests qui se déclenchent aussi
# (contradictions) et une fiabilité A PRIORI (« forte » si l'indice est explicite, « faible » sinon,
# « défaut » pour FACT par élimination). La fiabilité retenue par le moteur hybride est ensuite
# MESURÉE sur les données d'entraînement (précision de chaque test), pas fixée à la main.
COARSE = {"DEFINITION": "DEFINITION", "FACT": "FACT", "PROCESS": "PROCESS", "ADVANTAGE": "EVALUATION",
          "DISADVANTAGE": "EVALUATION", "COMPARISON": "FACT", "APPLICATION": "FACT"}
_PRIOR_STRENGTH = {"T1_copula": "forte", "T1_colon": "forte", "T1_section": "faible", "T1_v1": "faible",
                   "T2_comparison": "faible", "T3_cue": "faible", "T3_action": "faible", "T3_v1": "faible",
                   "T4_text": "forte", "T4_section": "faible", "T5_text": "faible", "T5_section": "faible",
                   "T6_text": "faible", "T6_section": "faible", "T7_default": "défaut"}


def rule_decision(row: dict, v2: bool | None = None) -> dict:
    """Même résultat que `rule_type(row)` (vérifié par les tests), avec la trace de la décision :
    {label (7 types), coarse (4 classes), rule_id, strength_prior, fired (tests déclenchés), contradiction}.
    `v2` : version des règles imposée (None = réglage `type_rules_v2`, comme `rule_type`)."""
    raw = row.get("text", "") or ""
    t = preprocess(raw, row.get("language", "")).clean
    sec = row.get("section_title", "") or ""
    fired: list[tuple[str, str]] = []           # (identifiant, label fin), dans l'ordre de la grille
    if not (_rules_v2() if v2 is None else v2):
        colon = t.find(":")
        if CUES["cue_definition"].search(t) or (0 < colon <= 40):
            fired.append(("T1_v1", "DEFINITION"))
        if SECTION_CUES["sec_definition"].search(sec):
            fired.append(("T1_section", "DEFINITION"))
        if CUES["cue_comparison"].search(t):
            fired.append(("T2_comparison", "COMPARISON"))
        if CUES["cue_process"].search(t):
            fired.append(("T3_v1", "PROCESS"))
    else:
        if _DEF_HEAD_COPULA.match(t):
            fired.append(("T1_copula", "DEFINITION"))
        if _colon_definition(t, sec):
            fired.append(("T1_colon", "DEFINITION"))
        if SECTION_CUES["sec_definition"].search(sec):
            fired.append(("T1_section", "DEFINITION"))
        if CUES["cue_comparison"].search(t):
            fired.append(("T2_comparison", "COMPARISON"))
        after_label = t.split(":", 1)[1] if 0 < t.find(":") <= 40 else ""
        if CUES["cue_process"].search(t):
            fired.append(("T3_cue", "PROCESS"))
        if starts_with_action(raw) or starts_with_action(t) or starts_with_action(after_label):
            fired.append(("T3_action", "PROCESS"))
    if CUES["cue_disadvantage"].search(t):
        fired.append(("T4_text", "DISADVANTAGE"))
    if SECTION_CUES["sec_disadvantage"].search(sec):
        fired.append(("T4_section", "DISADVANTAGE"))
    if CUES["cue_advantage"].search(t):
        fired.append(("T5_text", "ADVANTAGE"))
    if SECTION_CUES["sec_advantage"].search(sec):
        fired.append(("T5_section", "ADVANTAGE"))
    if CUES["cue_application"].search(t):
        fired.append(("T6_text", "APPLICATION"))
    if SECTION_CUES["sec_application"].search(sec):
        fired.append(("T6_section", "APPLICATION"))
    rule_id, label = fired[0] if fired else ("T7_default", "FACT")
    # contradiction : un autre test donne une AUTRE classe finale ; avantage + inconvénient dans la même
    # phrase compte aussi (polarité ambiguë, même si les deux donnent EVALUATION)
    others = {COARSE[lab] for _, lab in fired[1:]} - {COARSE[label]}
    pol = {lab for _, lab in fired if lab in ("ADVANTAGE", "DISADVANTAGE")}
    return {"label": label, "coarse": COARSE[label], "rule_id": rule_id,
            "strength_prior": _PRIOR_STRENGTH.get(rule_id, "faible"),
            "fired": [i for i, _ in fired], "contradiction": bool(others) or len(pol) == 2}
