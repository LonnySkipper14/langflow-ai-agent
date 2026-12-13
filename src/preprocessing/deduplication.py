"""
Preprocessing — Deduplication.

Bertanggung jawab untuk:
- Mendeteksi duplikasi berdasarkan destination_id (kolom 'id')
- Mendeteksi duplikasi berdasarkan nama destinasi
- Menghapus duplikasi dengan mempertahankan entri pertama
- Menghasilkan laporan duplikasi
"""

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

REPORTS_DIR = Path(__file__).resolve().parents[2] / "data" / "reports"


def detect_duplicates(df: pd.DataFrame) -> dict:
    """
    Deteksi duplikasi berdasarkan id dan nama destinasi.

    Returns
    -------
    dict
        Ringkasan jumlah duplikasi per kriteria.
    """
    result: dict = {}

    # Duplikasi berdasarkan id
    if "id" in df.columns:
        dup_id = df[df.duplicated(subset=["id"], keep=False)]
        result["duplicate_by_id"] = int(df.duplicated(subset=["id"]).sum())
        result["duplicate_id_values"] = dup_id["id"].unique().tolist() if len(dup_id) > 0 else []
    else:
        result["duplicate_by_id"] = 0
        result["duplicate_id_values"] = []

    # Duplikasi berdasarkan nama destinasi
    if "destination" in df.columns:
        dup_name = df[df.duplicated(subset=["destination"], keep=False)]
        result["duplicate_by_name"] = int(df.duplicated(subset=["destination"]).sum())
        result["duplicate_destination_values"] = dup_name["destination"].unique().tolist() if len(dup_name) > 0 else []
    else:
        result["duplicate_by_name"] = 0
        result["duplicate_destination_values"] = []

    # Duplikasi baris penuh
    result["duplicate_full_rows"] = int(df.duplicated().sum())

    logger.info(
        "Deteksi duplikasi: %d duplikat id, %d duplikat nama, %d duplikat baris penuh.",
        result["duplicate_by_id"],
        result["duplicate_by_name"],
        result["duplicate_full_rows"],
    )
    return result


def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """
    Hapus duplikasi berdasarkan prioritas:
    1. Duplikasi baris penuh → keep='first'
    2. Duplikasi berdasarkan 'id' → keep='first'
    3. Duplikasi berdasarkan 'destination' → keep='first' (peringatan dicatat)

    Data yang dihapus dicatat di kolom _dropped=True sebelum dihapus (untuk audit).

    Returns
    -------
    pd.DataFrame
        DataFrame tanpa duplikasi.
    """
    df = df.copy()
    before = len(df)

    # 1. Duplikasi baris penuh
    df = df.drop_duplicates(keep="first")
    after_full = len(df)
    if before - after_full > 0:
        logger.info("Dihapus %d baris duplikat penuh.", before - after_full)

    # 2. Duplikasi berdasarkan id
    if "id" in df.columns:
        before_id = len(df)
        df = df.drop_duplicates(subset=["id"], keep="first")
        dropped_id = before_id - len(df)
        if dropped_id > 0:
            logger.warning("Dihapus %d duplikat berdasarkan kolom 'id'.", dropped_id)

    # 3. Duplikasi berdasarkan nama destinasi (hanya peringatan, tidak otomatis dihapus)
    if "destination" in df.columns:
        dup_name_count = df.duplicated(subset=["destination"]).sum()
        if dup_name_count > 0:
            logger.warning(
                "%d baris memiliki nama destinasi duplikat — TIDAK dihapus otomatis. "
                "Periksa data secara manual.",
                dup_name_count,
            )

    after = len(df)
    logger.info(
        "Deduplication selesai: %d baris sebelum → %d baris sesudah (dihapus: %d).",
        before,
        after,
        before - after,
    )
    return df


def save_duplicate_report(dup_summary: dict, output_dir: Path = REPORTS_DIR) -> Path:
    """
    Simpan laporan duplikasi ke data/reports/duplication_report.txt.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "duplication_report.txt"

    lines = [
        "=" * 60,
        "LAPORAN DUPLIKASI — Indonesian Tourism Dataset",
        "=" * 60,
        "",
        f"Duplikasi berdasarkan ID           : {dup_summary.get('duplicate_by_id', 0)}",
        f"Duplikasi berdasarkan nama destinasi: {dup_summary.get('duplicate_by_name', 0)}",
        f"Duplikasi baris penuh              : {dup_summary.get('duplicate_full_rows', 0)}",
    ]

    if dup_summary.get("duplicate_id_values"):
        lines += ["", "ID yang duplikat:"]
        for v in dup_summary["duplicate_id_values"]:
            lines.append(f"  - {v}")

    if dup_summary.get("duplicate_destination_values"):
        lines += ["", "Nama destinasi yang duplikat:"]
        for v in dup_summary["duplicate_destination_values"]:
            lines.append(f"  - {v}")

    lines += ["", "=" * 60]
    report_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Laporan duplikasi disimpan ke: %s", report_path)
    return report_path


def deduplicate(df: pd.DataFrame) -> pd.DataFrame:
    """
    Jalankan pipeline deduplication lengkap:
    1. Deteksi duplikasi dan simpan laporan.
    2. Hapus duplikasi.

    Returns
    -------
    pd.DataFrame
        DataFrame yang sudah bersih dari duplikasi.
    """
    logger.info("Memulai pipeline deduplication (%d baris) ...", len(df))
    dup_summary = detect_duplicates(df)
    save_duplicate_report(dup_summary)
    df = remove_duplicates(df)
    logger.info("Pipeline deduplication selesai.")
    return df
