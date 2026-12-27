#connection.py: Establishes a PostgreSQL connection for regular application operations.

from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from backend.core.config import settings


@contextmanager # Manages the database connection lifecycle (open, use, close). @contextmanager manages the lifecycle using Python's with statement.
def connection():
    url = settings().database_url

    if not url:
        raise RuntimeError("DATABASE_URL is missing from .env")

    with psycopg.connect(
        url,
        row_factory=dict_row, # By default, Psycopg can return query results as tuples.dict_row makes database query results behave like dictionaries.
        connect_timeout=10 # maximum time, in seconds, to wait for the connection to be established.
    ) as conn:
        yield conn
