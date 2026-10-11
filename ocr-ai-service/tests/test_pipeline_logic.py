"""Test autonome (sans fitz/pydantic) de la logique ajoutee cette session.
Caracteres speciaux exprimes en \\uXXXX pour eviter tout probleme d'encodage
lors du transfert du fichier.
"""

EM_DASH = "—"       # tiret cadratin
SQUARE = "■"        # carre plein (marqueur niveau 1)
BULLET = "•"        # puce ronde standard
PUA_BULLET = ""    # glyphe de zone d'usage prive (police substituee)
ARROW = "→"         # fleche ->

_SENTENCE_OPENERS = set("\"'([{" + "«" + "“" + "‘" + "¿" + "¡")
_ARROW_CHARS = set(ARROW + "←↔⇒⇔↑↓↕⟶⟵⟹⟸")


def is_bullet_glyph(ch: str) -> bool:
    if not ch or ch.isspace():
        return False
    if ch.isalnum():
        return False
    if ch in _ARROW_CHARS or ch in _SENTENCE_OPENERS:
        return False
    return True


def trim_token_edges(tokens):
    tokens = list(tokens)
    while tokens and not tokens[0][0].strip():
        tokens.pop(0)
    while tokens and not tokens[-1][0].strip():
        tokens.pop()
    if tokens:
        t0, b0 = tokens[0]
        tokens[0] = (t0.lstrip(), b0)
    if tokens:
        t1, b1 = tokens[-1]
        tokens[-1] = (t1.rstrip(), b1)
    return tokens


def tokens_plain_and_bold_ranges(tokens):
    parts = []
    ranges = []
    pos = 0
    run_start = None
    for t, is_bold in tokens:
        if is_bold and t.strip():
            if run_start is None:
                run_start = pos
        elif run_start is not None:
            ranges.append((run_start, pos))
            run_start = None
        parts.append(t)
        pos += len(t)
    if run_start is not None:
        ranges.append((run_start, pos))
    return "".join(parts), ranges


import re as _re
NUMBERED_RE = _re.compile(r"^\d+[.)]\s+")


def process_line(tokens, pending_marker):
    tokens = trim_token_edges(tokens)
    if not tokens:
        return None, pending_marker
    plain_probe = "".join(t for t, _ in tokens)
    if len(plain_probe) <= 2 and all(is_bullet_glyph(ch) for ch in plain_probe):
        return "PENDING", (plain_probe[0] if plain_probe else None)

    marker = None
    is_list = False
    first_text, first_bold = tokens[0]
    if first_text and is_bullet_glyph(first_text[0]):
        marker = first_text[0]
        rest = first_text[1:].lstrip()
        if rest:
            tokens[0] = (rest, first_bold)
        else:
            tokens.pop(0)
            while tokens and not tokens[0][0].strip():
                tokens.pop(0)
            if tokens:
                t0, b0 = tokens[0]
                tokens[0] = (t0.lstrip(), b0)
        is_list = True
        pending_marker = None
    elif pending_marker is not None:
        marker = pending_marker
        is_list = True
        pending_marker = None
    else:
        if NUMBERED_RE.match(plain_probe):
            is_list = True
        pending_marker = None

    if not tokens:
        return None, pending_marker
    text, bold_ranges = tokens_plain_and_bold_ranges(tokens)
    if not text:
        return None, pending_marker
    return {"text": text, "marker": marker, "is_list": is_list, "bold_ranges": bold_ranges}, pending_marker


def is_near_flat_crop(img):
    small = img.convert("RGB").resize((48, 48))
    total = 48 * 48
    colors = small.getcolors(total)
    if colors is None or len(colors) > 40:
        return False  # trop de couleurs distinctes -> contenu reel
    colors.sort(reverse=True)
    top4_ratio = sum(c for c, _ in colors[:4]) / total
    return top4_ratio >= 0.93


def sp(text, bold=False):
    return (text, bold)


failures = []


def check(name, cond):
    status = "OK" if cond else "FAIL"
    print("[%s] %s" % (status, name))
    if not cond:
        failures.append(name)


# 1. Tiret standard (categorie Unicode Pd)
r, pm = process_line([sp(EM_DASH + "Some workers are asked to start")], None)
check("tiret cadratin standard detecte comme puce", r["is_list"] and r["marker"] == EM_DASH)
check("texte sans le tiret", r["text"] == "Some workers are asked to start")

# 2. Glyphe de police substituee (zone d'usage prive, non couvert par Pd)
r, pm = process_line([sp(PUA_BULLET + "Data collected via crowdsourcing")], None)
check("glyphe PUA (police substituee) detecte comme puce", r["is_list"] and r["marker"] == PUA_BULLET)
check("texte sans le glyphe PUA", r["text"] == "Data collected via crowdsourcing")

# 3. Puce carre + gras partiel inline
r, pm = process_line(
    [sp(SQUARE), sp("Data collected via "), sp("crowdsourcing platforms", True), sp(" (workers)")],
    None,
)
check("marqueur carre conserve tel quel", r["marker"] == SQUARE)
check("texte complet reconstruit", r["text"] == "Data collected via crowdsourcing platforms (workers)")
bold_a, bold_b = r["bold_ranges"][0]
check("gras inline correctement delimite", r["text"][bold_a:bold_b] == "crowdsourcing platforms")

# 4. Glyphe seul sur sa ligne (pending) puis texte reel sur la ligne suivante
r1, pm = process_line([sp(BULLET)], None)
check("ligne glyphe seul -> PENDING", r1 == "PENDING" and pm == BULLET)
r2, pm = process_line([sp("Ex: Empathetic Dialogues")], pm)
check("glyphe pending rattache a la ligne suivante", r2["is_list"] and r2["marker"] == BULLET)

# 5. Numerotation explicite : numero conserve dans le texte, pas de marker
r, pm = process_line([sp("1) Premier point important")], None)
check("numerotation detectee comme liste", r["is_list"] and r["marker"] is None)
check("numero conserve dans le texte", r["text"].startswith("1)"))

# 6. Phrase normale commencant par une parenthese -> PAS une puce
r, pm = process_line([sp("(see section 3 for details)")], None)
check("parenthese d'ouverture n'est pas une puce", not r["is_list"])

# 7. Fleche en tete de ligne -> PAS une puce
r, pm = process_line([sp(ARROW + " leads to convergence")], None)
check("fleche en tete n'est pas une puce", not r["is_list"])

# 8. Filtre image quasi plate (placeholder video noir) vs contenu reel
from PIL import Image, ImageDraw
black = Image.new("RGB", (200, 120), (0, 0, 0))
check("rectangle noir uni -> filtre (near flat)", is_near_flat_crop(black))

black_with_border = Image.new("RGB", (200, 120), (255, 255, 255))
d = ImageDraw.Draw(black_with_border)
d.rectangle([8, 8, 192, 112], fill=(0, 0, 0))
check("rectangle noir + bordure blanche (padding) -> filtre", is_near_flat_crop(black_with_border))

textish = Image.new("RGB", (200, 120), (255, 240, 240))
d = ImageDraw.Draw(textish)
for i in range(40):
    d.line([(5 + i * 4, 10), (5 + i * 4, 100)], fill=(20 + i * 5, 10, 10), width=1)
d.text((10, 10), "PRACTICE: some real text content here", fill=(0, 0, 0))
check("image avec du contenu (texte/traits) -> PAS filtree", not is_near_flat_crop(textish))

practice_like = Image.new("RGB", (600, 260), (250, 210, 215))
d = ImageDraw.Draw(practice_like)
d.rectangle([0, 0, 599, 259], outline=(180, 60, 70), width=3)
for i, ln in enumerate([
    "PRACTICE :", "Let's search the word on Wordnet website",
    "Q1: how many senses exist for this word?", "Q2: what is the size of the synset?",
]):
    d.text((20, 20 + i * 40), ln, fill=(20, 10, 10))
check("encadre colore avec texte clairsem\u00e9 -> PAS filtre", not is_near_flat_crop(practice_like))

short_word_box = Image.new("RGB", (300, 90), (255, 245, 220))
d = ImageDraw.Draw(short_word_box)
d.rectangle([0, 0, 299, 89], outline=(200, 150, 50), width=2)
d.text((15, 30), "Remarque", fill=(30, 20, 0))
check("encadre avec un seul mot court -> PAS filtre", not is_near_flat_crop(short_word_box))


# 9. Fusion de continuation
def continuation_merge(lines):
    merged = []
    cont_tol = 8.0
    for ln in lines:
        if merged and not ln.get("is_list", False) and merged[-1].get("is_list", False):
            prev = merged[-1]
            gap = ln.get("y", 0.0) - prev.get("y1", prev.get("y", 0.0))
            line_h = max(ln.get("size", 10.0), prev.get("size", 10.0), 8.0)
            indent_ok = ln.get("indent", 0.0) >= prev.get("indent", 0.0) - cont_tol
            if indent_ok and -2.0 <= gap <= line_h * 0.65:
                base = prev["text"].rstrip()
                addition = ln["text"].lstrip()
                shift = len(base) + 1
                shifted = [(a + shift, b + shift) for a, b in ln.get("bold_ranges", [])]
                prev["text"] = (base + " " + addition).strip()
                prev["bold_ranges"] = list(prev.get("bold_ranges", [])) + shifted
                prev["y1"] = ln.get("y1", prev.get("y1", prev["y"]))
                continue
        merged.append(dict(ln))
    return merged


lines_a = [
    {"text": "Some workers are asked to start the conversation following an emotional",
     "is_list": True, "indent": 40, "y": 100, "y1": 112, "size": 10, "bold_ranges": []},
    {"text": "prompt.", "is_list": False, "indent": 40, "y": 113, "y1": 124, "size": 10, "bold_ranges": []},
]
out_a = continuation_merge(lines_a)
check("continuation sans puce fusionnee dans le point precedent",
      len(out_a) == 1 and out_a[0]["text"].endswith("prompt."))

lines_b = [
    {"text": "Some workers are asked to start the conversation following an emotional prompt.",
     "is_list": True, "indent": 40, "y": 100, "y1": 112, "size": 10, "bold_ranges": []},
    {"text": "Others have to reply.", "is_list": True, "indent": 40, "y": 113, "y1": 124, "size": 10, "bold_ranges": []},
]
out_b = continuation_merge(lines_b)
check("deux puces distinctes restent separees", len(out_b) == 2)



# ---------------------------------------------------------------------------
# 11. Fusion generale des paragraphes de corps de texte (wrap sans puce)
# ---------------------------------------------------------------------------

def ends_mid_sentence(text):
    s = text.rstrip()
    if not s:
        return False
    return s[-1] not in ".!?:;)\u00bb\u201d\"\u2019'"

def general_continuation_merge(lines):
    """Reproduit la nouvelle boucle de fusion generale (paragraphes +
    listes) de _parse_lines."""
    merged = []
    cont_tol = 8.0
    for ln in lines:
        is_plain_text = ln.get("kind") == "text" and ln.get("level", 0) == 0
        prev = merged[-1] if merged else None
        prev_is_plain_text = bool(prev) and prev.get("kind") == "text" and prev.get("level", 0) == 0
        merge = False
        if is_plain_text and not ln.get("is_list", False) and prev_is_plain_text:
            if prev.get("is_list", False):
                merge = True
            elif ends_mid_sentence(prev.get("text", "")):
                merge = True
        if merge:
            gap = ln.get("y", 0.0) - prev.get("y1", prev.get("y", 0.0))
            line_h = max(ln.get("size", 10.0), prev.get("size", 10.0), 8.0)
            indent_ok = ln.get("indent", 0.0) >= prev.get("indent", 0.0) - cont_tol
            if indent_ok and -2.0 <= gap <= line_h * 0.65:
                base = prev["text"].rstrip()
                addition = ln["text"].lstrip()
                shift = len(base) + 1
                shifted = [(a + shift, b + shift) for a, b in ln.get("bold_ranges", [])]
                prev["text"] = (base + " " + addition).strip()
                prev["bold_ranges"] = list(prev.get("bold_ranges", [])) + shifted
                prev["y1"] = ln.get("y1", prev.get("y1", prev["y"]))
                continue
        merged.append(dict(ln))
    return merged

def mk(text, y, y1=None, indent=40, size=11, is_list=False, kind="text", level=0):
    return {"text": text, "y": y, "y1": y1 if y1 is not None else y + 12,
            "indent": indent, "size": size, "is_list": is_list, "kind": kind,
            "level": level, "bold_ranges": []}

# Cas reel signale : intro fragmentee ligne par ligne (paragraphe EN)
intro_lines = [
    mk("We know that you care how we use information", 100),
    mk("about you, and we appreciate your trust in us to", 112),
    mk("do that carefully and sensibly.  This Notice", 124),
    mk("outlines how we collect and use the personal", 136),
    mk("data of our employees.", 148),
]
out = general_continuation_merge(intro_lines)
check("paragraphe fragmente sur 5 lignes -> refusionne en 1 seul bloc",
      len(out) == 1 and out[0]["text"] == "We know that you care how we use information about you, and we appreciate your trust in us to do that carefully and sensibly.  This Notice outlines how we collect and use the personal data of our employees.")

# Cas reel : en-tete "A qui s'applique cette Notice de confidentialite ?"
# fragmente mot par mot
header_words = ["A", "qui", "s'applique", "cette", "Notice", "de", "confidentialit\u00e9 ?"]
header_lines = [mk(w, 200 + i * 12) for i, w in enumerate(header_words)]
out2 = general_continuation_merge(header_lines)
check("en-tete fragmente mot par mot -> refusionne en 1 seule phrase",
      len(out2) == 1 and out2[0]["text"] == "A qui s'applique cette Notice de confidentialit\u00e9 ?")

# Deux paragraphes COURTS mais DISTINCTS (chacun se termine par une vraie
# ponctuation de fin de phrase) proches verticalement -> ne doivent PAS
# fusionner en un seul bloc.
distinct_paras = [
    mk("Ceci est un premier paragraphe complet.", 300),
    mk("Ceci est un second paragraphe, totalement independant.", 312),
]
out3 = general_continuation_merge(distinct_paras)
check("deux paragraphes distincts (ponctuation finale) restent separes",
      len(out3) == 2)


# ---------------------------------------------------------------------------
# 12. Detection de colonnes tolerante au bruit (tableau bilingue EN/FR)
# ---------------------------------------------------------------------------

def detect_columns_weighted(ordered_lines, page_width):
    if not ordered_lines or page_width <= 0:
        return [(0.0, page_width)]
    max_col_width = page_width * 0.55
    bins = 50
    bin_w = page_width / bins
    weight = [0.0] * bins
    total_weighted_chars = 0.0
    for text, bbox, _hf in ordered_lines:
        if bbox is None:
            continue
        x0, x1 = bbox[0], bbox[2]
        if (x1 - x0) > max_col_width:
            continue
        n = max(1, len(text))
        total_weighted_chars += n
        b0 = max(0, min(bins - 1, int(x0 / bin_w)))
        b1 = max(0, min(bins - 1, int(x1 / bin_w)))
        span = max(1, b1 - b0 + 1)
        per_bin = n / span
        for b in range(b0, b1 + 1):
            weight[b] += per_bin
    noise_tol = max(1.0, total_weighted_chars * 0.006)
    covered = [w > noise_tol for w in weight]

    gaps = []
    i = 0
    while i < bins:
        if not covered[i]:
            j = i
            while j < bins and not covered[j]:
                j += 1
            gaps.append((i, j))
            i = j
        else:
            i += 1

    candidates = []
    for gi, gj in gaps:
        gx0, gx1 = gi * bin_w, gj * bin_w
        if gx1 - gx0 < page_width * 0.02:
            continue
        mid = (gx0 + gx1) / 2.0
        if page_width * 0.25 <= mid <= page_width * 0.75:
            candidates.append((gx0, gx1))
    if not candidates:
        return [(0.0, page_width)]
    gx0, gx1 = max(candidates, key=lambda g: g[1] - g[0])
    split = (gx0 + gx1) / 2.0
    left_chars = sum(len(t) for t, bbox, _hf in ordered_lines if bbox and (bbox[0] + bbox[2]) / 2 < split)
    right_chars = sum(len(t) for t, bbox, _hf in ordered_lines if bbox and (bbox[0] + bbox[2]) / 2 >= split)
    total_chars = left_chars + right_chars
    if total_chars < 40 or min(left_chars, right_chars) < total_chars * 0.15:
        return [(0.0, page_width)]
    return [(0.0, split), (split, page_width)]

# Page bilingue simulee : 2 colonnes propres (0-280 / 320-600 sur 600pt de
# large), MAIS une seule ligne deborde legerement dans la gouttiere (ex. une
# cellule de tableau un chouia plus large sur une ligne) -> ne doit PAS
# bloquer la detection.
page_w = 600.0
lines_bi = []
y = 50
for i in range(30):
    lines_bi.append((("English paragraph line %d filler text here" % i), (20, y, 280, y + 10), False))
    lines_bi.append((("Paragraphe francais ligne %d texte de remplissage" % i), (320, y, 590, y + 10), False))
    y += 14
# une seule ligne isolee qui deborde un peu dans la zone 280-320
lines_bi.append(("mot isole qui deborde", (270, 500, 330, 510), False))

cols = detect_columns_weighted(lines_bi, page_w)
check("gutter toleree malgre une ligne isolee empietant legerement",
      len(cols) == 2)
if len(cols) == 2:
    check("colonne gauche ~ (0, ~300)", cols[0][0] == 0.0 and 250 < cols[0][1] < 320)
    check("colonne droite ~ (~300, 600)", 250 < cols[1][0] < 320 and cols[1][1] == page_w)



# ---------------------------------------------------------------------------
# 13. Repli "sous-titre en gras a taille normale" (_line_tier)
# ---------------------------------------------------------------------------

def looks_like_heading_text(text):
    s = text.strip()
    if not s or len(s) > 90:
        return False
    if s.endswith((".", ",", ";")):
        return False
    words = s.split()
    return 1 <= len(words) <= 14

_BYLINE_CONNECTOR_RE = _re.compile(r"\s+(?:et|and|&)\s+")
_NAME_TOKEN_RE = _re.compile(r"^[A-ZÀ-ÞŒ][a-zà-ÿœ'’]*(?:-[A-ZÀ-ÞŒ][a-zà-ÿœ'’]*)*$")

def looks_like_byline(text):
    s = text.strip()
    if not s:
        return False
    parts = _BYLINE_CONNECTOR_RE.split(s)
    if len(parts) < 2:
        return False
    for part in parts:
        words = part.split()
        if not words:
            return False
        for w in words:
            if not _NAME_TOKEN_RE.match(w):
                return False
    return True

def line_tier(size, body, marker, all_bold, bold_reliable, text, all_italic=False):
    if marker is not None:
        return 0
    if len(text.strip()) <= 1:
        return 0
    if size >= body * 1.45:
        return 1
    is_byline = looks_like_byline(text)
    if size >= body * 1.15:
        if all_italic and not all_bold:
            return 0
        if is_byline:
            return 0
        return 2
    if bold_reliable and all_bold and looks_like_heading_text(text) and not is_byline:
        return 2
    return 0

def is_page_margin_line(bbox, page_height, text, size=0.0, body_size=0.0):
    if bbox is None or page_height <= 0:
        return False
    if len(text.strip()) > 90:
        return False
    # Garde-fou de taille : le mobilier de page (numero, running header,
    # copyright) n'est jamais compose plus grand que le corps du texte.
    if size > 0 and body_size > 0 and size >= body_size * 1.15:
        return False
    margin = page_height * 0.05
    y0, y1 = bbox[1], bbox[3]
    return y1 >= page_height - margin or y0 <= margin

BODY = 10.0

# Article 2 colonnes : intitule de section MEME taille que le corps, mais
# ENTIEREMENT gras, court, sans point final -> doit devenir sous-titre.
check("intitule de section en gras (meme taille) -> sous-titre",
      line_tier(10.0, BODY, None, True, True, "2.1 Related Work") == 2)

# Phrase de prose normale contenant UN mot en gras (bold=True au sens
# "any span"), mais PAS all_bold -> ne doit jamais devenir un titre.
check("phrase avec un seul mot en gras (pas toute la ligne) -> corps normal",
      line_tier(10.0, BODY, None, False, True, "This is a normal sentence with one emphasized word.") == 0)

# Page Beamer/LaTeX ou l'artefact de police grasse TOUT le texte
# (bold_reliable=False) -> le repli gras ne doit JAMAIS s'appliquer, meme
# pour une ligne courte et entierement grasse.
check("page a artefact de gras (bold_reliable=False) -> jamais promue",
      line_tier(10.0, BODY, None, True, False, "Train multilayer neural network") == 0)

# Une puce (marker) reste TOUJOURS niveau 0, meme grasse/courte/meme taille.
check("puce grasse courte -> jamais un titre (priorite absolue au marker)",
      line_tier(10.0, BODY, "\u25a0", True, True, "Data collected via crowdsourcing") == 0)

# Phrase entierement grasse mais trop longue / se terminant par un point ->
# vraie phrase de prose en gras (ex. avertissement), pas un titre.
long_bold_sentence = "This entire sentence happens to be bold for emphasis and is clearly too long to be a section heading."
check("phrase grasse complete mais longue/point final -> pas un titre",
      line_tier(10.0, BODY, None, True, True, long_bold_sentence) == 0)

# Taille de police normale mais grande (>= 1.45x) : reste toujours titre de
# niveau 1, peu importe le gras.
check("grande taille -> titre niveau 1 (signal principal inchange)",
      line_tier(15.0, BODY, None, False, True, "Chapitre 3") == 1)



# ---------------------------------------------------------------------------
# 14. Detection de colonnes robuste au texte JUSTIFIE (bord gauche, pas
#     largeur totale) -- reproduit le cas reel signale (notice EN/FR
#     entierement justifiee, ou le bord DROIT de chaque ligne varie
#     enormement et deborde dans la gouttiere).
# ---------------------------------------------------------------------------

def detect_columns_leftedge(ordered_lines, page_width):
    """Bord gauche (x0) uniquement : le split = milieu de l'ecart entre les 2
    positions de depart de colonne. Pas besoin de coincider avec la gouttiere
    visuelle : mathematiquement, tant qu'une ligne ne deborde pas dans la
    colonne voisine (x1 <= x0 de la colonne suivante), son CENTRE reste
    toujours du bon cote de ce split (preuve dans le commentaire de la
    fonction source ocr_service.py)."""
    if not ordered_lines or page_width <= 0:
        return [(0.0, page_width)]
    max_col_width = page_width * 0.55
    bins = 60
    bin_w = page_width / bins
    x0_hist = [0] * bins
    n_used = 0
    for text, bbox, _hf in ordered_lines:
        if bbox is None:
            continue
        x0, x1 = bbox[0], bbox[2]
        if (x1 - x0) > max_col_width:
            continue
        b = max(0, min(bins - 1, int(x0 / bin_w)))
        x0_hist[b] += 1
        n_used += 1
    if n_used < 6:
        return [(0.0, page_width)]
    peak_min = max(2, n_used * 0.05)
    is_peak = [c >= peak_min for c in x0_hist]
    gaps = []
    i = 0
    while i < bins:
        if not is_peak[i]:
            j = i
            while j < bins and not is_peak[j]:
                j += 1
            gaps.append((i, j))
            i = j
        else:
            i += 1
    candidates = []
    for gi, gj in gaps:
        if gi == 0 or gj == bins:
            continue
        gx0, gx1 = gi * bin_w, gj * bin_w
        mid = (gx0 + gx1) / 2.0
        if page_width * 0.20 <= mid <= page_width * 0.80:
            candidates.append((gx0, gx1))
    if not candidates:
        return [(0.0, page_width)]
    gx0, gx1 = max(candidates, key=lambda g: g[1] - g[0])
    split = (gx0 + gx1) / 2.0
    left_chars = sum(len(t) for t, bbox, _hf in ordered_lines if bbox and (bbox[0] + bbox[2]) / 2 < split)
    right_chars = sum(len(t) for t, bbox, _hf in ordered_lines if bbox and (bbox[0] + bbox[2]) / 2 >= split)
    total_chars = left_chars + right_chars
    if total_chars < 40 or min(left_chars, right_chars) < total_chars * 0.15:
        return [(0.0, page_width)]
    return [(0.0, split), (split, page_width)]

import random as _random
_random.seed(42)

# Document JUSTIFIE : colonne EN x0 ~ fixe a 20, colonne FR x0 ~ fixe a 320,
# mais le bord DROIT (x1) de CHAQUE ligne varie fortement (etirement de
# justification) et deborde parfois largement dans la zone 280-320 (la
# gouttiere visuelle reelle), simulant exactement l'echec de l'ancien
# algorithme base sur la couverture pleine largeur.
page_w = 600.0
lines_just = []
y = 50
for i in range(25):
    en_x1 = 280 + _random.uniform(-5, 45)   # deborde souvent jusqu'a 325
    fr_x1 = 595 + _random.uniform(-5, 10)
    lines_just.append(("English justified line %d filler" % i, (20, y, en_x1, y + 10), False))
    lines_just.append(("Ligne francaise justifiee %d remplissage" % i, (320, y, fr_x1, y + 10), False))
    y += 14

cols_just = detect_columns_leftedge(lines_just, page_w)
check("colonnes detectees malgre bords droits tres variables (texte justifie)",
      len(cols_just) == 2)
if len(cols_just) == 2:
    # Ce qui compte n'est pas que le split coincide visuellement avec la
    # gouttiere reelle (~300), mais que le classement par CENTRE de chaque
    # ligne (utilise partout en aval) reste correct malgre le split "biaise"
    # vers la gauche : preuve mathematique dans ocr_service.py._detect_columns.
    split = cols_just[0][1]
    en_centers = [(bbox[0] + bbox[2]) / 2.0 for text, bbox, _hf in lines_just if text.startswith("English")]
    fr_centers = [(bbox[0] + bbox[2]) / 2.0 for text, bbox, _hf in lines_just if text.startswith("Ligne")]
    check("toutes les lignes EN classees a gauche du split (par centre)",
          all(c < split for c in en_centers))
    check("toutes les lignes FR classees a droite du split (par centre)",
          all(c >= split for c in fr_centers))

# Faux positif a eviter : document a UNE SEULE colonne avec une liste
# imbriquee (quelques lignes plus indentees) -> ne doit PAS etre pris pour
# une 2eme colonne (garde-fou d'equilibre de caracteres).
lines_nested = []
y = 50
for i in range(25):
    lines_nested.append(("Point de liste principal numero %d avec du texte" % i, (20, y, 260, y + 10), False))
    y += 14
for i in range(3):
    lines_nested.append(("sous-point %d" % i, (340, y, 400, y + 10), False))
    y += 14
cols_nested = detect_columns_leftedge(lines_nested, page_w)
check("liste imbriquee (deseequilibree) N'EST PAS prise pour 2 colonnes",
      len(cols_nested) == 1)

# ── Correctif final : cascade de faux sous-titres sur page 2 colonnes ──
# Reproduit le bug reel signale (notice EU bilingue EN/FR) : ordre BRUT
# PyMuPDF entrelace par hauteur (EN ligne1, FR ligne1, EN ligne2, FR ligne2,
# ...) + artefact de police qui rapporte TOUT le texte comme gras
# (all_bold=True partout, bold_reliable global reste sous le seuil car le
# reste du document n'a pas ce defaut). Sans le tri par colonne + la fusion
# geometrique AVANT decision de tier, chaque fragment de paragraphe (court,
# sans ponctuation finale) etait promu a tort en sous-titre -> cascade de
# diapositives ne contenant qu'un titre, aucun corps.
def raw_col_key(entry, columns, page_w):
    text, bbox, is_list = entry
    if bbox is None:
        return (0, 0.0)
    x0, y0, x1, _y1 = bbox
    if (x1 - x0) > page_w * 0.55:
        return (-1, y0)
    xc = (x0 + x1) / 2.0
    for i, (cx0, cx1) in enumerate(columns):
        if cx0 - 5 <= xc <= cx1 + 5:
            return (i, y0)
    return (0, y0)

def geometric_premerge(ordered):
    merged = []
    for text, bbox, is_list in ordered:
        prev = merged[-1] if merged else None
        merge = False
        if prev is not None and not is_list and bbox is not None:
            p_text, p_bbox, p_is_list = prev
            if p_bbox is not None and (p_is_list or ends_mid_sentence(p_text)):
                gap = bbox[1] - p_bbox[3]
                line_h = max(11.0, 11.0, 8.0)
                indent_ok = bbox[0] >= p_bbox[0] - 8.0
                if indent_ok and -2.0 <= gap <= line_h * 0.65:
                    merge = True
        if merge:
            p_text, p_bbox, p_is_list = merged[-1]
            new_bbox = (min(p_bbox[0], bbox[0]), min(p_bbox[1], bbox[1]),
                        max(p_bbox[2], bbox[2]), max(p_bbox[3], bbox[3]))
            merged[-1] = (p_text.rstrip() + " " + text.lstrip(), new_bbox, p_is_list)
            continue
        merged.append((text, bbox, is_list))
    return merged

body_ns = 10.0
size_ns = 10.0
en_lines_ns = [
    ("This Notice applies to all employees, temporary", (20, 50, 260, 60)),
    ("and permanent, of Amazon and its affiliated", (20, 64, 260, 74)),
    ("companies in the European Economic Area (the", (20, 78, 260, 88)),
    ("\"EEA\"), Switzerland and the United Kingdom.", (20, 92, 260, 102)),
]
fr_lines_ns = [
    ("Cette Notice s'applique a tous les employes,", (320, 50, 560, 60)),
    ("temporaires et permanents, d'Amazon et de ses", (320, 64, 560, 74)),
    ("societes affiliees dans l'Espace Economique", (320, 78, 560, 88)),
    ("Europeen (l'«EEE»), la Suisse et le Royaume-Uni.", (320, 92, 560, 102)),
]
raw_interleaved_ns = []
for en, fr in zip(en_lines_ns, fr_lines_ns):
    raw_interleaved_ns.append((en[0], en[1], False))
    raw_interleaved_ns.append((fr[0], fr[1], False))

columns_ns = [(0.0, 300.0), (300.0, 600.0)]
page_w_ns = 600.0

raw_sorted_ns = sorted(raw_interleaved_ns, key=lambda e: raw_col_key(e, columns_ns, page_w_ns))
premerged_ns = geometric_premerge(raw_sorted_ns)
levels_ns = [line_tier(size_ns, body_ns, None, True, True, t) for t, _b, _l in premerged_ns]

check("notice bilingue : tri colonne + fusion geometrique -> 2 blocs (EN+FR), pas plus",
      len(premerged_ns) == 2)
check("notice bilingue : aucun fragment promu a tort en sous-titre",
      all(lv == 0 for lv in levels_ns))

# Non-regression : SANS le tri par colonne (ordre brut entrelace), le meme
# scenario doit bien reproduire la cascade -> confirme que le test ci-dessus
# teste effectivement quelque chose (pas un faux negatif qui passerait de
# toute facon).
premerged_bad = geometric_premerge(raw_interleaved_ns)
levels_bad = [line_tier(size_ns, body_ns, None, True, True, t) for t, _b, _l in premerged_bad]
check("(non-regression du repro) sans tri colonne, la cascade se produit bien",
      any(lv >= 1 for lv in levels_bad))

# ── Correctif : titre d'affiche multi-lignes (interligne serre/negatif) ──
# Donnees REELLES extraites du PDF "georgieva.pdf" (F&D, IMF, juin 2023) via
# `pdftotext -bbox` : le gros titre de couverture a un chevauchement de bbox
# de -4.13pt entre chaque ligne (police d'affiche ~35-40pt, interligne serre
# typique des titres de magazine) -- largement au-dela de l'ancien seuil fixe
# de -2pt, qui cassait la fusion en 3 fragments jamais recombines.
def title_merge(ordered, body):
    """Reproduit la boucle de fusion des titres multi-lignes (tier-based)."""
    merged = []
    for text, size, bbox, all_bold in ordered:
        tier = line_tier(size, body, None, all_bold, True, text)
        is_big = tier >= 1
        if merged and is_big:
            p_text, p_size, p_bbox, p_all_bold = merged[-1]
            p_tier = line_tier(p_size, body, None, p_all_bold, True, p_text)
            same_tier = p_tier >= 1 and tier == p_tier
            size_ratio_ok = max(size, p_size) <= min(size, p_size) * 1.8 + 0.01
            gap_ok = False
            if same_tier and size_ratio_ok:
                gap = bbox[1] - p_bbox[3]
                line_h = max(size, p_size, 8.0)
                gap_ok = -max(2.0, line_h * 0.3) <= gap <= line_h * 0.8
                pitch = bbox[1] - p_bbox[1]
                pitch_ok = 0.0 < pitch <= line_h * 1.6
                gap_ok = gap_ok or pitch_ok
            if same_tier and gap_ok:
                new_bbox = (min(p_bbox[0], bbox[0]), min(p_bbox[1], bbox[1]),
                            max(p_bbox[2], bbox[2]), max(p_bbox[3], bbox[3]))
                merged[-1] = (p_text.rstrip() + " " + text.lstrip(), max(size, p_size), new_bbox,
                              p_all_bold or all_bold)
                continue
        merged.append((text, size, bbox, all_bold))
    return merged

body_mag = 10.0  # taille de corps typique du document (paragraphes ~10-11pt)
headline = [
    ("LE COMMERCE MONDIAL", 36.0, (45.25, 46.04, 539.40, 98.16), True),
    ("PEUT ENCORE ÊTRE UN", 36.0, (45.25, 94.03, 496.19, 146.15), True),
    ("FACTEUR DE PROSPÉRITÉ", 36.0, (45.25, 142.02, 536.12, 194.14), True),
]
merged_headline = title_merge(headline, body_mag)
check("titre d'affiche magazine (interligne negatif -4.13pt) fusionne en 1 seul bloc",
      len(merged_headline) == 1)
if len(merged_headline) == 1:
    check("texte du titre fusionne integralement, dans l'ordre",
          merged_headline[0][0] == "LE COMMERCE MONDIAL PEUT ENCORE ÊTRE UN FACTEUR DE PROSPÉRITÉ")

# ── Correctif : titre "kicker + titre" a interligne tres serre (pas de ligne
# < taille de police) jamais fusionne (bug "Chapitre 3 :" orphelin) ──
# Donnees REELLES extraites de "DevOps 3 - Livraison continue_Docker.pdf" via
# `pdftotext -bbox` (page 1, police Cairo-Light 42pt identique pour les 2
# lignes) : chevauchement de bbox mesure = -18.85pt, taille de police 42pt.
# Seuil existant : -max(2, 42*0.3) = -12.6pt -> chevauchement REJETE (-18.85 <
# -12.6) alors qu'il s'agit bien de 2 lignes du meme titre wrappe (interligne
# du gabarit PowerPoint plus serre que le seuil proportionnel a la taille de
# police ne l'anticipait). Consequence observee cote utilisateur : le
# "chapitre" affiche perdait le prefixe "Chapitre 3 :" et un sous-chapitre
# fantome, vide, nomme "Chapitre 3 :" apparaissait seul dans le Slide Studio.
body_devops = 24.0  # taille de corps reelle de la page (ESPRIT/Bureau E204, 24pt x3 occurrences)
devops_title_lines = [
    ("Chapitre 3 :", 42.0, (593.75, 293.77, 691.86, 346.24), False),
    ("La livraison continue - Docker", 42.0, (521.06, 327.39, 831.71, 379.86), False),
]
merged_devops_title = title_merge(devops_title_lines, body_devops)
check("titre kicker+titre a interligne serre (chevauchement -18.85pt) fusionne en 1 seul bloc",
      len(merged_devops_title) == 1)
if len(merged_devops_title) == 1:
    check("texte du titre kicker+titre fusionne integralement, dans l'ordre",
          merged_devops_title[0][0] == "Chapitre 3 : La livraison continue - Docker")

# Non-regression explicite : deux titres de MEME palier mais clairement
# distincts (espacement normal, pas juste un interligne serre) ne doivent
# toujours PAS fusionner. Pas de ligne ~2.4x la taille de police -> au-dela du
# seuil pitch_ok (1.6x) ET du seuil de chevauchement classique.
distinct_titles_far_apart = [
    ("Premier titre de section", 20.0, (40.0, 100.0, 300.0, 125.0), False),
    ("Deuxieme titre sans rapport", 20.0, (40.0, 175.0, 320.0, 200.0), False),
]
merged_distinct = title_merge(distinct_titles_far_apart, 11.0)
check("(non-regression) deux titres distincts bien espaces restent 2 blocs separes",
      len(merged_distinct) == 2)

# Non-regression du garde-fou bold-coherent de la fusion geometrique : un
# sous-titre gras ("Les conséquences de la fragmentation") ne doit JAMAIS se
# faire absorber par le paragraphe NON gras qui le suit, meme quand l'ecart
# vertical est minime (donnees reelles : gap = -0.38pt, largement dans
# l'ancienne ET la nouvelle tolerance) -- seul le garde-fou de coherence de
# graisse (ajoute avec la tolerance proportionnelle) l'empeche.
def geometric_premerge_bold_aware(ordered):
    """Reproduit fidelement (y compris la fusion LETTRINE sans espace,
    correctif n. 34) la boucle `geo_merged` de `_parse_lines`. `ordered`
    contient des 6-uplets (text, size, bbox, is_list, all_bold, all_italic)."""
    merged = []
    for text, size, bbox, is_list, all_bold, all_italic in ordered:
        prev = merged[-1] if merged else None
        merge = False
        merge_no_space = False
        if prev is not None and not is_list and bbox is not None:
            p_text, p_size, p_bbox, p_is_list, p_all_bold, p_all_italic = prev
            p_stripped = p_text.strip()
            is_dropcap_prev = (len(p_stripped) == 1 and p_stripped.isalpha()
                                and p_size >= BODY * 1.45)
            continues_word = bool(text[:1]) and text[:1].islower()
            if is_dropcap_prev and continues_word:
                merge = True
                merge_no_space = True
            size_ratio_ok = max(size, p_size) <= min(size, p_size) * 1.8 + 0.01
            if not merge and (p_bbox is not None and p_all_bold == all_bold and size_ratio_ok
                    and (p_is_list or ends_mid_sentence(p_text))):
                gap = bbox[1] - p_bbox[3]
                line_h = max(size, p_size, 8.0)
                indent_ok = bbox[0] >= p_bbox[0] - 8.0
                min_gap = -max(2.0, line_h * 0.3)
                if indent_ok and min_gap <= gap <= line_h * 0.65:
                    merge = True
        if merge and merge_no_space:
            p_text, p_size, p_bbox, p_is_list, p_all_bold, p_all_italic = merged[-1]
            new_bbox = (min(p_bbox[0], bbox[0]), min(p_bbox[1], bbox[1]),
                        max(p_bbox[2], bbox[2]), max(p_bbox[3], bbox[3]))
            merged[-1] = (p_text.rstrip() + text.lstrip(), size, new_bbox, is_list, all_bold, all_italic)
            continue
        if merge:
            p_text, p_size, p_bbox, p_is_list, p_all_bold, p_all_italic = merged[-1]
            new_bbox = (min(p_bbox[0], bbox[0]), min(p_bbox[1], bbox[1]),
                        max(p_bbox[2], bbox[2]), max(p_bbox[3], bbox[3]))
            merged[-1] = (p_text.rstrip() + " " + text.lstrip(), max(size, p_size), new_bbox, p_is_list,
                          p_all_bold, p_all_italic and all_italic)
            continue
        merged.append((text, size, bbox, is_list, all_bold, all_italic))
    return merged

subheading_scenario = [
    ("Les conséquences de la fragmentation", 10.0, (299.25, 487.20, 521.02, 500.75), False, True, False),
    ("Dans ce contexte, la fragmentation pourrait s'avérer pénalisante", 10.0, (299.25, 500.37, 540.00, 513.72), False, False, False),
]
premerged_sub = geometric_premerge_bold_aware(subheading_scenario)
check("sous-titre gras NON absorbe par le paragraphe non-gras qui suit (donnees reelles georgieva.pdf)",
      len(premerged_sub) == 2)

# Non-regression : deux lignes de corps NORMALES (ni grasses), donnees
# reelles adjacentes du meme document, continuent de bien se refusionner.
body_scenario = [
    ("sur le principe que l'essor du commerce international", 10.0, (45.00, 308.37, 285.77, 321.72), False, False, False),
    ("va de pair avec la prospérité et la stabilité à l'échelle mondiale.", 10.0, (45.00, 320.37, 285.76, 333.72), False, False, False),
]
premerged_body = geometric_premerge_bold_aware(body_scenario)
check("deux lignes de corps normales (donnees reelles) se refusionnent bien",
      len(premerged_body) == 1)

# ── Correctif : sous-chapitre "Introduction" automatique (structure_analyzer) ──
# Reimplementation fidele (sans pydantic) de _build_structure_from_pages : un
# paragraphe/image/tableau qui arrive sans qu'aucun sous-titre n'ait encore
# ete trouve dans le chapitre courant ouvre desormais un sous-chapitre
# "Introduction" explicite -- un seul par chapitre, jamais un par paragraphe
# orphelin -- et un vrai sous-titre ulterieur prend normalement le relais.
class _Ch:
    def __init__(self, title, order):
        self.title = title; self.order = order; self.content = ""
        self.subchapters = []; self.images = []; self.important_points = []

class _Blk:
    def __init__(self, type_, title, content):
        self.type = type_; self.title = title; self.content = content

def build_structure(elements):
    chapters = []
    structured_content = []
    current_ch = None
    current_sub = None

    def ensure_chapter(title):
        nonlocal current_ch, current_sub
        current_ch = _Ch(title or "Section", len(chapters) + 1)
        chapters.append(current_ch)
        current_sub = None
        return current_ch

    def ensure_orphan_subchapter():
        nonlocal current_ch, current_sub
        if current_ch is None:
            current_ch = ensure_chapter("Introduction")
        if current_sub is None:
            current_sub = _Ch("Introduction", len(current_ch.subchapters) + 1)
            current_ch.subchapters.append(current_sub)
            structured_content.append(_Blk("subchapter_title", "Introduction", "Introduction"))
        return current_sub

    for el in elements:
        kind = el.get("kind", "text")
        if kind == "image":
            ensure_orphan_subchapter()
            structured_content.append(_Blk("image", None, ""))
            continue
        clean = el["text"]
        level = el.get("level", 0)
        if level == 1:
            ensure_chapter(clean)
            structured_content.append(_Blk("chapter_title", clean, clean))
        elif level == 2:
            if current_ch is None:
                ensure_chapter("Introduction")
            current_sub = _Ch(clean, len(current_ch.subchapters) + 1)
            current_ch.subchapters.append(current_sub)
            structured_content.append(_Blk("subchapter_title", clean, clean))
        else:
            target = ensure_orphan_subchapter()
            target.content = (target.content + "\n" + clean).strip() if target.content else clean
            structured_content.append(_Blk("text", None, clean))
    return chapters, structured_content

def _seq(sc):
    return [(b.type, b.content) for b in sc]

els_georgieva = [
    {"kind": "text", "text": "LE COMMERCE MONDIAL PEUT ENCORE ETRE UN FACTEUR DE PROSPERITE", "level": 1},
    {"kind": "text", "text": "Baties sur les cendres de trente annees calamiteuses...", "level": 0},
    {"kind": "text", "text": "Dans l'ensemble, les resultats obtenus...", "level": 0},
    {"kind": "text", "text": "Les consequences de la fragmentation", "level": 2},
    {"kind": "text", "text": "Dans ce contexte, la fragmentation pourrait...", "level": 0},
]
_, sc_g = build_structure(els_georgieva)
seq_g = _seq(sc_g)
check("1er paragraphe sans sous-titre -> sous-chapitre 'Introduction' automatique",
      seq_g[1] == ("subchapter_title", "Introduction"))
check("les paragraphes suivants s'accumulent SOUS la meme Introduction (pas de doublon)",
      sum(1 for t, c in seq_g if t == "subchapter_title" and c == "Introduction") == 1)
check("un vrai sous-titre ulterieur prend normalement le relais",
      ("subchapter_title", "Les consequences de la fragmentation") in seq_g)

els_docker = [
    {"kind": "text", "text": "Chapitre 1 : Introduction a Docker", "level": 1},
    {"kind": "text", "text": "1.1 Qu'est-ce que Docker ?", "level": 2},
    {"kind": "text", "text": "Docker est un outil de conteneurisation...", "level": 0},
]
_, sc_d = build_structure(els_docker)
check("pas d'Introduction fabriquee si un vrai sous-titre suit immediatement le chapitre",
      not any(t == "subchapter_title" and c == "Introduction" for t, c in _seq(sc_d)))

els_2ch = [
    {"kind": "text", "text": "Chapitre 1", "level": 1},
    {"kind": "text", "text": "Paragraphe orphelin du chapitre 1", "level": 0},
    {"kind": "text", "text": "Sous-titre 1.1", "level": 2},
    {"kind": "text", "text": "Chapitre 2", "level": 1},
    {"kind": "text", "text": "Paragraphe orphelin du chapitre 2", "level": 0},
]
_, sc_2ch = build_structure(els_2ch)
check("chaque chapitre recoit sa PROPRE Introduction (pas partagee entre chapitres)",
      sum(1 for t, c in _seq(sc_2ch) if t == "subchapter_title" and c == "Introduction") == 2)

# ── Correctif : lettrine (drop cap) jamais promue en titre ──
# Donnees REELLES du PDF georgieva.pdf : la lettrine "B" de "Bâties sur les
# cendres..." a une taille de police ENORME (~65pt, plus grande meme que le
# vrai titre du document a 36pt) car PyMuPDF la renvoie comme sa PROPRE ligne
# d'un seul caractere. Sans garde-fou, elle etait classee titre de chapitre
# a elle seule (level>=1 par la seule taille), reinitialisant a tort le
# sous-chapitre en cours en plein milieu du texte -> le contenu qui suivait
# se retrouvait attribue au titre de la section SUIVANTE plutot qu'a
# "Introduction" (bug remonte par l'utilisateur : "les paragraphes ne sont
# pas au titre correspondant").
check("lettrine 'B' (1 caractere, taille 65pt) jamais promue en titre malgre sa taille",
      line_tier(65.0, BODY, None, True, True, "B") == 0)
check("lettrine multi-caracteres normale ('IV', 2 car.) reste soumise aux regles habituelles",
      line_tier(11.0, BODY, None, False, True, "IV") == 0)  # taille normale -> corps, comme attendu

# Garde-fou de cohérence de taille : empeche la lettrine d'"avaler" la ligne
# de taille NORMALE juste au-dessus (ex. la signature des auteurs) via la
# fusion geometrique, meme quand l'ecart vertical est petit et le gras
# concorde -- l'ecart de taille (65pt vs 11pt, ratio > 1.8x) doit a lui seul
# bloquer la fusion.
dropcap_scenario = [
    ("Kristalina Georgieva et Ngozi Okonjo-Iweala", 11.0, (45.25, 241.88, 228.00, 256.38), False, True, False),
    ("B", 65.0, (40.54, 259.26, 80.11, 333.27), False, True, False),
]
premerged_dropcap = geometric_premerge_bold_aware(dropcap_scenario)
check("garde-fou de ratio de taille : la signature des auteurs N'est PAS avalee par la lettrine geante",
      len(premerged_dropcap) == 2)

# ── Correctif n. 34 : fusion LETTRINE + garde-fou "chapo italique" ──
# Donnees REELLES de georgieva.pdf (extraites via pdftotext -bbox) : la
# lettrine "B" (65pt) est immediatement suivie de "aties sur les cendres..."
# (10pt, debute par une MINUSCULE) -- ensemble ils forment UN SEUL mot
# ("Baties..."), pas deux paragraphes distincts. Sans fusion, le contenu
# affichait a tort "B\naties sur les cendres..." (bug remonte par
# l'utilisateur via Postman) au lieu de "Baties sur les cendres...".
dropcap_forward_scenario = [
    ("B", 65.0, (40.54, 259.26, 80.11, 333.27), False, True, False),
    ("âties sur les cendres de trente années calamiteuses", 10.0, (79.50, 272.37, 285.81, 285.72), False, False, False),
]
premerged_forward = geometric_premerge_bold_aware(dropcap_forward_scenario)
check("lettrine + suite du mot (minuscule) -> fusionnees en 1 seul bloc",
      len(premerged_forward) == 1)
if len(premerged_forward) == 1:
    check("texte reconstitue SANS espace ('B' + 'âties...' = 'Bâties...')",
          premerged_forward[0][0] == "Bâties sur les cendres de trente années calamiteuses")
    check("l'entree fusionnee garde la taille NORMALE (pas celle de la lettrine) -> reste du corps",
          premerged_forward[0][1] == 10.0)

# La lettrine ne doit JAMAIS fusionner vers l'ARRIERE (avec la signature des
# auteurs qui la precede) meme si (hypothetiquement) ce texte commencait par
# une minuscule -- seule la fusion VERS L'AVANT (lettrine -> suite du mot)
# est legitime. Verifie que l'ordre des deux garde-fous ne se marche pas
# dessus : la signature reste separee (deja couvert ci-dessus), et une fois
# la lettrine fusionnee avec la suite, le paragraphe complet ne se refusionne
# pas non plus avec la signature en amont (tailles incompatibles, 11pt vs
# 10pt normalement proches mais bloque par all_bold different : signature
# grasse, paragraphe non gras).
full_chain_scenario = [
    ("Kristalina Georgieva et Ngozi Okonjo-Iweala", 11.0, (45.25, 241.88, 228.00, 256.38), False, True, False),
    ("B", 65.0, (40.54, 259.26, 80.11, 333.27), False, True, False),
    ("âties sur les cendres de trente années calamiteuses", 10.0, (79.50, 272.37, 285.81, 285.72), False, False, False),
]
premerged_chain = geometric_premerge_bold_aware(full_chain_scenario)
check("chaine complete (signature + lettrine + suite) -> signature separee, lettrine fusionnee avec la suite",
      len(premerged_chain) == 2
      and premerged_chain[0][0] == "Kristalina Georgieva et Ngozi Okonjo-Iweala"
      and premerged_chain[1][0] == "Bâties sur les cendres de trente années calamiteuses")

# ── Correctif n. 34 : chapo/deck italique jamais promu en sous-titre ──
# Donnees REELLES de georgieva.pdf : le chapo ("L'architecture du commerce
# international doit toutefois s'adapter a un monde en mutation rapide"),
# juste sous le titre, a une taille intermediaire (~1.23x le corps, dans la
# fenetre 1.15x-1.45x) mais est ENTIEREMENT en italique et JAMAIS en gras
# (verifie dans le flux du PDF reel : police HKUBWT+VectoraLTStd en italique,
# vs. GHKVIV+VectoraLTStd-Black en gras pour le vrai sous-titre "Les
# consequences de la fragmentation" plus loin dans le document). Sans ce
# garde-fou, le chapo devenait a tort le titre de la 1ere sous-section,
# absorbant sous SON intitule (au lieu de "Introduction") tout le paragraphe
# d'ouverture -- bug remonte par l'utilisateur ("le sous-chapitre 1 n'est pas
# Introduction alors que je l'ai demande").
CHAPO_SIZE = 12.32   # ~1.23x le corps (10.0), mesure reel via bbox height
check("chapo italique pur (taille intermediaire) N'EST PAS promu en sous-titre",
      line_tier(CHAPO_SIZE, BODY, None, False, True, "L'architecture du commerce international doit toutefois s'adapter", all_italic=True) == 0)
check("le VRAI sous-titre du meme document (gras, meme s'il etait aussi en italique) resterait promu",
      line_tier(CHAPO_SIZE, BODY, None, True, True, "Un sous-titre en gras ET italique", all_italic=True) == 2)
check("un sous-titre a taille intermediaire NON italique reste promu normalement",
      line_tier(CHAPO_SIZE, BODY, None, False, True, "Un sous-titre normal a taille intermediaire", all_italic=False) == 2)

# Integration bout-en-bout (line_tier + build_structure) : le chapo, une fois
# correctement redescendu en corps (level=0) par le garde-fou italique, doit
# se retrouver DANS le sous-chapitre "Introduction" avec le paragraphe de la
# lettrine, et NON comme titre de sa propre sous-section.
els_georgieva_chapo = [
    {"kind": "text", "text": "LE COMMERCE MONDIAL PEUT ENCORE ETRE UN FACTEUR DE PROSPERITE", "level": 1},
    {"kind": "text",
     "text": "L'architecture du commerce international doit toutefois s'adapter a un monde en mutation rapide",
     "level": line_tier(CHAPO_SIZE, BODY, None, False, True, "chapo", all_italic=True)},
    {"kind": "text", "text": "Bâties sur les cendres de trente années calamiteuses...", "level": 0},
    {"kind": "text", "text": "Les consequences de la fragmentation", "level": 2},
    {"kind": "text", "text": "Dans ce contexte, la fragmentation pourrait...", "level": 0},
]
_, sc_gc = build_structure(els_georgieva_chapo)
seq_gc = _seq(sc_gc)
check("chapo redescendu en corps -> 1ere sous-section reste bien 'Introduction' (pas le chapo)",
      seq_gc[1] == ("subchapter_title", "Introduction"))
check("le texte du chapo est bien inclus DANS le contenu de l'Introduction",
      any("architecture du commerce international" in c for t, c in seq_gc if t == "text"))

# ── Correctif : élément de marge de page (pied de page / running header) ──
# Donnees REELLES de georgieva.pdf : le pied de page "10 FINANCES &
# DEVELOPPEMENT | Juin 2023" (page 774pt de haut) est a y0=742.14/y1=752.00,
# soit 95.9% de la hauteur -> dans la marge. La derniere ligne d'un VRAI
# paragraphe de corps sur la meme page s'arrete a 94.3% (sous le seuil) et ne
# doit JAMAIS etre retiree a tort. Le "running header" de page 2 ("COMMERCE :
# LA CASSURE ?", y0=23.82/y1=38.60 sur une page de meme hauteur) est lui
# aussi dans la marge HAUTE (3.1%-5.0%).
PAGE_H = 774.0
check("pied de page reel (95.9% de la hauteur) detecte comme marge",
      is_page_margin_line((45.00, 742.14, 230.80, 752.00), PAGE_H, "10  FINANCES & DÉVELOPPEMENT | Juin 2023"))
check("running header de page 2 (3.1%-5.0% de la hauteur) detecte comme marge",
      is_page_margin_line((355.19, 23.82, 520.66, 38.60), PAGE_H, "COMMERCE : LA CASSURE ?"))
check("derniere ligne d'un VRAI paragraphe (94.3%, sous le seuil) N'EST PAS retiree",
      not is_page_margin_line((36.0, 716.38, 285.80, 729.72), PAGE_H, "Premièrement, il rehausse la productivité en accentuant la"))
# Non-regression : avec la taille transmise, le mobilier de page reste detecte
# (un pied de page / running header est compose PLUS PETIT ou egal au corps).
check("pied de page reel reste detecte quand la taille est transmise (8pt <= corps 10pt)",
      is_page_margin_line((45.00, 742.14, 230.80, 752.00), PAGE_H,
                          "10  FINANCES & DÉVELOPPEMENT | Juin 2023", 8.0, BODY))
check("running header reste detecte quand la taille est transmise (9pt < corps*1.15)",
      is_page_margin_line((355.19, 23.82, 520.66, 38.60), PAGE_H,
                          "COMMERCE : LA CASSURE ?", 9.0, BODY))

# ── Correctif : TITRE DE DIAPOSITIVE retire a tort comme marge de page ──
# Donnees REELLES de "DevOps 3 - Livraison continue_Docker.pdf" (pdftotext
# -bbox + pdftohtml -xml) : page PAYSAGE de 540pt de haut, donc bande de marge
# = 27pt seulement. Le titre rouge "La virtualisation" (72pt) commence a
# y0=16pt : il tombait DANS la bande et disparaissait entierement du cours.
# Le titre "DevOps" de la page de garde, place au MILIEU de la page
# (y0=236pt), y echappait -- ce qui explique que seuls CERTAINS grands titres
# disparaissaient, et que les sous-titres restants se retrouvaient rattaches
# au mauvais parent.
PAGE_H_SLIDE = 540.0
BODY_SLIDE = 25.0
check("AVANT correctif : le titre de diapositive (y0=16pt sur 540pt) etait bien pris pour une marge (bug reproduit)",
      is_page_margin_line((86.0, 16.0, 469.0, 80.0), PAGE_H_SLIDE, "La virtualisation"))
check("APRES correctif : le titre 72pt n'est plus jamais confondu avec du mobilier de page",
      not is_page_margin_line((86.0, 16.0, 469.0, 80.0), PAGE_H_SLIDE,
                              "La virtualisation", 72.0, BODY_SLIDE))
check("numero de page reel de la diapositive (24pt, bas de page) reste detecte comme marge",
      is_page_margin_line((931.0, 499.3, 939.0, 515.3), PAGE_H_SLIDE, "5", 24.0, BODY_SLIDE))
check("pied de page reel de la diapositive (18pt, mention de copyright) reste detecte",
      is_page_margin_line((35.0, 518.0, 350.0, 530.0), PAGE_H_SLIDE,
                          "© 2024-2025 – Module DevOps – La livraison continue - Docker",
                          18.0, BODY_SLIDE))
check("titre 'DevOps' de la page de garde (milieu de page) n'a jamais ete concerne",
      not is_page_margin_line((563.0, 235.7, 730.0, 288.9), PAGE_H_SLIDE,
                              "DevOps", 72.0, BODY_SLIDE))

# ── Correctif : coherence de la hierarchie a l'echelle du DOCUMENT ──
# `_line_tier` compare la taille d'une ligne au corps de SA page. Le corps
# pouvant etre recale page par page, une MEME taille de police pouvait sortir
# en chapitre sur une page et en sous-chapitre sur une autre -> hierarchie
# incoherente, sous-titres rattaches au mauvais titre. Le classement des
# tailles est desormais calcule UNE SEULE FOIS sur tout le document.
def global_heading_levels(lines_seen, body):
    """Reproduit `_global_heading_levels`.

    `lines_seen` : liste de (texte, taille). Plus grande taille -> 1, reste ->
    2. Les lignes d'UN SEUL caractere (lettrine, puce agrandie) sont exclues du
    recensement, comme dans le code reel.
    """
    if body <= 0:
        return {}
    classes = sorted(
        {round(s) for t, s in lines_seen if len(t.strip()) > 1 and s >= body * 1.15},
        reverse=True,
    )
    if not classes:
        return {}
    return {s: (1 if s == classes[0] else 2) for s in classes}


def apply_levels(tier, size, mapping):
    """Le classement ne requalifie QUE des lignes deja reconnues comme titres."""
    if tier >= 1 and mapping:
        return mapping.get(round(size), tier)
    return tier


# Cas reel DevOps : titres de diapositive 72pt, titre de la page de garde
# 42pt, intertitres 26pt, corps 21pt.
levels_devops = global_heading_levels(
    [("La virtualisation", 72.0), ("Chapitre 3 :", 42.0),
     ("Avantages des VMs :", 26.0), ("texte de corps normal", 21.0)], 21.0)
check("classement DevOps : la plus grande taille (72pt) devient niveau 1",
      levels_devops.get(72) == 1)
check("classement DevOps : les tailles inferieures deviennent niveau 2",
      levels_devops.get(42) == 2 and levels_devops.get(26) == 2)
check("classement DevOps : le corps de texte (21pt) n'entre jamais dans le classement",
      21 not in levels_devops)
check("coherence : une meme taille donne le meme niveau, quel que soit le corps LOCAL de la page",
      apply_levels(line_tier(72.0, 21.0, None, True, True, "La virtualisation"), 72.0, levels_devops)
      == apply_levels(line_tier(72.0, 50.0, None, True, True, "Qu'est ce qu'un Conteneur ?"), 72.0, levels_devops)
      == 1)
check("un titre visuellement PLUS GRAND n'est jamais a un niveau plus profond qu'un plus petit",
      all(levels_devops[a] <= levels_devops[b]
          for a in levels_devops for b in levels_devops if a >= b))
# Non-regression georgieva : titre de couverture 36pt + intertitres gras a
# taille de corps (10pt, promus par le repli gras, donc HORS classement).
# La LETTRINE reelle ("B", 65pt, plus gros caractere de la page) est incluse
# ici volontairement : sans le garde-fou du caractere isole, elle formerait la
# plus grande classe du document et ferait retrograder le vrai titre de
# couverture au niveau 2.
levels_mag = global_heading_levels(
    [("LE COMMERCE MONDIAL PEUT ENCORE ÊTRE UN FACTEUR DE PROSPÉRITÉ", 36.0),
     ("B", 65.0),
     ("L'architecture du commerce international", 12.32),
     ("Les conséquences de la fragmentation", 10.0)], 10.0)
check("non-regression georgieva : la lettrine 65pt n'entre pas dans le classement des titres",
      65 not in levels_mag)
check("non-regression georgieva : le titre de couverture (36pt) reste niveau 1",
      levels_mag.get(36) == 1)
check("non-regression georgieva : l'intertitre gras a taille de corps garde son niveau 2",
      apply_levels(2, 10.0, levels_mag) == 2)
check("non-regression georgieva : le classement ne PROMEUT jamais du corps de texte",
      apply_levels(0, 36.0, levels_mag) == 0)

# ── Correctif n. 35 : tri final par colonne -- sous-titre/chapo forces en
# tete de page, decalant titre/contenu d'un cran sur tout le document ──
# Signale via Postman (JSON reel) apres le correctif n. 34 : chaque
# sous-chapitre affichait le TITRE de la section SUIVANTE avec le CONTENU de
# la section COURANTE (ex. `subchapters[1].title` = "Les consequences de la
# fragmentation" mais `.content` = tout le paragraphe 1), et le chapo
# italique ressortait injecte en PLEIN MILIEU d'un paragraphe sans rapport.
# Reproduit avec les VRAIES coordonnees de georgieva.pdf (extraites via
# `pdftotext -bbox` + regroupement par colonne) : la fonction reelle
# `_detect_columns`, executee sur les 46 lignes reelles de la page 1, donne
# un split a x=192 (PAS x=290, la gouttiere visuelle reelle) -- fidele a sa
# propre conception ("mathematiquement sur pour un classement par CENTRE",
# correctif n. 29), mais qui devient FAUX pour un element qui deborde d'une
# colonne (le chapo, dont le bloc fusionne va de x=45 a x=458 -> centre a
# 251.9, du MAUVAIS cote du split 192 alors qu'il doit passer AVANT les deux
# colonnes). Le tri final classait alors a tort : (1) tout sous-titre
# (niveau >= 1) en tete de page SANS VERIFIER SA LARGEUR -- un sous-titre
# etroit a mi-colonne (ex. "Les consequences de la fragmentation", 222pt de
# large sur une page de 576pt) se retrouvait donc place AVANT tout le
# contenu des 2 colonnes, "capturant" le contenu de la section EN COURS ; (2)
# tout element de NIVEAU 0 par son seul CENTRE, meme quand sa largeur reelle
# deborde une colonne (le chapo), le faisant atterrir trie APRES toute la
# colonne 0 au lieu d'avant les deux colonnes.
def col_idx_new(ln, columns, page_w):
    lvl = ln.get("level", 0)
    is_full_width = ln.get("width", 0.0) > page_w * 0.55
    if is_full_width:
        return -1
    if lvl == 1:
        return -1
    x = ln["x"]
    for i, (cx0, cx1) in enumerate(columns):
        if cx0 - 5 <= x <= cx1 + 5:
            return i
    return 0

def col_idx_old_buggy(ln, columns, page_w):
    if ln.get("level", 0) >= 1:
        return -1
    x = ln["x"]
    for i, (cx0, cx1) in enumerate(columns):
        if cx0 - 5 <= x <= cx1 + 5:
            return i
    return 0

PAGE_W_G = 576.0
# Colonnes REELLEMENT detectees par `_detect_columns` sur les 46 lignes
# reelles de georgieva.pdf page 1 (verifie par simulation complete) :
# split a x=192, tres a gauche de la gouttiere visuelle (~290) -- attendu et
# sans consequence pour du texte confine a sa colonne (voir correctif n. 29),
# mais revele le bug ci-dessus pour un element large ou un sous-titre etroit
# force en tete sans discernement.
COLUMNS_G = [(0.0, 192.0), (192.0, 576.0)]

def mk_g(text, level, y, x0, x1):
    return {"text": text, "level": level, "y": y, "x": (x0 + x1) / 2.0, "width": x1 - x0}

page1_elements = [
    mk_g("LE COMMERCE MONDIAL PEUT ENCORE ETRE UN FACTEUR DE PROSPERITE", 1, 46.0, 45.2, 539.4),
    mk_g("L'architecture du commerce international doit toutefois s'adapter a un monde en mutation rapide",
         0, 201.9, 45.2, 458.5),  # chapo fusionne (correctif n. 34), large -> AVANT les 2 colonnes
    mk_g("Kristalina Georgieva et Ngozi Okonjo-Iweala", 0, 241.9, 45.25, 228.0),
    mk_g("Bâties sur les cendres de trente années calamiteuses", 0, 259.3, 45.0, 285.8),
    mk_g("Premièrement, il rehausse la productivité en accentuant la", 0, 716.4, 45.0, 285.8),  # FIN colonne 0
    mk_g("division internationale du travail. Deuxièmement, il permet", 0, 272.4, 299.2, 540.0),  # DEBUT colonne 1
    mk_g("alors même qu'elle ne lui en avait jamais acheté auparavant.", 0, 464.4, 299.2, 534.4),  # fin paragraphe 1
    mk_g("Les conséquences de la fragmentation", 2, 487.2, 299.25, 521.02),  # VRAI sous-titre, ETROIT, mi-colonne 1
    mk_g("Dans ce contexte, la fragmentation pourrait s'avérer pénalisante", 0, 500.4, 299.2, 540.0),  # paragraphe 2
]

order_new = [ln["text"] for ln in
             sorted(page1_elements, key=lambda ln: (col_idx_new(ln, COLUMNS_G, PAGE_W_G), round(ln["y"], 1)))]
order_old = [ln["text"] for ln in
             sorted(page1_elements, key=lambda ln: (col_idx_old_buggy(ln, COLUMNS_G, PAGE_W_G), round(ln["y"], 1)))]

def idx_containing(seq, needle):
    for i, t in enumerate(seq):
        if needle in t:
            return i
    raise ValueError(needle)

check("(non-regression du repro) AVEC l'ancien tri buggy, le sous-titre est bien projete en tete (bug reproduit)",
      "Les conséquences de la fragmentation" in order_old[1])
check("(non-regression du repro) AVEC l'ancien tri buggy, le chapo est bien injecte en milieu de page (bug reproduit)",
      idx_containing(order_old, "L'architecture du commerce") > idx_containing(order_old, "Premièrement, il rehausse"))

check("nouveau tri : le chapo (large) reste bien en 2e position, juste apres le titre",
      "L'architecture du commerce" in order_new[1])
check("nouveau tri : le sous-titre etroit N'EST PLUS projete en tete de page",
      "Les conséquences de la fragmentation" not in order_new[1])
check("nouveau tri : 'Premièrement...' (fin colonne 0) precede bien 'division internationale...' (debut colonne 1)",
      idx_containing(order_new, "Premièrement, il rehausse") < idx_containing(order_new, "division internationale du travail"))
check("nouveau tri : le sous-titre reste bien APRES la fin du paragraphe 1 dans sa colonne (position naturelle)",
      idx_containing(order_new, "alors même qu'elle ne lui en avait jamais") < idx_containing(order_new, "Les conséquences de la fragmentation")
      < idx_containing(order_new, "Dans ce contexte, la fragmentation"))

# Integration bout-en-bout : avec le NOUVEL ordre (correct), la structure
# finale doit produire "Introduction" (paragraphe 1) PUIS "Les consequences
# de la fragmentation" (paragraphe 2) SANS decalage -- exactement le defaut
# rapporte par l'utilisateur.
els_page1_fixed = [
    {"kind": "text", "text": e["text"], "level": e["level"]}
    for e in sorted(page1_elements, key=lambda ln: (col_idx_new(ln, COLUMNS_G, PAGE_W_G), round(ln["y"], 1)))
]
_, sc_page1 = build_structure(els_page1_fixed)
seq_page1 = _seq(sc_page1)
check("integration : 'Introduction' est bien la 1ere sous-section (contient le chapo + la lettrine)",
      seq_page1[1] == ("subchapter_title", "Introduction")
      and any("Bâties sur les cendres" in c for t, c in seq_page1 if t == "text"))
check("integration : 'Les consequences de la fragmentation' n'apparait QU'APRES la fin du paragraphe 1",
      seq_page1.index(("subchapter_title", "Les conséquences de la fragmentation"))
      > seq_page1.index(("text", "alors même qu'elle ne lui en avait jamais acheté auparavant.")))

# ── Correctif n. 36 : signature d'auteurs promue a tort en sous-titre ──
# Confirme par un VRAI JSON Postman (georgieva-4381f825.pdf, apres les
# correctifs n. 34/35 deja actifs cote client) : `subchapters[0].title` =
# "Kristalina Georgieva et Ngozi Okonjo-Iweala" avec `.content` = "" (vide),
# au lieu de "Introduction" -- la signature d'auteurs, courte et entierement
# grasse, sans ponctuation finale, avait EXACTEMENT la forme attendue par le
# repli "sous-titre gras a taille normale" (correctif n. 20) et etait donc
# promue en sous-titre a elle seule, aussitot supplantee par le VRAI
# sous-titre suivant ("Les consequences de la fragmentation") avant d'avoir
# recu le moindre contenu.
check("signature d'auteurs ('Nom et Nom', gras, taille normale) N'EST PLUS promue en sous-titre",
      line_tier(10.0, BODY, None, True, True, "Kristalina Georgieva et Ngozi Okonjo-Iweala") == 0)
check("signature d'auteurs a taille INTERMEDIAIRE (comme mesuree via pdftohtml, ratio 1.2) non plus",
      line_tier(12.0, BODY, None, True, True, "Kristalina Georgieva et Ngozi Okonjo-Iweala") == 0)
check("non-regression : un VRAI sous-titre gras a taille normale reste promu ('et' absent)",
      line_tier(10.0, BODY, None, True, True, "Les consequences de la fragmentation") == 2)
check("non-regression : un intitule academique court en Casse de Titre SANS conjonction reste promu",
      line_tier(10.0, BODY, None, True, True, "Related Work") == 2)
check("non-regression : la lettrine + garde-fous precedents restent inchanges",
      line_tier(65.0, BODY, None, True, True, "B") == 0)

# Integration bout-en-bout : la signature d'auteurs, une fois redescendue en
# corps, doit s'incorporer normalement au contenu de "Introduction" (comme
# n'importe quelle autre ligne de corps), et NE JAMAIS creer son propre
# sous-chapitre vide.
els_page1_with_byline = [
    {"kind": "text", "text": "LE COMMERCE MONDIAL PEUT ENCORE ETRE UN FACTEUR DE PROSPERITE", "level": 1},
    {"kind": "text", "text": "L'architecture du commerce international doit toutefois s'adapter", "level": 0},
    {"kind": "text", "text": "Kristalina Georgieva et Ngozi Okonjo-Iweala",
     "level": line_tier(11.0, BODY, None, True, True, "Kristalina Georgieva et Ngozi Okonjo-Iweala")},
    {"kind": "text", "text": "Bâties sur les cendres de trente années calamiteuses...", "level": 0},
    {"kind": "text", "text": "Les consequences de la fragmentation", "level": 2},
    {"kind": "text", "text": "Dans ce contexte, la fragmentation pourrait...", "level": 0},
]
_, sc_byline = build_structure(els_page1_with_byline)
seq_byline = _seq(sc_byline)
check("integration : la signature d'auteurs N'apparait PLUS comme titre de sous-chapitre",
      not any(t == "subchapter_title" and "Georgieva" in c for t, c in seq_byline))
check("integration : 'Introduction' reste bien la 1ere (et unique) sous-section avant le vrai sous-titre",
      seq_byline[1] == ("subchapter_title", "Introduction")
      and sum(1 for t, c in seq_byline if t == "subchapter_title" and c == "Introduction") == 1)
check("integration : la signature d'auteurs est bien incluse comme contenu normal de 'Introduction'",
      any("Georgieva" in c for t, c in seq_byline if t == "text"))

# ── Correctif n. 37 : _assemble_elements a son PROPRE tri par colonne buggy,
# INDEPENDANT de celui deja corrige dans _parse_lines (correctif n. 35) ──
# Signale via un NOUVEAU JSON Postman reel (georgieva.pdf) APRES deploiement
# des correctifs n. 34/35/36 : le bug du sous-titre projete en tete de page
# ET du chapo injecte en milieu de paragraphe persistait EXACTEMENT a
# l'identique. Diagnostic : `_parse_lines` produit deja un ordre CORRECT
# (verifie par simulation dans le correctif n. 35), mais `_assemble_elements`
# (qui fusionne les lignes de texte avec images/tableaux/formules AVANT de
# les renvoyer au reste du pipeline) effectue un SECOND tri par colonne,
# entierement INDEPENDANT, avec sa PROPRE fonction `col_idx` -- une
# implementation dupliquee de la meme logique, jamais corrigee en meme temps
# que celle de `_parse_lines`. Elle forcait `kind == "heading"` (donc TOUT
# niveau >= 1, sans verification de largeur) en tete de page, annulant
# SILENCIEUSEMENT le tri deja correct de `_parse_lines` des qu'une page
# contient au moins une image/un tableau/une formule (le chemin qui passe
# par `_assemble_elements`).
def col_idx_assemble_old(e, columns):
    if not columns or len(columns) <= 1:
        return 0
    if e.get("kind") == "heading":
        return -1
    x = e.get("x", 0.0)
    for i, (cx0, cx1) in enumerate(columns):
        if cx0 - 5 <= x <= cx1 + 5:
            return i
    return 0

def col_idx_assemble_new(e, columns, page_w):
    if not columns or len(columns) <= 1:
        return 0
    lvl = e.get("level", 0)
    is_full_width = page_w > 0 and e.get("width", 0.0) > page_w * 0.55
    if is_full_width:
        return -1
    if e.get("kind") == "heading" and lvl == 1:
        return -1
    x = e.get("x", 0.0)
    for i, (cx0, cx1) in enumerate(columns):
        if cx0 - 5 <= x <= cx1 + 5:
            return i
    return 0

# Reprend les memes elements REELS que le correctif n. 35 (mais tel que
# `_assemble_elements` les recoit : "kind" derive du niveau, pas fourni tel
# quel).
assemble_elements_input = [
    {"kind": "heading" if e["level"] else "text", "text": e["text"], "level": e["level"],
     "y": e["y"], "x": e["x"], "width": e["width"]}
    for e in page1_elements
]
old_assemble_order = [e["text"] for e in sorted(
    assemble_elements_input, key=lambda e: (col_idx_assemble_old(e, COLUMNS_G), round(e["y"], 1)))]
new_assemble_order = [e["text"] for e in sorted(
    assemble_elements_input, key=lambda e: (col_idx_assemble_new(e, COLUMNS_G, PAGE_W_G), round(e["y"], 1)))]

check("(non-regression du repro) _assemble_elements AVEC l'ancien tri : le sous-titre repasse en tete (bug reproduit)",
      "Les conséquences de la fragmentation" in old_assemble_order[1])
check("(non-regression du repro) _assemble_elements AVEC l'ancien tri : le chapo repasse en milieu de page (bug reproduit)",
      idx_containing(old_assemble_order, "L'architecture du commerce") > idx_containing(old_assemble_order, "Premièrement, il rehausse"))
check("_assemble_elements corrige : le sous-titre etroit N'EST PLUS projete en tete",
      "Les conséquences de la fragmentation" not in new_assemble_order[1])
check("_assemble_elements corrige : le chapo (large) reste juste apres le titre",
      "L'architecture du commerce" in new_assemble_order[1])
check("_assemble_elements corrige : le sous-titre reste APRES la fin du paragraphe 1 (position naturelle)",
      idx_containing(new_assemble_order, "alors même qu'elle ne lui en avait jamais") < idx_containing(new_assemble_order, "Les conséquences de la fragmentation")
      < idx_containing(new_assemble_order, "Dans ce contexte, la fragmentation"))

# ── Correctif : un TITRE ne doit jamais etre avale par un encadre/boite
# colore detecte sous lui (bug "sections entieres disparues") ──
# Signale via un JSON Postman reel ("DevOps 3 - Livraison continue_
# Docker.pdf") : plusieurs titres de section entiers ("La virtualisation",
# "La Virtualisation lourde", pages 5 a 8, police rouge 72pt) etaient
# TOTALEMENT absents du contenu extrait (ni comme titre, ni fondus dans un
# paragraphe voisin) -- consequence : tout le contenu qui suivait restait
# fondu dans le sous-chapitre precedent, sans plus aucune limite entre les
# sections. Cause identifiee par inspection de code (non rejouee avec
# PyMuPDF reel, indisponible hors-ligne) : `_parse_lines` exclut du flux
# toute ligne dont le centre tombe dans une `box_region` (encadre colore
# deja recadre en image), SANS aucune exception pour les titres. Un
# bandeau/rectangle colore derriere un gros titre de section correspond
# exactement aux criteres geometriques de `_detect_box_regions` (couleur de
# fond + largeur/hauteur plausibles) -> le titre se faisait absorber par
# cette "boite", et disparaissait meme si le recadrage de la boite en image
# echouait ensuite (rejete comme quasi uniforme) : perdu nulle part visible.
def bbox_in_regions(bbox, regions):
    cx = (bbox[0] + bbox[2]) / 2.0
    cy = (bbox[1] + bbox[3]) / 2.0
    for r in regions:
        if r[0] - 1 <= cx <= r[2] + 1 and r[1] - 1 <= cy <= r[3] + 1:
            return True
    return False


def should_exclude_line(bbox, dominant_size, body, box_regions):
    """Reproduit la condition d'exclusion corrigee de `_parse_lines`."""
    is_title_sized = body > 0 and dominant_size >= body * 1.45
    if box_regions and bbox is not None and not is_title_sized:
        return bbox_in_regions(bbox, box_regions)
    return False


body_page5 = 25.0  # taille de corps reelle mesuree sur la page 5 (Arial 25pt, tres majoritaire)
# Region "boite coloree" plausible detectee sous le bandeau du titre (centree
# sur le titre reel, dimensions compatibles avec les filtres de
# `_detect_box_regions` : largeur 40% page, hauteur 12% page).
colored_banner_region = (60.0, 10.0, 460.0, 90.0)
title_bbox_real = (86.0, 16.0, 469.0, 80.0)  # "La virtualisation", 72pt, page 5 reelle
body_line_bbox_in_same_box = (100.0, 30.0, 300.0, 60.0)  # ligne de corps normale, meme boite

check("titre de section (72pt) dans une boite coloree N'EST PLUS exclu du flux",
      not should_exclude_line(title_bbox_real, 72.0, body_page5, [colored_banner_region]))
check("(non-regression) une VRAIE ligne de corps dans un encadre-callout reste exclue (deja dans l'image)",
      should_exclude_line(body_line_bbox_in_same_box, 25.0, body_page5, [colored_banner_region]))
check("(non-regression) un titre HORS de toute boite coloree n'est de toute facon jamais exclu",
      not should_exclude_line(title_bbox_real, 72.0, body_page5, []))

# ── Correctif : filtrage "image importante" vs "image decorative" ──
# Le tri se faisait sur les PIXELS SOURCE (>= 80x80 px), qui ne disent rien de
# l'importance : une icone tres definie affichee minuscule etait gardee, une
# capture peu definie affichee en grand pouvait etre ecartee. Le critere est
# desormais la taille REELLEMENT AFFICHEE sur la page.
# Donnees REELLES de "DevOps 3 - Livraison continue_Docker.pdf" (pdftohtml
# -xml, echelle 1.5x -> points PDF ; page paysage 960x540 pt).
PAGE_W_SLIDE, PAGE_AREA_SLIDE = 960.0, 960.0 * 540.0
MIN_RENDER_PT, MIN_PAGE_RATIO, MAX_ASPECT = 48.0, 0.012, 10.0


def image_is_kept(render_w, render_h, page_area=PAGE_AREA_SLIDE):
    """Reproduit le tri geometrique de `_extract_page_images`."""
    if render_w < MIN_RENDER_PT or render_h < MIN_RENDER_PT:
        return False
    if page_area > 0 and (render_w * render_h) / page_area < MIN_PAGE_RATIO:
        return False
    if max(render_w, render_h) / max(1.0, min(render_w, render_h)) > MAX_ASPECT:
        return False
    return True


# Le bandeau decoratif du bas de la page 1 est compose de 8946 pastilles de
# 12x12 (xml) = 8x8 pt : autant de fausses "images de cours" potentielles.
check("pastille decorative 8x8pt (repetee 8946 fois dans le PDF) ecartee",
      not image_is_kept(8.0, 8.0))
check("figure principale de la page 1 (556x323pt, 34.6% de la page) conservee",
      image_is_kept(556.0, 323.0))
check("schema principal de la page 5 (543x379pt, 39.7% de la page) conserve",
      image_is_kept(543.0, 379.0))
check("logo/bandeau fin (215x43pt) ecarte : hauteur affichee sous le seuil",
      not image_is_kept(215.0, 43.0))
check("petite icone de diagramme (44x44pt) ecartee",
      not image_is_kept(44.0, 44.0))
check("vignette de 97x52pt ecartee : moins de 1.2% de la surface de page",
      not image_is_kept(97.0, 52.0))
check("illustration de 153x69pt (2.0% de la page) conservee",
      image_is_kept(153.0, 69.0))
check("filet tres allonge (600x30pt) ecarte par le rapport d'aspect",
      not image_is_kept(600.0, 30.0))
# Le critere corrige les DEUX erreurs de l'ancien tri sur les pixels source.
check("capture peu definie mais affichee en grand : conservee (l'ancien tri sur 80x80px l'ecartait)",
      image_is_kept(400.0, 260.0))
check("icone tres definie mais affichee minuscule : ecartee (l'ancien tri sur 80x80px la gardait)",
      not image_is_kept(20.0, 20.0))

# ── Correctif : la normalisation Unicode detruisait la notation scientifique ──
# Ce bloc teste le VRAI fichier livre (`app/services/text_cleaner.py`), pas une
# copie : il n'a aucune dependance au projet. NFKC (utilise jusqu'ici) applique
# les equivalences dites "de compatibilite", qui ecrasent les exposants, les
# indices et les lettres mathematiques -- une formule "x² + y² = z²" ressortait
# donc "x2 + y2 = z2" dans le texte servant a generer les quiz.
import importlib.util as _ilu
import os as _os

_cleaner_path = None
for _base in (_os.path.join(_os.path.dirname(__file__), "..", "ocr-ai-service"),
              r"C:\Users\chaim\Desktop\eya\ProjetPFE\Wifak-Learning\ocr-ai-service",
              "/sessions/peaceful-gifted-bohr/mnt/ocr-ai-service"):
    _candidate = _os.path.join(_base, "app", "services", "text_cleaner.py")
    if _os.path.exists(_candidate):
        _cleaner_path = _candidate
        break

if _cleaner_path:
    _spec = _ilu.spec_from_file_location("_real_text_cleaner", _cleaner_path)
    _mod = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    _clean = _mod.TextCleaner().clean

    check("exposants preserves (x2 + y2 = z2 <- ancien resultat NFKC)",
          _clean("x\u00b2 + y\u00b2 = z\u00b2") == "x\u00b2 + y\u00b2 = z\u00b2")
    check("indices chimiques preserves (H2O <- ancien resultat NFKC)",
          _clean("H\u2082O et CO\u2082") == "H\u2082O et CO\u2082")
    check("exposant negatif preserve (10-6 <- ancien resultat NFKC)",
          _clean("10\u207b\u2076 m") == "10\u207b\u2076 m")
    check("lettres d'ensembles mathematiques preservees (R N Z <- ancien resultat NFKC)",
          _clean("\u211d, \u2115, \u2124") == "\u211d, \u2115, \u2124")
    check("fraction preservee (1/2 eclate <- ancien resultat NFKC)",
          _clean("\u00bd + \u00bc") == "\u00bd + \u00bc")
    check("operateurs et lettres grecques preserves",
          _clean("\u2211 x\u1d62 \u2265 \u03bb\u00b2") == "\u2211 x\u1d62 \u2265 \u03bb\u00b2")
    # Ce que NFKC apportait de BON est conserve par la table ciblee.
    check("ligatures typographiques toujours corrigees (fichier efficace)",
          _clean("\ufb01chier ef\ufb01cace") == "fichier efficace")
    check("espaces insecables toujours ramenes a une espace simple",
          _clean("espace\u00a0insecable") == "espace insecable")
    check("caracteres invisibles (largeur nulle) toujours retires",
          _clean("a\u200bb") == "ab")
    check("accents toujours correctement composes",
          _clean("caf\u00e9 na\u00efve \u00e7a") == "caf\u00e9 na\u00efve \u00e7a")
else:
    check("fichier text_cleaner.py introuvable (test Unicode non execute)", False)

# ── Disposition CÔTE À CÔTE conservée (texte en regard de son schéma) ──
# Tout etait empile verticalement : une image placee a DROITE d'un paragraphe
# se retrouvait au-dessus ou en dessous de lui, cassant la lecture voulue par
# l'auteur du cours. Les elements reellement cote a cote sont desormais
# regroupes en RANGEES. Une rangee n'est formee que si la geometrie l'etablit
# sans ambiguite : chevauchement vertical ET texte entierement d'un seul cote.
def group_side_by_side(elements, render_sizes, page_width):
    """Reproduit `_group_side_by_side` de `ocr_service.py`.

    REALIGNEE sur le code reel (correctif n. 51). Toute evolution du vrai
    `_group_side_by_side` DOIT etre repercutee ici, et inversement : deux
    implementations de la meme regle qui divergent en silence est exactement
    le piege du correctif n. 37. Les trois evolutions du correctif n. 51 sont
    reproduites fidelement :

      1. L'etendue horizontale se calcule autour du CENTRE (`x` est le centre,
         aussi bien pour une ligne de texte que pour une image) via
         `horizontal_span` ; les coordonnees du scenario de test suivent la
         meme convention.
      2. Deux VISUELS cote a cote peuvent former une rangee (pas seulement les
         couples image+texte).
      3. Les colonnes sont deduites du chevauchement horizontal reel, pas de
         la nature des elements (image vs texte).
    """
    if not render_sizes or page_width <= 0:
        return elements

    def horizontal_span(e):
        # `x` est le CENTRE de l'element dans les deux cas (image comme texte).
        image = e.get("image")
        if image:
            size = render_sizes.get(image)
            if not size:
                return None
            width = float(size[0])
        else:
            width = float(e.get("width", 0.0))
        if width <= 0:
            return None
        center = float(e.get("x", 0.0))
        return center - width / 2.0, center + width / 2.0

    rows, assigned = [], set()
    for visual in elements:
        image = visual.get("image")
        if not image or id(visual) in assigned:
            continue
        size = render_sizes.get(image)
        if not size:
            continue
        v_w, v_h = size
        if v_h <= 0 or v_w <= 0:
            continue
        v_cx = float(visual.get("x", 0.0))
        v_x0, v_x1 = v_cx - v_w / 2.0, v_cx + v_w / 2.0
        v_top = float(visual.get("y", 0.0))
        v_bottom = v_top + v_h
        partners, abandon = [], False
        for other in elements:
            # Partenaire valide : texte OU autre visuel (correctif n. 51-b).
            if other is visual or id(other) in assigned:
                continue
            o_y = float(other.get("y", 0.0))
            if not (v_top <= o_y <= v_bottom):
                continue
            span = horizontal_span(other)
            if span is None:
                continue
            o_x0, o_x1 = span
            if o_x1 <= v_x0 or o_x0 >= v_x1:
                partners.append(other)
            else:
                abandon = True
                break
        if abandon or not partners:
            continue
        members = partners + [visual]
        for member in members:
            assigned.add(id(member))
        rows.append(members)
    if not rows:
        return elements
    row_members = {}
    for row_id, members in enumerate(rows):
        spans = {id(m): horizontal_span(m) for m in members}
        ordered = sorted(members, key=lambda m: spans[id(m)][0])
        # Colonnes deduites du CHEVAUCHEMENT horizontal reel (correctif n. 51-c).
        groups = []
        for member in ordered:
            m_x0, m_x1 = spans[id(member)]
            if groups and m_x0 < groups[-1]["x1"]:
                groups[-1]["members"].append(member)
                groups[-1]["x0"] = min(groups[-1]["x0"], m_x0)
                groups[-1]["x1"] = max(groups[-1]["x1"], m_x1)
            else:
                groups.append({"members": [member], "x0": m_x0, "x1": m_x1})
        for col_index, group in enumerate(groups):
            col_width = (group["x1"] - group["x0"]) / page_width
            for member in group["members"]:
                member["layout_row"] = row_id
                member["layout_col"] = col_index
                member["layout_width"] = round(min(1.0, max(0.05, col_width)), 4)
        row_members[row_id] = ordered
    result, emitted = [], set()
    for element in elements:
        row_id = element.get("layout_row")
        if row_id is None:
            result.append(element)
            continue
        if row_id in emitted:
            continue
        emitted.add(row_id)
        result.extend(row_members[row_id])
    return result


# Cas type de la page 5 du PDF DevOps : schema a gauche, paragraphe a droite.
# `x` est le CENTRE de chaque element (convention reelle du pipeline).
PAGE_W_SBS = 960.0
IMG = "storage/results/images/x/page_5_figure_1.png"
IMG2 = "storage/results/images/x/page_5_figure_2.png"
sbs_elements = [
    {"kind": "heading", "text": "La virtualisation", "y": 16.0, "x": 250.0, "width": 383.0, "level": 1},
    {"kind": "image", "image": IMG, "y": 150.0, "x": 250.0},
    {"kind": "text", "text": "Louer du temps de calcul et de la capacite", "y": 197.0, "x": 700.0, "width": 337.0},
    {"kind": "text", "text": "de stockage et le controle de ressources", "y": 217.0, "x": 700.0, "width": 337.0},
    {"kind": "text", "text": "Conclusion sous le schema", "y": 480.0, "x": 430.0, "width": 700.0},
]
sizes_sbs = {IMG: (400.0, 300.0)}   # image affichee 400x300 pt, centree en x=250 -> [50,450]
grouped = group_side_by_side([dict(e) for e in sbs_elements], sizes_sbs, PAGE_W_SBS)

check("le titre au-dessus du schema reste en flux vertical (aucune rangee)",
      grouped[0].get("layout_row") is None)
check("l'image et le texte a sa droite forment bien UNE rangee",
      grouped[1].get("layout_row") == grouped[2].get("layout_row") is not None)
check("les deux lignes de texte a droite sont dans la MEME colonne",
      grouped[2].get("layout_col") == grouped[3].get("layout_col"))
check("l'image (a gauche) est en colonne 0, le texte (a droite) en colonne 1",
      grouped[1].get("layout_col") == 0 and grouped[2].get("layout_col") == 1)
check("les membres d'une rangee sont CONTIGUS dans le flux (rendu groupable)",
      [e.get("layout_row") for e in grouped] == [None, 0, 0, 0, None])
check("le texte situe SOUS le schema n'est pas aspire dans la rangee",
      grouped[-1].get("layout_row") is None)
check("la part de largeur de l'image reflete sa taille reelle (400/960)",
      abs(grouped[1]["layout_width"] - 400.0 / 960.0) < 0.001)

# Garde-fou : du texte qui CHEVAUCHE l'image horizontalement (legende par
# dessus, texte habille autour) ne doit jamais produire un faux cote a cote.
overlap_elements = [
    {"kind": "image", "image": IMG, "y": 150.0, "x": 480.0},
    {"kind": "text", "text": "Legende posee sur l'image", "y": 200.0, "x": 400.0, "width": 200.0},
]
grouped_overlap = group_side_by_side([dict(e) for e in overlap_elements], sizes_sbs, PAGE_W_SBS)
check("texte chevauchant l'image : aucune rangee formee (empilement conserve)",
      all(e.get("layout_row") is None for e in grouped_overlap))

# Une page SANS image n'est jamais modifiee.
no_image = [{"kind": "text", "text": "Paragraphe", "y": 100.0, "x": 80.0, "width": 700.0}]
check("page sans image : flux vertical strictement inchange",
      group_side_by_side([dict(e) for e in no_image], {}, PAGE_W_SBS)[0].get("layout_row") is None)

# Deux VISUELS cote a cote (comparaison « avant / apres ») : correctif n. 51-b/c.
# L'ancienne copie n'acceptait que les couples image+texte et alternait les
# colonnes selon la nature -> deux schemas voisins restaient empiles. Ils
# doivent desormais former UNE rangee et DEUX colonnes distinctes.
two_visuals = [
    {"kind": "image", "image": IMG, "y": 150.0, "x": 250.0},    # -> [50,450]
    {"kind": "image", "image": IMG2, "y": 150.0, "x": 700.0},   # -> [500,900]
]
sizes_two = {IMG: (400.0, 300.0), IMG2: (400.0, 300.0)}
grouped_two = group_side_by_side([dict(e) for e in two_visuals], sizes_two, PAGE_W_SBS)
check("deux schemas cote a cote forment UNE seule rangee",
      grouped_two[0].get("layout_row") == grouped_two[1].get("layout_row") is not None)
check("deux schemas disjoints forment DEUX colonnes distinctes",
      grouped_two[0].get("layout_col") != grouped_two[1].get("layout_col"))

# ── Sous-chapitre "Introduction" isole remonte dans son chapitre ──
# Chaque titre de diapositive devenant un chapitre, l'"Introduction"
# automatique separait le titre de son propre contenu : une diapositive ne
# contenant QUE le titre, suivie d'une diapositive "Introduction" portant le
# contenu attendu sous le titre d'origine.
class _Chap:
    def __init__(self, title, content="", points=None, images=None, subs=None):
        self.title, self.content = title, content
        self.important_points = points or []
        self.images = images or []
        self.subchapters = subs if subs is not None else []


def merge_lone_intro_subchapters(auto_intros, blocks):
    """Reproduit `_merge_lone_intro_subchapters` de `structure_analyzer.py`."""
    removed = set()
    for chapter, sub, block in auto_intros:
        if len(chapter.subchapters) != 1 or chapter.subchapters[0] is not sub:
            continue
        chapter.content = (chapter.content + "\n" + sub.content).strip() \
            if chapter.content else sub.content
        for point in sub.important_points:
            if point not in chapter.important_points:
                chapter.important_points.append(point)
        for img in sub.images:
            if img not in chapter.images:
                chapter.images.append(img)
        chapter.subchapters = []
        removed.add(id(block))
    return [b for b in blocks if id(b) not in removed] if removed else blocks


# Cas diapositive : le chapitre n'a QUE l'Introduction automatique.
intro_sub = _Chap("Introduction", "Contenu reel de la diapositive",
                  ["point 1"], ["img1.png"])
slide_chapter = _Chap("La virtualisation", subs=[intro_sub])
intro_block = {"type": "subchapter_title", "title": "Introduction"}
other_block = {"type": "paragraph", "title": None}
blocks_after = merge_lone_intro_subchapters(
    [(slide_chapter, intro_sub, intro_block)], [intro_block, other_block])

check("diapositive : le contenu remonte sous le titre d'origine",
      slide_chapter.content == "Contenu reel de la diapositive")
check("diapositive : plus aucun sous-chapitre 'Introduction' parasite",
      slide_chapter.subchapters == [])
check("diapositive : points cles et images remontent aussi",
      slide_chapter.important_points == ["point 1"] and slide_chapter.images == ["img1.png"])
check("diapositive : le bloc de titre 'Introduction' est retire du flux",
      intro_block not in blocks_after and other_block in blocks_after)

# Cas article : l'Introduction COEXISTE avec de vraies sous-sections -> gardee.
intro_mag = _Chap("Introduction", "Chapo de l'article")
real_sub = _Chap("Les consequences de la fragmentation", "Corps de la section")
mag_chapter = _Chap("LE COMMERCE MONDIAL...", subs=[intro_mag, real_sub])
intro_block_mag = {"type": "subchapter_title", "title": "Introduction"}
blocks_mag = merge_lone_intro_subchapters(
    [(mag_chapter, intro_mag, intro_block_mag)], [intro_block_mag])

check("non-regression article : l'Introduction est CONSERVEE quand de vraies sous-sections existent",
      len(mag_chapter.subchapters) == 2 and mag_chapter.subchapters[0] is intro_mag)
check("non-regression article : son bloc de titre reste dans le flux",
      intro_block_mag in blocks_mag)
check("non-regression article : le contenu du chapitre n'est pas ecrase",
      mag_chapter.content == "")

print()
if failures:
    print("%d test(s) EN ECHEC: %s" % (len(failures), failures))
else:
    print("Tous les tests sont passes.")
