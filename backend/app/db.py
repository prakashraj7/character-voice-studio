"""SQLite storage. One connection shared across threads, guarded by a lock."""

import json
import sqlite3
import threading
from contextlib import contextmanager

from .config import DB_PATH, SAMPLE_PLANNER
from .emotions import normalize

_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS characters (
  id TEXT PRIMARY KEY, ord INTEGER, name TEXT, role TEXT, look TEXT, pers TEXT, av TEXT, speaks INTEGER,
  voice_mode TEXT DEFAULT 'preset', preset TEXT, ref_file TEXT, ref_name TEXT,
  consent INTEGER DEFAULT 0, voice_ok INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS lines (
  id TEXT PRIMARY KEY, ord INTEGER, ch TEXT, text TEXT, emo TEXT, norm TEXT, del TEXT,
  status TEXT DEFAULT 'idle', ver INTEGER DEFAULT 0, approved_ver INTEGER DEFAULT 0, error TEXT
);
CREATE TABLE IF NOT EXISTS takes (
  line_id TEXT, version INTEGER, file TEXT, text TEXT, norm TEXT, del TEXT, voice TEXT,
  exaggeration REAL, cfg_weight REAL, duration_s REAL, gpu_s REAL, gpu TEXT, usd REAL, attempts INTEGER,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (line_id, version)
);
CREATE TABLE IF NOT EXISTS costs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT DEFAULT CURRENT_TIMESTAMP,
  shot_id TEXT, line_id TEXT, step TEXT, provider TEXT, detail TEXT, seconds REAL, usd REAL
);
"""

with _lock:
    _conn.executescript(SCHEMA)
    # Fine-tune values per line (NULL = use the emotion preset).
    for col in ("ex", "cfg"):
        try:
            _conn.execute(f"ALTER TABLE lines ADD COLUMN {col} REAL")
        except sqlite3.OperationalError:
            pass  # already there
    _conn.commit()


@contextmanager
def tx():
    with _lock:
        try:
            yield _conn
            _conn.commit()
        except Exception:
            _conn.rollback()
            raise


def rows(sql, args=()):
    with _lock:
        return [dict(r) for r in _conn.execute(sql, args).fetchall()]


def row(sql, args=()):
    r = rows(sql, args)
    return r[0] if r else None


def is_loaded() -> bool:
    return row("SELECT COUNT(*) AS n FROM lines")["n"] > 0


def load_planner(planner: dict, source: str):
    """Replace the project with a parsed planner. Generated audio files stay on disk."""
    with tx() as c:
        for t in ("characters", "lines", "takes", "meta"):
            c.execute(f"DELETE FROM {t}")
        for i, ch in enumerate(planner["characters"]):
            c.execute(
                "INSERT INTO characters (id, ord, name, role, look, pers, av, speaks) VALUES (?,?,?,?,?,?,?,?)",
                (ch["id"], i, ch["name"], ch["role"], ch["look"], ch["pers"], ch.get("av", "🎭"), int(ch.get("speaks", True))),
            )
        for i, ln in enumerate(planner["lines"]):
            c.execute(
                "INSERT INTO lines (id, ord, ch, text, emo, norm, del) VALUES (?,?,?,?,?,?,?)",
                (ln["id"], i, ln["ch"], ln["text"], ln["emo"], normalize(ln["emo"]), ln.get("del", "")),
            )
        meta = {"title": planner.get("title", ""), "stats": planner.get("stats", {}),
                "scenes": planner.get("scenes", {}), "source": source}
        for k, v in meta.items():
            c.execute("INSERT INTO meta (key, value) VALUES (?, ?)", (k, json.dumps(v)))


def load_sample(source="sample"):
    load_planner(json.loads(SAMPLE_PLANNER.read_text()), source)


def meta() -> dict:
    return {r["key"]: json.loads(r["value"]) for r in rows("SELECT key, value FROM meta")}


def log_cost(step, provider, detail, seconds, usd, line_id=None):
    shot_id = line_id  # dialogue IDs are shot IDs (S01_SH02)
    with tx() as c:
        c.execute(
            "INSERT INTO costs (shot_id, line_id, step, provider, detail, seconds, usd) VALUES (?,?,?,?,?,?,?)",
            (shot_id, line_id, step, provider, detail, seconds, usd),
        )
