# knowledge_manager.py — Manages document knowledge retrieval via ChromaDB
from sentence_transformers import SentenceTransformer
import logging
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)


class KnowledgeManager:
    def __init__(self):
        self.model = SentenceTransformer('all-MiniLM-L6-v2')

    def get_embedding(self, text: str) -> List[float]:
        if not text:
            return []
        return self.model.encode([text])[0].tolist()

    def global_search_chunks(self, question: str, db, org_id: str = "default", limit: int = 15, category_filter: Optional[str] = None) -> List[Dict]:
        """
        Search for relevant chunks using ChromaDB vector store.
        Filters by org_id for multi-tenant isolation.
        Falls back to brute-force MySQL search if ChromaDB is unavailable.
        """
        try:
            from vector_store import search_chunks
            results = search_chunks(
                query=question,
                org_id=org_id,
                limit=limit,
                category_filter=category_filter,
            )
            if results:
                return results
        except Exception as e:
            logger.warning(f"ChromaDB search failed, falling back to MySQL: {e}")

        # ── Fallback: brute-force search from MySQL (legacy) ──
        return self._mysql_fallback_search(question, db, org_id, limit)

    def _mysql_fallback_search(self, question: str, db, org_id: str, limit: int) -> List[Dict]:
        """Legacy brute-force search — loads all embeddings from MySQL."""
        import json
        import numpy as np
        from sklearn.metrics.pairwise import cosine_similarity as cos_sim
        import models

        q_emb = self.get_embedding(question)

        query = db.query(models.KnowledgeChunk).join(models.File).filter(
            models.File.status == "completed"
        )
        # Filter by org_id if the column exists
        if hasattr(models.File, 'org_id') and org_id:
            query = query.filter(models.File.org_id == org_id)

        all_db_chunks = query.all()

        results = []
        for chunk in all_db_chunks:
            if not chunk.embedding:
                continue
            try:
                chunk_emb = json.loads(chunk.embedding)
                sim = float(cos_sim(np.array([q_emb]), np.array([chunk_emb]))[0][0])
                results.append({
                    "file_id": chunk.file_id,
                    "file_name": chunk.file.file_name,
                    "category": getattr(chunk.file, 'category', 'Document'),
                    "content": chunk.content,
                    "page": chunk.page_number or "N/A",
                    "heading": chunk.heading or "General",
                    "similarity": float(sim)
                })
            except Exception:
                continue

        sorted_results = sorted(results, key=lambda x: x["similarity"], reverse=True)
        sorted_results = [r for r in sorted_results if r['heading'].lower() not in ['bibliography', 'references']]
        return sorted_results[:limit]

    def build_chunk_context(self, chunks: List[Dict]) -> str:
        """Build structured context string with source tags for the LLM."""
        context_parts = []
        for c in chunks:
            label = "SLIDE" if str(c.get('file_name', '')).lower().endswith('.pptx') else "PAGE"
            tag = f"[[ SOURCE: {c['file_name']} | {label}: {c['page']} | SECTION: {c['heading']} ]]"
            context_parts.append(f"{tag}\nCONTENT: {c['content']}")
        return "\n\n---\n\n".join(context_parts)


knowledge_manager = KnowledgeManager()
