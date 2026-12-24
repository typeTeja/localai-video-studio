import json
import time
import uuid
from typing import List, Optional

import psycopg
from psycopg.rows import dict_row

from .config import DATABASE_URL, DEFAULT_VIDEO_ENGINE, LEGACY_STATE_FILE

SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS characters (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    style_hint TEXT,
    sample_thumb TEXT,
    created_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    prompt TEXT NOT NULL,
    title TEXT,
    character_id TEXT,
    character TEXT,
    preset TEXT NOT NULL,
    engine TEXT NOT NULL DEFAULT 'wan22',
    model TEXT NOT NULL,
    duration INTEGER NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    fps INTEGER NOT NULL,
    voice BOOLEAN NOT NULL DEFAULT TRUE,
    voice_name TEXT,
    captions BOOLEAN NOT NULL DEFAULT TRUE,
    music BOOLEAN NOT NULL DEFAULT TRUE,
    music_track TEXT,
    qa_check BOOLEAN NOT NULL DEFAULT TRUE,
    status TEXT NOT NULL,
    progress INTEGER NOT NULL DEFAULT 0,
    stage TEXT,
    output_file TEXT,
    output_url TEXT,
    thumbnail_url TEXT,
    s3_video_key TEXT,
    s3_thumb_key TEXT,
    size_bytes BIGINT,
    storyboard_json TEXT,
    logs_json TEXT NOT NULL DEFAULT '[]',
    error TEXT,
    embedding vector(768),
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS beats (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    beat_index INTEGER NOT NULL,
    heading TEXT,
    caption TEXT,
    image_prompt TEXT,
    motion_prompt TEXT,
    duration_sec DOUBLE PRECISION,
    image_file TEXT,
    clip_file TEXT,
    qa_pass BOOLEAN,
    qa_reason TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    UNIQUE(job_id, beat_index)
);

ALTER TABLE jobs ADD COLUMN IF NOT EXISTS engine TEXT NOT NULL DEFAULT 'ltx2b';
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS progress INTEGER NOT NULL DEFAULT 0;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS stage TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS s3_video_key TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS s3_thumb_key TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS embedding vector(768);
ALTER TABLE beats ADD COLUMN IF NOT EXISTS duration_sec DOUBLE PRECISION;
"""


def _conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, autocommit=True)


def init_db():
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
            # Mark completed legacy jobs as 100% progress
            cur.execute("UPDATE jobs SET progress = 100 WHERE status = 'done' AND progress = 0")
    migrate_legacy_json()


def db_ping() -> bool:
    try:
        with _conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                return True
    except Exception:
        return False


def _row_to_job(row: dict, beats: Optional[List[dict]] = None) -> dict:
    d = dict(row)
    d.pop("embedding", None)
    sb = d.pop("storyboard_json", None)
    lg = d.pop("logs_json", None)
    d["storyboard"] = json.loads(sb) if sb else None
    d["logs"] = json.loads(lg) if lg else []
    if beats is not None:
        d["beats"] = beats
    return d


def migrate_legacy_json():
    if not LEGACY_STATE_FILE.exists():
        return
    try:
        legacy = json.loads(LEGACY_STATE_FILE.read_text())
        if not isinstance(legacy, dict):
            return
        with _conn() as conn:
            with conn.cursor() as cur:
                for jid, j in legacy.items():
                    cur.execute("SELECT id FROM jobs WHERE id = %s", (jid,))
                    if cur.fetchone():
                        continue
                    st = j.get("status", "done")
                    cur.execute(
                        """
                        INSERT INTO jobs (
                            id, prompt, title, character, preset, engine, model, duration, width, height, fps,
                            voice, voice_name, captions, music, qa_check, status, progress, output_file, output_url,
                            thumbnail_url, size_bytes, storyboard_json, logs_json, error, created_at, updated_at
                        ) VALUES (
                            %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                            %s,%s,%s,%s,%s,%s,%s,%s,%s,
                            %s,%s,%s,%s,%s,%s,%s
                        )
                        """,
                        (
                            jid,
                            j.get("prompt", ""),
                            j.get("title"),
                            j.get("character"),
                            j.get("preset", "comfyui-video"),
                            j.get("engine", "ltx2b"),
                            j.get("model", "qwen2.5-coder:7b"),
                            int(j.get("duration", 12)),
                            int(j.get("width", 512)),
                            int(j.get("height", 768)),
                            int(j.get("fps", 24)),
                            bool(j.get("voice", True)),
                            j.get("voice_name"),
                            bool(j.get("captions", True)),
                            bool(j.get("music", True)),
                            bool(j.get("qa_check", True)),
                            st,
                            100 if st == "done" else 0,
                            j.get("output_file"),
                            j.get("output_url"),
                            j.get("thumbnail_url"),
                            j.get("size_bytes"),
                            json.dumps(j.get("storyboard")) if j.get("storyboard") else None,
                            json.dumps(j.get("logs") or []),
                            j.get("error"),
                            float(j.get("created_at") or time.time()),
                            float(j.get("updated_at") or time.time()),
                        ),
                    )
    except Exception:
        pass


def create_job(data: dict) -> dict:
    now = time.time()
    jid = data.get("id") or uuid.uuid4().hex[:12]
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO jobs (
                    id, prompt, title, character_id, character, preset, engine, model, duration, width, height, fps,
                    voice, voice_name, captions, music, music_track, qa_check, status, progress, stage, logs_json, created_at, updated_at
                ) VALUES (
                    %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                    %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s
                )
                """,
                (
                    jid,
                    data["prompt"],
                    data.get("title"),
                    data.get("character_id"),
                    data.get("character"),
                    data["preset"],
                    data.get("engine") or DEFAULT_VIDEO_ENGINE,
                    data["model"],
                    int(data["duration"]),
                    int(data["width"]),
                    int(data["height"]),
                    int(data["fps"]),
                    bool(data.get("voice", True)),
                    data.get("voice_name"),
                    bool(data.get("captions", True)),
                    bool(data.get("music", True)),
                    data.get("music_track"),
                    bool(data.get("qa_check", True)),
                    "queued",
                    0,
                    "Queued",
                    json.dumps([f"[{time.strftime('%H:%M:%S')}] Job queued."]),
                    now,
                    now,
                ),
            )
    return get_job(jid)  # type: ignore


def get_job(job_id: str) -> Optional[dict]:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM jobs WHERE id = %s", (job_id,))
            row = cur.fetchone()
            if not row:
                return None
            cur.execute("SELECT * FROM beats WHERE job_id = %s ORDER BY beat_index ASC", (job_id,))
            beats = [dict(b) for b in cur.fetchall()]
            return _row_to_job(row, beats)


def list_jobs(limit: int = 50) -> List[dict]:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT %s", (limit,))
            rows = cur.fetchall()
            out = []
            for row in rows:
                cur.execute("SELECT * FROM beats WHERE job_id = %s ORDER BY beat_index ASC", (row["id"],))
                beats = [dict(b) for b in cur.fetchall()]
                out.append(_row_to_job(row, beats))
            return out


def list_stuck_jobs() -> List[dict]:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM jobs WHERE status IN ('queued', 'generating', 'rendering') ORDER BY created_at ASC")
            return [dict(r) for r in cur.fetchall()]


def update_job(job_id: str, **fields):
    if not fields:
        return
    if "storyboard" in fields:
        fields["storyboard_json"] = json.dumps(fields.pop("storyboard"))
    if "logs" in fields:
        fields["logs_json"] = json.dumps(fields.pop("logs"))
    if "embedding" in fields:
        vec = fields.pop("embedding")
        if isinstance(vec, list) and len(vec) == 768:
            fields["embedding"] = "[" + ",".join(f"{float(x):.6f}" for x in vec) + "]"
    fields["updated_at"] = time.time()
    cols = ", ".join(f"{k} = %s" for k in fields.keys())
    vals = list(fields.values()) + [job_id]
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(f"UPDATE jobs SET {cols} WHERE id = %s", vals)


def find_similar_jobs(vec: List[float], exclude_id: Optional[str] = None, limit: int = 3) -> List[dict]:
    if len(vec) != 768:
        return []
    vec_lit = "[" + ",".join(f"{float(x):.6f}" for x in vec) + "]"
    with _conn() as conn:
        with conn.cursor() as cur:
            if exclude_id:
                cur.execute(
                    """
                    SELECT id, title, prompt, preset, status, output_url, thumbnail_url,
                           1 - (embedding <=> %s::vector) AS similarity
                    FROM jobs
                    WHERE embedding IS NOT NULL AND id != %s
                    ORDER BY embedding <=> %s::vector ASC
                    LIMIT %s
                    """,
                    (vec_lit, exclude_id, vec_lit, limit),
                )
            else:
                cur.execute(
                    """
                    SELECT id, title, prompt, preset, status, output_url, thumbnail_url,
                           1 - (embedding <=> %s::vector) AS similarity
                    FROM jobs
                    WHERE embedding IS NOT NULL
                    ORDER BY embedding <=> %s::vector ASC
                    LIMIT %s
                    """,
                    (vec_lit, vec_lit, limit),
                )
            return [dict(r) for r in cur.fetchall()]


def append_log(job_id: str, message: str):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {message}"
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT logs_json FROM jobs WHERE id = %s", (job_id,))
            row = cur.fetchone()
            if not row:
                return
            logs = json.loads(row["logs_json"] or "[]")
            logs.append(line)
            cur.execute(
                "UPDATE jobs SET logs_json = %s, updated_at = %s WHERE id = %s",
                (json.dumps(logs), time.time(), job_id),
            )


def delete_job(job_id: str) -> Optional[dict]:
    job = get_job(job_id)
    if not job:
        return None
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM jobs WHERE id = %s", (job_id,))
    return job


def upsert_beat(job_id: str, beat_index: int, **fields):
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM beats WHERE job_id = %s AND beat_index = %s", (job_id, beat_index))
            existing = cur.fetchone()
            if existing:
                if not fields:
                    return
                cols = ", ".join(f"{k} = %s" for k in fields.keys())
                vals = list(fields.values()) + [existing["id"]]
                cur.execute(f"UPDATE beats SET {cols} WHERE id = %s", vals)
            else:
                bid = uuid.uuid4().hex[:12]
                data = {"id": bid, "job_id": job_id, "beat_index": beat_index, **fields}
                cols = ", ".join(data.keys())
                ph = ", ".join(["%s"] * len(data))
                cur.execute(f"INSERT INTO beats ({cols}) VALUES ({ph})", list(data.values()))


def list_characters() -> List[dict]:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM characters ORDER BY created_at DESC")
            return [dict(r) for r in cur.fetchall()]


def create_character(name: str, description: str, style_hint: Optional[str] = None) -> dict:
    cid = uuid.uuid4().hex[:10]
    now = time.time()
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO characters (id, name, description, style_hint, created_at) VALUES (%s,%s,%s,%s,%s)",
                (cid, name, description, style_hint, now),
            )
            cur.execute("SELECT * FROM characters WHERE id = %s", (cid,))
            return dict(cur.fetchone())


def get_character(cid: str) -> Optional[dict]:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM characters WHERE id = %s", (cid,))
            r = cur.fetchone()
            return dict(r) if r else None


def delete_character(cid: str) -> bool:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM characters WHERE id = %s", (cid,))
            return cur.rowcount > 0
