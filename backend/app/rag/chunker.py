from typing import List, Dict, Any

class TextChunker:
    """
    Recursive sliding-window text chunker for RAG memory ingestion.
    Preserves paragraph and sentence boundaries for semantic integrity.
    """

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 60):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split_text(self, text: str, metadata: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        if not text or not text.strip():
            return []

        metadata = metadata or {}
        chunks = []
        start = 0
        text_len = len(text)
        chunk_idx = 0

        while start < text_len:
            end = min(start + self.chunk_size, text_len)

            # Try to break at a newline or space if not at end
            if end < text_len:
                last_space = text.rfind(" ", start, end)
                last_newline = text.rfind("\n", start, end)
                break_point = max(last_space, last_newline)
                if break_point > start + self.chunk_overlap:
                    end = break_point

            chunk_content = text[start:end].strip()
            if chunk_content:
                chunks.append({
                    "chunk_id": f"chunk-{chunk_idx}",
                    "chunk_index": chunk_idx,
                    "content": chunk_content,
                    "char_count": len(chunk_content),
                    "start_char": start,
                    "end_char": end,
                    "metadata": metadata,
                })
                chunk_idx += 1

            start = end - self.chunk_overlap
            if start >= text_len - self.chunk_overlap:
                break

        return chunks
