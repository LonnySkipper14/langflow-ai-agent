"""
Retrieval — Vector Store Integration.

Mendukung Qdrant dan Chroma sebagai backend vector database.
Pemilihan backend dikonfigurasi melalui environment variable VECTOR_STORE.
"""

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

# VECTOR_STORE: 'qdrant' | 'chroma' (default: 'qdrant')
VECTOR_STORE_BACKEND = os.environ.get("VECTOR_STORE", "qdrant").lower()
COLLECTION_NAME = os.environ.get("VECTOR_COLLECTION_NAME", "indonesian_tourism")


# =============================================================================
# Qdrant
# =============================================================================

def get_qdrant_client():
    """
    Buat Qdrant client berdasarkan environment variables.

    Env vars:
    - QDRANT_URL  : URL Qdrant server (default: http://localhost:6333)
    - QDRANT_API_KEY : API key (opsional, untuk Qdrant Cloud)
    """
    try:
        from qdrant_client import QdrantClient
    except ImportError:
        raise ImportError("qdrant-client belum terinstal. Jalankan: pip install qdrant-client")

    url = os.environ.get("QDRANT_URL", "http://localhost:6333")
    api_key = os.environ.get("QDRANT_API_KEY")

    client = QdrantClient(url=url, api_key=api_key)
    logger.info("Qdrant client dibuat: %s", url)
    return client


def qdrant_upsert(documents: list[dict], collection_name: str = COLLECTION_NAME) -> None:
    """
    Upsert dokumen ke koleksi Qdrant.

    Parameters
    ----------
    documents : list[dict]
        Output dari embedding.generate_embeddings() — harus punya field 'embedding'.
    collection_name : str
        Nama koleksi Qdrant.
    """
    from qdrant_client.models import Distance, PointStruct, VectorParams

    client = get_qdrant_client()

    # Buat koleksi jika belum ada
    existing = [c.name for c in client.get_collections().collections]
    if collection_name not in existing:
        vector_size = len(documents[0]["embedding"])
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )
        logger.info("Koleksi Qdrant '%s' dibuat (dim=%d).", collection_name, vector_size)

    points = [
        PointStruct(
            id=int(doc["id"]),
            vector=doc["embedding"],
            payload=doc["metadata"],
        )
        for doc in documents
    ]

    client.upsert(collection_name=collection_name, points=points)
    logger.info("Upsert %d dokumen ke koleksi '%s' berhasil.", len(points), collection_name)


def qdrant_search(
    query_vector: list[float],
    collection_name: str = COLLECTION_NAME,
    top_k: int = 10,
    filters: dict[str, Any] | None = None,
) -> list[dict]:
    """
    Semantic search di Qdrant dengan optional metadata filtering.

    Parameters
    ----------
    query_vector : list[float]
        Vektor query hasil embedding.
    collection_name : str
        Nama koleksi Qdrant.
    top_k : int
        Jumlah hasil yang dikembalikan.
    filters : dict | None
        Dict berisi filter metadata, contoh: {"province": "Jawa Barat", "category": "alam"}.

    Returns
    -------
    list[dict]
        List hasil pencarian dengan field: destination_id, score, metadata.
    """
    from qdrant_client.models import FieldCondition, Filter, MatchValue

    client = get_qdrant_client()

    qdrant_filter = None
    if filters:
        conditions = [
            FieldCondition(key=k, match=MatchValue(value=v))
            for k, v in filters.items()
            if v is not None
        ]
        if conditions:
            qdrant_filter = Filter(must=conditions)

    results = client.search(
        collection_name=collection_name,
        query_vector=query_vector,
        query_filter=qdrant_filter,
        limit=top_k,
        with_payload=True,
    )

    return [
        {
            "destination_id": r.id,
            "score":          r.score,
            "metadata":       r.payload,
        }
        for r in results
    ]


# =============================================================================
# Chroma
# =============================================================================

def get_chroma_client():
    """
    Buat Chroma client berdasarkan environment variables.

    Env vars:
    - CHROMA_HOST : host Chroma server (default: localhost)
    - CHROMA_PORT : port (default: 8000)
    """
    try:
        import chromadb
    except ImportError:
        raise ImportError("chromadb belum terinstal. Jalankan: pip install chromadb")

    host = os.environ.get("CHROMA_HOST", "localhost")
    port = int(os.environ.get("CHROMA_PORT", "8000"))

    client = chromadb.HttpClient(host=host, port=port)
    logger.info("Chroma client dibuat: %s:%d", host, port)
    return client


def chroma_upsert(documents: list[dict], collection_name: str = COLLECTION_NAME) -> None:
    """
    Upsert dokumen ke koleksi Chroma.
    """
    client = get_chroma_client()
    collection = client.get_or_create_collection(name=collection_name)

    ids        = [doc["id"] for doc in documents]
    embeddings = [doc["embedding"] for doc in documents]
    texts      = [doc["text"] for doc in documents]
    metadatas  = [
        {k: (str(v) if v is not None else "") for k, v in doc["metadata"].items()}
        for doc in documents
    ]

    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=texts,
        metadatas=metadatas,
    )
    logger.info("Upsert %d dokumen ke koleksi Chroma '%s' berhasil.", len(documents), collection_name)


def chroma_search(
    query_vector: list[float],
    collection_name: str = COLLECTION_NAME,
    top_k: int = 10,
    filters: dict[str, Any] | None = None,
) -> list[dict]:
    """
    Semantic search di Chroma dengan optional metadata filtering.
    """
    client = get_chroma_client()
    collection = client.get_or_create_collection(name=collection_name)

    where = {k: v for k, v in (filters or {}).items() if v is not None} or None

    results = collection.query(
        query_embeddings=[query_vector],
        n_results=top_k,
        where=where,
        include=["metadatas", "distances", "documents"],
    )

    output = []
    for idx, doc_id in enumerate(results["ids"][0]):
        output.append({
            "destination_id": doc_id,
            "score":          1 - results["distances"][0][idx],  # Chroma pakai distance, bukan similarity
            "metadata":       results["metadatas"][0][idx],
        })
    return output


# =============================================================================
# Unified interface
# =============================================================================

def upsert_to_vector_store(documents: list[dict], backend: str = VECTOR_STORE_BACKEND) -> None:
    """Upsert dokumen ke vector store yang dikonfigurasi."""
    if backend == "qdrant":
        qdrant_upsert(documents)
    elif backend == "chroma":
        chroma_upsert(documents)
    else:
        raise ValueError(f"Vector store backend tidak dikenal: '{backend}'. Pilih 'qdrant' atau 'chroma'.")


def search_vector_store(
    query_vector: list[float],
    top_k: int = 10,
    filters: dict[str, Any] | None = None,
    backend: str = VECTOR_STORE_BACKEND,
) -> list[dict]:
    """Semantic search di vector store yang dikonfigurasi."""
    if backend == "qdrant":
        return qdrant_search(query_vector, top_k=top_k, filters=filters)
    elif backend == "chroma":
        return chroma_search(query_vector, top_k=top_k, filters=filters)
    else:
        raise ValueError(f"Vector store backend tidak dikenal: '{backend}'.")
