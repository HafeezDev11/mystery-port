"""Enumerate all layouts for CSC510 Puzzle 2 and answer its questions."""

from itertools import permutations
from operator import eq, lt

from puzzle_data import CATEGORIES, EVIDENCE, POSITIONS, QUESTIONS

SEARCH_ORDER = ("Chimney colour", "Cargo", "Departure time", "Country of origin", "Destination")


def adjacent(left, right):
    return abs(left - right) == 1


def at_end(position):
    return position in (POSITIONS[0], POSITIONS[-1])


OPERATIONS = {
    "same": (eq, 2),
    "left_of": (lt, 2),
    "adjacent": (adjacent, 2),
    "at_end": (at_end, 1),
}


def reference_category(reference):
    if isinstance(reference, int) and reference in POSITIONS:
        return None
    if isinstance(reference, tuple) and len(reference) == 2:
        category, value = reference
        if value in CATEGORIES.get(category, ()):
            return category
    raise ValueError(f"Unknown reference: {reference!r}")


def prepare_rules():
    if set(CATEGORIES) != set(SEARCH_ORDER) or POSITIONS != (1, 2, 3, 4, 5):
        raise ValueError("Expected the five assignment categories and positions 1 to 5.")

    for category, values in CATEGORIES.items():
        if len(values) != 5 or len(set(values)) != 5:
            raise ValueError(f"{category} must contain five distinct values.")

    if len(EVIDENCE) != 17 or len(QUESTIONS) != 2:
        raise ValueError("Expected 17 clues and two questions.")

    for _, target in QUESTIONS:
        reference_category(target)

    # Evaluate each rule at the first depth where all its categories are bound.
    ready = {category: [] for category in SEARCH_ORDER}
    order = {category: index for index, category in enumerate(SEARCH_ORDER)}

    for number, (_, rules) in enumerate(EVIDENCE, start=1):
        if not rules:
            raise ValueError(f"Clue {number} has no rules.")

        for operation, *references in rules:
            try:
                if operation not in OPERATIONS or len(references) != OPERATIONS[operation][1]:
                    raise ValueError(f"Invalid rule: {operation!r}, {references!r}")

                categories = [reference_category(reference) for reference in references]

                last_category = max(
                    (category for category in categories if category is not None),
                    key=order.__getitem__,
                    default=SEARCH_ORDER[0],
                )

            except (TypeError, ValueError) as error:
                raise ValueError(f"Clue {number}: {error}") from error

            ready[last_category].append((operation, references))

    return ready


def position_of(reference, layout):
    if isinstance(reference, int):
        return reference

    category, value = reference
    return layout[category][value]


def find_layouts(ready):
    """A permutation uses each physical position once within its category."""

    permutations_of_positions = tuple(permutations(POSITIONS))
    layout = {}

    def search(index):
        if index == len(SEARCH_ORDER):
            yield layout.copy()
            return

        category = SEARCH_ORDER[index]

        for positions in permutations_of_positions:
            layout[category] = dict(zip(CATEGORIES[category], positions))

            if all(
                OPERATIONS[operation][0](
                    *(position_of(reference, layout) for reference in references)
                )
                for operation, references in ready[category]
            ):
                yield from search(index + 1)

        del layout[category]

    yield from search(0)


def validate_puzzle():
    answer_sets = [set() for _ in QUESTIONS]
    layout_count = 0

    for layout in find_layouts(prepare_rules()):
        layout_count += 1

        origins_by_position = {
            position: origin
            for origin, position in layout["Country of origin"].items()
        }

        for (_, target), answers in zip(QUESTIONS, answer_sets):
            answers.add(origins_by_position[position_of(target, layout)])

    if not layout_count:
        raise ValueError("No layout satisfies all 17 clues.")

    return layout_count, answer_sets


if __name__ == "__main__":
    try:
        count, answer_sets = validate_puzzle()

    except ValueError as error:
        raise SystemExit(f"Validation failed: {error}")

    print("Puzzle 2 validated: 5 categories, 17 clues.")
    print(f"Valid layouts: {count}")

    for (question, _), answers in zip(QUESTIONS, answer_sets):
        print(question)

        if len(answers) == 1:
            print(f"Unique answer: {next(iter(answers))} ship.")
        else:
            print(f"Possible ships: {', '.join(sorted(answers))}.")