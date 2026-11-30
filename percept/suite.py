"""List, preview, run and replay matched DeckLab layout experiments."""
import argparse
from pathlib import Path
import sys

from .suite_tasks import PRIMARY_SCENARIOS, SCENARIOS, plan_cases


def add_selection(parser):
    parser.add_argument("--scenario", choices=SCENARIOS, action="append",
                        help="select a comparison; repeat for more (default: the three workflows)")
    parser.add_argument("--controls", action="store_true",
                        help="also run the unchanged and deliberately broken authoring examples")
    parser.add_argument("--profile", choices=("full", "reference", "narrow"))
    parser.add_argument("--rendering", choices=("default", "enlarged"))
    parser.add_argument("--strategy", choices=("coverage", "top-to-bottom"))


def selected_cases(args):
    selection = list(args.scenario or PRIMARY_SCENARIOS)
    if args.controls:
        selection.extend(s.id for s in SCENARIOS.values() if s.control)
    return tuple(plan_cases(tuple(dict.fromkeys(selection)), profile=args.profile,
                            rendering=args.rendering, strategy=args.strategy))


def print_catalog():
    for scenario in SCENARIOS.values():
        task = scenario.task
        print(f"{scenario.id}   {scenario.title}")
        print(f"  {task.layouts[task.baseline]} / {task.layouts[scenario.candidate]}")
        print(f"  {task.question}")
        print(f"  Renderings: {', '.join(task.renderings)}. Strategies: {', '.join(task.strategies)}.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show available comparisons and controls")
    preview = commands.add_parser("preview", help="show the exact conditions and fresh fixture count")
    add_selection(preview)
    run = commands.add_parser("run", help="execute comparisons and generate a portable replay")
    add_selection(run)
    run.add_argument("--decklab", type=Path, required=True, help="local checkout containing the pinned source and review dependencies")
    run.add_argument("--output", type=Path, required=True, help="fresh directory for measurements and replay")
    run.add_argument("--fixture-python", default=sys.executable, help="Python with the DeckLab fixture dependencies")
    run.add_argument("--browser", help="path to a Chromium executable")
    run.add_argument("--jobs", type=int, default=1, help="number of independent fixtures to run concurrently (default: 1)")
    replay = commands.add_parser("replay", help="rebuild the portable report from a saved matrix and its episodes")
    replay.add_argument("matrix", type=Path, help="path to matrix.json")
    replay.add_argument("--output", type=Path, required=True, help="fresh directory for the portable report")
    args = parser.parse_args(argv)

    if args.command == "list":
        print_catalog()
        return 0
    try:
        if args.command == "replay":
            from .suite_report import write_report
            print(f"Open {write_report(args.matrix, args.output)}")
            return 0
        cases = selected_cases(args)
        if not cases:
            parser.error("No comparison supports the selected conditions")
        noun = "pair" if len(cases) == 1 else "pairs"
        print(f"{len(cases)} matched {noun}, {2 * len(cases)} fresh fixtures", flush=True)
        if args.command == "preview":
            for case in cases:
                print(f"  {case.scenario.id}   {case.scenario.task.baseline} / {case.scenario.candidate}"
                      f"   {case.profile}   {case.rendering}   {case.strategy}")
            return 0
        if args.jobs < 1:
            parser.error("--jobs must be positive")
        from .suite_matrix import run_suite
        from .suite_report import write_report
        matrix = run_suite(args.output, args.decklab, cases, fixture_python=args.fixture_python,
                           browser=args.browser, jobs=args.jobs)
        report = write_report(args.output / "matrix.json", args.output / "replay")
        print(f"Suite qualified: {matrix['qualified_suite']}. Open {report}")
        return 0 if matrix["qualified_suite"] else 1
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Suite {args.command} failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
