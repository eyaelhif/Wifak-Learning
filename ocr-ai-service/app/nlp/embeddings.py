# -*- coding: utf-8 -*-
"""Embeddings de phrases (représentation du SENS), 100 % locaux — alternative au TF-IDF.

Le TF-IDF décrit une phrase par ses mots : « conteneur » et « container » sont deux colonnes
différentes, et deux phrases qui disent la même chose avec d'autres mots ne se ressemblent pas.
Un modèle d'embeddings (sentence-transformers) transforme chaque phrase en un vecteur de
384 nombres appris sur de grands corpus multilingues : des phrases de sens proche ont des
vecteurs proches, en français comme en anglais.

Modèle : `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (≈ 470 Mo, 50+ langues,
384 dimensions). Ce n'est PAS un modèle génératif : il ne produit pas de texte, il calcule des
vecteurs. Il est téléchargé UNE fois depuis Hugging Face dans `models/embeddings/`, puis
utilisé hors ligne : aucune donnée de cours n'est envoyée à l'extérieur.

Le modèle d'embeddings n'est pas ré-entraîné (il est « gelé ») : ses vecteurs servent de
features à nos classifieurs (régression logistique…), entraînés sur nos annotations. Les
configurations avec embeddings sont des CANDIDATS de plus dans `train_importance` : elles
ne sont retenues que si elles font mieux en validation croisée par document.

    python -m app.nlp.embeddings download     # une fois (connexion Internet nécessaire)
    python -m app.nlp.embeddings test         # vérifie le modèle local
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

ROOT = Path(__file__).resolve().parents[2]
MODEL_ID = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
LOCAL_DIR = ROOT / "models" / "embeddings" / "paraphrase-multilingual-MiniLM-L12-v2"
CACHE_FILE = ROOT / "models" / "embeddings" / "cache.joblib"
DIM = 384

_encoder = None
_cache: dict[str, np.ndarray] | None = None


def installed() -> bool:
    try:
        import sentence_transformers  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def available() -> bool:
    """Vrai si la librairie est installée ET le modèle téléchargé localement."""
    return installed() and (LOCAL_DIR / "config.json").exists()


def _load():
    global _encoder
    if _encoder is None:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")          # jamais d'appel réseau à l'usage
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        from sentence_transformers import SentenceTransformer
        _encoder = SentenceTransformer(str(LOCAL_DIR), device="cpu")
    return _encoder


def _key(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _get_cache() -> dict:
    global _cache
    if _cache is None:
        _cache = {}
        if CACHE_FILE.exists():
            try:
                import joblib
                _cache = joblib.load(CACHE_FILE)
            except Exception:  # noqa: BLE001
                _cache = {}
    return _cache


def save_cache() -> None:
    """Enregistre les vecteurs déjà calculés (l'entraînement réutilise les mêmes phrases
    des centaines de fois : validation croisée × configurations)."""
    if _cache:
        import joblib
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(_cache, CACHE_FILE)


def encode(texts: list[str]) -> np.ndarray:
    cache = _get_cache()
    missing = [t for t in dict.fromkeys(texts) if _key(t) not in cache]
    if missing:
        vecs = _load().encode(missing, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
        for t, v in zip(missing, vecs):
            cache[_key(t)] = np.asarray(v, dtype=np.float32)
    return np.vstack([cache[_key(t)] for t in texts]) if texts else np.zeros((0, DIM), dtype=np.float32)


class EmbeddingFeatures(BaseEstimator, TransformerMixin):
    """Vue « emb » pour `build_features` : un vecteur de 384 nombres par phrase (texte nettoyé)."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        from app.nlp.preprocessing import preprocess
        texts = [preprocess(r.get("text", "") or "", r.get("language", "")).clean or " " for r in X]
        return encode(texts)

    def get_feature_names_out(self, input_features=None):
        return np.array([f"dim{i}" for i in range(DIM)], dtype=object)


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "test"
    if cmd == "download":
        if not installed():
            raise SystemExit("sentence-transformers n'est pas installé : lancer install_embeddings.bat")
        from sentence_transformers import SentenceTransformer
        print(f"[embeddings] téléchargement de {MODEL_ID} (≈ 470 Mo, une seule fois)…")
        m = SentenceTransformer(MODEL_ID, device="cpu")
        LOCAL_DIR.mkdir(parents=True, exist_ok=True)
        m.save(str(LOCAL_DIR))
        print(f"[embeddings] modèle enregistré -> {LOCAL_DIR}")
    if not available():
        raise SystemExit("[embeddings] modèle local introuvable : lancer install_embeddings.bat")
    a, b, c = encode(["Un conteneur est une instance d'une image exécutée.",
                      "A container is a running instance of an image.",
                      "Le modèle de Rasch estime la maîtrise d'un apprenant."])
    print(f"[embeddings] OK — similarité FR/EN même sens : {float(a @ b):.2f} · sens différent : {float(a @ c):.2f}")


if __name__ == "__main__":
    main()
