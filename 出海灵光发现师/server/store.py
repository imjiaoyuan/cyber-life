"""SQLite 持久化：missions / cards / search_results / report。"""
import json
import os
import sqlite3
import threading
import time
import uuid

DB_PATH = os.environ.get("LINGGUANG_DB", os.path.join(os.path.dirname(os.path.dirname(__file__)), "data.db"))
_lock = threading.Lock()


def _conn():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with _lock, _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS missions (
              id TEXT PRIMARY KEY,
              created_at TEXT NOT NULL,
              mode TEXT NOT NULL,
              market TEXT NOT NULL,
              goal TEXT,
              depth TEXT NOT NULL DEFAULT 'standard',
              agent TEXT NOT NULL DEFAULT 'joint',
              text TEXT NOT NULL,
              paragraphs TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'running'
            );
            CREATE TABLE IF NOT EXISTS cards (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              mission_id TEXT NOT NULL,
              card_id TEXT NOT NULL,
              type TEXT NOT NULL,
              para_id TEXT NOT NULL,
              payload TEXT NOT NULL,
              primary_flag INTEGER NOT NULL DEFAULT 0,
              decision TEXT,
              UNIQUE(mission_id, card_id)
            );
            CREATE TABLE IF NOT EXISTS search_results (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              mission_id TEXT NOT NULL,
              payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reports (
              mission_id TEXT PRIMARY KEY,
              payload TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            """
        )
        columns = {row[1] for row in c.execute("PRAGMA table_info(missions)")}
        if "depth" not in columns:
            c.execute("ALTER TABLE missions ADD COLUMN depth TEXT NOT NULL DEFAULT 'standard'")
        if "agent" not in columns:
            c.execute("ALTER TABLE missions ADD COLUMN agent TEXT NOT NULL DEFAULT 'joint'")


def now_iso():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def create_mission(mode, market, goal, text, paragraphs, depth="standard", agent="joint"):
    mid = "M" + uuid.uuid4().hex[:8].upper()
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO missions(id,created_at,mode,market,goal,depth,agent,text,paragraphs,status) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (mid, now_iso(), mode, market, goal or "", depth, agent, text, json.dumps(paragraphs, ensure_ascii=False), "running"),
        )
    return mid


def save_cards(mid, cards):
    with _lock, _conn() as c:
        for card in cards:
            c.execute(
                "INSERT OR REPLACE INTO cards(mission_id,card_id,type,para_id,payload,primary_flag,decision) VALUES(?,?,?,?,?,?,NULL)",
                (
                    mid,
                    card["cardId"],
                    card["type"],
                    card["paraId"],
                    json.dumps(card, ensure_ascii=False),
                    1 if card.get("primary") else 0,
                ),
            )


def save_search(mid, payload):
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO search_results(mission_id,payload) VALUES(?,?)",
            (mid, json.dumps(payload, ensure_ascii=False)),
        )


def save_report(mid, report):
    with _lock, _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO reports(mission_id,payload,created_at) VALUES(?,?,?)",
            (mid, json.dumps(report, ensure_ascii=False), now_iso()),
        )
        c.execute("UPDATE missions SET status='done' WHERE id=?", (mid,))


def set_decision(mid, card_id, decision):
    with _lock, _conn() as c:
        cur = c.execute(
            "UPDATE cards SET decision=? WHERE mission_id=? AND card_id=?",
            (decision, mid, card_id),
        )
    return cur.rowcount > 0


def get_mission(mid):
    with _conn() as c:
        row = c.execute("SELECT * FROM missions WHERE id=?", (mid,)).fetchone()
        if not row:
            return None
        mission = dict(row)
        mission["paragraphs"] = json.loads(mission["paragraphs"])
        rows = c.execute("SELECT * FROM cards WHERE mission_id=? ORDER BY id", (mid,)).fetchall()
        cards = []
        for r in rows:
            card = json.loads(r["payload"])
            card["decision"] = r["decision"]
            cards.append(card)
        mission["cards"] = cards
        rep = c.execute("SELECT payload FROM reports WHERE mission_id=?", (mid,)).fetchone()
        mission["report"] = json.loads(rep["payload"]) if rep else None
        srow = c.execute("SELECT payload FROM search_results WHERE mission_id=? ORDER BY id DESC LIMIT 1", (mid,)).fetchone()
        mission["search"] = json.loads(srow["payload"]) if srow else None
        return mission
