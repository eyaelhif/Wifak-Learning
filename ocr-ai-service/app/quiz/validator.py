# -*- coding: utf-8 -*-
"""Phase 9 — Validation automatique des questions générées.

Chaque question passe une liste de contrôles. Une ERREUR la rejette ; un
AVERTISSEMENT la garde mais le signale (relecture humaine conseillée).

Erreurs (rejet) :
  E1  question vide ou trop courte
  E2  moins de 4 options
  E3  la bonne réponse n'est pas exactement une fois parmi les options
  E4  deux options identiques (après normalisation)
  E5  un distracteur contient la réponse ou y est contenu (ambigu)
  E6  phrase à compléter : trou absent, ou réponse encore visible dans la question
  E7  phrase à compléter : un distracteur apparaît dans la phrase (il pourrait être juste)
  E8  traçabilité incomplète (course_id, sentence_id, texte source)
  W4  pas de numéro de page (document sans pages) : avertissement seulement
  E9  option trop longue (> 300 caractères) ou vide
  E10 doublon d'une question déjà acceptée (même question normalisée, même phrase + gabarit,
      ou même réponse avec une phrase quasi identique)
  E12 trou dans une énumération (« (_____, RAM, disque) », « SOURCE/TARGET/_____ ») : un autre élément de la même
      catégorie pourrait aussi être juste, la question serait ambiguë
  E11 réponse devinable : le sigle caché est développé dans la phrase (« _____ – Singular Value
      Decomposition » pour SVD)
  E13 énoncé bruité : mise en forme (« ## », « ** »), date, adresse web, en-tête de diapositive ou mots
      déformés par l'OCR (« menegement », « Tadéquat ») — voir app/quiz/quality.py
  E14 énoncé trop long (> 45 mots) : plusieurs lignes de diapositive fusionnées
  E15 réponse faible : mot générique (« Erreur », « outils »), étiquette (« Principe n 4 »), affirmation
      (« Transparency is essential »), mot déformé par l'OCR, ou sujet de tout le cours dans un trou
  E16 la réponse est écrite telle quelle dans l'énoncé (tous les gabarits)
  E17 biais de longueur fort : la bonne réponse fait plus du double des autres (elle se devine)
  E19 options équivalentes : deux options désignent la même chose (sigle et son développement, même
      terme avec ou sans article) -> deux bonnes réponses possibles
  E20 traçabilité : la bonne réponse d'une question « terme » ou à trou n'apparaît pas dans la phrase source
  E21 phrase à trou : une option ne peut pas grammaticalement entrer dans le trou (« l'_____ » + consonne,
      « le / la _____ » + voyelle) : elle s'élimine sans connaître le cours
  E18 affirmation fausse NON démontrée : une option fausse d'une « affirmation exacte », ou la version
      « Faux » d'un vrai / faux, sans la phrase du cours qui la contredit (`falsity_evidence`)
Avertissements :
  W1  biais de longueur : la bonne réponse est nettement la plus longue (indice pour deviner)
  W2  options de natures différentes (nombres et texte mélangés)
  W3  indice lexical : un mot de la réponse se retrouve (même racine) dans la question
      (« Chaque VM intègre son propre système » -> « OS Intégré »)
"""
from __future__ import annotations

import html as h
import json
import re
from collections import Counter
from pathlib import Path

try:
    from app.quiz.distractor_generator import norm
    from app.quiz.question_generator import BLANK
    from app.quiz import quality as qa
except Exception:  # noqa: BLE001
    raise

MIN_OPTIONS = 4


def _expanded(acronym: str, text: str) -> bool:
    """Vrai si une suite de mots de `text` a pour initiales le sigle (SVD <- Singular Value Decomposition)."""
    letters = acronym.rstrip("s").upper()
    words = re.findall(r"[A-Za-zÀ-ÿ]+", text)
    initials = "".join(w[0].upper() for w in words)
    return len(letters) >= 2 and letters in initials and any(
        "".join(w[0].upper() for w in words[i:i + len(letters)]) == letters
        and all(w[0].isupper() for w in words[i:i + len(letters)]) for i in range(len(words)))


def _tokens(s: str) -> set:
    return set(norm(s).split())


# réponses qui sont des TERMES (pas des phrases) : contrôlées par quality.weak_answer (E15)
_TERM_TEMPLATES = ("definition_term", "cloze_term", "association_category", "association_examples")


_ARTICLE = re.compile(r"(?i)^(?:le|la|les|l['’]|un|une|des|du|the|an?)\s*")
_VOWEL_START = re.compile(r"(?i)^[aeiouyàâäéèêëîïôöùûüœh]")


def _same_thing(a: str, b: str) -> bool:
    """Deux options qui désignent la même chose : même terme sans article, ou sigle + développement."""
    na, nb = norm(_ARTICLE.sub("", a)), norm(_ARTICLE.sub("", b))
    if na and na == nb:
        return True
    for x, y in ((a, b), (b, a)):
        if re.fullmatch(r"[A-Z][A-Z0-9]{1,7}s?", x.strip()) and len(y.split()) >= 2 and _expanded(x.strip(), y):
            return True
    return False


def _blank_grammar_ok(qtext: str, option: str) -> bool:
    m = re.search(r"(?i)(?:^|[\s(«“\"])(l['’]|le|la)\s*" + re.escape(BLANK), qtext)
    if not m or re.fullmatch(r"[A-Z][A-Z0-9]{1,7}s?", option.strip()) or re.match(r"\d", option.strip()):
        return True
    vowel = bool(_VOWEL_START.match(option.strip()))
    return vowel if m.group(1).lower().startswith("l'") or m.group(1).lower().startswith("l’") else not vowel


def check_question(q: dict, course_words=None, n_sentences: int = 0) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    opts = [str(o) for o in q.get("options") or []]
    ans = str(q.get("answer") or "")
    qtext = str(q.get("question") or "")
    if len(qtext.strip()) < 10:
        errors.append("E1")
    tpl = str(q.get("template", ""))
    if len(opts) < (2 if tpl == "true_false" else MIN_OPTIONS):
        errors.append("E2")             # vrai / faux : 2 options
    if sum(1 for o in opts if o == ans) != 1:
        errors.append("E3")
    n_opts = [norm(o) for o in opts]
    if len(set(n_opts)) != len(n_opts):
        errors.append("E4")
    na = norm(ans)
    for o in opts:
        no = norm(o)
        if o != ans and no and na and (f" {na} " in f" {no} " or f" {no} " in f" {na} "):
            errors.append("E5")
            break
    if str(q.get("template", "")).startswith("cloze"):
        if BLANK not in qtext or f" {na} " in f" {norm(qtext)} ":
            errors.append("E6")
        src = f" {norm(q.get('source_text', ''))} "
        if any(o != ans and f" {norm(o)} " in src for o in opts):
            errors.append("E7")
        if re.fullmatch(r"[A-Z][A-Z0-9]{1,7}s?", ans) and _expanded(ans, qtext):
            errors.append("E11")
        b = re.escape(BLANK)
        if re.search(rf"[(,]\s*{b}\s*[,)]|{b}\s*,\s*[^,]{{1,25}},|,\s*[^,]{{1,25}},\s*{b}|/\s*{b}|{b}\s*/", qtext):
            errors.append("E12")
    for k in ("course_id", "sentence_id", "source_text"):
        if not q.get(k):
            errors.append("E8")
            break
    else:
        if q.get("page") in (None, ""):
            warnings.append("W4")               # document sans pages (Word, PowerPoint) : la section suffit
    if any(_same_thing(x, y) for i, x in enumerate(opts) for y in opts[i + 1:]):
        errors.append("E19")
    if tpl.startswith(("definition_term", "cloze", "association")) and na \
            and f" {na} " not in f" {norm(q.get('source_text', ''))} ":
        errors.append("E20")
    if tpl.startswith("cloze") and not all(_blank_grammar_ok(qtext, o) for o in opts):
        errors.append("E21")
    if tpl == "statement_true" or (tpl == "true_false" and q.get("answer_index") == 1):
        proofs = [e for e in q.get("falsity_evidence") or [] if e.get("contradicted_by")]
        if len(proofs) < (len(opts) - 1 if tpl == "statement_true" else 1):
            errors.append("E18")
    others = [len(o) for o in opts if o != ans]
    if any(not o.strip() or len(o) > 300 for o in opts):
        errors.append("E9")
    # ── formulation (app/quiz/quality.py) ──
    if qa.noise_reason(qtext, course_words) or any(qa.noise_reason(o, course_words) for o in opts):
        errors.append("E13")
    # « remettre dans l'ordre » : l'énoncé contient les étapes, il est plus long par nature
    if len(qtext.split()) > qa.MAX_STEM_WORDS * (2 if tpl == "order_steps" else 1):
        errors.append("E14")
    if tpl.startswith(_TERM_TEMPLATES) and qa.weak_answer(ans, course_words, n_sentences,
                                                          allow_topic=not tpl.startswith("cloze")):
        errors.append("E15")
    if not tpl.startswith(("cloze", "statement", "association", "true_false", "order")) and na and len(na) >= 4 and f" {na} " in f" {norm(qtext)} ":
        errors.append("E16")
    if others and len(ans) > 2.0 * (sum(others) / len(others)) and len(ans) > max(others) + 25:
        errors.append("E17")
    others = [len(o) for o in opts if o != ans]
    if others and len(ans) > 1.8 * (sum(others) / len(others)) and len(ans) > max(others) + 15:
        warnings.append("W1")
    q_stems = {w[:5] for w in norm(qtext).split() if len(w) >= 4}
    if any(w[:5] in q_stems for w in na.split() if len(w) >= 4):
        warnings.append("W3")
    is_num = [bool(re.fullmatch(r"[\d.,\s%€$]+\w{0,8}", o.strip())) for o in opts]
    if any(is_num) and not all(is_num):
        warnings.append("W2")
    return errors, warnings


def validate_quiz(questions: list[dict], course_words=None, n_sentences: int = 0) -> tuple[list[dict], dict]:
    """`course_words` (quality.course_word_counts des phrases du cours) : évite de prendre un terme du
    cours répété (« oozie », « dockerfile ») pour un mot déformé par l'OCR. Sans lui, on utilise les
    phrases sources des questions."""
    if course_words is None:
        course_words = qa.course_word_counts([q.get("source_text") or "" for q in questions])
    valid, seen_q, seen_src, seen_ans = [], set(), set(), []
    rejections, warns = Counter(), Counter()
    for q in questions:
        errors, warnings = check_question(q, course_words, n_sentences)
        key_q = norm(q.get("question", ""))
        key_s = (q.get("sentence_id"), q.get("template"), q.get("target"))
        near = any(a == norm(q.get("answer", "")) and len(t & _tokens(q.get("source_text", ""))) >=
                   0.6 * max(len(t), 1) for a, t in seen_ans)
        if not errors and (key_q in seen_q or key_s in seen_src or near):
            errors.append("E10")
        q["validation"] = {"errors": errors, "warnings": warnings}
        if errors:
            rejections.update(errors)
            continue
        warns.update(warnings)
        seen_q.add(key_q)
        seen_src.add(key_s)
        seen_ans.append((norm(q.get("answer", "")), _tokens(q.get("source_text", ""))))
        valid.append(q)
    report = {"n_generated": len(questions), "n_valid": len(valid),
              "rejections": dict(rejections), "warnings": dict(warns),
              "by_template": dict(Counter(q["template"] for q in valid)),
              "by_difficulty": dict(Counter(q.get("difficulty") for q in valid)),
              "rejected": [{"sentence_id": q["sentence_id"], "template": q["template"], "question": q["question"],
                            "errors": q["validation"]["errors"]} for q in questions if q["validation"]["errors"]]}
    return valid, report


def _html(classified: dict, valid: list[dict], report: dict) -> str:
    cards = []
    for n, q in enumerate(valid, 1):
        opts = "".join(f'<li class="{"ok" if i == q["answer_index"] else ""}">{chr(65 + i)}. {h.escape(o)}</li>'
                       for i, o in enumerate(q["options"]))
        warn = (' <span class="w">⚠ ' + ", ".join(q["validation"]["warnings"]) + "</span>") \
            if q["validation"]["warnings"] else ""
        cards.append(f'<div class="c"><div class="m">#{n} · {h.escape(q["template"])} · {h.escape(str(q["difficulty"]))} · '
                     f'p.{h.escape(str(q["page"]))} · {h.escape(str(q["concept"] or ""))}{warn}</div>'
                     f'<p class="q">{h.escape(q["question"]).replace(chr(10), "<br>")}</p><ul>{opts}</ul>'
                     f'<p class="e">{h.escape(q["explanation"])}</p></div>')
    rej = "".join(f'<li><code>{", ".join(r["errors"])}</code> {h.escape(r["question"][:140])}</li>'
                  for r in report["rejected"])
    return f"""<!doctype html><html lang="fr"><meta charset="utf-8"><title>Quiz — {h.escape(str(classified.get('source_file')))}</title>
<style>body{{font:15px/1.5 "Segoe UI",Arial,sans-serif;margin:0;background:#f6f7f9;color:#1d2330}}main{{max-width:900px;margin:0 auto;padding:16px}}
.c{{background:#fff;border:1px solid #e3e6ec;border-radius:10px;padding:14px 16px;margin:10px 0}}.m{{font-size:12px;color:#6b7280}}
.q{{font-weight:600;margin:6px 0}}ul{{list-style:none;padding:0;margin:0}}li{{padding:3px 8px;border-radius:6px}}li.ok{{background:#e5f5ec;color:#1f8a4c;font-weight:600}}
.e{{font-size:13px;color:#6b7280;margin:8px 0 0}}.w{{color:#b45309}}details{{background:#fff;border:1px solid #e3e6ec;border-radius:10px;padding:10px 16px}}</style>
<main><h2>Quiz généré — {h.escape(str(classified.get('source_file')))}</h2>
<p>{report['n_generated']} questions générées · <b>{report['n_valid']} validées</b> · gabarits {h.escape(str(report['by_template']))}
· difficulté {h.escape(str(report['by_difficulty']))}</p>
{''.join(cards)}
<details><summary>Questions rejetées par la validation ({len(report['rejected'])})</summary><ul>{rej}</ul>
<p>E3 réponse absente/multiple · E4 doublon d'options · E5 distracteur ambigu · E6 trou/réponse visible ·
E7 distracteur présent dans la phrase · E10 question en double · E11 sigle développé dans la phrase · E12 trou dans une énumération ·
E13 énoncé bruité · E14 énoncé trop long · E15 réponse faible · E16 réponse dans l'énoncé · E17 réponse qui se devine à sa longueur · E18 affirmation fausse non démontrée · E19 options équivalentes · E20 réponse absente de la source · E21 option impossible dans le trou<br>
Avertissements : W1 réponse nettement la plus longue · W2 nombres et texte mélangés · W3 indice lexical dans la question</p></details></main></html>"""


def write_quiz_outputs(classified: dict, valid: list[dict], report: dict, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cid = classified.get("course_id") or "course"
    jp = out_dir / f"{cid}_quiz.json"
    jp.write_text(json.dumps({"course_id": cid, "source_file": classified.get("source_file"),
                              "report": report, "questions": valid}, ensure_ascii=False, indent=2), encoding="utf-8")
    hp = out_dir / f"{cid}_quiz.html"
    hp.write_text(_html(classified, valid, report), encoding="utf-8")
    return [jp, hp]
