#connection.py: Establishes a PostgreSQL connection for regular application operations.

from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from backend.core.config import settings


@contextmanager # Manages the database connection lifecycle (open, use, close)
def connection():
    url = settings().database_url

    if not url:
        raise RuntimeError("DATABASE_URL is missing from .env")

    with psycopg.connect(
        url,
        row_factory=dict_row,
        connect_timeout=10
    ) as conn:
        yield conn
