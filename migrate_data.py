"""
import_os.py — Migrasi Tourism Master Dataset v1 ke Supabase (PostgreSQL)

Prasyarat:
  1. Tabel `destinations` & `destination_categories` sudah dibuat di Supabase.
  2. File `.env` berisi DATABASE_URL (Session Pooler port 5432).
  3. CSV: ./data/processed/tourism_master_v1.csv

Jalankan:
  python import_os.py
"""

import os
import math
import re
import sys
import time

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

# ── Load environment variables ────────────────────────────────
load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL tidak di-set. Salin .env.example ke .env dan isi "
        "connection string Supabase (Session Pooler, port 5432)."
    )

# Supabase Transaction Pooler (port 6543) tidak kompatibel dengan psycopg2
# untuk migrasi batch. Konversi otomatis ke Session Pooler (port 5432)
# dan bersihkan parameter pgbouncer.
DATABASE_URL = re.sub(r"[?&]pgbouncer=true", "", DATABASE_URL, flags=re.IGNORECASE)
DATABASE_URL = re.sub(r":6543/", ":5432/", DATABASE_URL)

# Pastikan prefix driver SQLAlchemy benar
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql+psycopg2://", 1
    )
elif DATABASE_URL.startswith("postgresql://") and "+psycopg2" not in DATABASE_URL:
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg2://", 1
    )

# ── Load Tourism Master Dataset v1 ────────────────────────────
CSV_PATH = "./data/processed/tourism_master_v1.csv"

if not os.path.exists(CSV_PATH):
    raise FileNotFoundError(
        f"File CSV tidak ditemukan: {CSV_PATH}. "
        "Pastikan path sudah benar dari root project."
    )

df = pd.read_csv(CSV_PATH, encoding="utf-8-sig")
print(f"Data dimuat: {len(df)} baris dari '{CSV_PATH}'")

# Validasi kolom wajib
REQUIRED_COLS = {"destination_id", "destination_name"}
missing_cols = REQUIRED_COLS - set(df.columns)
if missing_cols:
    raise ValueError(
        f"Kolom wajib tidak ditemukan di CSV: {missing_cols}. "
        f"Kolom tersedia: {list(df.columns)}"
    )

# Cek duplikasi destination_id (peringatan, bukan error)
dup_count = int(df["destination_id"].duplicated().sum())
if dup_count > 0:
    print(f"  [WARN] Ditemukan {dup_count} destination_id duplikat — "
          f"hanya baris terakhir yang akan dipakai (ON CONFLICT DO UPDATE).")

# ── Helper functions ──────────────────────────────────────────
def _clean(val):
    """Konversi NaN / float('nan') dari pandas ke None agar kompatibel dengan PostgreSQL."""
    if val is None:
        return None
    try:
        if math.isnan(float(val)):
            return None
    except (TypeError, ValueError):
        pass
    # pandas NA / NaT / pd.NA
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    # String kosong dianggap None
    if isinstance(val, str) and val.strip() == "":
        return None
    return val


def _safe_int(val):
    """Konversi aman ke int, mengembalikan None kalau NaN / tidak valid."""
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
        return int(val)
    except (TypeError, ValueError):
        return None


def _safe_float(val):
    """Konversi aman ke float, mengembalikan None kalau NaN / tidak valid."""
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
        return float(val)
    except (TypeError, ValueError):
        return None


# ── Siapkan records ───────────────────────────────────────────
records = []
for _, row in df.iterrows():
    records.append({
        # destination_id diambil dari kolom asli dataset (bukan auto-increment)
        "destination_id":   _safe_int(row.get("destination_id")),
        "destination_name": _clean(row.get("destination_name")),
        "province":         _clean(row.get("province")),
        "description":      _clean(row.get("description")),
        "best_time":        _clean(row.get("best_time")),
        "ticket_range":     _clean(row.get("ticket_range")),
        "ticket_price_min": _safe_float(row.get("ticket_price_min")),
        "ticket_price_max": _safe_float(row.get("ticket_price_max")),
        "popularity":       _clean(row.get("popularity")),
        "latitude":         _safe_float(row.get("latitude")),
        "longitude":        _safe_float(row.get("longitude")),
        "opening_hours":    _clean(row.get("opening_hours")),
        "visit_duration":   _clean(row.get("visit_duration")),
        "rating":           _safe_float(row.get("rating")),
        "data_source":      "HuggingFace:LorthGyu/indonesian-tourism",
        # kategori disimpan terpisah di destination_categories
        "_category":        _clean(row.get("category")),
    })

print(f"Records disiapkan: {len(records)} baris")

# ── SQL statements ────────────────────────────────────────────
insert_dest_sql = text("""
    INSERT INTO public.destinations (
        destination_id, destination_name, province, description, best_time,
        ticket_range, ticket_price_min, ticket_price_max, popularity,
        latitude, longitude, opening_hours, visit_duration, rating, data_source
    )
    VALUES (
        :destination_id, :destination_name, :province, :description, :best_time,
        :ticket_range, :ticket_price_min, :ticket_price_max, :popularity,
        :latitude, :longitude, :opening_hours, :visit_duration, :rating, :data_source
    )
    ON CONFLICT (destination_id) DO UPDATE SET
        destination_name  = EXCLUDED.destination_name,
        province          = EXCLUDED.province,
        description       = EXCLUDED.description,
        best_time         = EXCLUDED.best_time,
        ticket_range      = EXCLUDED.ticket_range,
        ticket_price_min  = EXCLUDED.ticket_price_min,
        ticket_price_max  = EXCLUDED.ticket_price_max,
        popularity        = EXCLUDED.popularity,
        latitude          = EXCLUDED.latitude,
        longitude         = EXCLUDED.longitude,
        opening_hours     = EXCLUDED.opening_hours,
        visit_duration    = EXCLUDED.visit_duration,
        rating            = EXCLUDED.rating,
        data_source       = EXCLUDED.data_source,
        last_updated      = NOW();
""")

insert_cat_sql = text("""
    INSERT INTO public.destination_categories (destination_id, category, is_primary)
    VALUES (:did, :cat, true)
    ON CONFLICT (destination_id, category) DO NOTHING;
""")

# ── Jalankan import ───────────────────────────────────────────
engine = create_engine(DATABASE_URL, pool_pre_ping=True)

# Filter record valid & siapkan payload batch
valid_records   = []
category_rows   = []
skipped         = 0

for rec in records:
    dest_id = rec["destination_id"]

    if dest_id is None:
        print("  [SKIP] baris tanpa destination_id (atau NaN)")
        skipped += 1
        continue

    category = rec.pop("_category")  # pisahkan sebelum insert destinations

    if not rec.get("destination_name"):
        print(f"  [SKIP] destination_id={dest_id} tanpa destination_name")
        skipped += 1
        continue

    valid_records.append(rec)

    if category:
        category_rows.append({"did": dest_id, "cat": category})

print(f"\nMulai migrasi: {len(valid_records)} destinasi, "
      f"{len(category_rows)} kategori, {skipped} dilewati")

start_ts = time.time()

try:
    with engine.begin() as conn:
        # Batch insert destinations (executemany)
        if valid_records:
            print("[OK] Insert/upsert ke public.destinations ...")
            conn.execute(insert_dest_sql, valid_records)

        # Batch insert categories
        if category_rows:
            print("[OK] Insert kategori ke public.destination_categories ...")
            conn.execute(insert_cat_sql, category_rows)

    elapsed = time.time() - start_ts
    print(f"\nSelesai: {len(valid_records)} destinasi berhasil di-import, "
          f"{skipped} dilewati, {len(category_rows)} kategori tersimpan.")
    print(f"  Durasi: {elapsed:.2f} detik")

except SQLAlchemyError as e:
    print("\nMigrasi GAGAL -- semua perubahan di-rollback.", file=sys.stderr)
    print(f"  Error: {e}", file=sys.stderr)
    sys.exit(1)

# ── Verifikasi cepat ──────────────────────────────────────────
print("\nVerifikasi jumlah baris di database ...")
try:
    with engine.connect() as conn:
        total_dest = conn.execute(
            text("SELECT COUNT(*) FROM public.destinations")
        ).scalar()
        total_cat = conn.execute(
            text("SELECT COUNT(*) FROM public.destination_categories")
        ).scalar()
    print(f"  destinations            : {total_dest}")
    print(f"  destination_categories  : {total_cat}")
except SQLAlchemyError as e:
    print(f"  [WARN] Verifikasi gagal: {e}", file=sys.stderr)