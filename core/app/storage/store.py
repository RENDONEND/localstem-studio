import json
import sqlite3
import time
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    preset TEXT,
    options TEXT,
    state TEXT,
    stage TEXT,
    pct REAL,
    error_code TEXT,
    title TEXT,
    tags TEXT,
    created_at REAL,
    started_at REAL,
    finished_at REAL,
    ttl_at REAL
);
CREATE TABLE IF NOT EXISTS tracks (
    id TEXT PRIMARY KEY,
    job_id TEXT,
    filename TEXT,
    title TEXT,
    artist TEXT,
    duration_s REAL,
    sample_rate INTEGER,
    channels INTEGER,
    sha256 TEXT
);
CREATE TABLE IF NOT EXISTS stems (
    id TEXT PRIMARY KEY,
    job_id TEXT,
    name TEXT,
    path TEXT,
    format TEXT,
    size INTEGER,
    peak_path TEXT
);
CREATE TABLE IF NOT EXISTS analysis (
    job_id TEXT PRIMARY KEY,
    json TEXT,
    edited_by_user INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state);
CREATE INDEX IF NOT EXISTS idx_stems_job ON stems(job_id);
"""


def get_conn(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


class Store:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        conn = get_conn(db_path)
        conn.executescript(SCHEMA)
        conn.commit()
        conn.close()

    # ---- jobs ----
    def create_job(self, job_id: str, preset: str, options: dict[str, Any], title: str) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute(
                "INSERT INTO jobs (id, preset, options, state, stage, pct, title, created_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (job_id, preset, json.dumps(options), "queued", "queued", 0.0, title, time.time()),
            )

    def update_job(
        self,
        job_id: str,
        *,
        state: str | None = None,
        stage: str | None = None,
        pct: float | None = None,
        error_code: str | None = None,
    ) -> None:
        sets: list[str] = []
        vals: list[Any] = []
        if state is not None:
            sets.append("state=?")
            vals.append(state)
        if stage is not None:
            sets.append("stage=?")
            vals.append(stage)
        if pct is not None:
            sets.append("pct=?")
            vals.append(pct)
        if error_code is not None:
            sets.append("error_code=?")
            vals.append(error_code)
        if not sets:
            return
        if state in ("running", "processing"):
            sets.append("started_at=?")
            vals.append(time.time())
        if state in ("done", "error", "cancelled"):
            sets.append("finished_at=?")
            vals.append(time.time())
        sets.append("ttl_at=?")
        vals.append(time.time() + (24 * 3600))
        vals.append(job_id)
        with get_conn(self.db_path) as conn:
            conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id=?", vals)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with get_conn(self.db_path) as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["options"] = json.loads(d["options"])
        d["tags"] = json.loads(d["tags"]) if d["tags"] else None
        return d

    def list_jobs(self, state: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        q = "SELECT * FROM jobs"
        args: tuple = ()
        if state:
            q += " WHERE state=?"
            args = (state,)
        q += " ORDER BY created_at DESC LIMIT ?"
        with get_conn(self.db_path) as conn:
            rows = conn.execute(q, args + (limit,)).fetchall()
        return [dict(r) for r in rows]

    def delete_job(self, job_id: str) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute("DELETE FROM stems WHERE job_id=?", (job_id,))
            conn.execute("DELETE FROM analysis WHERE job_id=?", (job_id,))
            conn.execute("DELETE FROM tracks WHERE job_id=?", (job_id,))
            conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))

    # ---- tracks ----
    def save_track(self, *, track_id: str, job_id: str, filename: str, title: str, artist: str,
                   duration_s: float, sample_rate: int, channels: int, sha256: str) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute(
                "INSERT INTO tracks (id, job_id, filename, title, artist, duration_s, sample_rate, channels, sha256) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (track_id, job_id, filename, title, artist, duration_s, sample_rate, channels, sha256),
            )

    # ---- stems ----
    def add_stem(self, *, stem_id: str, job_id: str, name: str, path: str, fmt: str,
                 size: int, peak_path: str | None) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute(
                "INSERT INTO stems (id, job_id, name, path, format, size, peak_path) VALUES (?,?,?,?,?,?,?)",
                (stem_id, job_id, name, path, fmt, size, peak_path),
            )

    def list_stems(self, job_id: str) -> list[dict[str, Any]]:
        with get_conn(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM stems WHERE job_id=?", (job_id,)).fetchall()
        return [dict(r) for r in rows]

    def get_stem(self, job_id: str, name: str) -> dict[str, Any] | None:
        with get_conn(self.db_path) as conn:
            row = conn.execute("SELECT * FROM stems WHERE job_id=? AND name=?", (job_id, name)).fetchone()
        return dict(row) if row else None

    # ---- analysis ----
    def save_analysis(self, job_id: str, data: dict[str, Any]) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute(
                "INSERT INTO analysis (job_id, json, edited_by_user) VALUES (?,?,0) "
                "ON CONFLICT(job_id) DO UPDATE SET json=excluded.json, edited_by_user=0",
                (job_id, json.dumps(data, default=_json_default)),
            )

    def update_analysis_edited(self, job_id: str, data: dict[str, Any]) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute(
                "INSERT INTO analysis (job_id, json, edited_by_user) VALUES (?,?,1) "
                "ON CONFLICT(job_id) DO UPDATE SET json=excluded.json, edited_by_user=1",
                (job_id, json.dumps(data, default=_json_default)),
            )

    def get_analysis(self, job_id: str) -> dict[str, Any] | None:
        with get_conn(self.db_path) as conn:
            row = conn.execute("SELECT json FROM analysis WHERE job_id=?", (job_id,)).fetchone()
        return json.loads(row["json"]) if row else None


def _json_default(o: Any) -> Any:
    """Serializa numpy scalars (float32/int64) que json no maneja."""
    import numpy as np

    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")