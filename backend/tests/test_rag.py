from backend.app.rag.chunker import TextChunker
from backend.app.rag.embeddings import DeterministicMockEmbeddingProvider, cosine_similarity

def test_text_chunker():
    chunker = TextChunker(chunk_size=100, chunk_overlap=20)
    text = (
        "Nexus AI is a next-generation agentic browser copilot. "
        "It provides permission-controlled automation and persistent RAG memory. "
        "Built on Chrome Manifest V3 and FastAPI, it enforces safe execution."
    )
    chunks = chunker.split_text(text, metadata={"source": "test"})
    
    assert len(chunks) >= 2
    for chunk in chunks:
        assert "chunk_id" in chunk
        assert "content" in chunk
        assert len(chunk["content"]) <= 120
        assert chunk["metadata"]["source"] == "test"

def test_mock_embeddings_similarity():
    embedder = DeterministicMockEmbeddingProvider(dimension=128)
    
    vec1 = embedder.embed_query("Chrome Manifest V3 browser extension")
    vec2 = embedder.embed_query("Chrome Manifest V3 browser extension and background worker")
    vec3 = embedder.embed_query("Baking chocolate chip cookies in oven")
    
    sim_related = cosine_similarity(vec1, vec2)
    sim_unrelated = cosine_similarity(vec1, vec3)
    
    # Related technical terms should have higher cosine similarity than baking
    assert sim_related > sim_unrelated
    assert sim_related > 0.5
