import re
import unicodedata


class TextCleaner:
    """Nettoyage du texte extrait, SANS jamais dégrader la notation scientifique.

    Point critique : la normalisation Unicode NFKC, utilisée jusqu'ici, est
    DESTRUCTRICE pour les mathématiques et la chimie. NFKC applique en effet
    les équivalences dites « de compatibilité », qui écrasent des caractères
    porteurs de sens :

        "x² + y² = z²"  ->  "x2 + y2 = z2"     (exposants perdus)
        "H₂O"           ->  "H2O"              (indices perdus)
        "10⁻⁶"          ->  "10-6"             (exposant négatif perdu)
        "ℝ", "ℕ", "𝔼"   ->  "R", "N", "E"      (ensembles/espérance perdus)
        "½"             ->  "1⁄2"              (fraction éclatée)

    Pour un cours scientifique — et plus encore pour la génération de quiz à
    partir de ce texte — ces pertes produisent des énoncés faux (« x2 » au
    lieu de « x² »). On utilise donc NFC (composition CANONIQUE, strictement
    réversible et sans perte de sens : elle ne fait que recombiner les accents
    décomposés, ex. "e" + accent aigu -> "é"), complété par une table de
    remplacement CIBLÉE pour les seules équivalences de compatibilité
    réellement souhaitables (ligatures typographiques, espaces exotiques,
    guillemets/tirets de présentation), afin de conserver le bénéfice de NFKC
    sur ces points-là sans toucher aux exposants, indices, symboles
    mathématiques ni fractions.
    """

    # Ligatures typographiques : purement décoratives dans le rendu du PDF,
    # elles cassent la recherche plein texte et les comparaisons de mots si on
    # les laisse telles quelles ("ﬁchier" != "fichier").
    _LIGATURES = {
        "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi",
        "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st",
        "Ĳ": "IJ", "ĳ": "ij", "Œ": "OE", "œ": "oe",
        "Æ": "AE", "æ": "ae",
    }

    # Espaces exotiques (insécables, fines, cadratins…) -> espace simple.
    # U+00A0 et consorts sont invisibles mais cassent les découpages de mots.
    _SPACES = {
        " ": " ", " ": " ", " ": " ", " ": " ",
        " ": " ", " ": " ", " ": " ", " ": " ",
        " ": " ", " ": " ", " ": " ", " ": " ",
        " ": " ", " ": " ", " ": " ", "　": " ",
    }

    # Caractères de contrôle / invisibles à supprimer purement et simplement :
    # liants de largeur nulle, marques de direction, BOM. Fréquents dans les
    # PDF exportés depuis Word/PowerPoint, ils polluent les comparaisons de
    # chaînes sans rien apporter au sens.
    _INVISIBLES = dict.fromkeys(
        ["​", "‌", "‍", "‎", "‏", "﻿", "­"], ""
    )

    _TRANSLATION = str.maketrans({**_LIGATURES, **_SPACES, **_INVISIBLES})

    # Glyphes de la zone d'usage privé (U+E000-U+F8FF) : polices de puces
    # personnalisées (Wingdings, Symbol…) que PowerPoint embarque pour ses
    # listes. Ils s'affichent en « tofu » (□) hors de leur police d'origine.
    # Les plus courants sont ramenés sur leur équivalent Unicode standard ;
    # les autres sont retirés plutôt que laissés en caractère illisible.
    _PUA_RE = re.compile(r"[-]")
    _PUA_KNOWN = {
        "": "▪",  # petit carré plein (Wingdings "§")
        "": "•",  # puce ronde (Symbol "·")
        "": "►",  # triangle pointant à droite
        "": "✔",  # coche
        "": "■",  # carré plein
        "": "○",  # cercle vide
        "": "–",  # tiret demi-cadratin
    }

    def clean(self, text: str) -> str:
        # NFC (canonique) et NON NFKC : voir la docstring de la classe. Les
        # exposants, indices, lettres mathématiques et fractions traversent
        # cette étape intacts.
        text = unicodedata.normalize("NFC", text)
        text = text.translate(self._TRANSLATION)
        text = self._PUA_RE.sub(lambda m: self._PUA_KNOWN.get(m.group(0), ""), text)
        text = text.replace("\x0c", "\n")
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        # Césure de fin de ligne ("informa-\ntion" -> "information").
        text = re.sub(r"(?<=\w)-\n(?=\w)", "", text)
        # Retour à la ligne en plein milieu d'une phrase -> espace. Le
        # garde-fou exclut les fins de phrase ET, désormais, les lignes se
        # terminant par un opérateur mathématique ou une parenthèse ouvrante
        # (une équation coupée en deux lignes ne doit pas être recollée avec
        # une espace parasite au milieu d'un terme).
        text = re.sub(r"(?<![.!?:;])\n(?=[a-zA-ZÀ-ÿ])", " ", text)
        return text.strip()

    def sentences(self, text: str) -> list[str]:
        chunks = re.split(r"(?<=[.!?])\s+", text)
        return [chunk.strip() for chunk in chunks if len(chunk.strip()) > 25]
