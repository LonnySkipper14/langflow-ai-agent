"""
Database — Connection & Session Management.

Menggunakan environment variables untuk konfigurasi.
Jangan menyimpan kredensial database di source code.
"""

import logging
import os
from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .models import Base

logger = logging.getLogger(__name__)


def get_database_url() -> str:
    """
    Ambil DATABASE_URL dari environment variable.

    Format: postgresql+psycopg2://user:password@host:port/dbname

    Raises
    ------
    RuntimeError
        Jika DATABASE_URL tidak di-set.
    """
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "Environment variable DATABASE_URL tidak di-set. "
            "Salin .env.example ke .env dan isi konfigurasi database."
        )
    return url


def create_db_engine(url: str | None = None, echo: bool = False) -> Engine:
    """
    Buat SQLAlchemy engine.

    Parameters
    ----------
    url : str | None
        Database URL. Jika None, diambil dari DATABASE_URL env var.
    echo : bool
        Jika True, SQL query dicetak ke log (hanya untuk development).
    """
    db_url = url or get_database_url()
    engine = create_engine(
        db_url,
        echo=echo,
        pool_pre_ping=True,     # Pastikan koneksi masih hidup sebelum digunakan
        pool_size=5,
        max_overflow=10,
    )
    logger.info("Database engine dibuat: %s", db_url.split("@")[-1])  # Sembunyikan kredensial di log
    return engine


def create_session_factory(engine: Engine) -> sessionmaker:
    """Buat session factory dari engine yang sudah ada."""
    return sessionmaker(bind=engine, autocommit=False, autoflush=False)


@contextmanager
def get_session(engine: Engine) -> Generator[Session, None, None]:
    """
    Context manager untuk session database.

    Usage:
        with get_session(engine) as session:
            session.add(obj)
            session.commit()
    """
    SessionLocal = create_session_factory(engine)
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(engine: Engine) -> None:
    """
    Inisialisasi database: buat semua tabel jika belum ada.
    Gunakan schema.sql untuk production migration.
    """
    Base.metadata.create_all(bind=engine)
    logger.info("Tabel database berhasil diinisialisasi.")


def check_connection(engine: Engine) -> bool:
    """
    Periksa koneksi database.

    Returns
    -------
    bool
        True jika koneksi berhasil.
    """
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("Koneksi database berhasil.")
        return True
    except Exception as e:
        logger.error("Koneksi database gagal: %s", e)
        return False
