"""Tests for the three offline Puzzle 2 algorithms."""

import unittest

from puzzle_data import CATEGORIES, EVIDENCE, POSITIONS
from solver_engine import (
    Run, backtracking, brute_force, compile_rules, csp_search, propagate, solve,
    verified_solution,
)
from validate_puzzle import find_layouts, prepare_rules, validate_puzzle


def fresh_domains():
    return {
        (category, value): set(POSITIONS)
        for category, values in CATEGORIES.items()
        for value in values
    }


class SolverEngineTests(unittest.TestCase):

    def test_exhaustive_solvers_match_existing_validator(self):
        expected = list(find_layouts(prepare_rules()))
        count, answer_sets = validate_puzzle()

        self.assertEqual(count, 1)

        for algorithm in ("backtracking", "csp"):
            with self.subTest(algorithm=algorithm):
                result = solve(algorithm)

                self.assertTrue(result.proves_unique)
                self.assertEqual(result.metrics.valid_solutions, count)
                self.assertEqual(
                    [solution.layout for solution in result.solutions],
                    expected
                )
                self.assertEqual(
                    [{answer} for answer in result.solutions[0].answers],
                    answer_sets
                )
                self.assertGreater(result.metrics.evaluations, 0)
                self.assertEqual(result.trace, [])

    def test_brute_force_checks_every_candidate_in_a_small_slice(self):
        expected = next(find_layouts(prepare_rules()))
        run = Run(None, None, 0)

        run.orders = tuple(
            dict.fromkeys(tuple(row.values()) for row in expected.values())
        )

        brute_force(run, compile_rules())

        self.assertEqual(
            run.metrics.candidates,
            len(run.orders) ** len(CATEGORIES)
        )
        self.assertEqual(run.metrics.nodes, run.metrics.candidates)
        self.assertEqual(run.metrics.backtracks, 0)
        self.assertEqual(run.layouts, [expected])

        verified_solution(run.layouts[0])

    def test_candidate_and_time_interruptions(self):
        result = solve("brute", candidate_limit=9, trace_limit=100)

        self.assertEqual(
            (result.status, result.limit),
            ("limit_reached", "candidates")
        )
        self.assertEqual(
            (result.metrics.nodes, result.metrics.candidates),
            (9, 9)
        )
        self.assertEqual(result.trace[-1]["event"], "search_limit_reached")
        self.assertFalse(result.proves_unique)

        for algorithm in ("brute", "backtracking", "csp"):
            with self.subTest(algorithm=algorithm):
                result = solve(algorithm, time_limit=0, trace_limit=4)

                self.assertEqual(
                    (result.status, result.limit),
                    ("limit_reached", "time")
                )
                self.assertEqual(
                    result.trace[-1]["event"],
                    "search_limit_reached"
                )
                self.assertEqual(result.metrics.candidates, 0)
                self.assertFalse(result.proves_unique)

    def test_a_witness_before_a_limit_does_not_prove_uniqueness(self):
        run = Run(None, None, 0)
        candidates_at_solution = []
        record = run.found

        def record_candidate(layout):
            candidates_at_solution.append(run.metrics.candidates)
            record(layout)

        run.found = record_candidate

        backtracking(run, compile_rules())

        result = solve(
            "backtracking",
            candidate_limit=candidates_at_solution[0]
        )

        self.assertEqual(result.status, "limit_reached")
        self.assertEqual(result.metrics.valid_solutions, 1)
        self.assertFalse(result.proves_unique)

    def test_invalid_constraints(self):
        for clause in (
            ("unknown", 1),
            ("same", 1),
            ("same", 1, 6),
            ("same", ("Cargo", "unknown"), 1),
            ("at_end", True),
        ):
            with self.subTest(clause=clause), self.assertRaisesRegex(
                ValueError, "Clue 1"
            ):
                compile_rules((("Test fixture", (clause,)),))

    def test_inconsistent_domains(self):
        cargo = [("Cargo", value) for value in CATEGORIES["Cargo"]]

        for empty in (False, True):
            with self.subTest(empty=empty):
                domains = fresh_domains()

                domains[cargo[0]] = set() if empty else {1}
                domains[cargo[1]] = {1}

                run = Run(None, None, 20)

                self.assertFalse(propagate(run, [], domains))
                self.assertEqual(
                    run.trace[-1]["event"],
                    "branch_rejection"
                )

    def test_all_different_prunes_a_hall_set(self):
        domains = fresh_domains()

        first, second, *rest = [
            ("Cargo", value) for value in CATEGORIES["Cargo"]
        ]

        domains[first] = domains[second] = {1, 2}

        run = Run(None, None, 0)

        self.assertTrue(propagate(run, [], domains))
        self.assertTrue(
            all(domains[variable] == {3, 4, 5} for variable in rest)
        )
        self.assertEqual(run.metrics.domain_reductions, 6)

    def test_mrv_and_backtracking_with_one_clue_omitted_in_fixture(self):
        fixture = [
            clue for number, clue in enumerate(EVIDENCE, start=1)
            if number != 4
        ]

        run = Run(None, None, 20_000)

        csp_search(run, compile_rules(fixture))

        self.assertGreater(run.metrics.nodes, 1)
        self.assertGreater(run.metrics.backtracks, 0)
        self.assertTrue(
            any(event.get("reason") == "mrv" for event in run.trace)
        )

    def test_trace_limit_does_not_change_deterministic_search_counts(self):
        plain = solve("csp")
        traced = solve("csp", trace_limit=3)

        self.assertEqual(len(traced.trace), 3)
        self.assertEqual(traced.trace[0]["event"], "initialization")
        self.assertTrue(traced.trace_truncated)
        self.assertEqual(plain.solutions, traced.solutions)

        for key in vars(plain.metrics).keys() - {"seconds"}:
            self.assertEqual(
                getattr(plain.metrics, key),
                getattr(traced.metrics, key)
            )

    def test_verifier_rejects_non_permutation(self):
        layout = next(find_layouts(prepare_rules()))
        row = layout["Cargo"]

        first, second = tuple(row)[:2]
        row[first] = row[second]

        with self.assertRaises(RuntimeError):
            verified_solution(layout)


if __name__ == "__main__":
    unittest.main()