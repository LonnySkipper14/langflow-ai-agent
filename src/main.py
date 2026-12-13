"""
Main pipeline — AI Travel Recommendation & Dynamic Itinerary Planner.

Entry point untuk menjalankan seluruh pipeline pemrosesan data:

  Phase 1 — Ingestion & Exploration
  Phase 2 — Cleaning, Normalization, Deduplication
           → Tourism Master Dataset v1
  Phase 3 — Database import (opsional, butuh PostgreSQL)
  Phase 4 — Embedding & Vector Store upsert (opsional)

Usage:
  # Jalankan Phase 1 & 2 saja (default)
  python src/main.py

  # Jalankan semua phase termasuk database dan embedding
  python src/main.py --all

  # Jalankan phase tertentu
  python src/main.py --phase 1 2 3
"""

import argparse
import logging
import os
import sys
from pathlib import Path

# Pastikan root proyek ada di sys.path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.ingestion.huggingface_loader import run as run_ingestion
from src.preprocessing.cleaning import clean
from src.preprocessing.deduplication import deduplicate
from src.preprocessing.master_builder import build_master_dataset, save_master_csv
from src.preprocessing.normalization import normalize
from src.validation.data_validation import (
    generate_quality_report,
    save_quality_report,
    validate,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def phase_1_ingestion():
    """Phase 1: Ambil dataset dari Hugging Face dan buat laporan eksplorasi."""
    logger.info("=" * 60)
    logger.info("PHASE 1 — INGESTION & EXPLORATION")
    logger.info("=" * 60)
    df_raw = run_ingestion()
    logger.info("Phase 1 selesai. Total baris: %d", len(df_raw))
    return df_raw


def phase_2_processing(df_raw):
    """Phase 2: Cleaning, normalisasi, deduplication, build Tourism Master Dataset v1."""
    logger.info("=" * 60)
    logger.info("PHASE 2 — DATA PROCESSING")
    logger.info("=" * 60)

    # Cleaning
    df = clean(df_raw)

    # Normalisasi
    df = normalize(df)

    # Deduplication
    df = deduplicate(df)

    # Validasi
    df = validate(df)

    # Laporan kualitas
    report = generate_quality_report(df_raw, df)
    save_quality_report(report)

    # Bangun Tourism Master Dataset v1
    master = build_master_dataset(df)
    output_path = save_master_csv(master)

    logger.info("Phase 2 selesai. Tourism Master Dataset disimpan ke: %s", output_path)
    return df, master


def phase_3_database(master):
    """Phase 3: Import ke PostgreSQL (membutuhkan DATABASE_URL di environment)."""
    logger.info("=" * 60)
    logger.info("PHASE 3 — DATABASE IMPORT")
    logger.info("=" * 60)

    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        logger.warning(
            "DATABASE_URL tidak di-set. Phase 3 dilewati. "
            "Set DATABASE_URL di file .env untuk mengaktifkan import database."
        )
        return

    from src.database.connection import check_connection, create_db_engine, get_session, init_db
    from src.database.models import Destination, DestinationCategory, DestinationDataSource

    engine = create_db_engine(db_url)
    if not check_connection(engine):
        logger.error("Koneksi database gagal. Phase 3 dilewati.")
        return

    init_db(engine)

    imported = 0
    skipped = 0
    with get_session(engine) as session:
        for _, row in master.iterrows():
            dest_id = row.get("destination_id")
            if dest_id is None:
                skipped += 1
                continue

            # Upsert destination
            existing = session.get(Destination, int(dest_id))
            if existing:
                existing.destination_name = row.get("destination_name")
                existing.province         = row.get("province")
                existing.description      = row.get("description")
                existing.best_time        = row.get("best_time")
                existing.ticket_range     = row.get("ticket_range")
                existing.ticket_price_min = row.get("ticket_price_min") if row.get("ticket_price_min") is not None else None
                existing.ticket_price_max = row.get("ticket_price_max") if row.get("ticket_price_max") is not None else None
                existing.popularity       = row.get("popularity")
                existing.data_source      = row.get("data_source")
            else:
                dest = Destination(
                    destination_id  = int(dest_id),
                    destination_name= row.get("destination_name"),
                    province        = row.get("province"),
                    description     = row.get("description"),
                    best_time       = row.get("best_time"),
                    ticket_range    = row.get("ticket_range"),
                    ticket_price_min= row.get("ticket_price_min"),
                    ticket_price_max= row.get("ticket_price_max"),
                    popularity      = row.get("popularity"),
                    data_source     = row.get("data_source"),
                )
                session.add(dest)

                # Tambahkan kategori utama
                cat = row.get("category")
                if cat:
                    session.add(DestinationCategory(
                        destination_id=int(dest_id),
                        category=cat,
                        is_primary=True,
                    ))

                # Tambahkan data source
                session.add(DestinationDataSource(
                    destination_id=int(dest_id),
                    source_name=row.get("data_source", ""),
                ))

            imported += 1

    logger.info("Phase 3 selesai. Import: %d destinasi, dilewati: %d.", imported, skipped)


def phase_4_embedding(master):
    """Phase 4: Buat embedding dan upsert ke vector store."""
    logger.info("=" * 60)
    logger.info("PHASE 4 — EMBEDDING & VECTOR STORE")
    logger.info("=" * 60)

    from src.retrieval.embedding import generate_embeddings, prepare_documents, save_documents_csv
    from src.retrieval.vector_store import upsert_to_vector_store

    documents = prepare_documents(master)
    save_documents_csv(documents)

    # Hanya lanjutkan ke embedding jika diminta eksplisit (proses berat)
    skip_embedding = os.environ.get("SKIP_EMBEDDING", "true").lower() == "true"
    if skip_embedding:
        logger.info(
            "SKIP_EMBEDDING=true — generasi embedding dilewati. "
            "Set SKIP_EMBEDDING=false di .env untuk mengaktifkan."
        )
        return

    documents = generate_embeddings(documents)
    upsert_to_vector_store(documents)
    logger.info("Phase 4 selesai. %d dokumen berhasil di-upsert ke vector store.", len(documents))


def main():
    parser = argparse.ArgumentParser(description="Tourism Data Pipeline")
    parser.add_argument(
        "--phase", nargs="+", type=int,
        choices=[1, 2, 3, 4],
        help="Jalankan phase tertentu (1=ingestion, 2=processing, 3=database, 4=embedding)",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="Jalankan semua phase",
    )
    args = parser.parse_args()

    phases = set(args.phase) if args.phase else ({1, 2, 3, 4} if args.all else {1, 2})

    df_raw = None
    df_processed = None
    master = None

    if 1 in phases:
        df_raw = phase_1_ingestion()

    if 2 in phases:
        if df_raw is None:
            # Load dari CSV jika Phase 1 dilewati
            raw_csv = ROOT / "data" / "raw" / "raw_indonesian_tourism.csv"
            if not raw_csv.exists():
                logger.error("Data mentah tidak ditemukan. Jalankan Phase 1 terlebih dahulu.")
                sys.exit(1)
            import pandas as pd
            df_raw = pd.read_csv(raw_csv)
            logger.info("Data mentah dimuat dari: %s", raw_csv)
        df_processed, master = phase_2_processing(df_raw)

    if 3 in phases:
        if master is None:
            processed_csv = ROOT / "data" / "processed" / "tourism_master_v1.csv"
            if not processed_csv.exists():
                logger.error("Tourism Master Dataset tidak ditemukan. Jalankan Phase 2 terlebih dahulu.")
                sys.exit(1)
            import pandas as pd
            master = pd.read_csv(processed_csv)
        phase_3_database(master)

    if 4 in phases:
        if master is None:
            processed_csv = ROOT / "data" / "processed" / "tourism_master_v1.csv"
            if not processed_csv.exists():
                logger.error("Tourism Master Dataset tidak ditemukan. Jalankan Phase 2 terlebih dahulu.")
                sys.exit(1)
            import pandas as pd
            master = pd.read_csv(processed_csv)
        phase_4_embedding(master)

    logger.info("Pipeline selesai.")


if __name__ == "__main__":
    main()
