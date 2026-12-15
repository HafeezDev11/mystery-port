"""Ranked gameplay and persistence tests using isolated SQLite files."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app import app
from leaderboard import Leaderboard, validate_name
from puzzle_data import CATEGORIES, POSITIONS, QUESTIONS
from validate_puzzle import find_layouts, position_of, prepare_rules


def correct_submission():
    layout = next(find_layouts(prepare_rules()))
    board = {category: [next(value for value, berth in values.items() if berth == position)
                        for position in POSITIONS] for category, values in layout.items()}
    answers = [board["Country of origin"][position_of(target, layout) - 1]
               for _, target in QUESTIONS]
    return {"board": board, "answers": answers}


def blank_board():
    return {category: [""] * len(POSITIONS) for category in CATEGORIES}


class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        temporary = self.enterContext(TemporaryDirectory())
        self.path = Path(temporary) / "instance" / "rankings.sqlite3"
        self.enterContext(patch.dict(app.config, LEADERBOARD_DATABASE=self.path))
        self.clock = self.enterContext(patch("leaderboard.now_ms", return_value=1_700_000_000_000))
        self.client = app.test_client()

    def start(self, name="A. Tester"):
        response = self.client.post("/investigation/start", json={"name": name})
        self.assertEqual(response.status_code, 201)
        return {"Authorization": f"Bearer {response.json['token']}"}, response.json

    def check(self, headers, payload):
        return self.client.post("/deduction/check", headers=headers, json=payload)

    def standings(self, headers=None):
        return self.client.get("/leaderboard/rankings", headers=headers).json

    def test_name_validation_and_token_authorization(self):
        self.assertEqual(validate_name("  Élodie 船  "), ("Élodie 船", "élodie 船"))
        self.assertEqual(validate_name(" Ｓtraße  Müller ")[1], "strasse müller")
        for name in ["", "  ", "x" * 31, "line\n", "a\x00b", "a\u202e", "\ud800", 42, None]:
            with self.subTest(name=name):
                self.assertEqual(self.client.post("/investigation/start", json={"name": name}).status_code, 400)
        headers, run = self.start("  Élodie 船  ")
        self.assertEqual(run["playerName"], "Élodie 船")
        self.assertEqual(run["startedAt"], self.clock.return_value)
        self.assertEqual(len(run["token"]), 64)
        self.assertFalse(self.standings(headers)["players"])
        wrong_token = {"Authorization": f"Bearer {run['id']}"}
        self.assertTrue(self.check(wrong_token, correct_submission()).json["rankedUnavailable"])
        self.assertFalse(self.standings()["players"])

    def test_only_verified_board_and_answers_and_server_penalties_enter_rankings(self):
        headers, _ = self.start()
        correct = correct_submission()
        incomplete = {**correct, "answers": ["", ""]}
        self.assertEqual(self.check(headers, incomplete).json["status"], "incomplete")
        incorrect = {**correct, "answers": list(correct["answers"])}
        incorrect["answers"][0] = next(value for value in CATEGORIES["Country of origin"]
                                       if value != correct["answers"][0])
        self.assertEqual(self.check(headers, incorrect).json["status"], "incorrect")
        self.assertEqual(self.check(headers, {**correct, "score": 1000, "elapsedSeconds": 0,
                                             "playerName": "Other", "hintsUsed": 0}).status_code, 400)
        self.assertFalse(self.standings()["players"])
        self.clock.return_value += 25_000
        result = self.check(headers, correct).json
        self.assertEqual(result["status"], "correct")
        self.assertEqual(result["ranked"]["score"], 948)
        self.assertEqual(result["ranked"]["elapsedSeconds"], 25)
        self.assertEqual(result["ranked"]["incorrectAttempts"], 1)
        self.assertEqual(result["ranked"]["playerName"], "A. Tester")
        self.clock.return_value += 40_000
        repeated = self.check(headers, correct).json["ranked"]
        self.assertEqual(repeated["completedAt"], result["ranked"]["completedAt"])
        self.assertEqual(repeated["score"], 948)
        self.assertEqual(self.standings(headers)["currentRank"], 1)
        self.assertEqual(len(self.standings()["players"]), 1)
        # Prove deduplication in storage as well as the player-facing grouped view.
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM leaderboard").fetchone()[0], 1)

    def test_hint_cache_is_canonical_and_charged_once(self):
        headers, _ = self.start()
        board = blank_board()
        options = {"headers": headers}
        first = self.client.post("/deduction/hint", json={"board": board}, **options).json
        self.assertEqual(first["status"], "useful")
        self.assertFalse(first["cached"])
        second = self.client.post("/deduction/hint", data=app.json.dumps(
            {"board": dict(reversed(list(board.items())))}, sort_keys=False),
            content_type="application/json", **options).json
        self.assertTrue(second["cached"])
        self.assertEqual(second["cells"], first["cells"])
        self.assertEqual(second["ranked"]["hintsUsed"], 1)
        result = self.check(headers, correct_submission()).json["ranked"]
        self.assertEqual(result["score"], 900)
        self.assertEqual(self.client.post("/deduction/hint", json={"board": board},
                                          **options).json["status"], "closed")

    def test_rank_order_personal_best_top_twenty_and_persistence(self):
        store = Leaderboard(self.path)

        def finish(name, elapsed, points_lost=False):
            name, key = validate_name(name)
            run = store.start(name, key)
            if points_lost:
                store.check(run["token"], "incorrect")
            self.clock.return_value += elapsed * 1000
            store.check(run["token"], "correct")
            return run

        first = finish("Élodie", 9)
        finish("élodie", 8)
        finish("Bao", 9)
        finish("Chandra", 9)
        finish("Dina", 1, points_lost=True)
        rows = Leaderboard(self.path).rankings(first["token"])
        self.assertEqual([row["player_name"] for row in rows], ["élodie", "Bao", "Chandra", "Dina"])
        self.assertTrue(rows[0]["current_player"])
        self.assertEqual(rows[0]["elapsed_seconds"], 8)
        for number in range(20):
            finish(f"Faster {number}", 0)
        result = self.standings({"Authorization": f"Bearer {first['token']}"})
        self.assertEqual(len(result["players"]), 20)
        self.assertEqual(result["currentRank"], 21)
        # Equal timestamps and elapsed times fall back to the stable investigation identifier.
        ranking = self.standings()["players"]
        with closing(sqlite3.connect(self.path)) as db, db:
            expected = db.execute("SELECT player_name FROM leaderboard WHERE elapsed_seconds = 0 "
                                  "ORDER BY investigation_id").fetchall()
        self.assertEqual([row["player_name"] for row in ranking], [name for (name,) in expected])

    def test_solver_and_unranked_check_leave_leaderboard_empty(self):
        response = self.client.post("/solver/solve", json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.check({}, correct_submission()).json["status"], "correct")
        self.assertFalse(self.standings()["players"])

    def test_unavailable_storage_preserves_manual_verification(self):
        headers, _ = self.start()
        app.config["LEADERBOARD_DATABASE"] = self.path.parent
        self.assertEqual(self.client.post("/investigation/start", json={"name": "Fallback"}).status_code, 503)
        self.assertEqual(self.client.get("/leaderboard/rankings").status_code, 503)
        self.assertEqual(self.client.post("/deduction/hint", headers=headers,
                                          json={"board": blank_board()}).status_code, 503)
        result = self.check(headers, correct_submission()).json
        self.assertEqual(result["status"], "correct")
        self.assertTrue(result["rankedUnavailable"])
        self.assertNotIn("ranked", result)

    def test_concurrent_checks_create_one_record_and_score_has_zero_floor(self):
        headers, _ = self.start()
        self.clock.return_value += 11_000_000
        payload = correct_submission()

        def submit(_):
            return app.test_client().post("/deduction/check", headers=headers, json=payload).json

        with ThreadPoolExecutor(max_workers=4) as workers:
            results = list(workers.map(submit, range(4)))
        self.assertEqual([result["ranked"]["score"] for result in results], [0] * 4)
        self.assertEqual(len({result["ranked"]["completedAt"] for result in results}), 1)
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM leaderboard").fetchone()[0], 1)

    def test_failed_leaderboard_insert_rolls_back_finalization(self):
        headers, _ = self.start()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                CREATE TRIGGER fail_insert BEFORE INSERT ON leaderboard BEGIN
                    SELECT RAISE(ABORT, 'simulated write failure');
                END
            """)
        self.assertTrue(self.check(headers, correct_submission()).json["rankedUnavailable"])
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertIsNone(db.execute("SELECT completed_at FROM investigations").fetchone()[0])
            db.execute("DROP TRIGGER fail_insert")
        self.assertEqual(self.check(headers, correct_submission()).json["ranked"]["score"], 1000)