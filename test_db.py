"""Unit tests for the storage layer. Run: python -m unittest test_db -v

Each test gets an isolated temp directory; db.DATA_DIR / db.DB_PATH are
monkeypatched so the real database is never touched.
"""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import db


class DBTestCase(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self._orig_data, self._orig_db = db.DATA_DIR, db.DB_PATH
        db.DATA_DIR = Path(self.tmp.name) / "data"
        db.DB_PATH = db.DATA_DIR / "learn.db"
        self._cm = db.connect()
        self.conn = self._cm.__enter__()

    def tearDown(self) -> None:
        self._cm.__exit__(None, None, None)
        db.DATA_DIR, db.DB_PATH = self._orig_data, self._orig_db
        self.tmp.cleanup()


class TestCards(DBTestCase):

    def test_card_dedupe(self):
        db.deck_create(self.conn, "d")
        first = db.card_add(self.conn, "d", "abandon", "放弃")
        again = db.card_add(self.conn, "d", "abandon", "放弃")
        self.assertTrue(first["created"])
        self.assertFalse(again["created"])
        self.assertTrue(again["duplicate"])
        self.assertEqual(first["card_id"], again["card_id"])

    def test_card_rejects_identical_sides(self):
        db.deck_create(self.conn, "d")
        with self.assertRaises(ValueError):
            db.card_add(self.conn, "d", "same", "same")

    def test_card_rejects_answer_leak(self):
        db.deck_create(self.conn, "d")
        with self.assertRaises(ValueError):
            db.card_add(self.conn, "d", "意思是放弃的单词", "放弃")

    def test_bulk_skips_invalid(self):
        db.deck_create(self.conn, "d")
        res = db.card_add_bulk(self.conn, "d", [
            {"front": "x", "back": "x"},
            {"front": "f1", "back": "b1"},
        ])
        self.assertEqual(res["added"], 1)
        self.assertEqual(res["skipped"], 1)

    def test_card_accepts_short_back(self):
        # one-character answers must not trip the leak check
        db.deck_create(self.conn, "d")
        res = db.card_add(self.conn, "d", "1+1=?", "2")
        self.assertTrue(res["created"])


class TestDueBudget(DBTestCase):

    def test_budget_enforced(self):
        db.deck_create(self.conn, "d")
        db.profile_update(self.conn, {"daily_new_limit": 2})
        for i in range(3):
            db.card_add(self.conn, "d", f"f{i}", f"b{i}")
        res = db.due_cards(self.conn)
        self.assertEqual(res["count"], 2)
        self.assertEqual(res["new_total"], 3)
        self.assertEqual(res["new_budget_left"], 2)
        self.assertTrue(res["truncated"])

    def test_budget_exhausted_by_today_learning(self):
        db.deck_create(self.conn, "d")
        db.profile_update(self.conn, {"daily_new_limit": 1})
        c = db.card_add(self.conn, "d", "f", "b")
        db.submit_review(self.conn, c["card_id"], 5)  # learned today
        c2 = db.card_add(self.conn, "d", "f2", "b2")
        res = db.due_cards(self.conn)
        self.assertEqual(res["new_budget_left"], 0)
        ids = [x["id"] for x in res["cards"]]
        self.assertNotIn(c2["card_id"], ids)


class TestLearningSteps(DBTestCase):

    def _new_card(self, front="f"):
        db.deck_create(self.conn, "d")
        return db.card_add(self.conn, "d", front, "b")["card_id"]

    def test_low_rating_schedules_retry_in_10_minutes(self):
        cid = self._new_card()
        res = db.submit_review(self.conn, cid, 2)
        self.assertTrue(res["learning_step_retry"])
        self.assertEqual(res["learning_step"], 1)
        self.assertEqual(res["lapses"], 0)  # learning-phase misses don't count
        when = datetime.strptime(res["next_review_at"], "%Y-%m-%d %H:%M:%S")
        self.assertGreater(when, datetime.now() + timedelta(minutes=9))
        self.assertLess(when, datetime.now() + timedelta(minutes=11))

    def test_pass_graduates_to_day_schedule(self):
        cid = self._new_card()
        db.submit_review(self.conn, cid, 2)
        res = db.submit_review(self.conn, cid, 5)
        self.assertFalse(res["learning_step_retry"])
        self.assertEqual(res["learning_step"], 0)
        self.assertEqual(res["interval_days"], 1.0)
        self.assertNotIn(":", res["next_review_at"])  # day format

    def test_retry_cap_falls_back_to_sm2(self):
        cid = self._new_card()
        for _ in range(db.MAX_LEARNING_STEPS):
            res = db.submit_review(self.conn, cid, 2)
        self.assertEqual(res["learning_step"], db.MAX_LEARNING_STEPS)
        res = db.submit_review(self.conn, cid, 2)  # one more low rating
        self.assertFalse(res["learning_step_retry"])
        self.assertEqual(res["learning_step"], 0)
        self.assertNotIn(":", res["next_review_at"])
        self.assertEqual(res["lapses"], 1)

    def test_retry_card_appears_in_due_after_window(self):
        cid = self._new_card()
        db.submit_review(self.conn, cid, 2)
        # not due yet (10 minutes away)
        ids = [c["id"] for c in db.due_cards(self.conn)["cards"]]
        self.assertNotIn(cid, ids)
        # pretend 11 minutes passed
        past = (datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute("UPDATE cards SET next_review = ? WHERE id = ?", (past, cid))
        ids = [c["id"] for c in db.due_cards(self.conn)["cards"]]
        self.assertIn(cid, ids)


class TestIdempotency(DBTestCase):

    def test_same_key_applies_once(self):
        db.deck_create(self.conn, "d")
        cid = db.card_add(self.conn, "d", "f", "b")["card_id"]
        first = db.submit_review(self.conn, cid, 5, idempotency_key="k1")
        replay = db.submit_review(self.conn, cid, 5, idempotency_key="k1")
        self.assertTrue(replay["idempotent_replay"])
        self.assertAlmostEqual(first["ease_factor"], 2.6)
        # EF advanced exactly once
        self.assertAlmostEqual(replay["ease_factor"], 2.6)
        n = self.conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
        self.assertEqual(n, 1)

    def test_different_keys_both_apply(self):
        db.deck_create(self.conn, "d")
        cid = db.card_add(self.conn, "d", "f", "b")["card_id"]
        db.submit_review(self.conn, cid, 5, idempotency_key="a")
        db.submit_review(self.conn, cid, 5, idempotency_key="b")
        n = self.conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
        self.assertEqual(n, 2)


class TestMigration(DBTestCase):

    def test_v1_database_upgrades_to_v2(self):
        # tear down the v2 db created in setUp, build a v1 db by hand
        self._cm.__exit__(None, None, None)
        import shutil
        shutil.rmtree(db.DATA_DIR, ignore_errors=True)
        db.DATA_DIR.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db.DB_PATH)
        conn.executescript("""
        CREATE TABLE decks (id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
        CREATE TABLE cards (id INTEGER PRIMARY KEY AUTOINCREMENT,
            deck_id INTEGER NOT NULL, front TEXT NOT NULL, back TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'new', ease_factor REAL NOT NULL DEFAULT 2.5,
            interval_days REAL NOT NULL DEFAULT 0, repetitions INTEGER NOT NULL DEFAULT 0,
            lapses INTEGER NOT NULL DEFAULT 0,
            learning_step INTEGER NOT NULL DEFAULT 0,
            next_review TEXT NOT NULL, last_review TEXT, first_review_at TEXT,
            created_at TEXT NOT NULL);
        CREATE TABLE reviews (id INTEGER PRIMARY KEY AUTOINCREMENT,
            card_id INTEGER NOT NULL, rating INTEGER NOT NULL,
            interval_after REAL NOT NULL, ef_after REAL NOT NULL,
            reviewed_at TEXT NOT NULL);
        CREATE TABLE profile (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        INSERT INTO decks (name, created_at) VALUES ('old', '2026-01-01 00:00:00');
        INSERT INTO cards (deck_id, front, back, next_review, created_at)
            VALUES (1, 'f', 'b', '2026-01-02', '2026-01-01 00:00:00');
        INSERT INTO reviews (card_id, rating, interval_after, ef_after, reviewed_at)
            VALUES (1, 5, 1.0, 2.6, '2026-01-01 00:01:00');
        PRAGMA user_version = 1;
        """)
        conn.commit()
        conn.close()

        self._cm = db.connect()
        self.conn = self._cm.__enter__()
        ver = self.conn.execute("PRAGMA user_version").fetchone()[0]
        self.assertEqual(ver, 2)
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(reviews)")}
        self.assertIn("idempotency_key", cols)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0], 1)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0], 1)


class TestExportImport(DBTestCase):

    def test_roundtrip_into_fresh_db(self):
        db.deck_create(self.conn, "d")
        db.card_add(self.conn, "d", "f", "b")
        out = db.export_data(self.conn, str(Path(self.tmp.name) / "backup.json"))
        self.assertEqual(out["cards"], 1)

        # fresh database in another directory
        other = tempfile.TemporaryDirectory()
        try:
            db.DATA_DIR = Path(other.name)
            db.DB_PATH = db.DATA_DIR / "learn.db"
            with db.connect() as conn2:
                res = db.import_data(conn2, out["path"])
                self.assertEqual(res["added_cards"], 1)
                self.assertEqual(conn2.execute("SELECT COUNT(*) FROM cards").fetchone()[0], 1)
            # importing again dedupes
            with db.connect() as conn3:
                res = db.import_data(conn3, out["path"])
                self.assertEqual(res["added_cards"], 0)
                self.assertEqual(res["skipped_cards"], 1)
        finally:
            db.DATA_DIR, db.DB_PATH = self._orig_data, self._orig_db
            # tearDown's temporary dir mapping is restored by reassignment below
            db.DATA_DIR = Path(self.tmp.name) / "data"
            db.DB_PATH = db.DATA_DIR / "learn.db"
            other.cleanup()


class TestProfileAndHistory(DBTestCase):

    def test_profile_int(self):
        prof = db.profile_get(self.conn)
        self.assertIsInstance(prof["daily_new_limit"], int)
        db.profile_update(self.conn, {"daily_new_limit": "15"})
        self.assertEqual(db.profile_get(self.conn)["daily_new_limit"], 15)

    def test_history_records_each_review(self):
        db.deck_create(self.conn, "d")
        cid = db.card_add(self.conn, "d", "f", "b")["card_id"]
        db.submit_review(self.conn, cid, 5)
        db.submit_review(self.conn, cid, 2)
        h = db.history_get(self.conn, cid)
        self.assertEqual(h["review_count"], 2)
        self.assertEqual([r["rating"] for r in h["reviews"]], [5, 2])
        self.assertEqual(h["lapses"], 1)


if __name__ == "__main__":
    unittest.main()
