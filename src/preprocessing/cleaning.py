"""
Preprocessing — Data Cleaning.

Bertanggung jawab untuk:
- Membersihkan whitespace dan karakter tidak diperlukan
- Menangani missing values
- Membersihkan kolom description (normalisasi newline)
- Mempertahankan kolom _original_* untuk audit trail
"""

import logging
import re

import pandas as pd

logger = logging.getLogger(__name__)

# Field wajib yang tidak boleh kosong
REQUIRED_FIELDS = ["destination", "province", "type"]


def strip_whitespace(df: pd.DataFrame) -> pd.DataFrame:
    """
    Bersihkan whitespace di semua kolom string.
    Kolom asli disimpan sebagai _original_<col> sebelum diubah.
    """
    df = df.copy()
    str_cols = df.select_dtypes(include="object").columns.tolist()
    for col in str_cols:
        df[f"_original_{col}"] = df[col]
        df[col] = df[col].str.strip()
    logger.info("Whitespace dibersihkan untuk %d kolom string.", len(str_cols))
    return df


def normalize_description(df: pd.DataFrame, col: str = "description") -> pd.DataFrame:
    """
    Normalisasi deskripsi:
    - Ganti newline ganda/lebih menjadi satu spasi
    - Bersihkan karakter kontrol
    """
    if col not in df.columns:
        logger.warning("Kolom '%s' tidak ditemukan, dilewati.", col)
        return df

    df = df.copy()

    def clean_text(text):
        if pd.isna(text):
            return text
        # Ganti newline/tab dengan spasi
        text = re.sub(r"[\r\n\t]+", " ", text)
        # Bersihkan spasi berlebih
        text = re.sub(r" {2,}", " ", text)
        return text.strip()

    df[col] = df[col].apply(clean_text)
    logger.info("Deskripsi dinormalisasi pada kolom '%s'.", col)
    return df


def handle_missing_values(df: pd.DataFrame) -> pd.DataFrame:
    """
    Tangani missing values:
    - Kolom wajib: baris dengan nilai kosong dicatat sebagai invalid (kolom _is_valid=False)
    - Kolom opsional: biarkan NULL, tidak diisi dengan asumsi
    """
    df = df.copy()
    df["_is_valid"] = True
    df["_invalid_reason"] = None

    for field in REQUIRED_FIELDS:
        if field not in df.columns:
            continue
        mask_empty = df[field].isnull() | (df[field].str.strip() == "")
        invalid_count = mask_empty.sum()
        if invalid_count > 0:
            logger.warning(
                "Field wajib '%s' kosong pada %d baris — ditandai tidak valid.", field, invalid_count
            )
            df.loc[mask_empty, "_is_valid"] = False
            df.loc[mask_empty, "_invalid_reason"] = df.loc[mask_empty, "_invalid_reason"].fillna("") + f"[{field} kosong] "

    valid_count = df["_is_valid"].sum()
    logger.info(
        "Validasi field wajib: %d valid, %d tidak valid dari total %d baris.",
        valid_count,
        len(df) - valid_count,
        len(df),
    )
    return df


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """
    Jalankan seluruh pipeline cleaning secara berurutan:
    1. strip_whitespace
    2. normalize_description
    3. handle_missing_values

    Returns
    -------
    pd.DataFrame
        DataFrame yang sudah dibersihkan, dengan kolom audit _original_* dan _is_valid.
    """
    logger.info("Memulai pipeline cleaning (%d baris) ...", len(df))
    df = strip_whitespace(df)
    df = normalize_description(df)
    df = handle_missing_values(df)
    logger.info("Pipeline cleaning selesai.")
    return df
