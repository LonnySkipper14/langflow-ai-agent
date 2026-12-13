"""
Retrieval — Embedding Module.

Bertanggung jawab untuk:
- Menyiapkan text representation per destinasi untuk embedding
- Menghasilkan vektor embedding menggunakan Sentence Transformers
- Menyiapkan metadata untuk vector database filtering
"""

import logging
from pathlib import Path
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

PROCESSED_DIR = Path(__file__).resolve().parents[2] / "data" / "processed"

# Model multilingual/Indonesia yang direkomendasikan
# Alternatif: 'sentence-transformers/paraphrase-multilingual-mpnet-base-v2'
DEFAULT_EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def build_text_representation(row: dict | pd.Series) -> str:
    """
    Bangun text representation satu destinasi untuk proses embedding.

    Format yang digunakan menggabungkan field semantik utama agar
    model embedding dapat menangkap konteks wisata secara menyeluruh.

    Parameters
    ----------
    row : dict | pd.Series
        Satu baris data dari Tourism Master Dataset.

    Returns
    -------
    str
        Teks siap embedding.
    """
    name        = row.get("destination_name") or ""
    province    = row.get("province") or ""
    category    = row.get("category") or ""
    description = row.get("description") or ""
    best_time   = row.get("best_time") or ""
    popularity  = row.get("popularity") or ""

    parts = [
        f"Destinasi: {name}.",
        f"Provinsi: {province}.",
        f"Kategori: {category}.",
    ]
    if description:
        parts.append(description)
    if best_time:
        parts.append(f"Waktu terbaik berkunjung: {best_time}.")
    if popularity:
        parts.append(f"Popularitas: {popularity}.")

    return " ".join(parts).strip()


def prepare_documents(df: pd.DataFrame) -> list[dict[str, Any]]:
    """
    Siapkan daftar dokumen siap masuk vector database.

    Setiap dokumen terdiri dari:
    - `id`       : destination_id
    - `text`     : text representation untuk embedding
    - `metadata` : dict field yang dapat digunakan untuk filtering

    Parameters
    ----------
    df : pd.DataFrame
        Tourism Master Dataset (sudah diproses).

    Returns
    -------
    list[dict]
        List dokumen {id, text, metadata}.
    """
    documents = []
    for _, row in df.iterrows():
        dest_id = row.get("destination_id")
        if dest_id is None:
            continue

        text_repr = build_text_representation(row)

        metadata = {
            "destination_id":   int(dest_id) if pd.notna(dest_id) else None,
            "destination_name": row.get("destination_name"),
            "province":         row.get("province"),
            "category":         row.get("category"),
            "best_time":        row.get("best_time"),
            "popularity":       row.get("popularity"),
            "ticket_price_min": float(row["ticket_price_min"]) if pd.notna(row.get("ticket_price_min")) else None,
            "ticket_price_max": float(row["ticket_price_max"]) if pd.notna(row.get("ticket_price_max")) else None,
        }

        documents.append({
            "id":       str(dest_id),
            "text":     text_repr,
            "metadata": metadata,
        })

    logger.info("Disiapkan %d dokumen untuk embedding.", len(documents))
    return documents


def generate_embeddings(documents: list[dict], model_name: str = DEFAULT_EMBEDDING_MODEL) -> list[dict]:
    """
    Hasilkan embedding untuk setiap dokumen menggunakan Sentence Transformers.

    Setiap dokumen akan mendapatkan field tambahan 'embedding' berupa list[float].

    Parameters
    ----------
    documents : list[dict]
        Output dari prepare_documents().
    model_name : str
        Nama model Sentence Transformers.

    Returns
    -------
    list[dict]
        Dokumen yang sama dengan tambahan field 'embedding'.
    """
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        raise ImportError(
            "sentence-transformers belum terinstal. "
            "Jalankan: pip install sentence-transformers"
        )

    logger.info("Memuat model embedding: %s ...", model_name)
    model = SentenceTransformer(model_name)

    texts = [doc["text"] for doc in documents]
    logger.info("Menghasilkan embedding untuk %d dokumen ...", len(texts))

    embeddings = model.encode(
        texts,
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
    )

    for doc, emb in zip(documents, embeddings):
        doc["embedding"] = emb.tolist()

    logger.info("Embedding selesai. Dimensi vektor: %d", len(embeddings[0]))
    return documents


def save_documents_csv(documents: list[dict], output_dir: Path = PROCESSED_DIR) -> Path:
    """
    Simpan text representation dan metadata (tanpa embedding) ke CSV
    untuk inspeksi dan debugging.

    Returns
    -------
    Path
        Path file CSV.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "documents_for_embedding.csv"

    rows = [
        {
            "id":       doc["id"],
            "text":     doc["text"],
            **{f"meta_{k}": v for k, v in doc["metadata"].items()},
        }
        for doc in documents
    ]
    pd.DataFrame(rows).to_csv(output_path, index=False, encoding="utf-8-sig")
    logger.info("Dokumen disimpan ke: %s", output_path)
    return output_path
