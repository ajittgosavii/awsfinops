import aiosqlite
import json
from datetime import datetime

DB_PATH = "./dbperf.db"


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TEXT NOT NULL,
                source_format TEXT,
                db_name TEXT,
                query_count INTEGER DEFAULT 0,
                overall_severity TEXT,
                top_root_causes TEXT DEFAULT '[]',
                status TEXT DEFAULT 'running',
                result_json TEXT
            )
        """)
        await db.commit()


async def save_session(session_id: str, username: str, data: dict):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT OR REPLACE INTO sessions
               (id, username, created_at, source_format, db_name, query_count,
                overall_severity, top_root_causes, status, result_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id, username,
                datetime.utcnow().isoformat(),
                data.get("source_format", "unknown"),
                data.get("db_name"),
                len(data.get("parsed_queries", [])),
                data.get("overall_severity"),
                json.dumps(data.get("top_root_causes", [])),
                data.get("status", "completed"),
                json.dumps(data),
            ),
        )
        await db.commit()


async def get_sessions(username: str, limit: int = 30):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM sessions WHERE username = ? ORDER BY created_at DESC LIMIT ?",
            (username, limit),
        ) as cursor:
            rows = await cursor.fetchall()
            result = []
            for row in rows:
                d = dict(row)
                d["top_root_causes"] = json.loads(d.get("top_root_causes") or "[]")
                result.append(d)
            return result


async def get_session(session_id: str, username: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM sessions WHERE id = ? AND username = ?",
            (session_id, username),
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                d = dict(row)
                d["top_root_causes"] = json.loads(d.get("top_root_causes") or "[]")
                if d.get("result_json"):
                    d["result"] = json.loads(d["result_json"])
                return d
            return None


async def delete_session(session_id: str, username: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM sessions WHERE id = ? AND username = ?",
            (session_id, username),
        )
        await db.commit()
