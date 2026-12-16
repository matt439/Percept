"""Compare caption placements or wheel targets when returning to the long AuraDream bin."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from . import auradream
from .benchmark import save
from .bin_return import _episode, frozen_inputs, read_episode, trial_name
from .bin_return_seed import ORDERS


def cases(comparison="placements"):
    layouts = [(order, placement) for order in ORDERS for placement in ("overlay", "below")]
    fixed = dict(repeat=False, layout="previous", profile="reference")
    if comparison == "placements":
        designs = [dict(order=order, placement=placement, **fixed, strategy="viewport-sweep-captions")
                   for order, placement in layouts]
        return designs + [dict(case, repeat=True) for case in designs if case["placement"] == "overlay"]
    if comparison == "wheel-targets":
        designs = [dict(order=order, placement=placement, **fixed, strategy=strategy, comparison=comparison)
                   for order, placement in layouts for strategy in ("viewport-sweep-captions", "identified-thumbnail-wheel")]
        return designs + [dict(case, repeat=True) for case in designs
                          if case["order"] == "farther" and case["strategy"] == "identified-thumbnail-wheel"]
    if comparison == "wheel-reacquisition":
        designs = [dict(order=order, placement=placement, **fixed, strategy=strategy, comparison=comparison)
                   for order, placement in layouts for strategy in ("identified-thumbnail-wheel", "reacquire-thumbnail-wheel")]
        return designs + [dict(case, repeat=True) for case in designs
                          if case["order"] == "farther" and case["strategy"] == "reacquire-thumbnail-wheel"]
    if comparison == "wheel-second-column":
        designs = [dict(order=order, placement=placement, **fixed, strategy=strategy, comparison=comparison)
                   for order, placement in layouts for strategy in ("reacquire-thumbnail-wheel", "second-column-wheel")]
        return designs + [dict(case, repeat=True) for case in designs
                          if case["order"] == "farther" and case["strategy"] == "second-column-wheel"]
    raise ValueError(f"Unknown bin comparison {comparison!r}")


def plan(comparison="placements"):
    result = dict(version=1, pin=auradream.PIN, seed_orders={name: list(seeds) for name, seeds in ORDERS.items()},
                  priority="Gain the farther selective restoration and preserve the adjacent one.",
                  cases=cases(comparison))
    if comparison == "wheel-targets":
        result.update(comparison=comparison,
                      priority="For each placement, gain the farther selective restoration with a current identified "
                               "wheel target and preserve the adjacent recovery.")
    elif comparison == "wheel-reacquisition":
        result.update(comparison=comparison,
                      priority="For each placement, keep the first verified wheel fixed, reacquire a post-scroll "
                               "thumbnail to gain the farther selective restoration, and preserve the adjacent recovery.")
    elif comparison == "wheel-second-column":
        result.update(comparison=comparison,
                      priority="For each placement, keep the first verified wheel fixed, sweep the bin's second column "
                               "after scrolling to gain the farther selective restoration, and preserve the adjacent recovery.")
    return result


def input_hashes(comparison="placements"):
    extra = ("bin_wheel_evidence.py",) if comparison in ("wheel-targets", "wheel-reacquisition", "wheel-second-column") else ()
    return frozen_inputs(("bin_caption_placement.py", "bin_caption_evidence.py", "bin_caption_geometry.cjs",
                          "benchmark.py", "matrix.py", *extra))


def evidence_hashes(study, comparison="placements"):
    paths = [study / "plan.json"]
    for case in cases(comparison):
        episode = study / "episodes" / trial_name(case)
        paths.append(episode / "run.json")
        paths.extend(episode / auradream.SUITE / name for name in ("suite-start.json", "summary.json", "policy-trace.json"))
    return {path.relative_to(study).as_posix(): sha256(path.read_bytes()).hexdigest() for path in paths}


def export_report(output, measurements, comparison):
    if comparison in ("wheel-targets", "wheel-reacquisition", "wheel-second-column"):
        from .bin_wheel_evidence import summarize
        summarize(output, measurements, comparison=comparison)
    else:
        from .bin_caption_evidence import summarize
        summarize(output, measurements)


def run(args):
    comparison = getattr(args, "compare", "placements")
    output = args.output.absolute()
    if (output.resolve().is_relative_to(args.auradream.resolve()) or any(
            p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (output, *output.parents))):
        raise ValueError("Choose a fresh evidence directory outside the AuraDream checkout without directory links")
    inputs = input_hashes(comparison)
    experiment = plan(comparison)
    output.mkdir(parents=True, exist_ok=False)
    save(output / "plan.json", dict(**experiment, inputs=inputs))
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        measurements = list(pool.map(lambda case: _episode(args, case), experiment["cases"]))
    if inputs != input_hashes(comparison):
        raise ValueError("Measurement inputs changed during the comparison")
    export_report(output, measurements, comparison)
    save(output / "evidence-sha256.json", evidence_hashes(output, comparison))
    return output / "index.html"


def replay(study, output):
    frozen = json.loads((study / "plan.json").read_bytes())
    comparison = frozen.get("comparison", "placements")
    experiment = plan(comparison)
    if (any(frozen.get(key) != value for key, value in experiment.items())
            or json.loads((study / "evidence-sha256.json").read_bytes()) != evidence_hashes(study, comparison)):
        raise ValueError("Saved conditions or raw episode evidence differ from the measured study")
    measurements = [read_episode(study / "episodes" / trial_name(case), case) for case in frozen["cases"]]
    output.mkdir(parents=True, exist_ok=False)
    export_report(output, measurements, comparison)
    return output / "index.html"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    preview = commands.add_parser("preview", help="list the matched paths and repeats")
    measure = commands.add_parser("run", help="measure the selected paths in fresh browser fixtures")
    for command in (preview, measure):
        command.add_argument("--compare", choices=("placements", "wheel-targets", "wheel-reacquisition", "wheel-second-column"),
                             default="placements")
    measure.add_argument("--auradream", type=Path, required=True)
    measure.add_argument("--fixture-python", type=Path, default=Path(sys.executable))
    measure.add_argument("--playwright", type=Path, required=True)
    measure.add_argument("--browser", type=Path)
    measure.add_argument("--jobs", type=int, choices=(1, 2, 3), default=1)
    export = commands.add_parser("replay", help="rebuild the standalone report from the saved episodes")
    export.add_argument("study", type=Path)
    for command in (measure, export):
        command.add_argument("--output", type=Path, required=True, help="new output directory")
    args = parser.parse_args(argv)
    try:
        if args.command == "preview":
            if args.compare in ("wheel-targets", "wheel-reacquisition", "wheel-second-column"):
                print("4 matched strategy pairs and 2 farther-order repeats, 10 fresh fixtures")
            else:
                print("2 matched orders and 2 overlay repeats, 6 fresh fixtures")
            for case in cases(args.compare):
                print(f"  {trial_name(case)}   {case['profile']}   {case['strategy']}   previous position")
        else:
            path = run(args) if args.command == "run" else replay(args.study, args.output)
            print(f"Open {path}")
        return 0
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Bin caption comparison failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
