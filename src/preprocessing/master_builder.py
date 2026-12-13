"""
Tourism Master Dataset Builder.

Bertanggung jawab untuk:
- Memetakan DataFrame yang sudah diproses ke struktur Tourism Master Dataset v1
- Menambahkan field yang belum tersedia sebagai NULL
- Menyimpan ke data/processed/tourism_master_v1.csv
"""

import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

PROCESSED_DIR = Path(__file__).resolve().parents[2] / "data" / "processed"
MASTER_CSV_FILENAME = "tourism_master_v1.csv"

# Kolom Tourism Master Dataset v1 (sesuai spec)
MASTER_COLUMNS = [
    "destination_id",
    "destination_name",
    "province",
    "category",
    "description",
    "best_time",
    "ticket_range",
    "ticket_price_min",
    "ticket_price_max",
    "popularity",
    "latitude",
    "longitude",
    "opening_hours",
    "visit_duration",
    "rating",
    "data_source",
    "last_updated",
]

DATA_SOURCE = "HuggingFace:LorthGyu/indonesian-tourism"


def build_master_dataset(df: pd.DataFrame) -> pd.DataFrame:
    """
    Transformasikan DataFrame yang sudah diproses ke Tourism Master Dataset v1.

    Mapping:
    - id               → destination_id
    - destination      → destination_name
    - province         → province (sudah dinormalisasi)
    - category         → category (sudah dinormalisasi dari 'type')
    - description      → description
    - best_time        → best_time
    - ticket_range     → ticket_range
    - ticket_price_min → ticket_price_min
    - ticket_price_max → ticket_price_max
    - popularity       → popularity (sudah dinormalisasi)
    - (tidak tersedia) → latitude, longitude, opening_hours, visit_duration, rating = NULL

    Returns
    -------
    pd.DataFrame
        Tourism Master Dataset dengan kolom sesuai MASTER_COLUMNS.
    """
    master = pd.DataFrame()

    # destination_id — gunakan nilai asli 'id', bukan index baris
    id_col = "id" if "id" in df.columns else None
    master["destination_id"] = df[id_col] if id_col else pd.Series(dtype="Int64")

    # destination_name
    master["destination_name"] = df["destination"] if "destination" in df.columns else None

    # province
    master["province"] = df["province"] if "province" in df.columns else None

    # category — gunakan kolom 'category' hasil normalisasi, fallback ke 'type'
    if "category" in df.columns:
        master["category"] = df["category"]
    elif "type" in df.columns:
        master["category"] = df["type"]
    else:
        master["category"] = None

    # description
    master["description"] = df["description"] if "description" in df.columns else None

    # best_time
    master["best_time"] = df["best_time"] if "best_time" in df.columns else None

    # ticket_range (nilai asli)
    # Gunakan _original_ticket_range jika tersedia (sebelum cleaning), fallback ke ticket_range
    if "_original_ticket_range" in df.columns:
        master["ticket_range"] = df["_original_ticket_range"]
    elif "ticket_range" in df.columns:
        master["ticket_range"] = df["ticket_range"]
    else:
        master["ticket_range"] = None

    # ticket_price_min / max (hasil parsing)
    master["ticket_price_min"] = df["ticket_price_min"] if "ticket_price_min" in df.columns else None
    master["ticket_price_max"] = df["ticket_price_max"] if "ticket_price_max" in df.columns else None

    # popularity
    master["popularity"] = df["popularity"] if "popularity" in df.columns else None

    # Field yang belum tersedia — NULL (tidak diisi asumsi)
    master["latitude"] = None
    master["longitude"] = None
    master["opening_hours"] = None
    master["visit_duration"] = None
    master["rating"] = None

    # Metadata
    master["data_source"] = DATA_SOURCE
    master["last_updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Pastikan urutan kolom sesuai spec
    for col in MASTER_COLUMNS:
        if col not in master.columns:
            master[col] = None

    master = master[MASTER_COLUMNS]

    logger.info(
        "Tourism Master Dataset v1 dibangun: %d baris, %d kolom.",
        len(master),
        len(master.columns),
    )
    return master


def save_master_csv(master: pd.DataFrame, output_dir: Path = PROCESSED_DIR, filename: str = MASTER_CSV_FILENAME) -> Path:
    """
    Simpan Tourism Master Dataset ke data/processed/tourism_master_v1.csv.

    Returns
    -------
    Path
        Path file yang disimpan.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / filename
    master.to_csv(output_path, index=False, encoding="utf-8-sig")
    logger.info("Tourism Master Dataset v1 disimpan ke: %s (%d baris)", output_path, len(master))
    return output_path
