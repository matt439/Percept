"""List, preview, run and replay matched local layout experiments."""
import argparse
from pathlib import Path
import sys

from .suite_adapters import APPLICATIONS, DEFAULT_APPLICATION, get_adapter, load_registration
from .suite_tasks import plan_cases


def add_selection(parser):
    parser.add_argument("--scenario", action="append", help="select a comparison; repeat for more")
    parser.add_argument("--controls", action="store_true",
                        help="also run unchanged and deliberately broken controls for the selected comparisons")
    parser.add_argument("--profile", choices=("full", "reference", "narrow"))
    parser.add_argument("--rendering", choices=("default", "enlarged"))
    parser.add_argument("--strategy", help="select a search strategy listed for the chosen scenario")


def selected_cases(args, adapter):
    selection = list(args.scenario or adapter.primary)
    if args.controls:
        controls = [s for s in adapter.scenarios.values() if s.control]
        scoped = {s.control_for for s in controls if s.control_for}
        selected_designs = {adapter.scenarios[name].control_for or name for name in selection
                            if name in adapter.scenarios}
        include_general = bool(selected_designs - scoped)
        selection.extend(s.id for s in controls if s.control_for in selected_designs
                         or (s.control_for is None and include_general))
    return tuple(plan_cases(tuple(dict.fromkeys(selection)), profile=args.profile,
                            rendering=args.rendering, strategy=args.strategy, catalog=adapter.scenarios))


def print_catalog(adapter):
    for scenario in adapter.scenarios.values():
        task = scenario.task
        print(f"{scenario.id}   {scenario.title}")
        print(f"  {task.layouts[task.baseline]} / {task.layouts[scenario.candidate]}")
        print(f"  {task.question}")
        print(f"  Renderings: {', '.join(task.renderings)}. Strategies: {', '.join(task.strategies)}.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    catalog = commands.add_parser("list", help="show available comparisons and controls")
    preview = commands.add_parser("preview", help="show the exact conditions and fresh fixture count")
    add_selection(preview)
    run = commands.add_parser("run", help="execute comparisons and generate a portable replay")
    add_selection(run)
    for command in (catalog, preview, run):
        registration = command.add_mutually_exclusive_group()
        registration.add_argument("--app", choices=APPLICATIONS, default=DEFAULT_APPLICATION,
                                  help="choose the built-in application catalog (default: %(default)s)")
        registration.add_argument("--adapter", type=Path, help="load a trusted local Python registration file")
    checkout = run.add_mutually_exclusive_group(required=True)
    checkout.add_argument("--source", type=Path, help="local application checkout containing the pinned source")
    for app in APPLICATIONS:
        checkout.add_argument(f"--{app}", type=Path, help=f"local {app} checkout containing the pinned source")
    run.add_argument("--revision", help="full application commit for an adapter supporting revision comparisons")
    run.add_argument("--max-looks", type=int, help="reduce the configured look limit for a budget control")
    run.add_argument("--playwright", type=Path, help="installed playwright-core package for adapters using an external driver")
    run.add_argument("--output", type=Path, required=True, help="fresh directory for measurements and replay")
    run.add_argument("--fixture-python", default=sys.executable, help="Python with the selected fixture dependencies")
    run.add_argument("--browser", help="path to a Chromium executable")
    run.add_argument("--jobs", type=int, default=1, help="number of independent fixtures to run concurrently (default: 1)")
    replay = commands.add_parser("replay", help="rebuild the portable report from a saved matrix and its episodes")
    replay.add_argument("matrix", type=Path, help="path to matrix.json")
    replay.add_argument("--output", type=Path, required=True, help="fresh directory for the portable report")
    replay.add_argument("--adapter", type=Path, help="trusted registration for an external application's matrix")
    args = parser.parse_args(argv)

    try:
        if args.command == "replay":
            from .suite_report import write_report
            options = {"adapter": load_registration(args.adapter)} if args.adapter else {}
            print(f"Open {write_report(args.matrix, args.output, **options)}")
            return 0
        adapter = load_registration(args.adapter) if args.adapter else get_adapter(args.app)
        if args.command == "list":
            print_catalog(adapter)
            return 0
        cases = selected_cases(args, adapter)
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
        checkout_path = args.source
        if checkout_path is None and not args.adapter:
            checkout_path = getattr(args, args.app)
        if checkout_path is None:
            parser.error(f"select {adapter.title}'s checkout with --source")
        from .suite_matrix import run_suite
        from .suite_report import write_report
        matrix = run_suite(args.output, checkout_path, cases, fixture_python=args.fixture_python,
                           browser=args.browser, jobs=args.jobs, adapter=adapter, revision=args.revision,
                           max_looks=args.max_looks, playwright=args.playwright)
        report = write_report(args.output / "matrix.json", args.output / "replay", adapter=adapter)
        print(f"Suite qualified: {matrix['qualified_suite']}. Open {report}")
        return 0 if matrix["qualified_suite"] else 1
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Suite {args.command} failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
