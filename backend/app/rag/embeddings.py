"""
Nexus AI — Vector Embedding Provider Abstraction
Supports:
  - GeminiEmbeddingProvider (Real Google GenAI `gemini-embedding-001` Matryoshka 768-dim)
  - DeterministicMockEmbeddingProvider (768-dim token-hash unit vector for offline/test)

Rules:
  - Real embedding failures raise visible errors; they do NOT silently fall back to mock.
  - API keys are never logged or exposed.
  - Dimension defaults to 768 matching pgvector table column & HNSW index.
"""
import math
import hashlib
import logging
import time
from typing import List, Optional, Protocol
from backend.app.core.config import settings

logger = logging.getLogger(__name__)

GEMINI_EMBEDDING_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GEMINI_EMBED_MODEL = "gemini-embedding-001"
FALLBACK_GEMINI_EMBED_MODEL = "gemini-embedding-2"
EMBEDDING_DIM = 768
BATCH_SIZE = 50


class EmbeddingProvider(Protocol):
    dimension: int
    model_name: str
    is_mock: bool

    def embed_query(self, text: str) -> List[float]: ...
    def embed_documents(self, texts: List[str]) -> List[List[float]]: ...


class DeterministicMockEmbeddingProvider:
    """
    Zero-external-API deterministic embedding generator.
    Generates consistent normalized vectors (dim=768) based on token hashing.
    Enables cosine similarity and vector search to work offline, in CI, and sandboxes.
    """
    model_name = "deterministic_mock_768"
    is_mock = True

    def __init__(self, dimension: int = EMBEDDING_DIM):
        self.dimension = dimension

    def _generate_vector(self, text: str) -> List[float]:
        tokens = text.lower().split()
        vector = [0.0] * self.dimension

        if not tokens:
            return vector

        for token in tokens:
            h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
            idx = h % self.dimension
            val = ((h >> 16) % 100) / 100.0
            vector[idx] += val

        norm = math.sqrt(sum(x * x for x in vector))
        if norm > 0:
            vector = [x / norm for x in vector]

        return vector

    def embed_query(self, text: str) -> List[float]:
        return self._generate_vector(text)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._generate_vector(t) for t in texts]


class GeminiEmbeddingProvider:
    """
    Real Google Gemini embedding provider using Google Generative Language REST API.
    Model: gemini-embedding-001 (Matryoshka 768 dimensions).
    Features:
      - Batching up to 50 items per request via batchEmbedContents.
      - Single embedContent for low-latency query embedding.
      - Retry with exponential backoff on 429/503.
      - Fallback to gemini-embedding-2 on 404.
      - Strict error propagation: never silently substitutes mock vectors.
    """
    is_mock = False

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: str = DEFAULT_GEMINI_EMBED_MODEL,
        dimension: int = EMBEDDING_DIM,
    ):
        self.api_key = api_key or settings.GEMINI_API_KEY or ""
        self.model_name = model_name
        self.dimension = dimension

        if not self.api_key.strip():
            logger.warning("[Nexus AI] GEMINI_API_KEY missing for embeddings. Falling back to Mock.")
            self._fallback: Optional[DeterministicMockEmbeddingProvider] = (
                DeterministicMockEmbeddingProvider(dimension=dimension)
            )
        else:
            self._fallback = None

    def _call_single(self, text: str, model: str) -> List[float]:
        """Make a single embedContent REST call with retry."""
        import httpx
        url = f"{GEMINI_EMBEDDING_API_BASE}/{model}:embedContent?key={self.api_key}"
        payload = {
            "model": f"models/{model}",
            "content": {"parts": [{"text": text[:10000]}]},
            "outputDimensionality": self.dimension,
        }

        retries = 3
        for attempt in range(retries):
            try:
                with httpx.Client(timeout=20.0) as client:
                    r = client.post(url, json=payload)
            except Exception as exc:
                if attempt < retries - 1:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                raise RuntimeError(f"Gemini embedContent network error: {exc}")

            if r.status_code == 200:
                values = r.json().get("embedding", {}).get("values", [])
                if len(values) != self.dimension:
                    raise ValueError(f"Expected dim {self.dimension}, got {len(values)}")
                return values

            # Model 404 -> retry with fallback model
            if r.status_code == 404 and model == DEFAULT_GEMINI_EMBED_MODEL:
                logger.warning(f"[Nexus AI] Embedding model {model} returned 404. Trying {FALLBACK_GEMINI_EMBED_MODEL}")
                return self._call_single(text, FALLBACK_GEMINI_EMBED_MODEL)

            # Rate limit or server error -> backoff
            if r.status_code in (429, 503) and attempt < retries - 1:
                time.sleep(1.0 * (2 ** attempt))
                continue

            err_msg = r.json().get("error", {}).get("message", r.text[:200])
            raise RuntimeError(f"Gemini embedContent HTTP {r.status_code}: {err_msg}")

        raise RuntimeError(f"Gemini embedContent failed after {retries} retries.")

    def _call_batch(self, texts: List[str], model: str) -> List[List[float]]:
        """Make a batchEmbedContents REST call with retry."""
        if not texts:
            return []

        import httpx
        url = f"{GEMINI_EMBEDDING_API_BASE}/{model}:batchEmbedContents?key={self.api_key}"
        payload = {
            "requests": [
                {
                    "model": f"models/{model}",
                    "content": {"parts": [{"text": t[:10000]}]},
                    "outputDimensionality": self.dimension,
                }
                for t in texts
            ]
        }

        retries = 3
        for attempt in range(retries):
            try:
                with httpx.Client(timeout=30.0) as client:
                    r = client.post(url, json=payload)
            except Exception as exc:
                if attempt < retries - 1:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                raise RuntimeError(f"Gemini batchEmbedContents network error: {exc}")

            if r.status_code == 200:
                items = r.json().get("embeddings", [])
                vectors = []
                for item in items:
                    vals = item.get("values", [])
                    if len(vals) != self.dimension:
                        raise ValueError(f"Expected dim {self.dimension}, got {len(vals)}")
                    vectors.append(vals)
                return vectors

            if r.status_code == 404 and model == DEFAULT_GEMINI_EMBED_MODEL:
                logger.warning(f"[Nexus AI] Batch embed model {model} returned 404. Trying {FALLBACK_GEMINI_EMBED_MODEL}")
                return self._call_batch(texts, FALLBACK_GEMINI_EMBED_MODEL)

            if r.status_code in (429, 503) and attempt < retries - 1:
                time.sleep(1.0 * (2 ** attempt))
                continue

            err_msg = r.json().get("error", {}).get("message", r.text[:200])
            raise RuntimeError(f"Gemini batchEmbedContents HTTP {r.status_code}: {err_msg}")

        raise RuntimeError(f"Gemini batchEmbedContents failed after {retries} retries.")

    def embed_query(self, text: str) -> List[float]:
        if self._fallback:
            return self._fallback.embed_query(text)
        return self._call_single(text, self.model_name)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if self._fallback:
            return self._fallback.embed_documents(texts)
        if not texts:
            return []

        all_vectors: List[List[float]] = []
        for i in range(0, len(texts), BATCH_SIZE):
            batch = texts[i : i + BATCH_SIZE]
            vecs = self._call_batch(batch, self.model_name)
            all_vectors.extend(vecs)

        return all_vectors


def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    """Computes cosine similarity between two vectors."""
    if len(v1) != len(v2) or not v1:
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    norm1 = math.sqrt(sum(a * a for a in v1))
    norm2 = math.sqrt(sum(b * b for b in v2))
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return max(-1.0, min(1.0, dot / (norm1 * norm2)))


def get_embedding_provider(name: Optional[str] = None) -> EmbeddingProvider:
    """
    Factory resolving configured Embedding Provider.
    If name is None, reads settings.EMBEDDING_PROVIDER (defaults to 'gemini').
    Falls back to DeterministicMockEmbeddingProvider when no Gemini key is set.
    Under pytest, uses DeterministicMockEmbeddingProvider to guarantee fast, deterministic tests.
    """
    import os
    if os.getenv("PYTEST_CURRENT_TEST"):
        return DeterministicMockEmbeddingProvider(dimension=EMBEDDING_DIM)

    provider_type = (name or getattr(settings, "EMBEDDING_PROVIDER", "gemini")).lower()
    is_prod_strict = settings.is_production and not settings.ALLOW_MOCK_IN_PRODUCTION
    if provider_type == "gemini":
        has_key = bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip())
        if has_key:
            return GeminiEmbeddingProvider(api_key=settings.GEMINI_API_KEY)
        if is_prod_strict:
            raise RuntimeError(
                "[Nexus AI Security] GEMINI_API_KEY is required for embeddings in production; "
                "mock embeddings cannot be mixed with production pgvector data."
            )
    if is_prod_strict:
        raise RuntimeError(
            f"[Nexus AI Security] Embedding provider '{provider_type}' is invalid or mock is disabled in production."
        )
    return DeterministicMockEmbeddingProvider(dimension=EMBEDDING_DIM)
