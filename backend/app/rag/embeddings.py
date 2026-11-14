import math
import hashlib
from typing import List, Protocol

class EmbeddingProvider(Protocol):
    def embed_query(self, text: str) -> List[float]:
        ...

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        ...

class DeterministicMockEmbeddingProvider:
    """
    Zero-external-API deterministic embedding generator.
    Generates consistent normalized vectors (dim=384) based on token hashing.
    Enables cosine similarity and hybrid vector retrieval to work offline and in CI.
    """

    def __init__(self, dimension: int = 384):
        self.dimension = dimension

    def _generate_vector(self, text: str) -> List[float]:
        tokens = text.lower().split()
        vector = [0.0] * self.dimension

        if not tokens:
            return vector

        for token in tokens:
            # Deterministic bucket hash
            h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
            idx = h % self.dimension
            val = (h >> 16) % 100 / 100.0
            vector[idx] += val

        # Normalize to unit length (L2 norm)
        norm = math.sqrt(sum(x * x for x in vector))
        if norm > 0:
            vector = [x / norm for x in vector]

        return vector

    def embed_query(self, text: str) -> List[float]:
        return self._generate_vector(text)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._generate_vector(t) for t in texts]

def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    """Computes cosine similarity between two unit vectors."""
    if len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    return max(-1.0, min(1.0, dot))
