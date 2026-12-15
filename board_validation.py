"""Check a player's submitted layout using the existing puzzle rules."""

from puzzle_data import CATEGORIES, EVIDENCE, POSITIONS, QUESTIONS
from validate_puzzle import OPERATIONS, position_of

ORIGINS = CATEGORIES["Country of origin"]


def check_submission(payload):
    if not isinstance(payload, dict) or set(payload) != {"board", "answers"}:
        return "invalid"

    board, answers = payload["board"], payload["answers"]

    if not isinstance(board, dict) or set(board) != set(CATEGORIES):
        return "invalid"

    if not isinstance(answers, list) or len(answers) != len(QUESTIONS):
        return "invalid"

    if any(answer != "" and answer not in ORIGINS for answer in answers):
        return "invalid"

    layout = {}

    for category, allowed in CATEGORIES.items():
        row = board[category]

        if not isinstance(row, list) or len(row) != len(POSITIONS):
            return "invalid"

        placed = {}

        for position, value in zip(POSITIONS, row):
            if value == "":
                continue

            if not isinstance(value, str) or value not in allowed or value in placed:
                return "invalid"

            placed[value] = position

        layout[category] = placed

    if "" in answers or any(len(placed) != len(POSITIONS) for placed in layout.values()):
        return "incomplete"

    for _, rules in EVIDENCE:
        for operation, *references in rules:
            compare, _ = OPERATIONS[operation]

            if not compare(*(position_of(reference, layout) for reference in references)):
                return "incorrect"

    for answer, (_, target) in zip(answers, QUESTIONS):
        if layout["Country of origin"][answer] != position_of(target, layout):
            return "incorrect"

    return "correct"