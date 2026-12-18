# models/db.py
import sqlite3
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine

db = SQLAlchemy()

_SQLITE_LISTENER_REGISTERED = False


def _on_sqlite_connect(dbapi_connection, connection_record):
    """Apply SQLite concurrency pragmas without enabling strict FK checks."""
    if not isinstance(dbapi_connection, sqlite3.Connection):
        return
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA journal_mode=WAL")
    except Exception:
        pass
    finally:
        cursor.close()


def configure_sqlite_pragmas():
    """Register the SQLAlchemy Engine connect listener for SQLite once."""
    global _SQLITE_LISTENER_REGISTERED
    if _SQLITE_LISTENER_REGISTERED:
        return
    event.listen(Engine, "connect", _on_sqlite_connect)
    _SQLITE_LISTENER_REGISTERED = True
