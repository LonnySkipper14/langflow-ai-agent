-- =============================================================
-- PostgreSQL Schema — AI Travel Recommendation System
-- Tourism Master Dataset v1
-- =============================================================
-- Jalankan dengan:
--   psql -U <user> -d <database> -f schema.sql
-- =============================================================

-- Extension PostGIS (opsional, untuk fitur geografis)
-- CREATE EXTENSION IF NOT EXISTS postgis;

-- Extension untuk UUID generation
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- =============================================================
-- TABEL: destinations
-- Tabel utama yang menyimpan data destinasi wisata
-- =============================================================
CREATE TABLE IF NOT EXISTS destinations (
    destination_id      INTEGER         PRIMARY KEY,
    destination_name    VARCHAR(255)    NOT NULL,
    province            VARCHAR(100)    NOT NULL,
    description         TEXT,
    best_time           VARCHAR(255),
    ticket_range        VARCHAR(500),   -- nilai asli dari sumber data
    ticket_price_min    NUMERIC(15, 2),
    ticket_price_max    NUMERIC(15, 2),
    popularity          VARCHAR(50),
    latitude            NUMERIC(10, 7),
    longitude           NUMERIC(10, 7),
    opening_hours       VARCHAR(255),
    visit_duration      VARCHAR(100),   -- estimasi durasi kunjungan
    rating              NUMERIC(3, 2),  -- skala 0.00 – 5.00
    data_source         VARCHAR(255),
    last_updated        TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    -- Constraints
    CONSTRAINT chk_ticket_price_positive   CHECK (ticket_price_min IS NULL OR ticket_price_min >= 0),
    CONSTRAINT chk_ticket_price_order      CHECK (ticket_price_min IS NULL OR ticket_price_max IS NULL OR ticket_price_max >= ticket_price_min),
    CONSTRAINT chk_latitude_range          CHECK (latitude IS NULL OR (latitude >= -90  AND latitude <= 90)),
    CONSTRAINT chk_longitude_range         CHECK (longitude IS NULL OR (longitude >= -180 AND longitude <= 180)),
    CONSTRAINT chk_rating_range            CHECK (rating IS NULL OR (rating >= 0 AND rating <= 5))
);

COMMENT ON TABLE  destinations IS 'Tabel utama destinasi wisata Indonesia';
COMMENT ON COLUMN destinations.destination_id   IS 'ID destinasi dari sumber data asli';
COMMENT ON COLUMN destinations.ticket_range     IS 'Format harga tiket asli dari sumber data (audit)';
COMMENT ON COLUMN destinations.ticket_price_min IS 'Harga tiket minimum hasil parsing (IDR)';
COMMENT ON COLUMN destinations.ticket_price_max IS 'Harga tiket maksimum hasil parsing (IDR)';
COMMENT ON COLUMN destinations.popularity       IS 'Enum: populer | sangat_populer | tersembunyi | kurang_populer';
COMMENT ON COLUMN destinations.rating           IS 'Rating destinasi skala 0–5';

-- =============================================================
-- TABEL: destination_categories
-- Kategori wisata (many-to-many: satu destinasi bisa punya lebih dari satu kategori)
-- =============================================================
CREATE TABLE IF NOT EXISTS destination_categories (
    id              SERIAL          PRIMARY KEY,
    destination_id  INTEGER         NOT NULL REFERENCES destinations(destination_id) ON DELETE CASCADE,
    category        VARCHAR(100)    NOT NULL,
    is_primary      BOOLEAN         NOT NULL DEFAULT TRUE,

    CONSTRAINT uq_destination_category UNIQUE (destination_id, category)
);

COMMENT ON TABLE  destination_categories IS 'Kategori wisata per destinasi (alam, pantai, gunung, budaya, kuliner, bahari, sejarah)';
COMMENT ON COLUMN destination_categories.is_primary IS 'TRUE jika ini kategori utama destinasi';

-- =============================================================
-- TABEL: destination_data_sources
-- Audit trail sumber data
-- =============================================================
CREATE TABLE IF NOT EXISTS destination_data_sources (
    id              SERIAL          PRIMARY KEY,
    destination_id  INTEGER         NOT NULL REFERENCES destinations(destination_id) ON DELETE CASCADE,
    source_name     VARCHAR(255)    NOT NULL,
    source_url      TEXT,
    imported_at     TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    raw_data        JSONB,          -- Simpan data mentah asli untuk keperluan audit

    CONSTRAINT uq_destination_source UNIQUE (destination_id, source_name)
);

COMMENT ON TABLE  destination_data_sources IS 'Sumber data per destinasi untuk audit trail';
COMMENT ON COLUMN destination_data_sources.raw_data IS 'Data asli dalam format JSON sebelum pemrosesan';

-- =============================================================
-- TABEL: destination_operating_hours
-- Jam operasional per hari
-- =============================================================
CREATE TABLE IF NOT EXISTS destination_operating_hours (
    id              SERIAL          PRIMARY KEY,
    destination_id  INTEGER         NOT NULL REFERENCES destinations(destination_id) ON DELETE CASCADE,
    day_of_week     SMALLINT        NOT NULL,   -- 0=Senin, 1=Selasa, ..., 6=Minggu
    open_time       TIME,
    close_time      TIME,
    is_closed       BOOLEAN         NOT NULL DEFAULT FALSE,
    notes           VARCHAR(255),

    CONSTRAINT uq_destination_day UNIQUE (destination_id, day_of_week),
    CONSTRAINT chk_day_of_week    CHECK (day_of_week >= 0 AND day_of_week <= 6)
);

COMMENT ON TABLE  destination_operating_hours IS 'Jam operasional destinasi per hari dalam seminggu';

-- =============================================================
-- TABEL: destination_prices
-- Riwayat harga tiket (mendukung berbagai tipe pengunjung)
-- =============================================================
CREATE TABLE IF NOT EXISTS destination_prices (
    id              SERIAL          PRIMARY KEY,
    destination_id  INTEGER         NOT NULL REFERENCES destinations(destination_id) ON DELETE CASCADE,
    visitor_type    VARCHAR(50)     NOT NULL DEFAULT 'umum',  -- umum, anak, lansia, mancanegara
    price_min       NUMERIC(15, 2)  NOT NULL DEFAULT 0,
    price_max       NUMERIC(15, 2),
    currency        VARCHAR(10)     NOT NULL DEFAULT 'IDR',
    effective_date  DATE            NOT NULL DEFAULT CURRENT_DATE,
    source          VARCHAR(255),
    notes           VARCHAR(500),

    CONSTRAINT chk_price_positive   CHECK (price_min >= 0),
    CONSTRAINT chk_price_order      CHECK (price_max IS NULL OR price_max >= price_min)
);

COMMENT ON TABLE  destination_prices IS 'Riwayat dan tipe harga tiket per destinasi';

-- =============================================================
-- TABEL: destination_reviews
-- Untuk pengembangan berikutnya — ulasan pengguna
-- =============================================================
CREATE TABLE IF NOT EXISTS destination_reviews (
    id              BIGSERIAL       PRIMARY KEY,
    destination_id  INTEGER         NOT NULL REFERENCES destinations(destination_id) ON DELETE CASCADE,
    reviewer_id     UUID,
    reviewer_name   VARCHAR(100),
    rating          NUMERIC(3, 2)   NOT NULL,
    review_text     TEXT,
    visit_date      DATE,
    source          VARCHAR(100),
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_review_rating CHECK (rating >= 0 AND rating <= 5)
);

COMMENT ON TABLE destination_reviews IS 'Ulasan pengguna (untuk pengembangan berikutnya)';

-- =============================================================
-- INDEX
-- =============================================================

-- Pencarian berdasarkan nama destinasi
CREATE INDEX IF NOT EXISTS idx_destinations_name     ON destinations(destination_name);

-- Pencarian berdasarkan provinsi
CREATE INDEX IF NOT EXISTS idx_destinations_province ON destinations(province);

-- Pencarian berdasarkan popularitas
CREATE INDEX IF NOT EXISTS idx_destinations_popularity ON destinations(popularity);

-- Index JSONB untuk raw_data
CREATE INDEX IF NOT EXISTS idx_data_sources_raw ON destination_data_sources USING GIN(raw_data);

-- Index teks penuh untuk deskripsi (bahasa Indonesia)
CREATE INDEX IF NOT EXISTS idx_destinations_description_fts
    ON destinations
    USING GIN(to_tsvector('indonesian', COALESCE(description, '')));

-- Index geografis (aktifkan jika PostGIS tersedia)
-- CREATE INDEX IF NOT EXISTS idx_destinations_geo
--     ON destinations USING GIST(ST_MakePoint(longitude, latitude))
--     WHERE latitude IS NOT NULL AND longitude IS NOT NULL;

-- =============================================================
-- UPSERT FUNCTION — import aman tanpa duplikasi
-- =============================================================
CREATE OR REPLACE FUNCTION upsert_destination(
    p_destination_id    INTEGER,
    p_destination_name  VARCHAR,
    p_province          VARCHAR,
    p_category          VARCHAR,
    p_description       TEXT,
    p_best_time         VARCHAR,
    p_ticket_range      VARCHAR,
    p_ticket_price_min  NUMERIC,
    p_ticket_price_max  NUMERIC,
    p_popularity        VARCHAR,
    p_data_source       VARCHAR
) RETURNS VOID AS $$
BEGIN
    INSERT INTO destinations (
        destination_id, destination_name, province, description,
        best_time, ticket_range, ticket_price_min, ticket_price_max,
        popularity, data_source, last_updated
    )
    VALUES (
        p_destination_id, p_destination_name, p_province, p_description,
        p_best_time, p_ticket_range, p_ticket_price_min, p_ticket_price_max,
        p_popularity, p_data_source, NOW()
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
        data_source       = EXCLUDED.data_source,
        last_updated      = NOW();

    -- Upsert kategori utama
    INSERT INTO destination_categories (destination_id, category, is_primary)
    VALUES (p_destination_id, p_category, TRUE)
    ON CONFLICT (destination_id, category) DO NOTHING;
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION upsert_destination IS 'Fungsi upsert aman untuk import destinasi tanpa menghasilkan duplikasi';
