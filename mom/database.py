import sqlite3
from contextlib import contextmanager
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "mom_bookkeeping.db"


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS task_types (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                upstream_price REAL NOT NULL CHECK(upstream_price >= 0),
                downstream_price REAL NOT NULL CHECK(downstream_price >= 0)
            );

            CREATE TABLE IF NOT EXISTS workers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                worker_id INTEGER NOT NULL,
                task_type_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                is_downstream_settled INTEGER NOT NULL DEFAULT 0,
                is_upstream_settled INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                record_date TEXT NOT NULL,
                FOREIGN KEY(worker_id) REFERENCES workers(id),
                FOREIGN KEY(task_type_id) REFERENCES task_types(id)
            );

            CREATE INDEX IF NOT EXISTS idx_records_record_date ON records(record_date);
            CREATE INDEX IF NOT EXISTS idx_records_worker_id ON records(worker_id);
            CREATE INDEX IF NOT EXISTS idx_records_task_type_id ON records(task_type_id);
            """
        )
