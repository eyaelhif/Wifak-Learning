"""
Service d'amélioration du texte OCR via Ollama (LLM local).

Utilise le modèle Ollama configuré (OLLAMA_MODEL, Llama 3.2) pour corriger les erreurs typiques de l'OCR :
- Caractères confondus (l→1, O→0, rn→m)
- Mots cassés ou collés
- Structure du document perdue
- Passages illisibles remplacés par des marqueurs
"""

import time

import httpx
import structlog

from app.core.config import settings

logger = structlog.get_logger()

# ──────────────────────────────────────────────────────────────────────
# System prompt pour l'amélioration du texte OCR
# ──────────────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """\
Tu es un système spécialisé dans l'amélioration et la restructuration de textes issus d'OCR de cours académiques et professionnels.

On te fournit un texte extrait d'un document (diapositives, PDF, images).
Ce texte contient des erreurs d'OCR, du bruit d'interface et des répétitions.

Ton rôle :

1. Nettoyer et filtrer le bruit récurrent du document :
   - Supprime systématiquement les en-têtes et pieds de page répétés à chaque page (ex: "© 2024-2025 - Module DevOps", "ESPRIT - UP ASI", "Architecture des Systèmes", "Bureau E204", "HONORIS UNITED UNIVERSITIES", etc.).
   - Supprime les éléments parasites d'interface utilisateur s'ils ont été lus par l'OCR (boutons, menus de navigation, barres de recherche de navigateur comme "Search by repository name", "All Content", "Total Pulls").
2. Corriger uniquement les erreurs évidentes d'OCR (orthographe, mots cassés, caractères confondus comme l->1, O->0, rn->m, etc.).
3. Restaurer la structure logique et propre du cours sous forme de texte clair :
   - Identifie les vrais titres de sections ou chapitres (ex: "La livraison continue - Docker", "1. La virtualisation lourde", etc.) et formate-les clairement avec des balises Markdown (# ou ##).
   - Organise le texte sous forme de paragraphes fluides ou de listes à puces propres.
4. Si une partie du texte provient d'un schéma complexe (comme un diagramme de comparaison VM vs Conteneur) ou est totalement illisible, remplace-la simplement par [CONTENU_NON_TEXTE] ou [INSÉRÉ_IMAGE].
5. Ne jamais inventer de contenu ou d'explications qui ne figurent pas dans le texte d'origine.
6. Ne pas halluciner ni ajouter de commentaires personnels (pas de "Voici le texte corrigé"). Retourne uniquement le cours restructuré.

Retourne uniquement la version corrigée et structurée en Markdown pour un cours propre et directement étudiable.\
"""


class OcrTextImproverService:
    """Service d'amélioration du texte OCR via Ollama (LLM local)."""

    def __init__(self) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.ollama_model
        self.timeout = settings.ollama_timeout
        self.max_chunk_chars = settings.ocr_improve_max_chunk

    # ── Public API ────────────────────────────────────────────────────

    async def improve(self, ocr_text: str) -> str:
        """
        Améliore le texte OCR via Ollama.

        Découpe le texte en chunks, envoie chaque chunk avec le contexte
        du chunk précédent au modèle, puis réassemble le résultat.
        Retourne le texte original en cas d'erreur.
        """
        if not ocr_text or not ocr_text.strip():
            return ocr_text

        start = time.time()

        try:
            available = await self.is_available()
            if not available:
                logger.warning("ollama_not_available", base_url=self.base_url, model=self.model)
                return ocr_text

            # Découpage du texte en paragraphes
            paragraphs = [p.strip() for p in ocr_text.split("\n\n") if p.strip()]
            chunks: list[str] = []
            current_chunk = []
            current_len = 0

            for p in paragraphs:
                if current_len + len(p) > self.max_chunk_chars and current_chunk:
                    chunks.append("\n\n".join(current_chunk))
                    current_chunk = [p]
                    current_len = len(p)
                else:
                    current_chunk.append(p)
                    current_len += len(p) + 2
            if current_chunk:
                chunks.append("\n\n".join(current_chunk))

            improved_chunks: list[str] = []
            previous_context = ""

            for i, chunk in enumerate(chunks):
                logger.info(
                    "ocr_improve_chunk",
                    chunk_index=i + 1,
                    total_chunks=len(chunks),
                    chunk_length=len(chunk),
                )
                improved = await self._improve_chunk(chunk, previous_context)
                improved_chunks.append(improved)
                
                # Le contexte pour le prochain chunk est le dernier paragraphe de la version améliorée actuelle
                improved_paragraphs = [p.strip() for p in improved.split("\n\n") if p.strip()]
                previous_context = improved_paragraphs[-1] if improved_paragraphs else ""

            result = self._dedupe_paragraphs("\n\n".join(improved_chunks))
            elapsed = round(time.time() - start, 2)
            logger.info(
                "ocr_improvement_done",
                elapsed_seconds=elapsed,
                total_chunks=len(chunks),
                original_length=len(ocr_text),
                improved_length=len(result),
            )
            return result

        except Exception as exc:
            elapsed = round(time.time() - start, 2)
            logger.warning("ocr_improvement_failed", error=str(exc), elapsed_seconds=elapsed)
            return ocr_text

    @staticmethod
    def _dedupe_paragraphs(text: str) -> str:
        """Supprime les paragraphes dupliqués (répétitions entre chunks voisins)."""
        seen: set[str] = set()
        kept: list[str] = []
        for para in text.split("\n\n"):
            stripped = para.strip()
            if not stripped:
                continue
            # Clé normalisée pour repérer les quasi-doublons
            key = " ".join(stripped.lower().split())
            if key in seen:
                continue
            seen.add(key)
            kept.append(stripped)
        return "\n\n".join(kept)

    async def is_available(self) -> bool:
        """Vérifie si Ollama est accessible."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                if response.status_code != 200:
                    return False
                models = response.json().get("models", [])
                model_base = self.model.split(":")[0]
                return any(m.get("name", "").startswith(model_base) for m in models)
        except Exception:
            return False

    # ── Private ───────────────────────────────────────────────────────

    async def _improve_chunk(self, chunk: str, previous_context: str) -> str:
        """Envoie un chunk de texte à Ollama avec son contexte précédent."""
        url = f"{self.base_url}/api/generate"

        prompt = ""
        if previous_context:
            prompt += (
                f"[CONTEXTE DU PARAGRAPHE PRÉCÉDENT - NE PAS RÉPÉTER CETTE SECTION DANS TA RÉPONSE] :\n"
                f"{previous_context}\n"
                f"──────────────────────────────────────────────────\n\n"
            )
        
        prompt += (
            f"Voici le texte OCR actuel à corriger, structurer et réécrire fidèlement :\n"
            f'"""\n'
            f"{chunk}\n"
            f'"""\n\n'
            f"Retourne uniquement la version corrigée et structurée de ce texte OCR actuel."
        )

        payload = {
            "model": self.model,
            "system": SYSTEM_PROMPT,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.1,
                "top_p": 0.9,
                # num_ctx évite la troncature SILENCIEUSE de l'entrée par Ollama
                # (défaut 2048) qui ferait perdre la fin de chaque chunk.
                "num_ctx": settings.ollama_num_ctx,
                "num_predict": max(len(chunk) * 3, 2048),
            },
        }

        async with httpx.AsyncClient(timeout=float(self.timeout)) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            improved = data.get("response", "").strip()

            if not improved or len(improved) < len(chunk) * 0.3:
                logger.warning(
                    "ocr_improve_suspicious_response",
                    original_length=len(chunk),
                    response_length=len(improved),
                )
                return chunk

            # Supprimer toute répétition accidentelle du paragraphe de contexte en début de réponse
            if previous_context:
                first_lines = improved.split("\n", 3)
                # Si le modèle a répété le contexte au début malgré les consignes
                for line in first_lines[:2]:
                    if len(line) > 10 and (line in previous_context or previous_context in line):
                        improved = improved.replace(line, "").strip()

            return improved
