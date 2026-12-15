"""Tests for the automatic solver page and its bounded endpoints."""

import unittest
from unittest.mock import patch

from app import app
from board_validation import check_submission
from puzzle_data import CATEGORIES, EVIDENCE, POSITIONS, QUESTIONS
from solver_engine import solve
from solver_web import BRUTE_CANDIDATES, deduction_steps
from validate_puzzle import validate_puzzle


class SolverWebTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_solver_page_does_not_contain_answers(self):
        with patch("solver_web.solve") as engine:
            response = self.client.get("/solver")
        engine.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Solve Puzzle", response.data)
        self.assertNotIn(b"Malaysian ship", response.data)
        self.assertNotIn(b"Thai ship", response.data)

    def test_solution_matches_original_rules_questions_and_trace(self):
        response = self.client.post("/solver/solve", json={})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.no_store)
        report = response.get_json()
        self.assertEqual(report["categories"], list(CATEGORIES))
        self.assertEqual([row[0] for row in report["ships"]], list(POSITIONS))
        self.assertEqual([answer["question"] for answer in report["answers"]],
                         [question for question, _ in QUESTIONS])
        self.assertEqual(report["clues_verified"], len(EVIDENCE))
        self.assertTrue(report["unique"])
        board = {
            category: [ship[index] for ship in report["ships"]]
            for index, category in enumerate(report["categories"], start=1)
        }
        origins = [answer["ship"].removesuffix(" ship") for answer in report["answers"]]
        self.assertEqual(check_submission({"board": board, "answers": origins}), "correct")
        _, expected = validate_puzzle()
        self.assertEqual([{origin} for origin in origins], expected)
        trace = solve("csp", trace_limit=2_000).trace
        self.assertEqual(report["steps"], deduction_steps(trace))
        self.assertEqual(report["steps"][0]["reason"], EVIDENCE[1][0])
        self.assertFalse(report["trace_truncated"])

    def test_comparison_reports_measured_work_and_limits(self):
        response = self.client.post("/solver/compare", json={})
        self.assertEqual(response.status_code, 200)
        brute, backtracking, csp = response.get_json()["algorithms"]
        self.assertEqual(brute["status"], "limit_reached")
        self.assertIn(brute["limit"], ("candidates", "time"))
        self.assertLessEqual(brute["metrics"]["candidates"], BRUTE_CANDIDATES)
        for row in (backtracking, csp):
            self.assertEqual(row["status"], "completed")
            self.assertEqual(row["metrics"]["valid_solutions"], 1)
        for row in (brute, backtracking, csp):
            self.assertGreater(row["metrics"]["seconds"], 0)
            self.assertNotIn("answers", row)

    def test_invalid_requests_do_not_start_an_engine(self):
        with patch("solver_web.solve") as engine:
            for endpoint in ("/solver/solve", "/solver/compare"):
                with self.subTest(endpoint=endpoint):
                    self.assertEqual(self.client.get(endpoint).status_code, 405)
                    self.assertEqual(self.client.post(endpoint, data="{}").status_code, 415)
                    self.assertEqual(self.client.post(endpoint, json=[]).status_code, 400)
                    self.assertEqual(self.client.post(endpoint, json={"trace_limit": 9999}).status_code, 400)
                    self.assertEqual(self.client.post(endpoint, data="{",
                                                     content_type="application/json").status_code, 400)
                    self.assertEqual(self.client.post(endpoint, json={"extra": "x" * 300}).status_code, 413)
        engine.assert_not_called()

    def test_solver_limit_returns_an_error_without_partial_results(self):
        interrupted = solve("csp", time_limit=0)
        with patch("solver_web.solve", return_value=interrupted):
            response = self.client.post("/solver/solve", json={})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(set(response.get_json()), {"error"})

    def test_manual_pages_and_submission_remain_available(self):
        menu = self.client.get("/")
        self.assertEqual(menu.status_code, 200)
        self.assertIn(b'href="/solver"', menu.data)
        for endpoint in ("/briefing", "/evidence", "/deduction"):
            response = self.client.get(endpoint)
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'href="/" aria-label="Mystery Port main menu"', response.data)
        payload = {
            "board": {category: [""] * len(POSITIONS) for category in CATEGORIES},
            "answers": [""] * len(QUESTIONS),
        }
        response = self.client.post("/deduction/check", json=payload)
        self.assertEqual(response.get_json()["status"], "incomplete")


if __name__ == "__main__":
    unittest.main()