"""SQLite storage layer for learn-memory.

Single-file local database: data/learn.db
Tables: decks, cards, reviews, profile
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "learn.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS decks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS cards (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    deck_id        INTEGER NOT NULL REFERENCES decks(id),
    front          TEXT NOT NULL,
    back           TEXT NOT NULL,
    state          TEXT NOT NULL DEFAULT 'new',      -- new | learning | mastered
    ease_factor    REAL NOT NULL DEFAULT 2.5,
    interval_days  REAL NOT NULL DEFAULT 0,
    repetitions    INTEGER NOT NULL DEFAULT 0,
    lapses         INTEGER NOT NULL DEFAULT 0,
    next_review    TEXT NOT NULL,                    -- YYYY-MM-DD
    last_review    TEXT,
    first_review_at TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_cards_due  ON cards(next_review);
CREATE INDEX IF NOT EXISTS idx_cards_deck ON cards(deck_id);

CREATE TABLE IF NOT EXISTS reviews (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id        INTEGER NOT NULL REFERENCES cards(id),
    rating         INTEGER NOT NULL,
    interval_after REAL NOT NULL,
    ef_after       REAL NOT NULL,
    reviewed_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_reviews_card ON reviews(card_id);
CREATE INDEX IF NOT EXISTS idx_reviews_time ON reviews(reviewed_at);

CREATE TABLE IF NOT EXISTS profile (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

DEFAULT_PROFILE = {
    "daily_new_limit": "20",
    "goal": "",
    "level": "",
}


def _today() -> str:
    return date.today().isoformat()


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open a connection, ensure schema exists, commit on success."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------- decks

def deck_create(conn: sqlite3.Connection, name: str) -> dict:
    name = name.strip()
    if not name:
        raise ValueError("deck name is empty")
    row = conn.execute("SELECT id, name, created_at FROM decks WHERE name = ?", (name,)).fetchone()
    if row:
        return {"deck_id": row["id"], "name": row["name"], "created": False}
    cur = conn.execute("INSERT INTO decks (name) VALUES (?)", (name,))
    return {"deck_id": cur.lastrowid, "name": name, "created": True}


def deck_list(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT d.id, d.name, d.created_at,
               COUNT(c.id) AS card_count,
               COALESCE(SUM(CASE WHEN c.next_review <= ? THEN 1 ELSE 0 END), 0) AS due_count
        FROM decks d LEFT JOIN cards c ON c.deck_id = d.id
        GROUP BY d.id ORDER BY d.id
        """,
        (_today(),),
    ).fetchall()
    return [dict(r) for r in rows]


def _deck_id(conn: sqlite3.Connection, name: str | None) -> int | None:
    if name is None:
        return None
    row = conn.execute("SELECT id FROM decks WHERE name = ?", (name.strip(),)).fetchone()
    if row is None:
        raise ValueError(f"deck not found: {name!r}")
    return row["id"]


# ---------------------------------------------------------------- cards

def card_add(conn: sqlite3.Connection, deck: str, front: str, back: str) -> dict:
    deck_id = _deck_id(conn, deck)
    if deck_id is None:
        raise ValueError("deck is required")
    front, back = front.strip(), back.strip()
    if not front or not back:
        raise ValueError("front/back must not be empty")
    cur = conn.execute(
        "INSERT INTO cards (deck_id, front, back, next_review) VALUES (?, ?, ?, ?)",
        (deck_id, front, back, _today()),
    )
    return {"card_id": cur.lastrowid, "deck": deck, "front": front, "due": _today()}


def card_add_bulk(conn: sqlite3.Connection, deck: str, cards: list[dict]) -> dict:
    deck_id = _deck_id(conn, deck)
    if deck_id is None:
        raise ValueError("deck is required")
    added, skipped = [], []
    for item in cards:
        front = str(item.get("front", "")).strip()
        back = str(item.get("back", "")).strip()
        if not front or not back:
            skipped.append({"item": item, "reason": "empty front/back"})
            continue
        cur = conn.execute(
            "INSERT INTO cards (deck_id, front, back, next_review) VALUES (?, ?, ?, ?)",
            (deck_id, front, back, _today()),
        )
        added.append({"card_id": cur.lastrowid, "front": front})
    return {"added": len(added), "skipped": len(skipped), "cards": added, "skipped_items": skipped}


def _card_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["due"] = d["next_review"] <= _today()
    return d


def due_cards(conn: sqlite3.Connection, deck: str | None = None, limit: int = 50) -> dict:
    limit = max(1, min(int(limit), 200))
    params: list[Any] = [_today()]
    sql = (
        "SELECT c.*, d.name AS deck FROM cards c JOIN decks d ON d.id = c.deck_id "
        "WHERE c.next_review <= ?"
    )
    deck_id = _deck_id(conn, deck)
    if deck_id is not None:
        sql += " AND c.deck_id = ?"
        params.append(deck_id)
    sql += " ORDER BY c.next_review ASC, c.id ASC LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    return {"today": _today(), "count": len(rows), "cards": [_card_dict(r) for r in rows]}


def get_card(conn: sqlite3.Connection, card_id: int) -> dict | None:
    row = conn.execute(
        "SELECT c.*, d.name AS deck FROM cards c JOIN decks d ON d.id = c.deck_id WHERE c.id = ?",
        (card_id,),
    ).fetchone()
    return _card_dict(row) if row else None


def submit_review(conn: sqlite3.Connection, card_id: int, rating: int) -> dict:
    """Apply SM-2 update for a card and log the review."""
    import srs

    rating = int(rating)
    if not 0 <= rating <= 5:
        raise ValueError("rating must be 0-5")
    row = conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
    if row is None:
        raise ValueError(f"card not found: {card_id}")

    upd = srs.update(
        ease_factor=row["ease_factor"],
        interval=row["interval_days"],
        repetitions=row["repetitions"],
        state=row["state"],
        lapses=row["lapses"],
        q=rating,
    )
    next_review = (date.today() + timedelta(days=int(round(upd["interval_days"])))).isoformat()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """UPDATE cards SET state=?, ease_factor=?, interval_days=?, repetitions=?,
               lapses=?, next_review=?, last_review=?,
               first_review_at = COALESCE(first_review_at, ?)
           WHERE id=?""",
        (upd["state"], upd["ease_factor"], upd["interval_days"], upd["repetitions"],
         upd["lapses"], next_review, now, now, card_id),
    )
    conn.execute(
        "INSERT INTO reviews (card_id, rating, interval_after, ef_after) VALUES (?, ?, ?, ?)",
        (card_id, rating, upd["interval_days"], upd["ease_factor"]),
    )
    card = get_card(conn, card_id)
    assert card is not None
    card["rating"] = rating
    card["next_review_in_days"] = int(round(upd["interval_days"]))
    return card


# ---------------------------------------------------------------- stats

def stats(conn: sqlite3.Connection, deck: str | None = None) -> dict:
    deck_id = _deck_id(conn, deck)
    where_clause = ""
    params: list[Any] = []
    if deck_id is not None:
        where_clause = " WHERE c.deck_id = ?"
        params.append(deck_id)

    total = conn.execute(f"SELECT COUNT(*) FROM cards c{where_clause}", params).fetchone()[0]
    states = {"new": 0, "learning": 0, "mastered": 0}
    for r in conn.execute(f"SELECT c.state, COUNT(*) n FROM cards c{where_clause} GROUP BY c.state", params):
        states[r["state"]] = r["n"]

    today = _today()
    if deck_id is None:
        today_new = conn.execute(
            "SELECT COUNT(*) FROM cards WHERE date(first_review_at) = ?", (today,)
        ).fetchone()[0]
        today_reviews = conn.execute(
            "SELECT COUNT(*) FROM reviews WHERE date(reviewed_at) = ?", (today,)
        ).fetchone()[0]
        accuracy_row = conn.execute(
            "SELECT COUNT(*) total, SUM(CASE WHEN rating >= 3 THEN 1 ELSE 0 END) ok FROM reviews"
        ).fetchone()
        review_dates = [r[0] for r in conn.execute(
            "SELECT DISTINCT date(reviewed_at) AS d FROM reviews ORDER BY d DESC"
        )]
    else:
        today_new = conn.execute(
            "SELECT COUNT(*) FROM cards c WHERE c.deck_id = ? AND date(c.first_review_at) = ?",
            (deck_id, today),
        ).fetchone()[0]
        today_reviews = conn.execute(
            "SELECT COUNT(*) FROM reviews rv JOIN cards c ON c.id = rv.card_id "
            "WHERE c.deck_id = ? AND date(rv.reviewed_at) = ?",
            (deck_id, today),
        ).fetchone()[0]
        accuracy_row = conn.execute(
            "SELECT COUNT(*) total, SUM(CASE WHEN rv.rating >= 3 THEN 1 ELSE 0 END) ok "
            "FROM reviews rv JOIN cards c ON c.id = rv.card_id WHERE c.deck_id = ?",
            (deck_id,),
        ).fetchone()
        review_dates = [r[0] for r in conn.execute(
            "SELECT DISTINCT date(rv.reviewed_at) AS d FROM reviews rv "
            "JOIN cards c ON c.id = rv.card_id WHERE c.deck_id = ? ORDER BY d DESC",
            (deck_id,),
        )]

    # streak: consecutive days with reviews ending today or yesterday
    streak = 0
    cursor = date.today()
    date_set = set(review_dates)
    if cursor.isoformat() not in date_set and (cursor - timedelta(days=1)).isoformat() in date_set:
        cursor -= timedelta(days=1)
    while cursor.isoformat() in date_set:
        streak += 1
        cursor -= timedelta(days=1)

    acc_total = accuracy_row["total"] or 0
    acc_ok = accuracy_row["ok"] or 0
    accuracy = round(acc_ok / acc_total * 100, 1) if acc_total else None

    # forecast: due counts for next 7 days
    forecast = []
    for i in range(7):
        d = (date.today() + timedelta(days=i)).isoformat()
        if deck_id is None:
            n = conn.execute("SELECT COUNT(*) FROM cards WHERE next_review = ?", (d,)).fetchone()[0]
        else:
            n = conn.execute(
                "SELECT COUNT(*) FROM cards WHERE deck_id = ? AND next_review = ?", (deck_id, d)
            ).fetchone()[0]
        forecast.append({"date": d, "due": n})

    return {
        "deck": deck or "all",
        "total_cards": total,
        "states": states,
        "today_new_learned": today_new,
        "today_reviews": today_reviews,
        "streak_days": streak,
        "accuracy_pct": accuracy,
        "reviews_total": acc_total,
        "forecast_7d": forecast,
    }


# ---------------------------------------------------------------- profile

def profile_get(conn: sqlite3.Connection) -> dict:
    rows = conn.execute("SELECT key, value FROM profile").fetchall()
    data = dict(DEFAULT_PROFILE)
    data.update({r["key"]: r["value"] for r in rows})
    data["onboarded"] = bool(data.get("goal"))
    return data


def profile_update(conn: sqlite3.Connection, fields: dict) -> dict:
    allowed = {"daily_new_limit", "goal", "level"}
    for k, v in fields.items():
        if k not in allowed:
            raise ValueError(f"unknown profile field: {k!r} (allowed: {sorted(allowed)})")
        conn.execute(
            "INSERT INTO profile (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (k, str(v)),
        )
    return profile_get(conn)


# ---------------------------------------------------------------- export / import

def export_data(conn: sqlite3.Connection, path: str | None = None) -> dict:
    import os

    if path is None:
        exports = DATA_DIR / "exports"
        exports.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = str(exports / f"learn_export_{stamp}.json")
    Path(path).parent.mkdir(parents=True, exist_ok=True)

    data = {
        "version": 1,
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "decks": [dict(r) for r in conn.execute("SELECT * FROM decks")],
        "cards": [dict(r) for r in conn.execute("SELECT * FROM cards")],
        "reviews": [dict(r) for r in conn.execute("SELECT * FROM reviews")],
        "profile": {r["key"]: r["value"] for r in conn.execute("SELECT * FROM profile")},
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return {"path": os.path.abspath(path), "decks": len(data["decks"]),
            "cards": len(data["cards"]), "reviews": len(data["reviews"])}


def import_data(conn: sqlite3.Connection, path: str) -> dict:
    """Merge export JSON into current DB. Skips duplicate cards (same deck+front+back)."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    deck_map: dict[int, int] = {}
    created_decks = 0
    for d in data.get("decks", []):
        res = deck_create(conn, d["name"])
        deck_map[d["id"]] = res["deck_id"]
        if res["created"]:
            created_decks += 1

    added_cards = skipped = 0
    for c in data.get("cards", []):
        deck_id = deck_map.get(c["deck_id"])
        if deck_id is None:
            skipped += 1
            continue
        dup = conn.execute(
            "SELECT 1 FROM cards WHERE deck_id = ? AND front = ? AND back = ?",
            (deck_id, c["front"], c["back"]),
        ).fetchone()
        if dup:
            skipped += 1
            continue
        conn.execute(
            """INSERT INTO cards (deck_id, front, back, state, ease_factor, interval_days,
                   repetitions, lapses, next_review, last_review, first_review_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (deck_id, c["front"], c["back"], c.get("state", "new"),
             c.get("ease_factor", 2.5), c.get("interval_days", 0),
             c.get("repetitions", 0), c.get("lapses", 0),
             c.get("next_review", _today()), c.get("last_review"),
             c.get("first_review_at")),
        )
        added_cards += 1

    for k, v in data.get("profile", {}).items():
        conn.execute(
            "INSERT INTO profile (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (k, str(v)),
        )

    return {"added_cards": added_cards, "skipped_cards": skipped,
            "created_decks": created_decks}
