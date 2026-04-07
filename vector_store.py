# vector_store.py — ChromaDB vector store for scalable similarity search
import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
import logging
import os
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

# ── Singleton ChromaDB client ──
_chroma_client = None
_collection = None

CHROMA_DIR = os.path.join(os.path.dirname(__file__), "chroma_db")
COLLECTION_NAME = "knowledge_chunks"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"


def get_chroma_client():
    """Get or create a persistent ChromaDB client."""
    global _chroma_client
    if _chroma_client is None:
        os.makedirs(CHROMA_DIR, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)
        logger.info(f"ChromaDB initialized at {CHROMA_DIR}")
    return _chroma_client


def get_collection():
    """Get or create the knowledge_chunks collection with sentence-transformer embeddings."""
    global _collection
    if _collection is None:
        client = get_chroma_client()
        embedding_fn = SentenceTransformerEmbeddingFunction(
            model_name=EMBEDDING_MODEL
        )
        _collection = client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=embedding_fn,
            metadata={"hnsw:space": "cosine"}
        )
        logger.info(f"ChromaDB collection '{COLLECTION_NAME}' ready (count: {_collection.count()})")
    return _collection


def add_chunks(
    chunks: List[Dict],
    file_id: str,
    file_name: str,
    category: str,
    org_id: str
):
    """
    Add document chunks to ChromaDB.
    
    Each chunk dict must have: content, page_number, heading, chunk_index
    """
    collection = get_collection()
    
    ids = []
    documents = []
    metadatas = []
    
    for chunk in chunks:
        chunk_id = f"{file_id}__{chunk['chunk_index']}"
        ids.append(chunk_id)
        
        # Enrich the document text with metadata for better embedding
        enriched = f"Category: {category}\nSection: {chunk['heading']}\nContent: {chunk['content']}"
        documents.append(enriched)
        
        metadatas.append({
            "file_id": file_id,
            "file_name": file_name,
            "category": category or "Document",
            "org_id": org_id or "default",
            "page_number": chunk.get("page_number") or 0,
            "heading": chunk.get("heading") or "General",
            "chunk_index": chunk["chunk_index"],
        })
    
    if not ids:
        return
    
    # ChromaDB handles batching internally, but we batch at 500 to be safe
    batch_size = 500
    for i in range(0, len(ids), batch_size):
        batch_ids = ids[i:i + batch_size]
        batch_docs = documents[i:i + batch_size]
        batch_meta = metadatas[i:i + batch_size]
        collection.upsert(
            ids=batch_ids,
            documents=batch_docs,
            metadatas=batch_meta,
        )
    
    logger.info(f"Added {len(ids)} chunks to ChromaDB for file {file_name} (org: {org_id})")


def search_chunks(
    query: str,
    org_id: str,
    limit: int = 15,
    category_filter: Optional[str] = None
) -> List[Dict]:
    """
    Search for relevant chunks using ChromaDB similarity search.
    
    Filters by org_id for multi-tenant isolation.
    Optionally filters by document category.
    
    Returns list of dicts with: file_id, file_name, category, content, 
                                page, heading, similarity
    """
    collection = get_collection()
    
    if collection.count() == 0:
        return []
    
    # Build where filter for org_id isolation
    where_filter = {"org_id": org_id or "default"}
    if category_filter:
        where_filter = {
            "$and": [
                {"org_id": org_id or "default"},
                {"category": category_filter}
            ]
        }
    
    try:
        results = collection.query(
            query_texts=[query],
            n_results=min(limit, collection.count()),
            where=where_filter,
            include=["documents", "metadatas", "distances"]
        )
    except Exception as e:
        logger.error(f"ChromaDB search error: {e}")
        return []
    
    if not results or not results["ids"] or not results["ids"][0]:
        return []
    
    chunks = []
    for i, chunk_id in enumerate(results["ids"][0]):
        meta = results["metadatas"][0][i]
        distance = results["distances"][0][i]
        # ChromaDB cosine distance: 0 = identical, 2 = opposite
        # Convert to similarity: 1 - (distance / 2)
        similarity = 1.0 - (distance / 2.0)
        
        # Filter out low-relevance chunks and bibliography/references
        heading = (meta.get("heading") or "General").lower()
        if heading in ["bibliography", "references"]:
            continue
        if similarity < 0.15:
            continue
        
        chunks.append({
            "file_id": meta.get("file_id", ""),
            "file_name": meta.get("file_name", "Unknown"),
            "category": meta.get("category", "Document"),
            "content": results["documents"][0][i].split("\nContent: ", 1)[-1] if results["documents"][0][i] else "",
            "page": meta.get("page_number", "N/A"),
            "heading": meta.get("heading", "General"),
            "similarity": round(similarity, 4),
        })
    
    # Sort by similarity descending
    chunks.sort(key=lambda x: x["similarity"], reverse=True)
    return chunks[:limit]


def delete_by_file_id(file_id: str):
    """Delete all chunks for a specific file from ChromaDB."""
    collection = get_collection()
    try:
        # Get all chunk IDs for this file
        results = collection.get(
            where={"file_id": file_id},
            include=[]
        )
        if results and results["ids"]:
            collection.delete(ids=results["ids"])
            logger.info(f"Deleted {len(results['ids'])} chunks from ChromaDB for file {file_id}")
    except Exception as e:
        logger.error(f"ChromaDB delete error for file {file_id}: {e}")


def delete_by_org_id(org_id: str):
    """Delete all chunks for an organization from ChromaDB."""
    collection = get_collection()
    try:
        results = collection.get(
            where={"org_id": org_id},
            include=[]
        )
        if results and results["ids"]:
            collection.delete(ids=results["ids"])
            logger.info(f"Deleted {len(results['ids'])} chunks from ChromaDB for org {org_id}")
    except Exception as e:
        logger.error(f"ChromaDB delete error for org {org_id}: {e}")


def get_collection_stats() -> Dict:
    """Get ChromaDB collection statistics."""
    collection = get_collection()
    return {
        "total_chunks": collection.count(),
        "collection_name": COLLECTION_NAME,
        "embedding_model": EMBEDDING_MODEL,
        "persist_directory": CHROMA_DIR,
    }
