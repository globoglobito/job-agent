import sqlite3
from pathlib import Path
from typing import Iterable, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT,
    url TEXT NOT NULL,
    description TEXT,
    source TEXT,
    hash TEXT UNIQUE NOT NULL,
    ingested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS scores (
    job_id INTEGER PRIMARY KEY,
    score INTEGER NOT NULL,
    rationale TEXT,
    scored_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(job_id) REFERENCES jobs(id)
);
CREATE TABLE IF NOT EXISTS documents (
    job_id INTEGER PRIMARY KEY,
    markdown_path TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(job_id) REFERENCES jobs(id)
);
"""

class Database:
    def __init__(self, db_path: str | Path):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.executescript(SCHEMA)
        return conn

    def insert_job(self, job: dict) -> Optional[int]:
        with self.connect() as conn:
            cur = conn.execute("""
                INSERT OR IGNORE INTO jobs
                (title, company, location, url, description, source, hash)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                job["title"], job["company"], job.get("location"), job["url"],
                job.get("description"), job.get("source"), job["hash"]
            ))
            if cur.rowcount:
                return cur.lastrowid
            return None

    def get_unscored_jobs(self) -> list[sqlite3.Row]:
        with self.connect() as conn:
            return list(conn.execute("""
                SELECT j.* FROM jobs j
                LEFT JOIN scores s ON s.job_id = j.id
                WHERE s.job_id IS NULL
                ORDER BY j.ingested_at DESC
            """))

    def save_score(self, job_id: int, score: int, rationale: str) -> None:
        with self.connect() as conn:
            conn.execute("""
                INSERT INTO scores(job_id, score, rationale)
                VALUES (?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    score=excluded.score,
                    rationale=excluded.rationale,
                    scored_at=CURRENT_TIMESTAMP
            """, (job_id, score, rationale))

    def save_document(self, job_id: int, markdown_path: str) -> None:
        with self.connect() as conn:
            conn.execute("""
                INSERT INTO documents(job_id, markdown_path)
                VALUES (?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    markdown_path=excluded.markdown_path,
                    created_at=CURRENT_TIMESTAMP
            """, (job_id, markdown_path))

    def digest(self, hours: int = 24, minimum_score: int = 7) -> list[sqlite3.Row]:
        with self.connect() as conn:
            return list(conn.execute("""
                SELECT j.title, j.company, j.location, j.url,
                       s.score, s.rationale, d.markdown_path,
                       s.scored_at
                FROM jobs j
                JOIN scores s ON s.job_id = j.id
                LEFT JOIN documents d ON d.job_id = j.id
                WHERE s.score > ?
                  AND datetime(s.scored_at) >= datetime('now', ?)
                ORDER BY s.score DESC, s.scored_at DESC
            """, (minimum_score, f'-{hours} hours')))
