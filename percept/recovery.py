"""Compare DeckLab Undo and AuraDream Restore after a neutral interruption."""
import argparse
from pathlib import Path

from .recovery_plan import APPLICATIONS, DECISION_RULE, cases_for, plan_manifest


def preview():
    for app in APPLICATIONS:
        cases = cases_for(app)
        task = cases[0].task
        print(f"{app}: {task.layouts[task.baseline]} / {task.layouts[cases[0].candidate]}")
        for case in cases:
            print(f"  {case.profile}  {case.strategy}  {case.rendering}  {case.recovery_condition}")
        print(f"  {len(cases)} layout pairs, {2 * len(cases)} fresh fixtures")
    print(DECISION_RULE)


def run(args):
    from .benchmark import save
    from .recovery_report import write_recovery_report
    from .suite_matrix import run_suite

    output = args.output.absolute()
    if args.jobs < 1:
        raise ValueError("--jobs must be positive")
    for app in APPLICATIONS:
        checkout = getattr(args, app).resolve(strict=True)
        if output.resolve().is_relative_to(checkout):
            raise ValueError("Choose an output directory outside both application checkouts")
        getattr(args, app + "_python").resolve(strict=True)
    if any(path.is_symlink() or getattr(path, "is_junction", lambda: False)()
           for path in (output, *output.parents)):
        raise ValueError("Choose an output directory without directory links")
    output.mkdir(parents=True, exist_ok=False)
    save(output / "plan.json", plan_manifest())
    qualified = True
    for app in APPLICATIONS:
        cases = cases_for(app)
        print(f"Running {len(cases)} {app} layout pairs", flush=True)
        matrix = run_suite(output / app, getattr(args, app), cases, application=app,
                           fixture_python=getattr(args, app + "_python"),
                           playwright=args.playwright if app == "auradream" else None,
                           browser=args.browser, jobs=args.jobs)
        qualified = qualified and matrix["qualified_suite"]
    print(f"Open {write_recovery_report(output, output / 'report')}")
    return 0 if qualified else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview", help="show all comparisons and the design decision rule")
    measure = commands.add_parser("run", help="run both applications in fresh fixtures")
    for app in APPLICATIONS:
        measure.add_argument(f"--{app}", type=Path, required=True, help=f"local {app} checkout")
        measure.add_argument(f"--{app}-python", type=Path, required=True, help=f"{app} fixture Python")
    measure.add_argument("--playwright", type=Path, help="installed playwright-core package for AuraDream")
    measure.add_argument("--browser", type=Path, help="installed Chromium executable for both apps")
    measure.add_argument("--jobs", type=int, default=1, help="maximum concurrent fixtures")
    measure.add_argument("--output", type=Path, required=True, help="new directory for both apps and the report")
    replay = commands.add_parser("replay", help="rebuild the relocatable brief from the saved episodes")
    replay.add_argument("root", type=Path, help="directory containing decklab/ and auradream/ matrices")
    replay.add_argument("--output", type=Path, required=True, help="new directory for the portable report")
    args = parser.parse_args(argv)
    try:
        if args.command == "preview":
            preview()
            return 0
        if args.command == "replay":
            from .recovery_report import write_recovery_report
            print(f"Open {write_recovery_report(args.root, args.output)}")
            return 0
        return run(args)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Recovery {args.command} failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
