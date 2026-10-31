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
CREATE TABLE IF NOT EXISTS models (
    model_id TEXT PRIMARY KEY,
    file TEXT,
    path TEXT,
    sha256 TEXT,
    size INTEGER,
    license TEXT,
    verified INTEGER DEFAULT 0,
    downloaded_at REAL
);
CREATE TABLE IF NOT EXISTS settings (
    k TEXT PRIMARY KEY,
    v TEXT
);
CREATE TABLE IF NOT EXISTS user_presets (
    name TEXT PRIMARY KEY,
    spec TEXT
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

    # ---- biblioteca (Fase 4, filtros por BPM/key/estilo) ----
    def list_library(self, limit: int = 2000) -> list[dict[str, Any]]:
        with get_conn(self.db_path) as conn:
            rows = conn.execute(
                "SELECT j.id, j.title, j.state, j.preset, j.created_at, a.json AS analysis_json, "
                "(SELECT COUNT(*) FROM stems s WHERE s.job_id = j.id) AS stems_count "
                "FROM jobs j LEFT JOIN analysis a ON a.job_id = j.id "
                "ORDER BY j.created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "title": r["title"],
                "state": r["state"],
                "preset": r["preset"],
                "created_at": r["created_at"],
                "stems_count": r["stems_count"],
                "analysis": json.loads(r["analysis_json"]) if r["analysis_json"] else None,
            }
            for r in rows
        ]

    # ---- TTL / limpieza automática (Fase 4) ----
    def purge_expired(self, cutoff: float) -> list[str]:
        with get_conn(self.db_path) as conn:
            rows = conn.execute("SELECT id FROM jobs WHERE ttl_at IS NOT NULL AND ttl_at < ?", (cutoff,)).fetchall()
            ids = [r["id"] for r in rows]
            for job_id in ids:
                conn.execute("DELETE FROM tracks WHERE job_id=?", (job_id,))
                conn.execute("DELETE FROM stems WHERE job_id=?", (job_id,))
                conn.execute("DELETE FROM analysis WHERE job_id=?", (job_id,))
                conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        return ids

    # ---- modelos (Centro de modelos, RF-61) ----
    def register_model(self, *, model_id: str, file: str, path: str, sha256: str,
                       size: int, license_name: str, verified: bool = False) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute(
                "INSERT INTO models (model_id, file, path, sha256, size, license, verified, downloaded_at) "
                "VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(model_id) DO UPDATE SET file=excluded.file, path=excluded.path, "
                "sha256=excluded.sha256, size=excluded.size, license=excluded.license, "
                "verified=excluded.verified, downloaded_at=excluded.downloaded_at",
                (model_id, file, path, sha256, size, license_name, 1 if verified else 0, time.time()),
            )

    def get_model(self, model_id: str) -> dict[str, Any] | None:
        with get_conn(self.db_path) as conn:
            row = conn.execute("SELECT * FROM models WHERE model_id=?", (model_id,)).fetchone()
        return dict(row) if row else None

    def list_models(self) -> list[dict[str, Any]]:
        with get_conn(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM models").fetchall()
        return [dict(r) for r in rows]

    def delete_model(self, model_id: str) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute("DELETE FROM models WHERE model_id=?", (model_id,))

    def get_setting(self, k: str, default: Any = None) -> Any:
        with get_conn(self.db_path) as conn:
            row = conn.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row[0])
        except Exception:
            return row[0]

    def set_setting(self, k: str, v: Any) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, json.dumps(v)))

    def list_presets(self) -> list[dict[str,Any]]:
        with get_conn(self.db_path) as conn:
            rows = conn.execute("SELECT name,spec FROM user_presets").fetchall()
        return [{"name": r[0], "spec": json.loads(r[1])} for r in rows]

    def save_preset(self, name: str, spec: dict[str,Any]) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute("INSERT INTO user_presets(name,spec) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET spec=excluded.spec", (name, json.dumps(spec)))

    def delete_preset(self, name: str) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute("DELETE FROM user_presets WHERE name=?", (name,))


def _json_default(o: Any) -> Any:
    """Serializa numpy scalars (float32/int64) que json no maneja."""
    import numpy as np

    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")