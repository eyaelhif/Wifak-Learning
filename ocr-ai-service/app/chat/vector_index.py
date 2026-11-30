# -*- coding: utf-8 -*-
"""RAG vectoriel du chatbot avec LlamaIndex — embeddings LOCAUX, VectorStore par défaut sauvegardé.

Rôle dans le chatbot (`course_chatbot.py`) : retrouver les passages du cours qui répondent à la
question. Tout le reste (refus hors cours, réponse rédigée par Ollama puis vérifiée, repli sur
les phrases exactes) est inchangé.

Briques LlamaIndex utilisées (llama-index-core) :
  - `BaseEmbedding` : `OllamaLocalEmbedding`, embeddings calculés par Ollama sur la machine
    (route /api/embed) — aucune donnée envoyée à l'extérieur ;
  - découpage en chunks (« node parsers ») : un chunk par section, `SentenceSplitter` (N mots),
    `SentenceWindowNodeParser` (une phrase + ses voisines), un chunk par page ;
  - `VectorStoreIndex` avec le VectorStore PAR DÉFAUT de LlamaIndex (`SimpleVectorStore`),
    sauvegardé sur disque (`storage_context.persist`) puis rechargé (`load_index_from_storage`) :
        storage/vectorstores/<id du cours>/<modèle>__<découpage>/
            default__vector_store.json   (les embeddings)
            docstore.json                (le texte des chunks et leurs métadonnées)
            index_store.json             (la structure de l'index)
            meta.json                    (modèle, découpage, date de l'analyse -> recalcul si elle change)
  - retrievers : `VectorIndexRetriever` (dense), un retriever BM25 (`LexicalRetriever`, le score
    lexical du chatbot) et `QueryFusionRetriever` pour la recherche HYBRIDE
    (« reciprocal_rerank » = RRF, ou « relative_score » = somme pondérée des scores normalisés).

« Small-to-big » : les chunks (phrases, petits morceaux) servent à CHERCHER ; le contexte donné
au modèle de langage reste le passage-section entier qui contient le chunk (texte exact, page).

Le réglage (modèle d'embeddings, découpage, méthode, nombre de chunks, garde hors cours) est
choisi par `python -m app.chat.optimize_rag` et enregistré dans `models/rag/rag_config.json`.

    python -m app.chat.vector_index selftest      # vérifie LlamaIndex + Ollama sur un cours
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "models" / "rag" / "rag_config.json"
INDEX_VERSION = 2          # 2 : symboles Wingdings, numérotations, titres longs (course_chatbot._units)

# modèles d'embeddings servis par Ollama (`ollama pull <nom>`), du plus léger au plus lourd
EMBED_MODELS = {
    "all-minilm": {"query": "", "doc": "", "taille": "≈ 45 Mo", "langues": "anglais", "contexte": "256 tokens"},
    "nomic-embed-text": {"query": "search_query: ", "doc": "search_document: ", "taille": "≈ 270 Mo",
                         "langues": "surtout anglais", "contexte": "2 048 tokens"},
    "paraphrase-multilingual": {"query": "", "doc": "", "taille": "≈ 560 Mo", "langues": "50+ dont fr/en",
                                "contexte": "128 tokens (texte plus long tronqué)"},
    "bge-m3": {"query": "", "doc": "", "taille": "≈ 1,2 Go", "langues": "100+ dont fr/en", "contexte": "8 192 tokens"},
}
# découpages comparés : section (≈ 700 car.), petits morceaux de N mots, phrase + fenêtre, page
CHUNKINGS = ("section", "mots_40", "mots_80", "phrase_fenetre", "page")
METHODS = ("lexical", "dense", "hybride_rrf", "hybride_score", "hybride_adaptatif")
DEFAULT_CONFIG = {"embed_model": "paraphrase-multilingual", "chunking": "section", "method": "hybride_rrf",
                  "alpha": 0.5, "top_k": 4, "dense_gate": None,
                  "source": "réglage par défaut (python -m app.chat.optimize_rag pas encore lancé)"}


def installed() -> bool:
    try:
        import llama_index.core  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception:  # noqa: BLE001
            pass
    return cfg


def ollama_models(base_url: str) -> list[str]:
    import httpx
    r = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=10)
    r.raise_for_status()
    return [m.get("name", "") for m in r.json().get("models", [])]


def has_model(name: str, available: list[str]) -> bool:
    return any(a == name or a.split(":")[0] == name.split(":")[0] for a in available)


# ── embeddings (LlamaIndex BaseEmbedding -> Ollama local) ───────────────────
_EMBED_CLASS = None


def _embedding_class():
    global _EMBED_CLASS
    if _EMBED_CLASS is not None:
        return _EMBED_CLASS
    from llama_index.core.embeddings import BaseEmbedding
    from pydantic import PrivateAttr

    class OllamaLocalEmbedding(BaseEmbedding):
        """Embeddings calculés par Ollama sur la machine (POST /api/embed, par lots).
        Préfixes propres à certains modèles (nomic : « search_query: » / « search_document: »)."""
        base_url: str = "http://localhost:11434"
        query_prefix: str = ""
        doc_prefix: str = ""
        request_timeout: float = 180.0
        _cache: dict = PrivateAttr(default_factory=dict)

        @classmethod
        def class_name(cls) -> str:
            return "OllamaLocalEmbedding"

        def _embed(self, texts: list[str]) -> list[list[float]]:
            import httpx
            url = self.base_url.rstrip("/")
            r = httpx.post(f"{url}/api/embed", json={"model": self.model_name, "input": texts},
                           timeout=self.request_timeout)
            if r.status_code == 404 and "model" not in r.text.lower():
                # ancienne version d'Ollama : une requête par texte
                out = []
                for t in texts:
                    r2 = httpx.post(f"{url}/api/embeddings", json={"model": self.model_name, "prompt": t},
                                    timeout=self.request_timeout)
                    if r2.status_code >= 400:
                        raise RuntimeError(f"Ollama {r2.status_code} : {r2.text[:200]}")
                    out.append(r2.json()["embedding"])
                return out
            if r.status_code >= 400:
                raise RuntimeError(f"Ollama {r.status_code} : {r.text[:200]}")
            return r.json()["embeddings"]

        def _get_query_embedding(self, query: str) -> list[float]:
            if query not in self._cache:                  # une question est cherchée plusieurs fois
                self._cache[query] = self._embed([self.query_prefix + query])[0]
            return self._cache[query]

        async def _aget_query_embedding(self, query: str) -> list[float]:
            return self._get_query_embedding(query)

        def _get_text_embedding(self, text: str) -> list[float]:
            return self._embed([self.doc_prefix + text])[0]

        def _get_text_embeddings(self, texts: list[str]) -> list[list[float]]:
            return self._embed([self.doc_prefix + t for t in texts])

    _EMBED_CLASS = OllamaLocalEmbedding
    return _EMBED_CLASS


_EMBED_MODELS_CACHE: dict = {}


def make_embed_model(name: str, base_url: str):
    key = (name, base_url)
    if key not in _EMBED_MODELS_CACHE:
        spec = EMBED_MODELS.get(name.split(":")[0], {})
        _EMBED_MODELS_CACHE[key] = _embedding_class()(
            model_name=name, base_url=base_url, query_prefix=spec.get("query", ""),
            doc_prefix=spec.get("doc", ""), embed_batch_size=32)
    return _EMBED_MODELS_CACHE[key]


# ── découpage en chunks (node parsers LlamaIndex) ───────────────────────────
_EXCLUDED = ["passages", "page"]          # métadonnées techniques : ni dans l'embedding ni dans le contexte


def _split_sentences(text: str) -> list[str]:
    from app.chat.course_chatbot import _SENT_SPLIT
    out = []
    for line in text.split("\n"):
        out += [s.strip() for s in _SENT_SPLIT.split(line) if s.strip()]
    return out


def _passage_documents(idx, by_page: bool = False) -> list:
    from llama_index.core import Document
    groups: dict = {}
    for p in idx.passages:
        key = (p.page if by_page else None, None if by_page else p.idx)
        groups.setdefault(key, []).append(p)
    docs = []
    for ps in groups.values():
        lines = [t for p in ps for t, _ in (p.lines or [(p.text, p.page)])]
        docs.append(Document(
            text="\n".join(lines),
            metadata={"passages": ",".join(str(p.idx) for p in ps), "page": ps[0].page,
                      "section": " / ".join(dict.fromkeys(p.section for p in ps if p.section))},
            excluded_embed_metadata_keys=list(_EXCLUDED), excluded_llm_metadata_keys=list(_EXCLUDED)))
    return docs


def build_nodes(idx, chunking: str) -> list:
    """Chunks d'un cours. Chaque chunk garde `passages` (le ou les passages-sections d'où il vient)
    et `section` (titre, inclus dans l'embedding : il donne le contexte du chunk)."""
    if chunking == "section":
        return _passage_documents(idx)                     # un Document = un nœud = un passage
    if chunking == "page":
        return _passage_documents(idx, by_page=True)
    docs = _passage_documents(idx)
    if chunking.startswith("mots_"):
        from llama_index.core.node_parser import SentenceSplitter
        n = int(chunking.split("_")[1])
        parser = SentenceSplitter(chunk_size=n, chunk_overlap=n // 4, tokenizer=str.split,
                                  paragraph_separator="\n", chunking_tokenizer_fn=_split_sentences)
        nodes = []
        for d in docs:
            try:
                nodes += parser.get_nodes_from_documents([d])
            except ValueError:               # titre de section plus long que le chunk : section entière
                nodes.append(d)
        return nodes
    if chunking == "phrase_fenetre":
        from llama_index.core.node_parser import SentenceWindowNodeParser
        parser = SentenceWindowNodeParser.from_defaults(sentence_splitter=_split_sentences, window_size=2)
        return parser.get_nodes_from_documents(docs)
    raise ValueError(f"découpage inconnu : {chunking}")


# ── index vectoriel sauvegardé ──────────────────────────────────────────────
def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", name)


def index_dir(vector_dir: Path, course_id: str, model: str, chunking: str) -> Path:
    return Path(vector_dir) / course_id / f"{_slug(model)}__{chunking}"


# index déjà chargés en mémoire : sans ce cache, chaque question rechargeait les fichiers de l'index
# (« Loading all indices. ») — une fois par cours pour l'assistant de la plateforme
_LOADED: dict[str, tuple] = {}


def course_vector_index(idx, model: str, chunking: str, base_url: str, vector_dir: Path,
                        rebuild: bool = False):
    """VectorStoreIndex du cours : rechargé depuis le disque s'il existe et que l'analyse du cours
    n'a pas changé, sinon calculé (embeddings) puis sauvegardé. Retourne (index, info)."""
    from llama_index.core import StorageContext, VectorStoreIndex, load_index_from_storage
    embed = make_embed_model(model, base_url)
    d = index_dir(vector_dir, idx.course_id, model, chunking)
    want = {"version": INDEX_VERSION, "model": model, "chunking": chunking,
            "analysis_mtime": getattr(idx, "source_mtime", None), "n_passages": len(idx.passages)}
    meta_path = d / "meta.json"
    key = str(d)
    cached = _LOADED.get(key)
    if not rebuild and cached and cached[0] == want:
        return cached[1], cached[2]
    if not rebuild and meta_path.exists() and (d / "docstore.json").exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if all(meta.get(k) == v for k, v in want.items()):
                index = load_index_from_storage(StorageContext.from_defaults(persist_dir=str(d)), embed_model=embed)
                _LOADED[key] = (want, index, {**meta, "loaded": True})
                return index, {**meta, "loaded": True}
        except Exception:  # noqa: BLE001  (fichiers abîmés : on recalcule)
            pass
    t0 = time.time()
    nodes = build_nodes(idx, chunking)
    index = VectorStoreIndex(nodes=nodes, embed_model=embed, show_progress=False)
    d.mkdir(parents=True, exist_ok=True)
    index.storage_context.persist(persist_dir=str(d))
    meta = {**want, "n_chunks": len(nodes), "seconds": round(time.time() - t0, 2),
            "created": time.strftime("%Y-%m-%d %H:%M:%S")}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    _LOADED[key] = (want, index, {**meta, "loaded": True})
    return index, {**meta, "loaded": False}


def store_size(vector_dir: Path, model: str, chunking: str) -> int:
    return sum(f.stat().st_size for f in Path(vector_dir).glob(f"*/{_slug(model)}__{chunking}/*") if f.is_file())


# ── retrievers ──────────────────────────────────────────────────────────────
_RETRIEVER_CLASSES = None


def _retriever_classes():
    global _RETRIEVER_CLASSES
    if _RETRIEVER_CLASSES is not None:
        return _RETRIEVER_CLASSES
    from llama_index.core.retrievers import BaseRetriever
    from llama_index.core.schema import NodeWithScore

    class PassageDenseRetriever(BaseRetriever):
        """Recherche DENSE : les chunks les plus proches de la question (similarité cosinus des
        embeddings), ramenés à leur passage-section (score du passage = meilleur de ses chunks)."""

        def __init__(self, vector_retriever, passage_nodes: list, top_k: int):
            super().__init__()
            self._vr, self._nodes, self._k = vector_retriever, passage_nodes, top_k

        def _retrieve(self, query_bundle):
            best: dict[int, float] = {}
            for nws in self._vr.retrieve(query_bundle):
                for i in str(nws.node.metadata.get("passages", "")).split(","):
                    if i.strip().isdigit():
                        best[int(i)] = max(best.get(int(i), -1.0), float(nws.score or 0.0))
            order = sorted(best, key=lambda i: -best[i])[:self._k]
            return [NodeWithScore(node=self._nodes[i], score=best[i]) for i in order]

    class LexicalRetriever(BaseRetriever):
        """Recherche LEXICALE (BM25 + n-grammes de caractères) du chatbot, en retriever LlamaIndex."""

        def __init__(self, course_index, passage_nodes: list, top_k: int):
            super().__init__()
            self._idx, self._nodes, self._k = course_index, passage_nodes, top_k

        def _retrieve(self, query_bundle):
            sc = self._idx.lexical_scores(query_bundle.query_str)
            order = [i for i in sorted(range(len(sc)), key=lambda i: -sc[i])[:self._k] if sc[i] > 0]
            return [NodeWithScore(node=self._nodes[i], score=float(sc[i])) for i in order]

    _RETRIEVER_CLASSES = (PassageDenseRetriever, LexicalRetriever)
    return _RETRIEVER_CLASSES


def _passage_nodes(idx) -> list:
    """Un TextNode par passage, partagé par les deux retrievers (la fusion les reconnaît)."""
    if getattr(idx, "_li_passage_nodes", None) is None:
        from llama_index.core.schema import TextNode
        idx._li_passage_nodes = [TextNode(id_=f"{idx.course_id}:p{p.idx}", text=p.text,
                                          metadata={"passages": str(p.idx), "page": p.page, "section": p.section},
                                          excluded_embed_metadata_keys=list(_EXCLUDED),
                                          excluded_llm_metadata_keys=list(_EXCLUDED))
                                 for p in idx.passages]
    return idx._li_passage_nodes


ADAPTIVE_MIN_COVERAGE = 0.5      # même seuil que la garde hors cours lexicale du chatbot


def _keep_passage(idx, question: str):
    """Écarte les passages « méta » (plan, références, objectifs…) : ils contiennent les mots du
    cours sans les expliquer (« Atout Hadoop » dans le plan). Gardés si la question porte dessus."""
    from app.chat.course_chatbot import _terms
    from app.ml.predictor import _META_SECTION
    q = set(idx.query_terms(question))

    def keep(p) -> bool:
        if not _META_SECTION.search(p.section or ""):
            return True
        return bool(q & (set(_terms(p.section, idx.language)) - {"cours", "course"}))
    return keep


def _own_fusion(lists: list[list], weights: list[float], mode: str, k: int) -> list:
    """Même calcul que QueryFusionRetriever (utilisé seulement si sa version ne le permet pas)."""
    from llama_index.core.schema import NodeWithScore
    scores: dict[str, float] = {}
    nodes: dict = {}
    for lst, w in zip(lists, weights):
        if not lst:
            continue
        vals = [n.score or 0.0 for n in lst]
        lo, hi = min(vals), max(vals)
        for rank, n in enumerate(sorted(lst, key=lambda x: -(x.score or 0.0))):
            key = n.node.node_id
            nodes[key] = n.node
            if mode == "reciprocal_rerank":
                add = 1.0 / (60.0 + rank)
            else:
                add = w * (((n.score or 0.0) - lo) / (hi - lo) if hi > lo else 1.0)
            scores[key] = scores.get(key, 0.0) + add
    order = sorted(scores, key=lambda key: -scores[key])[:k]
    return [NodeWithScore(node=nodes[key], score=scores[key]) for key in order]


class VectorRAG:
    """Recherche du chatbot avec LlamaIndex, selon le réglage choisi par `optimize_rag`."""

    def __init__(self, config: dict, base_url: str, vector_dir: Path):
        self.cfg = config
        self.base_url = base_url
        self.vector_dir = Path(vector_dir)
        self.disabled_until = 0.0
        self.last_error = ""
        self.fusion_impl = "llama_index"

    @classmethod
    def from_settings(cls, settings) -> "VectorRAG | None":
        mode = str(getattr(settings, "chat_rag", "auto") or "auto").lower()
        if mode in ("off", "false", "non", "0") or not installed():
            return None
        cfg = load_config()
        if getattr(settings, "chat_embed_model", None):
            cfg["embed_model"] = settings.chat_embed_model
        return cls(cfg, getattr(settings, "ollama_base_url", "http://localhost:11434"),
                   getattr(settings, "vector_dir", Path("storage/vectorstores")))

    def describe(self) -> str:
        c = self.cfg
        m = c["method"] + (f" α={c['alpha']}" if c["method"] in ("hybride_score", "hybride_adaptatif") else "")
        return f"LlamaIndex · {c['embed_model']} · chunks « {c['chunking']} » · {m} · top {c['top_k']}"

    def retrieve(self, idx, question: str, k: int | None = None, cfg: dict | None = None,
                 ) -> tuple[list[tuple], float]:
        """[(Passage, score)] dans l'ordre de la méthode choisie, et la similarité cosinus du meilleur
        passage (pour la garde hors cours). Lève une exception si Ollama / l'index échoue."""
        c = {**self.cfg, **(cfg or {})}
        k = k or int(c["top_k"])
        if time.time() < self.disabled_until:
            raise RuntimeError(f"RAG vectoriel en pause après une erreur : {self.last_error}")
        try:
            return self._retrieve(idx, question, k, c)
        except Exception as e:  # noqa: BLE001
            self.last_error = f"{type(e).__name__}: {str(e)[:160]}"
            self.disabled_until = time.time() + 120          # pas de nouvel essai lent pendant 2 min
            raise

    def _retrieve(self, idx, question: str, k: int, c: dict) -> tuple[list[tuple], float]:
        from llama_index.core.schema import QueryBundle
        Dense, Lexical = _retriever_classes()
        nodes = _passage_nodes(idx)
        depth = max(10, 3 * k)
        lexical = Lexical(idx, nodes, depth)
        keep = _keep_passage(idx, question)
        if c["method"] == "lexical":
            res = lexical.retrieve(QueryBundle(question))
            out = [(idx.passages[int(n.node.metadata["passages"])], float(n.score or 0)) for n in res]
            out = [(p, sc) for p, sc in out if keep(p)][:k]
            if c.get("dense_gate") is None:
                return out, 0.0
            # ordre lexical, mais similarité par le sens calculée pour la garde hors cours
            _, dense_top = self._retrieve(idx, question, k, {**c, "method": "dense"})
            return out, dense_top
        index, _ = course_vector_index(idx, c["embed_model"], c["chunking"], self.base_url, self.vector_dir)
        per_passage = max(1, len(index.docstore.docs) // max(len(idx.passages), 1))
        vr = index.as_retriever(similarity_top_k=min(60, depth * per_passage))
        dense = Dense(vr, nodes, depth)
        dense_res = dense.retrieve(QueryBundle(question))
        dense_top = float(dense_res[0].score) if dense_res else 0.0
        method = c["method"]
        if method == "hybride_adaptatif":
            # les mots distinctifs de la question sont-ils dans le cours ? sinon (question posée avec
            # d'autres mots), le score lexical ne repose que sur des mots génériques -> sens seul
            cov = idx.coverage(idx.query_groups(question))
            method = "hybride_score" if cov >= ADAPTIVE_MIN_COVERAGE else "dense"
        if method == "dense":
            res = dense_res
        else:
            mode = "reciprocal_rerank" if method == "hybride_rrf" else "relative_score"
            weights = [float(c.get("alpha", 0.5)), 1.0 - float(c.get("alpha", 0.5))]
            res = self._fuse(question, [dense, lexical], weights, mode, depth)
        out = []
        for n in res:
            i = int(str(n.node.metadata.get("passages", "-1")).split(",")[0])
            if 0 <= i < len(idx.passages) and keep(idx.passages[i]):
                out.append((idx.passages[i], float(n.score or 0.0)))
        return out[:k], dense_top

    def _fuse(self, question: str, retrievers: list, weights: list[float], mode: str, k: int) -> list:
        from llama_index.core.schema import QueryBundle
        try:
            from llama_index.core.llms import MockLLM
            from llama_index.core.retrievers import QueryFusionRetriever
            kw = dict(retrievers=retrievers, llm=MockLLM(), mode=mode, similarity_top_k=k, num_queries=1,
                      use_async=False, verbose=False)
            if mode == "relative_score":
                kw["retriever_weights"] = weights
            fused = QueryFusionRetriever(**kw).retrieve(QueryBundle(question))
            self.fusion_impl = "llama_index"
            return fused
        except Exception:  # noqa: BLE001  (version de LlamaIndex sans ce paramètre : même formule, codée ici)
            self.fusion_impl = "interne"
            lists = [r.retrieve(QueryBundle(question)) for r in retrievers]
            return _own_fusion(lists, weights, mode, k)


# ── vérification rapide ─────────────────────────────────────────────────────
def selftest() -> None:
    from app.chat.course_chatbot import load_index
    from app.core.config import settings
    from app.quiz.evaluate_quiz import _latest_analyses
    print("[rag] llama-index-core installé :", installed())
    if not installed():
        raise SystemExit("-> lancer install_llamaindex.bat")
    import llama_index.core as lic
    print("[rag] version LlamaIndex :", getattr(lic, "__version__", "?"))
    cfg = load_config()
    print("[rag] réglage :", cfg)
    avail = ollama_models(settings.ollama_base_url)
    print("[rag] modèles Ollama :", avail)
    if not has_model(cfg["embed_model"], avail):
        raise SystemExit(f"-> modèle d'embeddings absent : ollama pull {cfg['embed_model']}")
    courses = _latest_analyses()
    name = next((n for n in courses if "Hadoop" in n), next(iter(courses)))
    idx = load_index(courses[name].stem, Path(settings.results_dir))
    rag = VectorRAG(cfg, settings.ollama_base_url, settings.vector_dir)
    for chunking in CHUNKINGS:
        t = time.time()
        _, meta = course_vector_index(idx, cfg["embed_model"], chunking, settings.ollama_base_url,
                                      settings.vector_dir, rebuild=True)
        print(f"[rag] {name} · découpage {chunking:15s} {meta['n_chunks']:4d} chunks · {time.time() - t:5.1f} s")
    for method in METHODS:
        hits, top = rag.retrieve(idx, "Quels sont les avantages de Hadoop ?", cfg={"method": method})
        print(f"[rag] {method:14s} -> pages {[p.page for p, _ in hits]} (cosinus max {top:.3f}, "
              f"fusion {rag.fusion_impl})")
    print(f"[rag] OK — index sauvegardés dans {index_dir(settings.vector_dir, idx.course_id, cfg['embed_model'], 'section').parent}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        selftest()
    else:
        print(__doc__)
