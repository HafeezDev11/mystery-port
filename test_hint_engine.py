"""Check the hint proofs and HTTP contract against the original puzzle."""

import unittest

from app import app
from hint_engine import get_hint, reduce_board
from puzzle_data import CATEGORIES, EVIDENCE, POSITIONS
from solver_engine import Run
from validate_puzzle import find_layouts, prepare_rules


def blank_board():
    return {
        category: [""] * len(POSITIONS)
        for category in CATEGORIES
    }


def place(board, category, position, value):
    board[category][position - 1] = value


def entries(cells):
    return [
        (cell["category"], cell["position"], cell["value"])
        for cell in cells
    ]


class HintTests(unittest.TestCase):

    def assert_proof(self, board, hint):

        self.assertEqual(hint["status"], "useful")

        numbers = [
            clue["number"]
            for clue in hint["clues"]
        ]

        self.assertEqual(hint["clues"], [
            {
                "number": number,
                "text": EVIDENCE[number - 1][0]
            }
            for number in numbers
        ])

        layouts = list(find_layouts(prepare_rules()))

        run = Run(None, 1, 0)

        if hint["hint_type"] == "deduction":

            self.assertEqual(len(hint["cells"]), 1)

            (category, position, value), = entries(
                hint["cells"]
            )

            supporting = entries(
                hint["supporting_cells"]
            )

            self.assertEqual(
                board[category][position - 1],
                ""
            )

            for name, index, used in supporting:

                self.assertEqual(
                    board[name][index - 1],
                    used
                )

            self.assertEqual(
                reduce_board(
                    run,
                    numbers,
                    supporting
                )[category, value],
                {position}
            )

            for number in numbers:

                weaker = reduce_board(
                    run,
                    [n for n in numbers if n != number],
                    supporting
                )

                self.assertNotEqual(
                    weaker[category, value],
                    {position}
                )

            self.assertTrue(
                all(
                    layout[category][value] == position
                    for layout in layouts
                )
            )

        else:

            conflict = entries(hint["cells"])

            for category, position, value in conflict:

                self.assertEqual(
                    board[category][position - 1],
                    value
                )

            self.assertIsNone(
                reduce_board(run, numbers, conflict)
            )

            for number in numbers:

                self.assertIsNotNone(
                    reduce_board(
                        run,
                        [n for n in numbers if n != number],
                        conflict
                    )
                )


    def test_empty_board_direct_clue_is_deterministic(self):

        board = blank_board()

        hint = get_hint({"board": board})

        self.assertEqual(
            hint,
            get_hint({"board": board})
        )

        self.assertEqual(
            [clue["number"] for clue in hint["clues"]],
            [2]
        )

        self.assert_proof(board, hint)

        self.assertEqual(board, blank_board())


    def test_valid_partial_board_has_a_supported_multiple_clue_deduction(self):

        board = blank_board()

        for entry in (
            ("Chimney colour", 3, "black"),
            ("Departure time", 3, "eight o'clock"),
            ("Destination", 1, "Bangkok"),
            ("Cargo", 3, "tea"),
        ):

            place(board, *entry)

        hint = get_hint({"board": board})

        self.assertGreater(
            len(hint["clues"]),
            1
        )

        self.assert_proof(board, hint)


    def test_multiple_clue_contradiction(self):

        board = blank_board()

        place(
            board,
            "Country of origin",
            3,
            "Chinese"
        )

        hint = get_hint({"board": board})

        self.assertEqual(
            hint["hint_type"],
            "contradiction"
        )

        self.assertEqual(
            [clue["number"] for clue in hint["clues"]],
            [2, 3, 13]
        )

        self.assert_proof(board, hint)


    def test_duplicate_values_use_distinctness_without_a_clue(self):

        board = blank_board()

        place(board, "Cargo", 1, "coffee")
        place(board, "Cargo", 2, "coffee")

        hint = get_hint({"board": board})

        self.assertEqual(
            hint["hint_type"],
            "contradiction"
        )

        self.assertEqual(hint["clues"], [])

        self.assertEqual(
            len(hint["cells"]),
            2
        )

        self.assert_proof(board, hint)


    def test_complete_layout_has_no_hint_and_timeout_has_no_proof(self):

        layout = next(
            find_layouts(prepare_rules())
        )

        board = {
            category: sorted(values, key=values.get)
            for category, values in layout.items()
        }

        self.assertEqual(
            get_hint({"board": board})["status"],
            "no_hint"
        )

        self.assertEqual(
            get_hint(
                {"board": blank_board()},
                time_limit=0
            )["status"],
            "unavailable"
        )


    def test_endpoint_rejects_malformed_requests_and_returns_only_one_deduction(self):

        with app.test_client() as client:

            self.assertEqual(
                client.get("/deduction/hint").status_code,
                405
            )

            self.assertEqual(
                client.post(
                    "/deduction/hint",
                    data="{}"
                ).status_code,
                415
            )

            self.assertEqual(
                client.post(
                    "/deduction/hint",
                    json={"board": "x" * 4200}
                ).status_code,
                413
            )

            board = blank_board()

            board["Cargo"][0] = "unknown"

            for payload in (
                [],
                {},
                {"board": board},
                {"board": {"Cargo": []}}
            ):

                self.assertEqual(
                    client.post(
                        "/deduction/hint",
                        json=payload
                    ).status_code,
                    400
                )

            board = blank_board()

            response = client.post(
                "/deduction/hint",
                json={"board": board}
            )

            self.assertEqual(
                response.status_code,
                200
            )

            self.assertTrue(
                response.cache_control.no_store
            )

            self.assertEqual(
                set(response.json),
                {
                    "status",
                    "hint_type",
                    "message",
                    "explanation",
                    "clues",
                    "cells",
                    "supporting_cells"
                }
            )

            self.assert_proof(
                board,
                response.json
            )


if __name__ == "__main__":
    unittest.main()