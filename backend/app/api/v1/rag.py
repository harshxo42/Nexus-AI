from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Dict, Any
from backend.app.rag.chunker import TextChunker
from backend.app.rag.embeddings import DeterministicMockEmbeddingProvider, cosine_similarity

router = APIRouter()
chunker = TextChunker(chunk_size=400, chunk_overlap=50)
embedding_provider = DeterministicMockEmbeddingProvider()

# In-memory document store for fast local access
MEMORY_CHUNKS: List[Dict[str, Any]] = []

class IndexPageRequest(BaseModel):
    title: str
    url: str
    domain: str
    cleanedText: str

class SearchMemoryRequest(BaseModel):
    query: str
    limit: int = 5

@router.post("/index")
def index_webpage(req: IndexPageRequest):
    chunks = chunker.split_text(req.cleanedText, metadata={"title": req.title, "url": req.url, "domain": req.domain})
    texts = [c["content"] for c in chunks]
    vectors = embedding_provider.embed_documents(texts)

    indexed_count = 0
    for chunk, vec in zip(chunks, vectors):
        chunk["vector"] = vec
        MEMORY_CHUNKS.append(chunk)
        indexed_count += 1

    return {
        "success": True,
        "title": req.title,
        "chunks_indexed": indexed_count,
        "total_memory_chunks": len(MEMORY_CHUNKS),
        "embedding_provider": "deterministic_mock",
        "notice": "[LOCAL DEVELOPMENT MOCK] Indexed using deterministic token-hash vectors for structural pipeline verification.",
    }

@router.post("/search")
def search_memory(req: SearchMemoryRequest):
    if not MEMORY_CHUNKS:
        return {"query": req.query, "results": [], "embedding_provider": "deterministic_mock"}

    query_vec = embedding_provider.embed_query(req.query)
    scored_results = []

    for chunk in MEMORY_CHUNKS:
        sim = cosine_similarity(query_vec, chunk["vector"])
        scored_results.append({
            "chunk_id": chunk["chunk_id"],
            "content": chunk["content"],
            "similarity": round(sim, 4),
            "metadata": chunk["metadata"],
        })

    scored_results.sort(key=lambda x: x["similarity"], reverse=True)
    return {
        "query": req.query,
        "results": scored_results[: req.limit],
        "embedding_provider": "deterministic_mock",
        "notice": "[LOCAL DEVELOPMENT MOCK] Ranked by mock hash cosine similarity. Semantic ranking requires configured embedding model.",
    }
