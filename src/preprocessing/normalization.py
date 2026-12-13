"""
Preprocessing — Normalisasi.

Bertanggung jawab untuk:
- Normalisasi nama provinsi
- Normalisasi kategori wisata (kolom 'type')
- Normalisasi nilai popularitas
- Parsing ticket_range menjadi ticket_price_min dan ticket_price_max
"""

import logging
import re

import pandas as pd

logger = logging.getLogger(__name__)

# Mapping kategori yang didukung (lowercase → canonical)
CATEGORY_MAP: dict[str, str] = {
    "alam": "alam",
    "pantai": "pantai",
    "gunung": "gunung",
    "budaya": "budaya",
    "kuliner": "kuliner",
    "bahari": "bahari",
    "sejarah": "sejarah",
}

# Mapping nama provinsi — normalisasi penulisan tidak konsisten
PROVINCE_MAP: dict[str, str] = {
    "di yogyakarta": "DI Yogyakarta",
    "daerah istimewa yogyakarta": "DI Yogyakarta",
    "yogyakarta": "DI Yogyakarta",
    "dki jakarta": "DKI Jakarta",
    "jakarta": "DKI Jakarta",
    "jawa barat": "Jawa Barat",
    "jabar": "Jawa Barat",
    "jawa tengah": "Jawa Tengah",
    "jateng": "Jawa Tengah",
    "jawa timur": "Jawa Timur",
    "jatim": "Jawa Timur",
    "kalimantan tengah": "Kalimantan Tengah",
    "kalimantan selatan": "Kalimantan Selatan",
    "kalimantan barat": "Kalimantan Barat",
    "kalimantan timur": "Kalimantan Timur",
    "kalimantan utara": "Kalimantan Utara",
    "sulawesi selatan": "Sulawesi Selatan",
    "sulawesi utara": "Sulawesi Utara",
    "sulawesi tengah": "Sulawesi Tengah",
    "sulawesi tenggara": "Sulawesi Tenggara",
    "sulawesi barat": "Sulawesi Barat",
    "sumatera utara": "Sumatera Utara",
    "sumatera barat": "Sumatera Barat",
    "sumatera selatan": "Sumatera Selatan",
    "nusa tenggara barat": "Nusa Tenggara Barat",
    "ntb": "Nusa Tenggara Barat",
    "nusa tenggara timur": "Nusa Tenggara Timur",
    "ntt": "Nusa Tenggara Timur",
    "papua barat daya": "Papua Barat Daya",
    "papua barat": "Papua Barat",
    "papua": "Papua",
    "maluku utara": "Maluku Utara",
    "maluku": "Maluku",
    "aceh": "Aceh",
    "riau": "Riau",
    "kepulauan riau": "Kepulauan Riau",
    "bengkulu": "Bengkulu",
    "jambi": "Jambi",
    "lampung": "Lampung",
    "banten": "Banten",
    "bali": "Bali",
    "gorontalo": "Gorontalo",
    "bangka belitung": "Bangka Belitung",
}

# Mapping popularitas
POPULARITY_MAP: dict[str, str] = {
    "populer": "populer",
    "popular": "populer",
    "sangat_populer": "sangat_populer",
    "sangat populer": "sangat_populer",
    "tersembunyi": "tersembunyi",
    "hidden": "tersembunyi",
    "kurang_populer": "kurang_populer",
    "kurang populer": "kurang_populer",
}


def normalize_category(df: pd.DataFrame, col: str = "type") -> pd.DataFrame:
    """
    Normalisasi kolom kategori ke lowercase sesuai CATEGORY_MAP.
    Kategori di luar daftar tidak dihapus — ditandai di kolom _unknown_category.
    """
    if col not in df.columns:
        logger.warning("Kolom '%s' tidak ditemukan, normalisasi kategori dilewati.", col)
        return df

    df = df.copy()
    df["category"] = df[col].str.strip().str.lower().map(
        lambda v: CATEGORY_MAP.get(v, v) if pd.notna(v) else v
    )

    unknown = df.loc[~df["category"].isin(CATEGORY_MAP.values()) & df["category"].notna(), "category"].unique()
    if len(unknown) > 0:
        logger.warning(
            "Kategori tidak dikenal ditemukan (tidak dihapus): %s", list(unknown)
        )
        df["_unknown_category"] = ~df["category"].isin(CATEGORY_MAP.values()) & df["category"].notna()
    else:
        df["_unknown_category"] = False

    logger.info("Normalisasi kategori selesai. Kolom 'category' ditambahkan.")
    return df


def normalize_province(df: pd.DataFrame, col: str = "province") -> pd.DataFrame:
    """
    Normalisasi penulisan nama provinsi menggunakan PROVINCE_MAP.
    Provinsi yang tidak ada di mapping tetap dipertahankan apa adanya.
    """
    if col not in df.columns:
        logger.warning("Kolom '%s' tidak ditemukan, normalisasi provinsi dilewati.", col)
        return df

    df = df.copy()
    df[col] = df[col].str.strip().map(
        lambda v: PROVINCE_MAP.get(v.lower(), v) if pd.notna(v) else v
    )
    logger.info("Normalisasi provinsi selesai.")
    return df


def normalize_popularity(df: pd.DataFrame, col: str = "popularity") -> pd.DataFrame:
    """
    Normalisasi nilai popularitas ke enum standar menggunakan POPULARITY_MAP.
    Nilai tidak dikenal tetap dipertahankan dan dicatat.
    """
    if col not in df.columns:
        logger.warning("Kolom '%s' tidak ditemukan, normalisasi popularitas dilewati.", col)
        return df

    df = df.copy()
    df[col] = df[col].str.strip().str.lower().map(
        lambda v: POPULARITY_MAP.get(v, v) if pd.notna(v) else v
    )

    known_values = set(POPULARITY_MAP.values())
    unknown = df.loc[df[col].notna() & ~df[col].isin(known_values), col].unique()
    if len(unknown) > 0:
        logger.warning("Nilai popularitas tidak dikenal: %s", list(unknown))

    logger.info("Normalisasi popularitas selesai.")
    return df


def _parse_ticket_price(ticket_str: str) -> tuple[float | None, float | None]:
    """
    Parse string ticket_range menjadi (min, max).

    Contoh input → output:
    - 'Rp10.000'                       → (10000.0, 10000.0)
    - 'Gratis'                          → (0.0, 0.0)
    - 'Rp150.000-Rp250.000 (keterangan)' → (150000.0, 250000.0)
    - 'Rp1.000.000 (tiket konservasi)' → (1000000.0, 1000000.0)
    - Lainnya / tidak dikenali          → (None, None)
    """
    if pd.isna(ticket_str):
        return None, None

    s = str(ticket_str).strip()

    # Gratis / free
    if re.search(r"^(gratis|free)$", s, re.IGNORECASE):
        return 0.0, 0.0

    # Ekstrak semua angka format Rp (titik sebagai pemisah ribuan)
    # Format: Rp150.000 atau Rp1.000.000
    numbers = re.findall(r"Rp\s*([\d.]+)", s, re.IGNORECASE)

    def to_int(num_str: str) -> float:
        return float(num_str.replace(".", ""))

    if len(numbers) == 0:
        return None, None
    elif len(numbers) == 1:
        val = to_int(numbers[0])
        return val, val
    else:
        vals = [to_int(n) for n in numbers]
        return min(vals), max(vals)


def parse_ticket_range(df: pd.DataFrame, col: str = "ticket_range") -> pd.DataFrame:
    """
    Tambahkan kolom ticket_price_min dan ticket_price_max hasil parsing ticket_range.
    Nilai asli ticket_range tetap dipertahankan.
    """
    if col not in df.columns:
        logger.warning("Kolom '%s' tidak ditemukan, parsing harga dilewati.", col)
        return df

    df = df.copy()
    parsed = df[col].apply(lambda v: pd.Series(_parse_ticket_price(v), index=["ticket_price_min", "ticket_price_max"]))
    df["ticket_price_min"] = parsed["ticket_price_min"]
    df["ticket_price_max"] = parsed["ticket_price_max"]

    unparsed = df[df["ticket_price_min"].isnull() & df[col].notna()]
    if len(unparsed) > 0:
        logger.warning(
            "%d nilai ticket_range tidak dapat diparse: %s",
            len(unparsed),
            unparsed[col].tolist(),
        )

    logger.info("Parsing ticket_range selesai. Kolom ticket_price_min/max ditambahkan.")
    return df


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """
    Jalankan seluruh pipeline normalisasi:
    1. normalize_province
    2. normalize_category
    3. normalize_popularity
    4. parse_ticket_range

    Returns
    -------
    pd.DataFrame
        DataFrame yang telah dinormalisasi.
    """
    logger.info("Memulai pipeline normalisasi (%d baris) ...", len(df))
    df = normalize_province(df)
    df = normalize_category(df)
    df = normalize_popularity(df)
    df = parse_ticket_range(df)
    logger.info("Pipeline normalisasi selesai.")
    return df
