"""Bounded web reports built from the existing Puzzle 2 engine."""

from dataclasses import asdict
from itertools import groupby

from flask import current_app, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from board_validation import check_submission
from puzzle_data import CATEGORIES, EVIDENCE, POSITIONS, QUESTIONS
from solver_engine import solve

TIME_LIMIT = 1.0
TRACE_LIMIT = 2_000
SEARCH_CANDIDATES = 1_000
BRUTE_CANDIDATES = 10_000


def position_list(positions):
    label = "position" if len(positions) == 1 else "positions"
    return f"{label} {', '.join(map(str, positions))}"


def deduction_steps(trace):
    reductions = (
        event for event in trace
        if event["event"] == "domain_reduction"
    )

    steps = []

    for source, events in groupby(
        reductions, key=lambda event: event["source"]
    ):
        if isinstance(source, int):
            title = f"Clue {source}"
            reason = EVIDENCE[source - 1][0]
        else:
            title = f"Distinct {source.lower()} values"
            reason = (
                "Each value in this category must occupy a different position. "
                "Only positions that still allow all five values to fit are kept."
            )

        changes = []

        for event in events:
            category, value = event["variable"]
            before = position_list(event["before"])
            after = position_list(event["after"])

            changes.append(
                f"“{value}” ({category.lower()}) is narrowed "
                f"from {before} to {after}."
            )

        steps.append({
            "title": title,
            "reason": reason,
            "changes": changes
        })

    return steps


def solution_report():
    result = solve(
        "csp",
        time_limit=TIME_LIMIT,
        candidate_limit=SEARCH_CANDIDATES,
        trace_limit=TRACE_LIMIT
    )

    if result.status == "limit_reached":
        raise TimeoutError

    if result.status != "completed" or not result.solutions:
        raise RuntimeError(
            "The solver did not return a completed solution."
        )

    solution = result.solutions[0]

    by_position = {
        category: {
            position: value
            for value, position in solution.layout[category].items()
        }
        for category in CATEGORIES
    }

    board = {
        category: [values[position] for position in POSITIONS]
        for category, values in by_position.items()
    }

    if check_submission({
        "board": board,
        "answers": list(solution.answers)
    }) != "correct":
        raise RuntimeError(
            "The displayed arrangement failed verification."
        )

    return {
        "algorithm": "Constraint satisfaction with propagation",
        "steps": deduction_steps(result.trace),
        "trace_truncated": result.trace_truncated,
        "categories": list(CATEGORIES),
        "ships": [
            [
                position,
                *(board[category][position - 1]
                  for category in CATEGORIES)
            ]
            for position in POSITIONS
        ],
        "answers": [
            {
                "question": question,
                "ship": f"{origin} ship"
            }
            for (question, _), origin
            in zip(QUESTIONS, solution.answers)
        ],
        "clues_verified": len(EVIDENCE),
        "unique": result.proves_unique,
    }


def comparison_report():
    rows = []

    for algorithm, label in (
        ("brute", "Brute force"),
        ("backtracking", "Backtracking"),
        ("csp", "CSP")
    ):
        result = solve(
            algorithm,
            time_limit=TIME_LIMIT,
            candidate_limit=(
                BRUTE_CANDIDATES
                if algorithm == "brute"
                else SEARCH_CANDIDATES
            ),
        )

        rows.append({
            "algorithm": label,
            "status": result.status,
            "limit": result.limit or None,
            "metrics": asdict(result.metrics),
        })

    return {"algorithms": rows}


def solver_action(report):
    request.max_content_length = 256

    if not request.is_json:
        return jsonify(error="Send a JSON request."), 415

    try:
        if request.get_json(silent=True) != {}:
            return jsonify(error="Send an empty JSON object."), 400

    except RequestEntityTooLarge:
        return jsonify(error="The request is too large."), 413

    try:
        response = jsonify(report())

    except TimeoutError:
        return jsonify(
            error="The search reached its execution limit. Try again."
        ), 503

    except RuntimeError:
        current_app.logger.exception(
            "Automatic solver report failed"
        )

        return jsonify(
            error="The solver could not verify a result."
        ), 500

    response.cache_control.no_store = True

    return response