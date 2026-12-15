"""Derive one hint from Puzzle 2 constraints and the submitted placements."""

from itertools import combinations

from puzzle_data import CATEGORIES, EVIDENCE, POSITIONS
from solver_engine import Run, SearchLimit, compile_rules, propagate

RULES = tuple(compile_rules())
CLUE_NUMBERS = tuple(range(1, len(EVIDENCE) + 1))


def read_entries(payload):
    if not isinstance(payload, dict) or set(payload) != {"board"}:
        raise ValueError

    board = payload["board"]

    if not isinstance(board, dict) or set(board) != set(CATEGORIES):
        raise ValueError

    entries = []

    for category, allowed in CATEGORIES.items():
        row = board[category]

        if not isinstance(row, list) or len(row) != len(POSITIONS):
            raise ValueError

        for position, value in zip(POSITIONS, row):

            if not isinstance(value, str) or (value and value not in allowed):
                raise ValueError

            if value:
                entries.append((category, position, value))

    return entries


def cell(category, position, value):
    return {
        "category": category,
        "position": position,
        "value": value
    }


def useful(kind, message, explanation, numbers, cells, supporting=()):
    return {
        "status": "useful",
        "hint_type": kind,
        "message": message,
        "explanation": explanation,
        "clues": [
            {
                "number": number,
                "text": EVIDENCE[number - 1][0]
            }
            for number in sorted(numbers)
        ],
        "cells": [cell(*entry) for entry in cells],
        "supporting_cells": [
            cell(*entry) for entry in supporting
        ],
    }


def reduce_board(run, numbers, entries):
    domains = {
        (category, value): set(POSITIONS)
        for category, values in CATEGORIES.items()
        for value in values
    }

    for category, position, value in entries:
        domains[category, value].intersection_update({position})

    rules = [
        rule for rule in RULES
        if rule.clue in numbers
    ]

    return domains if propagate(run, rules, domains) else None


def trim(items, still_proves):
    """Discard assumptions whose absence leaves the same proof valid."""

    remaining = tuple(items)

    for item in items:

        trial = tuple(
            value for value in remaining
            if value != item
        )

        if still_proves(trial):
            remaining = trial

    return remaining


def first_placement(domains, entries):
    assigned = {
        (category, value)
        for category, _, value in entries
    }

    for (category, value), domain in domains.items():

        if len(domain) == 1 and (category, value) not in assigned:
            return category, next(iter(domain)), value

    return None


def placement_is_forced(domains, target):
    category, position, value = target

    return (
        domains is not None
        and domains[category, value] == {position}
    )


def derive_hint(run, entries):
    seen = {}

    # Detect duplicate values within the same category.

    for category, position, value in entries:

        key = (category, value)

        if key in seen:

            return useful(
                "contradiction",
                "Review two entries in the same category.",
                f"“{value}” can occupy only one position in the {category.lower()} row.",
                (),
                [
                    (category, seen[key], value),
                    (category, position, value)
                ],
            )

        seen[key] = position

    # Apply all original puzzle constraints.

    full = reduce_board(run, CLUE_NUMBERS, entries)

    # Identify contradictory assignments.

    if full is None:

        def contradicts(trial):
            return reduce_board(run, trial, entries) is None

        numbers = min(
            trim(CLUE_NUMBERS, contradicts),
            trim(CLUE_NUMBERS[::-1], contradicts),
            key=len
        )

        conflict = trim(
            entries,
            lambda trial: reduce_board(run, numbers, trial) is None
        )

        return useful(
            "contradiction",
            "Review the conflicting entries.",
            "Keeping these entries and applying the cited clues with the distinct-position rule "
            "leaves a value without a legal position or a category without a legal arrangement.",
            numbers,
            conflict,
        )

    # Find an unassigned value with only one possible position.

    target = first_placement(full, entries)

    if target is None:

        return {
            "status": "no_hint",
            "message": "No useful placement is available for this board."
        }

    # Prefer deductions supported by one or two clues.

    small_sets = (
        (number,) for number in CLUE_NUMBERS
    )

    for trial in (*small_sets, *combinations(CLUE_NUMBERS, 2)):

        direct = reduce_board(run, trial, entries)

        placement = first_placement(direct, entries)

        if placement is not None:
            target, candidates = placement, trial
            break

    else:
        candidates = CLUE_NUMBERS

    # Remove unnecessary clues from the deduction.

    numbers = trim(
        candidates,
        lambda trial: placement_is_forced(
            reduce_board(run, trial, entries),
            target
        )
    )

    # Identify the player's entries supporting the deduction.

    supporting = trim(
        entries,
        lambda trial: placement_is_forced(
            reduce_board(run, numbers, trial),
            target
        )
    )

    category, position, value = target

    alternatives = ", ".join(
        str(other)
        for other in POSITIONS
        if other != position
    )

    basis = (
        "the cited evidence and the distinct-position rule"
        if numbers
        else "the distinct-position rule"
    )

    return useful(
        "deduction",
        f"Consider {category.lower()} at position {position}.",
        f"Apply {basis} to the current possibilities, using any supporting entries shown. "
        f"Positions {alternatives} are eliminated for “{value}”, leaving position {position}.",
        numbers,
        [target],
        supporting,
    )


def get_hint(payload, *, time_limit=0.75):

    try:
        entries = read_entries(payload)

    except ValueError:

        return {
            "status": "invalid",
            "message": "Send one valid row per category. Empty cells are allowed."
        }

    try:

        return derive_hint(
            Run(None, time_limit, 0),
            entries
        )

    except SearchLimit:

        return {
            "status": "unavailable",
            "message": "The hint search timed out. Please try again."
        }