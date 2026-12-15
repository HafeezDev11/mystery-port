"""Offline solvers for CSC510 Puzzle 2. Nothing here is exposed by Flask."""

from dataclasses import dataclass
from itertools import permutations, product
from math import isfinite
from time import perf_counter

from board_validation import check_submission
from puzzle_data import CATEGORIES, EVIDENCE, POSITIONS, QUESTIONS
from validate_puzzle import OPERATIONS, SEARCH_ORDER, position_of, reference_category


@dataclass(frozen=True)
class Rule:
    clue: int
    operation: str
    references: tuple


@dataclass
class Metrics:
    seconds: float = 0.0
    nodes: int = 0
    candidates: int = 0
    evaluations: int = 0
    backtracks: int = 0
    domain_reductions: int = 0
    valid_solutions: int = 0


@dataclass
class Solution:
    layout: dict
    answers: tuple


@dataclass
class SearchResult:
    status: str
    limit: str
    metrics: Metrics
    solutions: list
    trace: list
    trace_truncated: bool

    @property
    def proves_unique(self):
        return self.status == "completed" and len(self.solutions) == 1


def compile_rules(evidence=EVIDENCE):
    """Validate references and operations, preserving their clue numbers."""
    rules = []
    for number, (_, clauses) in enumerate(evidence, start=1):
        if not clauses:
            raise ValueError(f"Clue {number} has no rules.")
        for clause in clauses:
            try:
                operation, *references = clause
                if operation not in OPERATIONS or len(references) != OPERATIONS[operation][1]:
                    raise ValueError(f"Invalid operation or arity: {clause!r}")
                for reference in references:
                    if isinstance(reference, bool):
                        raise ValueError("A position cannot be a boolean.")
                    reference_category(reference)
            except (TypeError, ValueError) as error:
                raise ValueError(f"Clue {number}: {error}") from error
            rules.append(Rule(number, operation, tuple(references)))
    return rules


class SearchLimit(Exception):
    """Internal signal for a timed or candidate-limited stop."""


class Run:
    def __init__(self, candidate_limit, time_limit, trace_limit):
        self.candidate_limit = candidate_limit
        self.time_limit = time_limit
        self.trace_limit = trace_limit
        self.trace = []
        self.trace_truncated = False
        self.metrics = Metrics()
        self.layouts = []
        self.orders = tuple(permutations(POSITIONS))
        self.started = perf_counter()

    def emit(self, event, **fields):
        if len(self.trace) < self.trace_limit:
            self.trace.append({"event": event, **fields})
        elif self.trace_limit:
            self.trace_truncated = True

    def poll(self):
        if self.time_limit is not None and perf_counter() - self.started >= self.time_limit:
            raise SearchLimit("time")

    def candidate(self):
        self.poll()
        if self.candidate_limit is not None and self.metrics.candidates >= self.candidate_limit:
            raise SearchLimit("candidates")
        self.metrics.candidates += 1

    def evaluate(self, rule, positions):
        self.metrics.evaluations += 1
        compare, _ = OPERATIONS[rule.operation]
        passed = compare(*positions)
        if self.trace_limit:
            self.emit(
                "constraint_evaluation", clue=rule.clue, operation=rule.operation,
                positions=list(positions), passed=passed,
            )
        return passed

    def accepts(self, rules, layout):
        for rule in rules:
            if not self.evaluate(rule, [position_of(ref, layout) for ref in rule.references]):
                if self.trace_limit:
                    self.emit("branch_rejection", clue=rule.clue)
                return False
        return True

    def found(self, layout):
        self.layouts.append(layout.copy())
        self.metrics.valid_solutions += 1
        if self.trace_limit:
            self.emit("solution_found", layout=layout.copy(), candidate=self.metrics.candidates)


def brute_force(run, rules):
    for orders in product(run.orders, repeat=len(SEARCH_ORDER)):
        run.candidate()
        run.metrics.nodes += 1
        layout = {
            category: dict(zip(CATEGORIES[category], order))
            for category, order in zip(SEARCH_ORDER, orders)
        }
        if run.trace_limit:
            run.emit("variable_assignment", layout=layout)
        if run.accepts(rules, layout):
            run.found(layout)


def backtracking(run, rules):
    order = {category: index for index, category in enumerate(SEARCH_ORDER)}
    ready = {category: [] for category in SEARCH_ORDER}
    for rule in rules:
        last = max(
            (ref[0] for ref in rule.references if isinstance(ref, tuple)),
            key=order.__getitem__, default=SEARCH_ORDER[0],
        )
        ready[last].append(rule)

    layout = {}

    def search(depth):
        category = SEARCH_ORDER[depth]
        complete = depth == len(SEARCH_ORDER) - 1
        for positions in run.orders:
            if complete:
                run.candidate()
            else:
                run.poll()
            run.metrics.nodes += 1
            layout[category] = dict(zip(CATEGORIES[category], positions))
            if run.trace_limit:
                run.emit("variable_assignment", category=category, positions=layout[category])
            if run.accepts(ready[category], layout):
                if complete:
                    run.found(layout)
                else:
                    search(depth + 1)
            del layout[category]
            run.metrics.backtracks += 1
            if run.trace_limit:
                run.emit("backtracking", category=category, depth=depth)

    run.poll()
    run.metrics.nodes += 1
    search(0)


def reduce_domain(run, domains, variable, supported, source):
    previous = domains[variable]
    if previous == supported:
        return False
    domains[variable] = supported
    run.metrics.domain_reductions += len(previous) - len(supported)
    if run.trace_limit:
        run.emit("domain_reduction", variable=variable, source=source,
                 before=sorted(previous), after=sorted(supported))
        if len(supported) == 1:
            run.emit("variable_assignment", variable=variable,
                     position=next(iter(supported)), reason="propagation")
    return True


def clue_supports(run, rule, domains):
    variables = tuple(dict.fromkeys(ref for ref in rule.references if isinstance(ref, tuple)))
    supports = {variable: set() for variable in variables}
    passed = False
    for values in product(*(sorted(domains[var]) for var in variables)):
        assignment = dict(zip(variables, values))
        positions = [assignment[ref] if isinstance(ref, tuple) else ref for ref in rule.references]
        if run.evaluate(rule, positions):
            passed = True
            for variable, position in assignment.items():
                supports[variable].add(position)
    return passed, supports


def category_supports(run, category, domains):
    variables = [(category, value) for value in CATEGORIES[category]]
    allowed = [domains[variable] for variable in variables]
    supports = {variable: set() for variable in variables}
    matches = 0
    for positions in run.orders:
        run.metrics.evaluations += 1
        if all(position in domain for position, domain in zip(positions, allowed)):
            matches += 1
            for variable, position in zip(variables, positions):
                supports[variable].add(position)
    if run.trace_limit:
        run.emit("constraint_evaluation", operation="all_different", category=category,
                 checks=len(run.orders), matches=matches)
    return matches > 0, supports


def propagate(run, rules, domains):
    """Make every remaining value supported by each constraint in isolation."""
    if any(not domain for domain in domains.values()):
        run.emit("branch_rejection", reason="empty_domain")
        return False

    sources = [(rule.clue, rule) for rule in rules]
    sources.extend((category, None) for category in SEARCH_ORDER)
    while True:
        changed = False
        for source, rule in sources:
            run.poll()
            if rule is None:
                passed, supports = category_supports(run, source, domains)
            else:
                passed, supports = clue_supports(run, rule, domains)
            for variable, supported in supports.items():
                changed |= reduce_domain(run, domains, variable, supported, source)
            if not passed:
                run.emit("branch_rejection", source=source, reason="no_support")
                return False
        if not changed:
            return True


def csp_search(run, rules):
    domains = {
        (category, value): set(POSITIONS)
        for category in SEARCH_ORDER for value in CATEGORIES[category]
    }

    def search(current):
        run.poll()
        run.metrics.nodes += 1
        if not propagate(run, rules, current):
            return

        unresolved = [variable for variable, domain in current.items() if len(domain) > 1]
        if not unresolved:
            run.candidate()
            layout = {category: {} for category in SEARCH_ORDER}
            for (category, value), domain in current.items():
                layout[category][value] = next(iter(domain))
            if run.accepts(rules, layout):
                run.found(layout)
            return

        variable = min(unresolved, key=lambda item: len(current[item]))
        for position in sorted(current[variable]):
            branch = current.copy()
            branch[variable] = {position}
            if run.trace_limit:
                run.emit("variable_assignment", variable=variable, position=position, reason="mrv")
            search(branch)
            run.metrics.backtracks += 1
            if run.trace_limit:
                run.emit("backtracking", variable=variable, position=position)

    search(domains)


def verified_solution(layout):
    if set(layout) != set(CATEGORIES) or any(
        set(layout[category]) != set(values) or set(layout[category].values()) != set(POSITIONS)
        for category, values in CATEGORIES.items()
    ):
        raise RuntimeError("The engine generated a layout that is not a set of permutations.")
    origins = {position: origin for origin, position in layout["Country of origin"].items()}
    answers = tuple(origins[position_of(target, layout)] for _, target in QUESTIONS)
    board = {category: sorted(values, key=values.get) for category, values in layout.items()}
    if check_submission({"board": board, "answers": list(answers)}) != "correct":
        raise RuntimeError("The engine generated an invalid solution.")
    return Solution(layout, answers)


ALGORITHMS = {"brute": brute_force, "backtracking": backtracking, "csp": csp_search}


def solve(algorithm, *, candidate_limit=None, time_limit=None, trace_limit=0):
    """Run one algorithm. A zero trace limit disables tracing."""
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unknown algorithm: {algorithm}")
    for name, value in (("candidate_limit", candidate_limit), ("trace_limit", trace_limit)):
        if (name == "trace_limit" or value is not None) and (type(value) is not int or value < 0):
            raise ValueError(f"{name} must be a nonnegative integer.")
    if time_limit is not None and (
        not isinstance(time_limit, (int, float)) or not isfinite(time_limit) or time_limit < 0
    ):
        raise ValueError("time_limit must be a finite, nonnegative number.")
    if algorithm == "brute" and candidate_limit is None and time_limit is None:
        candidate_limit = 10_000

    rules = compile_rules()
    run = Run(candidate_limit, time_limit, trace_limit)
    run.emit("initialization", algorithm=algorithm, positions=POSITIONS,
             candidate_limit=candidate_limit, time_limit=time_limit)
    status, limit = "completed", ""
    try:
        ALGORITHMS[algorithm](run, rules)
    except SearchLimit as error:
        status, limit = "limit_reached", str(error)
        run.emit("search_limit_reached", limit=limit)
    run.metrics.seconds = perf_counter() - run.started

    return SearchResult(
        status, limit, run.metrics, [verified_solution(layout) for layout in run.layouts],
        run.trace, run.trace_truncated,
    )