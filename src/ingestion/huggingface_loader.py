"""
Ingestion module — HuggingFace dataset loader.

Bertanggung jawab untuk:
- Mengambil dataset dari Hugging Face
- Menyimpan data mentah ke data/raw/
- Menghasilkan laporan eksplorasi awal ke data/reports/
"""

import logging
import os
from pathlib import Path

import pandas as pd
from datasets import load_dataset

logger = logging.getLogger(__name__)

# Direktori default relatif terhadap root proyek
RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"
REPORTS_DIR = Path(__file__).resolve().parents[2] / "data" / "reports"

DATASET_ID = "LorthGyu/indonesian-tourism"
DATASET_SPLIT = "train"
RAW_CSV_FILENAME = "raw_indonesian_tourism.csv"


def load_raw_dataset(dataset_id: str = DATASET_ID, split: str = DATASET_SPLIT) -> pd.DataFrame:
    """
    Ambil dataset dari Hugging Face dan kembalikan sebagai DataFrame.

    Parameters
    ----------
    dataset_id : str
        ID dataset di Hugging Face Hub.
    split : str
        Nama split yang akan diambil (default: 'train').

    Returns
    -------
    pd.DataFrame
    """
    logger.info("Mengambil dataset '%s' (split: %s) dari Hugging Face ...", dataset_id, split)
    dataset = load_dataset(dataset_id)

    available_splits = list(dataset.keys())
    logger.info("Splits tersedia: %s", available_splits)

    if split not in available_splits:
        raise ValueError(
            f"Split '{split}' tidak ditemukan. Split yang tersedia: {available_splits}"
        )

    df = dataset[split].to_pandas()
    logger.info("Dataset berhasil dimuat: %d baris, %d kolom", len(df), len(df.columns))
    return df


def save_raw_csv(df: pd.DataFrame, output_dir: Path = RAW_DIR, filename: str = RAW_CSV_FILENAME) -> Path:
    """
    Simpan DataFrame ke CSV di folder data/raw/.

    Returns
    -------
    Path
        Path lengkap file yang disimpan.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / filename
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    logger.info("Data mentah disimpan ke: %s", output_path)
    return output_path


def explore_dataset(df: pd.DataFrame) -> dict:
    """
    Lakukan eksplorasi awal dataset dan kembalikan ringkasan sebagai dict.

    Returns
    -------
    dict
        Berisi: splits, shape, columns, dtypes, missing_values, unique_counts,
        sample_rows, value_distributions.
    """
    logger.info("Memulai eksplorasi dataset ...")

    # --- Kolom & tipe data ---
    columns_info = {col: str(dtype) for col, dtype in df.dtypes.items()}

    # --- Missing values ---
    missing = df.isnull().sum().to_dict()
    missing_pct = (df.isnull().mean() * 100).round(2).to_dict()

    # --- Unique counts ---
    unique_counts = {col: int(df[col].nunique()) for col in df.columns}

    # --- Duplikasi ---
    total_rows = len(df)
    duplicate_rows = int(df.duplicated().sum())

    dest_col = "destination" if "destination" in df.columns else None
    duplicate_destinations = int(df[dest_col].duplicated().sum()) if dest_col else None

    # --- Distribusi kolom kategoris ---
    distributions: dict = {}
    for col in ["province", "type", "popularity"]:
        if col in df.columns:
            distributions[col] = df[col].value_counts().to_dict()

    # --- Sample ticket_range ---
    ticket_samples: list = []
    if "ticket_range" in df.columns:
        ticket_samples = df["ticket_range"].dropna().unique().tolist()[:20]

    summary = {
        "total_rows": total_rows,
        "total_columns": len(df.columns),
        "columns": columns_info,
        "missing_values": missing,
        "missing_values_pct": missing_pct,
        "unique_counts": unique_counts,
        "duplicate_rows": duplicate_rows,
        "duplicate_destinations": duplicate_destinations,
        "distributions": distributions,
        "ticket_range_samples": ticket_samples,
    }

    logger.info("Eksplorasi selesai.")
    return summary


def save_exploration_report(summary: dict, output_dir: Path = REPORTS_DIR) -> Path:
    """
    Simpan laporan eksplorasi sebagai teks ke data/reports/.

    Returns
    -------
    Path
        Path file laporan.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "exploration_report.txt"

    lines = [
        "=" * 60,
        "LAPORAN EKSPLORASI DATASET — Indonesian Tourism",
        "=" * 60,
        "",
        f"Total baris    : {summary['total_rows']}",
        f"Total kolom    : {summary['total_columns']}",
        f"Baris duplikat : {summary['duplicate_rows']}",
        f"Destinasi duplikat (berdasarkan nama): {summary['duplicate_destinations']}",
        "",
        "--- KOLOM & TIPE DATA ---",
    ]
    for col, dtype in summary["columns"].items():
        lines.append(f"  {col:<25} {dtype}")

    lines += ["", "--- MISSING VALUES ---"]
    for col, count in summary["missing_values"].items():
        pct = summary["missing_values_pct"][col]
        lines.append(f"  {col:<25} {count} ({pct}%)")

    lines += ["", "--- UNIQUE VALUES PER KOLOM ---"]
    for col, count in summary["unique_counts"].items():
        lines.append(f"  {col:<25} {count}")

    for dist_name, dist_values in summary["distributions"].items():
        lines += ["", f"--- DISTRIBUSI: {dist_name.upper()} ---"]
        for val, cnt in sorted(dist_values.items(), key=lambda x: -x[1]):
            lines.append(f"  {str(val):<40} {cnt}")

    lines += ["", "--- SAMPLE TICKET_RANGE (20 pertama, unik) ---"]
    for sample in summary["ticket_range_samples"]:
        lines.append(f"  {sample}")

    lines += ["", "=" * 60]

    report_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Laporan eksplorasi disimpan ke: %s", report_path)
    return report_path


def run(dataset_id: str = DATASET_ID, split: str = DATASET_SPLIT) -> pd.DataFrame:
    """
    Jalankan pipeline ingestion lengkap:
    1. Muat dataset dari Hugging Face.
    2. Simpan CSV mentah ke data/raw/.
    3. Eksplorasi dataset.
    4. Simpan laporan eksplorasi ke data/reports/.

    Returns
    -------
    pd.DataFrame
        Data mentah.
    """
    df = load_raw_dataset(dataset_id, split)
    save_raw_csv(df)
    summary = explore_dataset(df)
    save_exploration_report(summary)
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s — %(message)s")
    run()
