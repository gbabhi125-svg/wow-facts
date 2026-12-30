"""Postgres connection and schema setup (Neon in production)."""
from __future__ import annotations

import pathlib
import threading

import psycopg
from psycopg.rows import dict_row

from . import config

_conn: psycopg.Connection | None = None
_lock = threading.Lock()
HAS_VECTOR = False


def conn() -> psycopg.Connection:
    """One reused connection per warm instance; reconnect if it dropped."""
    global _conn
    with _lock:
        if _conn is None or _conn.closed or _conn.broken:
            if not config.DATABASE_URL:
                raise RuntimeError("DATABASE_URL is not set")
            _conn = psycopg.connect(config.DATABASE_URL, autocommit=True, row_factory=dict_row,
                                    prepare_threshold=None, connect_timeout=10)
        return _conn


def _statements(sql: str) -> list[str]:
    out = []
    for chunk in sql.split(";"):
        lines = [l for l in chunk.splitlines() if not l.strip().startswith("--")]
        stmt = "\n".join(lines).strip()
        if stmt:
            out.append(stmt)
    return out


def init_schema() -> dict:
    """Create tables. Falls back to REAL[] embeddings when pgvector is missing."""
    global HAS_VECTOR
    sql = (pathlib.Path(__file__).parent / "schema.sql").read_text()
    c = conn()
    vector_ok = True
    for stmt in _statements(sql):
        if stmt.startswith("CREATE EXTENSION IF NOT EXISTS vector"):
            try:
                c.execute(stmt)
            except psycopg.errors.Error:
                vector_ok = False
            continue
        if not vector_ok:
            stmt = stmt.replace("vector(768)", "REAL[]")
        c.execute(stmt)
    HAS_VECTOR = check_vector()
    return {"ok": True, "pgvector": HAS_VECTOR}


def check_vector() -> bool:
    row = conn().execute(
        "SELECT data_type, udt_name FROM information_schema.columns WHERE table_name='facts' AND column_name='embedding'"
    ).fetchone()
    return bool(row and row["udt_name"] == "vector")
