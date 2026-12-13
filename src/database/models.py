"""
Database — SQLAlchemy Models.

Mendefinisikan ORM model yang sesuai dengan schema.sql.
"""

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, relationship
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    pass


class Destination(Base):
    """Tabel utama destinasi wisata."""

    __tablename__ = "destinations"

    destination_id      = Column(Integer, primary_key=True)
    destination_name    = Column(String(255), nullable=False)
    province            = Column(String(100), nullable=False)
    description         = Column(Text)
    best_time           = Column(String(255))
    ticket_range        = Column(String(500))
    ticket_price_min    = Column(Numeric(15, 2))
    ticket_price_max    = Column(Numeric(15, 2))
    popularity          = Column(String(50))
    latitude            = Column(Numeric(10, 7))
    longitude           = Column(Numeric(10, 7))
    opening_hours       = Column(String(255))
    visit_duration      = Column(String(100))
    rating              = Column(Numeric(3, 2))
    data_source         = Column(String(255))
    last_updated        = Column(DateTime(timezone=True), nullable=False, default=func.now(), onupdate=func.now())
    created_at          = Column(DateTime(timezone=True), nullable=False, default=func.now())

    # Relationships
    categories          = relationship("DestinationCategory",   back_populates="destination", cascade="all, delete-orphan")
    data_sources        = relationship("DestinationDataSource", back_populates="destination", cascade="all, delete-orphan")
    operating_hours     = relationship("DestinationOperatingHours", back_populates="destination", cascade="all, delete-orphan")
    prices              = relationship("DestinationPrice",      back_populates="destination", cascade="all, delete-orphan")
    reviews             = relationship("DestinationReview",     back_populates="destination", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("ticket_price_min IS NULL OR ticket_price_min >= 0",          name="chk_ticket_price_positive"),
        CheckConstraint("ticket_price_min IS NULL OR ticket_price_max IS NULL OR ticket_price_max >= ticket_price_min", name="chk_ticket_price_order"),
        CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",   name="chk_latitude_range"),
        CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="chk_longitude_range"),
        CheckConstraint("rating IS NULL OR (rating >= 0 AND rating <= 5)",            name="chk_rating_range"),
        Index("idx_destinations_name",       "destination_name"),
        Index("idx_destinations_province",   "province"),
        Index("idx_destinations_popularity", "popularity"),
    )

    def __repr__(self) -> str:
        return f"<Destination id={self.destination_id} name='{self.destination_name}'>"


class DestinationCategory(Base):
    """Kategori wisata per destinasi."""

    __tablename__ = "destination_categories"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    destination_id  = Column(Integer, ForeignKey("destinations.destination_id", ondelete="CASCADE"), nullable=False)
    category        = Column(String(100), nullable=False)
    is_primary      = Column(Boolean, nullable=False, default=True)

    destination = relationship("Destination", back_populates="categories")

    __table_args__ = (
        UniqueConstraint("destination_id", "category", name="uq_destination_category"),
    )

    def __repr__(self) -> str:
        return f"<DestinationCategory destination_id={self.destination_id} category='{self.category}'>"


class DestinationDataSource(Base):
    """Audit trail sumber data."""

    __tablename__ = "destination_data_sources"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    destination_id  = Column(Integer, ForeignKey("destinations.destination_id", ondelete="CASCADE"), nullable=False)
    source_name     = Column(String(255), nullable=False)
    source_url      = Column(Text)
    imported_at     = Column(DateTime(timezone=True), nullable=False, default=func.now())
    raw_data        = Column(JSONB)

    destination = relationship("Destination", back_populates="data_sources")

    __table_args__ = (
        UniqueConstraint("destination_id", "source_name", name="uq_destination_source"),
    )

    def __repr__(self) -> str:
        return f"<DestinationDataSource destination_id={self.destination_id} source='{self.source_name}'>"


class DestinationOperatingHours(Base):
    """Jam operasional per hari."""

    __tablename__ = "destination_operating_hours"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    destination_id  = Column(Integer, ForeignKey("destinations.destination_id", ondelete="CASCADE"), nullable=False)
    day_of_week     = Column(SmallInteger, nullable=False)   # 0=Senin ... 6=Minggu
    open_time       = Column(Time)
    close_time      = Column(Time)
    is_closed       = Column(Boolean, nullable=False, default=False)
    notes           = Column(String(255))

    destination = relationship("Destination", back_populates="operating_hours")

    __table_args__ = (
        UniqueConstraint("destination_id", "day_of_week", name="uq_destination_day"),
        CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="chk_day_of_week"),
    )


class DestinationPrice(Base):
    """Riwayat harga tiket."""

    __tablename__ = "destination_prices"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    destination_id  = Column(Integer, ForeignKey("destinations.destination_id", ondelete="CASCADE"), nullable=False)
    visitor_type    = Column(String(50), nullable=False, default="umum")
    price_min       = Column(Numeric(15, 2), nullable=False, default=Decimal("0"))
    price_max       = Column(Numeric(15, 2))
    currency        = Column(String(10), nullable=False, default="IDR")
    effective_date  = Column(Date, nullable=False, default=func.current_date())
    source          = Column(String(255))
    notes           = Column(String(500))

    destination = relationship("Destination", back_populates="prices")

    __table_args__ = (
        CheckConstraint("price_min >= 0",                        name="chk_price_positive"),
        CheckConstraint("price_max IS NULL OR price_max >= price_min", name="chk_price_order"),
    )


class DestinationReview(Base):
    """Ulasan pengguna (untuk pengembangan berikutnya)."""

    __tablename__ = "destination_reviews"

    id              = Column(BigInteger, primary_key=True, autoincrement=True)
    destination_id  = Column(Integer, ForeignKey("destinations.destination_id", ondelete="CASCADE"), nullable=False)
    reviewer_id     = Column(UUID(as_uuid=True))
    reviewer_name   = Column(String(100))
    rating          = Column(Numeric(3, 2), nullable=False)
    review_text     = Column(Text)
    visit_date      = Column(Date)
    source          = Column(String(100))
    created_at      = Column(DateTime(timezone=True), nullable=False, default=func.now())

    destination = relationship("Destination", back_populates="reviews")

    __table_args__ = (
        CheckConstraint("rating >= 0 AND rating <= 5", name="chk_review_rating"),
    )
