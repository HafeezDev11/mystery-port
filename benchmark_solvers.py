"""Run untraced benchmarks, with an optional separate trace replay."""

import argparse
import json
from dataclasses import asdict

from solver_engine import ALGORITHMS, solve


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("--brute-candidates", type=int, default=10_000)
    parser.add_argument("--seconds", type=float, help="Optional time limit per run.")
    parser.add_argument("--trace", choices=ALGORITHMS, help="Replay this algorithm after timing.")
    parser.add_argument("--trace-limit", type=int, default=200)
    parser.add_argument("--show-answers", action="store_true")

    args = parser.parse_args()

    def run(algorithm, trace_limit=0):
        return solve(
            algorithm,
            candidate_limit=args.brute_candidates if algorithm == "brute" else None,
            time_limit=args.seconds,
            trace_limit=trace_limit,
        )

    try:
        for algorithm in ALGORITHMS:
            result = run(algorithm)

            record = {
                "algorithm": algorithm,
                "status": result.status,
                "limit": result.limit or None,
                **asdict(result.metrics),
                "proves_unique": result.proves_unique,
            }

            if args.show_answers:
                record["answers"] = [
                    solution.answers for solution in result.solutions
                ]

            print(json.dumps(record))

        if args.trace:
            replay = run(args.trace, args.trace_limit)

            print(json.dumps({
                "trace_replay": args.trace,
                "status": replay.status,
                "limit": replay.limit or None,
                "truncated": replay.trace_truncated,
                "events": replay.trace,
            }))

    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()