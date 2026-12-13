"""
Validation — Data Validation Module.

Bertanggung jawab untuk:
- Validasi field wajib
- Validasi tipe dan range nilai
- Menghasilkan laporan kualitas data
"""

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

REPORTS_DIR = Path(__file__).resolve().parents[2] / "data" / "reports"

# Nilai enum yang valid
VALID_CATEGORIES = {"alam", "pantai", "gunung", "budaya", "kuliner", "bahari", "sejarah"}
VALID_POPULARITY = {"populer", "sangat_populer", "tersembunyi", "kurang_populer"}


def validate(df: pd.DataFrame) -> pd.DataFrame:
    """
    Jalankan semua aturan validasi dan tambahkan kolom:
    - _is_valid (bool)
    - _validation_errors (str, pipe-separated list of errors)

    Rules:
    1. destination_id tidak boleh NULL
    2. destination_name tidak boleh kosong
    3. province tidak boleh kosong
    4. category harus dalam VALID_CATEGORIES
    5. ticket_price_min >= 0 jika ada
    6. ticket_price_max >= ticket_price_min jika keduanya ada
    7. latitude dalam [-90, 90] jika ada
    8. longitude dalam [-180, 180] jika ada

    Returns
    -------
    pd.DataFrame
        DataFrame dengan kolom validasi tambahan.
    """
    df = df.copy()
    df["_is_valid"] = True
    df["_validation_errors"] = ""

    def add_error(mask: pd.Series, msg: str) -> None:
        df.loc[mask, "_is_valid"] = False
        df.loc[mask, "_validation_errors"] = df.loc[mask, "_validation_errors"].apply(
            lambda s: (s + " | " + msg).strip(" | ")
        )

    # Rule 1 — destination_id / id tidak boleh NULL
    id_col = "destination_id" if "destination_id" in df.columns else "id"
    if id_col in df.columns:
        add_error(df[id_col].isnull(), f"{id_col} NULL")

    # Rule 2 — destination_name / destination tidak boleh kosong
    name_col = "destination_name" if "destination_name" in df.columns else "destination"
    if name_col in df.columns:
        add_error(
            df[name_col].isnull() | (df[name_col].astype(str).str.strip() == ""),
            f"{name_col} kosong",
        )

    # Rule 3 — province tidak boleh kosong
    if "province" in df.columns:
        add_error(
            df["province"].isnull() | (df["province"].astype(str).str.strip() == ""),
            "province kosong",
        )

    # Rule 4 — category harus dalam enum yang valid (jika kolom ada)
    cat_col = "category" if "category" in df.columns else "type"
    if cat_col in df.columns:
        invalid_cat_mask = (
            df[cat_col].notna()
            & ~df[cat_col].str.strip().str.lower().isin(VALID_CATEGORIES)
        )
        if invalid_cat_mask.sum() > 0:
            # Tidak mark invalid — hanya peringatan sesuai spec
            unknown_cats = df.loc[invalid_cat_mask, cat_col].unique().tolist()
            logger.warning(
                "Kategori tidak dikenal (tidak divalidasi sebagai error): %s", unknown_cats
            )

    # Rule 5 — ticket_price_min >= 0
    if "ticket_price_min" in df.columns:
        mask = df["ticket_price_min"].notna() & (df["ticket_price_min"] < 0)
        add_error(mask, "ticket_price_min negatif")

    # Rule 6 — ticket_price_max >= ticket_price_min
    if "ticket_price_min" in df.columns and "ticket_price_max" in df.columns:
        both_notna = df["ticket_price_min"].notna() & df["ticket_price_max"].notna()
        mask = both_notna & (df["ticket_price_max"] < df["ticket_price_min"])
        add_error(mask, "ticket_price_max < ticket_price_min")

    # Rule 7 — latitude dalam range jika ada
    if "latitude" in df.columns:
        mask = df["latitude"].notna() & ((df["latitude"] < -90) | (df["latitude"] > 90))
        add_error(mask, "latitude di luar range [-90, 90]")

    # Rule 8 — longitude dalam range jika ada
    if "longitude" in df.columns:
        mask = df["longitude"].notna() & ((df["longitude"] < -180) | (df["longitude"] > 180))
        add_error(mask, "longitude di luar range [-180, 180]")

    valid_count = df["_is_valid"].sum()
    invalid_count = len(df) - valid_count
    logger.info(
        "Validasi selesai: %d valid, %d tidak valid dari %d total baris.",
        valid_count,
        invalid_count,
        len(df),
    )
    return df


def generate_quality_report(df_raw: pd.DataFrame, df_processed: pd.DataFrame) -> dict:
    """
    Hasilkan ringkasan kualitas data sebelum dan sesudah pemrosesan.

    Parameters
    ----------
    df_raw : pd.DataFrame
        Data mentah dari Hugging Face.
    df_processed : pd.DataFrame
        Data setelah cleaning, normalisasi, deduplication, dan validasi.

    Returns
    -------
    dict
        Ringkasan kualitas data.
    """
    report: dict = {
        "total_raw": len(df_raw),
        "total_processed": len(df_processed),
        "dropped_rows": len(df_raw) - len(df_processed),
    }

    # Missing values per kolom (processed)
    report["missing_values"] = df_processed.isnull().sum().to_dict()

    # Valid vs invalid
    if "_is_valid" in df_processed.columns:
        report["valid_rows"] = int(df_processed["_is_valid"].sum())
        report["invalid_rows"] = int((~df_processed["_is_valid"]).sum())
    else:
        report["valid_rows"] = len(df_processed)
        report["invalid_rows"] = 0

    # Distribusi per provinsi
    if "province" in df_processed.columns:
        report["distribution_province"] = df_processed["province"].value_counts().to_dict()

    # Distribusi per kategori
    cat_col = "category" if "category" in df_processed.columns else "type"
    if cat_col in df_processed.columns:
        report["distribution_category"] = df_processed[cat_col].value_counts().to_dict()

    # Duplikasi destinasi (nama)
    if "destination" in df_processed.columns:
        report["duplicate_destinations"] = int(df_processed["destination"].duplicated().sum())

    return report


def save_quality_report(report: dict, output_dir: Path = REPORTS_DIR) -> Path:
    """
    Simpan laporan kualitas ke data/reports/quality_report.txt.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "quality_report.txt"

    lines = [
        "=" * 60,
        "LAPORAN KUALITAS DATA — Indonesian Tourism Dataset",
        "=" * 60,
        "",
        f"Total data mentah       : {report.get('total_raw', '-')}",
        f"Total data setelah proses: {report.get('total_processed', '-')}",
        f"Baris yang dihapus       : {report.get('dropped_rows', '-')}",
        f"Data valid               : {report.get('valid_rows', '-')}",
        f"Data tidak valid         : {report.get('invalid_rows', '-')}",
        f"Duplikasi destinasi      : {report.get('duplicate_destinations', '-')}",
        "",
        "--- MISSING VALUES (data processed) ---",
    ]

    for col, count in report.get("missing_values", {}).items():
        if not col.startswith("_"):
            lines.append(f"  {col:<30} {count}")

    if "distribution_province" in report:
        lines += ["", "--- DISTRIBUSI PER PROVINSI ---"]
        for prov, cnt in sorted(report["distribution_province"].items(), key=lambda x: -x[1]):
            lines.append(f"  {str(prov):<40} {cnt}")

    if "distribution_category" in report:
        lines += ["", "--- DISTRIBUSI PER KATEGORI ---"]
        for cat, cnt in sorted(report["distribution_category"].items(), key=lambda x: -x[1]):
            lines.append(f"  {str(cat):<40} {cnt}")

    lines += ["", "=" * 60]
    report_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Laporan kualitas disimpan ke: %s", report_path)
    return report_path
