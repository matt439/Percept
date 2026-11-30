"""Measure an implemented checklist design and its release history in a disposable checkout."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .benchmark import save
from .candidate_choice import write_choice
from .core import ROOT
from .history_demo import git
from .suite_adapters import load_registration


COURSE_ADAPTER = ROOT / "examples/manual_course"
SHEET = "css/lesson.css"
DESIGN_SCENARIOS = ("clear-design-raised", "clear-design-larger", "untick-design-raised", "untick-design-larger")
SOURCE_SCENARIOS = ("clear-source", "untick-source")
LABELS = {
    "implemented": "Implemented checklist design",
    "preserved": "Print styling changed",
    "gap": "Unmeasured intermediate revision",
    "loss": "Clear label words spaced apart",
    "revert": "Reverted the word spacing",
    "relapse": "Reintroduced the word spacing",
}


def choose_treatment(choice):
    """Choose a measured stylesheet change even when native wins or no layout meets every requirement."""
    if choice["status"] == "inconclusive":
        raise ValueError("The design choice lacks comparable evidence")
    alternatives = {"native-12", "raised"} & choice["missed"].keys()
    if not alternatives:
        raise ValueError("The comparison must include a measured course stylesheet alternative")
    winners = alternatives.intersection(choice["selected"])
    return min(winners or alternatives, key=lambda layout: (len(choice["missed"][layout]), layout))


def make_course_revisions(source, checkout, pin, bundle, layout):
    """Create a linear, reproducible course history and retain its Git objects in a bundle."""
    subprocess.run(["git", "clone", "--quiet", "--local", "--no-hardlinks", "--no-checkout",
                    str(source), str(checkout)], check=True)
    git(checkout, "checkout", "--quiet", "-b", "percept-course-release", pin)
    date = git(checkout, "show", "-s", "--format=%aI", pin).decode().strip()
    env = {**os.environ, **{f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER")
                           for key, value in (("DATE", date), ("NAME", "Percept fixture"),
                                              ("EMAIL", "fixture@percept.invalid"))}}
    stylesheet = checkout / SHEET
    original = git(checkout, "show", f"{pin}:{SHEET}")
    # The raised fixture measured (24, 341) in a 960 x 720 viewport, centred vertically.
    css = {"native-12": "font-size: 12px;", "raised": "position: fixed; left: 24px; top: 50%; translate: 0 -50%;"}
    implementation = original + f"\n#clearChecks {{ {css[layout]} }}\n".encode()
    preserved = implementation + b"\n@media print { .gloss dt { break-after: avoid; } }\n"
    intermediate = preserved + b"\n@media print { .gloss dd { break-inside: avoid; } }\n"
    loss = intermediate + b"\n#clearChecks { word-spacing: 8em; }\n"
    revisions = {}
    for label, contents in (("implemented", implementation), ("preserved", preserved), ("gap", intermediate),
                            ("loss", loss), ("revert", intermediate), ("relapse", loss)):
        if label in ("revert", "relapse"):
            target = revisions["loss" if label == "revert" else "revert"]
            git(checkout, "revert", "--no-edit", target, env=env)
        else:
            stylesheet.write_bytes(contents)
            git(checkout, "add", "--", SHEET)
            git(checkout, "commit", "--quiet", "-m", LABELS[label], env=env)
        if (git(checkout, "show", f"HEAD:{SHEET}") != contents
                or git(checkout, "diff", "--name-only", "HEAD^", "HEAD").decode().splitlines() != [SHEET]):
            raise ValueError("A disposable course revision changed beyond the registered stylesheet edit")
        revisions[label] = git(checkout, "rev-parse", "HEAD").decode().strip()
    for first, second in (("gap", "revert"), ("loss", "relapse")):
        trees = [git(checkout, "rev-parse", revisions[key] + "^{tree}") for key in (first, second)]
        if trees[0] != trees[1]:
            raise ValueError(f"The {second} did not restore the {first} source tree")
    git(checkout, "bundle", "create", str(bundle), "refs/heads/percept-course-release", "^" + pin)
    git(checkout, "bundle", "verify", str(bundle))
    return revisions


def _records(path, scenarios, layout, side):
    matrix = json.loads(path.read_bytes())
    if matrix["application"] != "manual-course" or not matrix["qualified_suite"] or not matrix["unchanged_inputs"]:
        raise ValueError("Expected a qualified course suite with frozen inputs")
    records = {}
    for index, pair in enumerate(matrix["pairs"], 1):
        if pair["scenario"] not in scenarios:
            continue
        episode = pair["baseline" if side == "baseline" else "candidate_run"]
        if (not pair["comparable"] or pair["rendering"] != "default" or pair["scan_strategy"] != "coverage"
                or episode["layout"] != layout or not episode["fixture_qualified"] or not episode["policy_valid"]):
            raise ValueError("Expected each chosen layout to qualify at default text with the coverage search")
        directory = (path.parent / episode["directory"]).resolve(strict=True)
        summary = (directory / "percept-qualification/summary.json").resolve(strict=True)
        if not summary.is_relative_to(directory) or not directory.is_relative_to(path.parent):
            raise ValueError("Expected each episode summary inside its course suite directory")
        evidence = json.loads(summary.read_bytes())
        if evidence["task"] != pair["task"] or evidence["layout"] != layout:
            raise ValueError("The checklist summary disagrees with the selected matrix episode")
        sample = evidence["typography"]["actual"]
        state = evidence["checklist"]["after"]
        key = ("reset" if pair["scenario"].startswith("clear-") else "selective", pair["profile"])
        if key in records:
            raise ValueError("Multiple measurements for the same chosen checklist path")
        records[key] = dict(bounds=sample["button"], font_size=sample["font_css_px"], stored=state["stored"],
                            checked=state["checked"], tally=state["count"], first_read_looks=episode["first_read_looks"],
                            verified_success=episode["verified_success"], fixture_qualified=episode["fixture_qualified"],
                            scenario=pair["scenario"], directory=episode["directory"], ordinal=index, side=side)
    expected = {(task, profile) for task in ("reset", "selective") for profile in ("reference", "full")}
    if records.keys() != expected:
        raise ValueError("The design prediction needs both checklist tasks and both profiles")
    return matrix, records


def compare_prediction(prediction_matrix, implemented_matrix, selected_layout="native-12"):
    """Compare the browser measurements behind previously qualified design and source matrices."""
    prediction_matrix = Path(prediction_matrix).resolve(strict=True)
    implemented_matrix = Path(implemented_matrix).resolve(strict=True)
    suffix = {"native-12": "larger", "raised": "raised"}[selected_layout]
    design = ("clear-design-" + suffix, "untick-design-" + suffix)
    predicted, forecasts = _records(prediction_matrix, design, selected_layout, "candidate")
    implemented, measurements = _records(implemented_matrix, SOURCE_SCENARIOS, "source", "baseline")
    _, repeats = _records(implemented_matrix, SOURCE_SCENARIOS, "source", "candidate")
    fields = ("bounds", "font_size", "stored", "checked", "tally", "first_read_looks", "verified_success")
    paths = []
    for key in sorted(forecasts):
        before, after = forecasts[key], measurements[key]
        if any(after[k] != repeats[key][k] for k in fields):
            raise ValueError(f"The two ordinary source fixtures disagree for {key}")
        different = [k for k in fields if before[k] != after[k]]
        paths.append(dict(task=key[0], profile=key[1], predicted=before, implemented=after,
                          agrees=not different, differences=different))
    return dict(prediction_revision=predicted["application_revision"], implemented_revision=implemented["application_revision"],
                prediction_matrix_sha256=sha256(prediction_matrix.read_bytes()).hexdigest(),
                implemented_matrix_sha256=sha256(implemented_matrix.read_bytes()).hexdigest(), selected_layout=selected_layout,
                agreements=all(p["agrees"] for p in paths), paths=paths)


def run_demo(source, output, playwright, *, prediction=None, prediction_adapter=None, browser=None, jobs=2):
    source, output = Path(source).resolve(strict=True), Path(output).resolve()
    if output.is_relative_to(source) or jobs < 1:
        raise ValueError("Use a fresh output outside the course checkout and a positive fixture job count")
    output.mkdir(parents=True, exist_ok=False)
    # Keep the registered files used for qualification beside the matrices for later offline review.
    shutil.copytree(COURSE_ADAPTER, output / "adapter", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    registration = output / "adapter/registration.py"
    adapter = load_registration(registration)
    if prediction_adapter and not prediction:
        raise ValueError("Use --prediction-adapter with its saved --prediction matrix")
    original_adapter = load_registration(prediction_adapter) if prediction_adapter else adapter
    if original_adapter.id != adapter.id:
        raise ValueError("The saved prediction must be an external course comparison")

    def measure(checkout, revision, scenarios, name):
        command = [sys.executable, "-m", "percept.suite", "run", "--source", str(checkout),
                   "--adapter", str(registration), "--revision", revision, "--jobs", str(jobs),
                   "--playwright", str(Path(playwright).resolve(strict=True)), "--output", str(output / name)]
        if browser:
            command.extend(("--browser", str(Path(browser).resolve(strict=True))))
        for scenario in scenarios:
            command.extend(("--scenario", scenario))
        print(f"Measuring {name} at {revision}", flush=True)
        subprocess.run(command, cwd=ROOT, check=True)
        return output / name / "matrix.json"

    if prediction:
        prediction = Path(prediction).resolve(strict=True)
    else:
        prediction = measure(source, adapter.pin, DESIGN_SCENARIOS, "prediction")
    if json.loads(prediction.read_bytes())["application_revision"] != adapter.pin:
        raise ValueError("The chosen checklist comparison must measure the course pin used for implementation")
    choice_path = write_choice([prediction], output / "checklist-both", adapter=original_adapter, choice="checklist-both")
    choice = json.loads(choice_path.with_name("decision.json").read_bytes())
    selected = choose_treatment(choice)
    with TemporaryDirectory(prefix="percept-course-release-") as temporary:
        checkout = Path(temporary) / "course"
        bundle = output / "course-revisions.bundle"
        revisions = make_course_revisions(source, checkout, adapter.pin, bundle, selected)
        save(output / "revisions.json", dict(parent=adapter.pin, stylesheet=SHEET, design=selected,
                                            revisions=revisions, bundle_sha256=sha256(bundle.read_bytes()).hexdigest()))
        series = [dict(revision=pin, label=LABELS[key], matrix=None if key == "gap" else f"{key}/matrix.json")
                  for key, pin in revisions.items()]
        # The accepted baseline is supplied separately to release_series.
        save(output / "release-series-input.json", dict(revisions=series[1:]))
        frozen = None
        for key, pin in revisions.items():
            if key == "gap":
                continue
            matrix = measure(checkout, pin, SOURCE_SCENARIOS, key)
            current = json.loads(matrix.read_bytes())
            if (not current["qualified_suite"] or not current["unchanged_inputs"]
                    or current["application_revision"] != pin
                    or (frozen is not None and current["input_sha256"] != frozen)):
                raise ValueError("Each course matrix must qualify with the same adapter, policy and evaluator")
            frozen = current["input_sha256"]
            if key == "implemented":
                save(output / "prediction.json", compare_prediction(prediction, matrix, selected))
    return output / "release-series-input.json"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--course", required=True, type=Path)
    parser.add_argument("--playwright", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--prediction", type=Path, help="earlier checklist comparison, or measure all three designs afresh")
    parser.add_argument("--prediction-adapter", type=Path, help="trusted registration matching the earlier comparison")
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args(argv)
    try:
        path = run_demo(args.course, args.output, args.playwright, prediction=args.prediction,
                        prediction_adapter=args.prediction_adapter, browser=args.browser, jobs=args.jobs)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        parser.exit(1, f"Course release demonstration failed: {error}\n")
    print(f"Review the measured revisions in {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
