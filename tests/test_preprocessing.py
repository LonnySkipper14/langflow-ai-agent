"""
Tests — Unit test untuk preprocessing pipeline.

Jalankan:
  python -m pytest tests/ -v
"""

import pandas as pd
import pytest

# Pastikan root proyek ada di sys.path saat dijalankan langsung
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.preprocessing.cleaning import handle_missing_values, normalize_description, strip_whitespace
from src.preprocessing.deduplication import detect_duplicates, remove_duplicates
from src.preprocessing.normalization import (
    _parse_ticket_price,
    normalize_category,
    normalize_popularity,
    normalize_province,
    parse_ticket_range,
)
from src.validation.data_validation import validate


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def sample_df():
    return pd.DataFrame({
        "id":          [1, 2, 3, 4, 2],
        "destination": ["Pantai Kuta", "Borobudur", "Rinjani", "  Labuan Bajo  ", "Borobudur"],
        "province":    ["bali", "jawa tengah", "nusa tenggara barat", "ntt", "jawa tengah"],
        "type":        ["pantai", "sejarah", "gunung", "bahari", "sejarah"],
        "description": ["Pantai indah.\n\nAir biru.", "Candi megah.", None, "Pulau cantik.", "Candi megah."],
        "ticket_range": ["Rp25.000", "Rp50.000", "Rp150.000-Rp250.000", "Gratis", "Rp50.000"],
        "popularity":  ["populer", "sangat_populer", "tersembunyi", "populer", "sangat_populer"],
        "best_time":   ["Mei-September", "Sepanjang tahun", "April-Oktober", "April-Oktober", "Sepanjang tahun"],
    })


# =============================================================================
# cleaning.py
# =============================================================================

class TestStripWhitespace:
    def test_strips_leading_trailing(self, sample_df):
        df = strip_whitespace(sample_df)
        assert df["destination"].iloc[3] == "Labuan Bajo"

    def test_original_columns_preserved(self, sample_df):
        df = strip_whitespace(sample_df)
        assert "_original_destination" in df.columns
        assert df["_original_destination"].iloc[3] == "  Labuan Bajo  "


class TestNormalizeDescription:
    def test_removes_newlines(self, sample_df):
        df = normalize_description(sample_df)
        assert "\n" not in str(df["description"].iloc[0])

    def test_handles_null(self, sample_df):
        df = normalize_description(sample_df)
        assert pd.isna(df["description"].iloc[2])  # Baris ke-2 tetap None


class TestHandleMissingValues:
    def test_flags_invalid_when_required_field_empty(self):
        df = pd.DataFrame({
            "destination": ["Pantai A", None, ""],
            "province":    ["Bali",    "Jawa", "Jawa"],
            "type":        ["pantai",  "alam", "alam"],
        })
        result = handle_missing_values(df)
        assert result["_is_valid"].iloc[0] is True or result["_is_valid"].iloc[0] == True
        assert result["_is_valid"].iloc[1] == False
        assert result["_is_valid"].iloc[2] == False


# =============================================================================
# normalization.py
# =============================================================================

class TestNormalizeProvince:
    def test_maps_known_province(self, sample_df):
        df = normalize_province(sample_df)
        assert df["province"].iloc[1] == "Jawa Tengah"

    def test_maps_abbreviation(self, sample_df):
        df = normalize_province(sample_df)
        assert df["province"].iloc[3] == "Nusa Tenggara Timur"


class TestNormalizeCategory:
    def test_known_categories(self, sample_df):
        df = normalize_category(sample_df)
        assert df["category"].iloc[0] == "pantai"
        assert df["category"].iloc[1] == "sejarah"

    def test_unknown_category_not_deleted(self):
        df = pd.DataFrame({"type": ["extreme_sport"]})
        result = normalize_category(df)
        assert result["category"].iloc[0] == "extreme_sport"
        assert result["_unknown_category"].iloc[0] == True


class TestNormalizePopularity:
    def test_maps_known_values(self, sample_df):
        df = normalize_popularity(sample_df)
        assert df["popularity"].iloc[1] == "sangat_populer"

    def test_handles_case_variations(self):
        df = pd.DataFrame({"popularity": ["POPULER", "Sangat Populer"]})
        result = normalize_popularity(df)
        assert result["popularity"].iloc[0] == "populer"
        assert result["popularity"].iloc[1] == "sangat_populer"


class TestParseTicketPrice:
    def test_single_price(self):
        assert _parse_ticket_price("Rp25.000") == (25000.0, 25000.0)

    def test_range_price(self):
        assert _parse_ticket_price("Rp150.000-Rp250.000") == (150000.0, 250000.0)

    def test_free(self):
        assert _parse_ticket_price("Gratis") == (0.0, 0.0)

    def test_price_with_note(self):
        low, high = _parse_ticket_price("Rp1.000.000 (tiket konservasi + retribusi)")
        assert low == 1000000.0
        assert high == 1000000.0

    def test_null(self):
        assert _parse_ticket_price(None) == (None, None)

    def test_range_with_note(self):
        low, high = _parse_ticket_price("Rp150.000-Rp250.000 (termasuk sewa perahu)")
        assert low == 150000.0
        assert high == 250000.0


class TestParseTicketRange:
    def test_adds_min_max_columns(self, sample_df):
        df = parse_ticket_range(sample_df)
        assert "ticket_price_min" in df.columns
        assert "ticket_price_max" in df.columns

    def test_gratis_is_zero(self, sample_df):
        df = parse_ticket_range(sample_df)
        gratis_row = df[df["ticket_range"] == "Gratis"]
        assert gratis_row["ticket_price_min"].iloc[0] == 0.0
        assert gratis_row["ticket_price_max"].iloc[0] == 0.0


# =============================================================================
# deduplication.py
# =============================================================================

class TestDeduplication:
    def test_detect_duplicates(self, sample_df):
        summary = detect_duplicates(sample_df)
        assert summary["duplicate_by_id"] >= 1  # id=2 muncul dua kali
        assert summary["duplicate_by_name"] >= 1  # Borobudur muncul dua kali

    def test_remove_duplicates(self, sample_df):
        before = len(sample_df)
        df = remove_duplicates(sample_df)
        assert len(df) < before  # setidaknya 1 baris dihapus


# =============================================================================
# data_validation.py
# =============================================================================

class TestValidation:
    def test_valid_row(self):
        df = pd.DataFrame({
            "id":          [1],
            "destination": ["Pantai Kuta"],
            "province":    ["Bali"],
            "ticket_price_min": [25000.0],
            "ticket_price_max": [25000.0],
        })
        result = validate(df)
        assert result["_is_valid"].iloc[0] == True

    def test_invalid_ticket_order(self):
        df = pd.DataFrame({
            "id":          [1],
            "destination": ["X"],
            "province":    ["Bali"],
            "ticket_price_min": [50000.0],
            "ticket_price_max": [10000.0],
        })
        result = validate(df)
        assert result["_is_valid"].iloc[0] == False
        assert "ticket_price_max < ticket_price_min" in result["_validation_errors"].iloc[0]

    def test_invalid_latitude(self):
        df = pd.DataFrame({
            "id":          [1],
            "destination": ["X"],
            "province":    ["Bali"],
            "latitude":    [200.0],
        })
        result = validate(df)
        assert result["_is_valid"].iloc[0] == False
