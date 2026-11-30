"""Build the portable course release brief from the measured source-revision exercise."""
import argparse
from html import escape
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from . import history
from .benchmark import save
from .candidate_choice import write_choice
from .core import ROOT
from .history_store import load_baseline
from .release_review import validate_requirements
from .release_review_demo import fingerprints
from .release_selection import catalog, select_requirements
from .release_series import write_series
from .suite_adapters import load_registration


# Match each declared fixture task to the same task using the ordinary course stylesheet.
TASKS = {"clear-design": ("clear-source", "Clear all ticks"),
         "untick-design": ("untick-source", "Untick radio and keep shoes")}


def required_paths(snapshot, choice, layout):
    """Carry the chosen design's measured outcomes and discovery costs into release review."""
    options = {(opt["path"]["scenario"], opt["path"]["profile"]): opt for opt in catalog(snapshot)
               if (opt["path"]["side"] == "baseline" and opt["path"]["layout"] == "source"
                   and opt["path"]["rendering"] == "default" and opt["path"]["scan_strategy"] == "coverage"
                   and "milestone" not in opt["path"])}
    picks, unestablished, ceilings = [], [], {}
    for row in choice["conditions"]:
        if not row["required"]:
            continue
        task, rendering, profile, scan = row["condition"].split("/")
        if rendering != "default" or scan != "coverage":
            raise ValueError("This course demonstration requires the measured default coverage search.")
        scenario, title = TASKS[task]
        name = f"{title} ({profile})"
        option = options.get((scenario, profile))
        if not option:
            raise ValueError(f"The source baseline is missing {name}.")
        result = row["layouts"][layout]
        if option["established"]:
            picks.append(f'{option["id"]}={name}')
        else:
            # Keep the author's required path visible. The selector flags this option
            # as unavailable, and history will mark its baseline inconclusive.
            unestablished.append(dict(option["path"], name=name))
        if result["met"] and result["first_read_looks"] is not None:
            ceilings[name] = result["first_read_looks"]
    title = "Preserve the course checklist"
    requirements = (select_requirements(snapshot, title, picks) if picks
                    else dict(name=title, application=snapshot["application"], paths=[]))
    requirements["paths"].extend(unestablished)
    for path in requirements["paths"]:
        if path["name"] in ceilings:
            path["max_first_read_looks"] = ceilings[path["name"]]
    validate_requirements(requirements)
    return requirements


def _link(href, label):
    return f'<a href="{escape(href, quote=True)}">{escape(label)}</a>'


def _geometry(record):
    box = record["bounds"]
    return (f'{record["font_size"]:g} px text at ({box["x"]:.2f}, {box["y"]:.2f}), '
            f'{box["width"]:.2f} × {box["height"]:.2f} CSS px')


def render(choice, layout, labels, prediction, series):
    source_pass = all(row["observations"][0]["status"] == "preserved" for row in series["paths"])
    if choice["status"] == "unmet":
        decision = "The tested designs leave a checklist requirement unmet."
    elif choice["selected"] == [layout] and source_pass:
        decision = f'Keep {labels[layout]}.'
    elif choice["selected"] == [layout]:
        decision = "The implemented design missed a release requirement."
    else:
        decision = "The fixture supports " + " or ".join(labels[key] for key in choice["selected"]) + "."
    parts = [f"<h1>{escape(decision)}</h1>",
             "<p>The checklist must support two actions at default text in a 960 × 720 CSS-pixel viewport. "
             "Clear must remove both ticks. Unticking the radio item must keep the shoes item checked. "
             "Each action must work under the full structured and reference policies.</p>",
             '<p><a href="choice/index.html">Compare the three layouts</a> · '
             '<a href="series/index.html">Inspect the measured revisions</a> · '
             '<a href="requirements.json">Exported release requirements</a></p>',
             "<h2>From the fixture to the course stylesheet</h2>"]
    parts.append(f'<p>Implemented treatment: {escape(labels[layout])}. ')
    samples = {(_geometry(p["predicted"]), _geometry(p["implemented"])) for p in prediction["paths"]}
    if len(samples) == 1:
        before, after = samples.pop()
        parts.append(f'The fixture measured {escape(before)}. The source measured {escape(after)}. ')
    parts.append('The <a href="source-comparison.json">source comparison</a> records both measurements '
                 'and the persisted outcome for each path.</p>')
    rows = choice["conditions"]
    fixture_results = {(TASKS[r["task"]][0], r["condition"].split("/")[2]): r for r in rows}
    for row in series["paths"]:
        name = row["name"]
        original = fixture_results[row["scenario"], row["profile"]]
        fixture_result = original["layouts"][layout]
        citation = fixture_result["citations"][0]
        baseline = row["observations"][0]
        cost = baseline.get("reading_cost", {})
        links = [_link("choice/" + citation["href"], "Fixture evidence")]
        if cost.get("href"):
            links.append(_link("series/" + cost["href"], "Source reading" if cost["state"] == "read" else "Source search"))
        if baseline["evidence"]:
            links.append(_link("series/" + baseline["evidence"][0]["href"], "Source completion evidence"))
        measured = next(p["implemented"] for p in prediction["paths"]
                        if p["implemented"]["scenario"] == row["scenario"] and p["profile"] == row["profile"])
        forecast = fixture_result["first_read_looks"]
        actual = measured["first_read_looks"]
        parts.append(f'<h3>{escape(name)}</h3><p>Paid looks to first reading · '
                     f'fixture {forecast if forecast is not None else "unread"}, '
                     f'source {actual if actual is not None else "unread"}. Both fixtures qualified. '
                     f'Independent completion {"verified" if baseline["verified_success"] else "unverified"}. '
                     + " · ".join(links) + ".</p>")
    parts.append("<h2>What would change the choice?</h2>")
    for task, (_, title) in TASKS.items():
        task_rows = [row for row in rows if row["task"] == task]
        for design in choice["missed"]:
            if design == layout:
                continue
            misses = [row for row in task_rows if not row["layouts"][design]["met"]]
            if misses:
                links = []
                for row in misses:
                    cite = row["layouts"][design]["citations"][-1]
                    links.append(_link("choice/" + cite["href"], row["condition"].split("/")[2] + " final step"))
                parts.append(f'<p>{escape(labels[design])} missed “{escape(title)}” on ' + ", ".join(links) + ".</p>")
        if task_rows and all(result["met"] for row in task_rows for result in row["layouts"].values()):
            parts.append(f'<p>If the only requirement were “{escape(title)}”, all three layouts would qualify. ')
            links = []
            for design, result in task_rows[-1]["layouts"].items():
                links.append(_link("choice/" + result["citations"][-2]["href"], labels[design]))
            parts.append("Compare the verified actions for " + ", ".join(links) + ".</p>")
    parts.append("<h2>When the source lost a required path</h2>")
    for row in series["paths"]:
        by_revision = {obs["revision"]: obs for obs in row["observations"]}
        for transition in row["transitions"]:
            old, new = (by_revision[transition[key]] for key in ("from_revision", "to_revision"))
            links = []
            for obs in (old, new):
                href = obs.get("reading_cost", {}).get("href") or next((e["href"] for e in obs["evidence"]), None)
                if href:
                    links.append(_link("series/" + href, f'{obs["label"]} ({obs["revision"][:12]})'))
            gap = len(transition["unmeasured_revisions"])
            interval = (f" · {gap} intervening {'revision' if gap == 1 else 'revisions'} unmeasured" if gap else "")
            parts.append(f'<p>{escape(row["name"])} · {escape(transition["kind"])} · '
                         + " → ".join(links) + interval + ".</p>")
    parts.append('<p><a href="series/index.html">All measured outcomes, gaps and revision replays</a> · '
                 '<a href="release.json">Machine-readable design and release record</a></p>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" '
            'content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'">'
            '<title>Course checklist release decision</title><style>body{max-width:58rem;margin:auto;'
            'padding:1rem;font:1rem/1.55 system-ui,sans-serif;color:#20312d}a{color:#165c70}'
            'h1,h2,h3{line-height:1.2}h2{margin-top:2rem}p{overflow-wrap:anywhere}</style>'
            '<main>' + "".join(parts) + '</main></html>')


def _history(*args):
    if history.main(list(map(str, args))) != 0:
        raise ValueError(f"Course baseline {args[0]} failed.")


def _check_regression(series, revisions):
    expected = [revisions[key] for key in ("implemented", "preserved", "gap", "loss", "revert", "relapse")]
    if [r["revision"] for r in series["revisions"]] != expected:
        raise ValueError("The release series must include the complete ordered course history.")
    for path in series["paths"]:
        reset = path["scenario"] == "clear-source" and path["profile"] == "reference"
        states = [o["status"] for o in path["observations"]]
        passes = {"preserved", "trace-changed"}
        expected_states = [passes, passes, {"inconclusive"}, {"lost"} if reset else passes,
                           passes, {"lost"} if reset else passes]
        if any(status not in allowed for status, allowed in zip(states, expected_states)):
            raise ValueError(f'The planted word-spacing exercise did not reproduce the declared path: {path["name"]}')
        if reset:
            transitions = [(t["kind"], t["from_revision"], t["to_revision"], t["unmeasured_revisions"])
                           for t in path["transitions"]]
            if transitions != [("loss", expected[1], expected[3], [expected[2]]),
                               ("recovery", expected[3], expected[4], []),
                               ("relapse", expected[4], expected[5], [])]:
                raise ValueError("The series did not locate the reset loss, gap, revert and relapse.")


def _public_prediction(prediction):
    fields = ("bounds", "font_size", "fixture_qualified", "verified_success", "first_read_looks")
    paths = []
    for path in prediction["paths"]:
        row = {key: path[key] for key in ("task", "profile", "agrees", "differences")}
        for side in ("predicted", "implemented"):
            sample = path[side]
            result = {key: sample[key] for key in fields}
            target = [] if path["task"] == "reset" else ["shoes"]
            result["page_and_storage_match_required_ticks"] = sample["stored"] == sample["checked"] == target
            row[side] = result
        paths.append(row)
    return dict(prediction, paths=paths)


def write_report(measurements, prediction_matrix, prediction_adapter, output, *, source_adapter=None):
    """Requalify both experiments and save the choice, release requirements and revision evidence."""
    from .course_release_demo import choose_treatment, compare_prediction

    measurements = Path(measurements).resolve(strict=True)
    prediction_matrix = Path(prediction_matrix).resolve(strict=True)
    registration = source_adapter or ROOT / "examples/manual_course/registration.py"
    adapter = load_registration(registration)
    implemented = measurements / "implemented/matrix.json"
    output = Path(output).resolve()
    if output.exists():
        raise ValueError("Choose a new output directory for the baselines and portable brief.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "release"
        store, brief = stage / "baselines", stage / "brief"
        brief.mkdir(parents=True)
        fixture = load_registration(prediction_adapter)
        write_choice([prediction_matrix], brief / "choice", adapter=fixture, choice="checklist-both")
        choice = json.loads((brief / "choice/decision.json").read_bytes())
        layout = choose_treatment(choice)
        prediction = compare_prediction(prediction_matrix, implemented, layout)
        if prediction != json.loads((measurements / "prediction.json").read_bytes()):
            raise ValueError("The recorded fixture-to-source comparison differs from the supplied measurements.")
        save(brief / "source-comparison.json", _public_prediction(prediction))

        _history("save", implemented, "--store", store, "--name", "implemented", "--adapter", registration)
        original = fingerprints(store / "implemented")
        snapshot, _ = load_baseline(store, "implemented")
        requirements = required_paths(snapshot, choice, layout)
        save(brief / "requirements.json", requirements)
        series = write_series(measurements / "release-series-input.json", store, "implemented",
                              requirements, brief / "series", adapter=adapter)
        revisions = json.loads((measurements / "revisions.json").read_bytes())["revisions"]
        if choice["selected"] == ["native-12"] and all(
                path["observations"][0]["status"] == "preserved" for path in series["paths"]):
            _check_regression(series, revisions)
        revert = measurements / "revert/matrix.json"
        reverted_pin = json.loads(revert.read_bytes())["application_revision"]
        reverted = next((r for r in series["revisions"] if r["revision"] == reverted_pin), None)
        if not reverted:
            raise ValueError("The series is missing the revert measurement.")
        saved = json.loads((store / "implemented/entry.json").read_bytes())
        accepted = None
        if reverted["verdict"] in ("preserved", "trace-changed"):
            _history("accept", revert, "--adapter", registration, "--store", store, "--baseline", "implemented",
                     "--expect", "application-revision", "--name", "verified-revert")
            entry = json.loads((store / "verified-revert/entry.json").read_bytes())
            if entry["parent"] != "implemented" or entry["parent_snapshot_sha256"] != saved["snapshot_sha256"]:
                raise ValueError("The accepted revert must identify its original parent baseline.")
            accepted = entry["snapshot_sha256"]
        if original != fingerprints(store / "implemented"):
            raise ValueError("The original baseline changed during release review.")
        labels = fixture.tasks["clear-design"].layouts
        save(brief / "release.json", dict(version=1, tested_design=labels[layout], implemented_layout=layout,
             design_verdict=choice["status"], recommended_layouts=choice["selected"],
             fixture_source_agreement=prediction["agreements"], implemented_revision=snapshot["application_revision"],
             reverted_revision=reverted_pin, revert_verdict=reverted["verdict"], latest_revision_verdict=series["verdict"],
             original_baseline_sha256=saved["snapshot_sha256"], accepted_revert_sha256=accepted,
             choice="choice/decision.json", requirements="requirements.json", revisions="series/series.json",
             source_comparison="source-comparison.json"))
        (brief / "index.html").write_text(render(choice, layout, labels, prediction, series), encoding="utf-8")
        stage.rename(output)
    return output / "brief/index.html"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measurements", type=Path, required=True, help="completed course_release_demo directory")
    parser.add_argument("--prediction", type=Path, required=True, help="three-layout course matrix")
    parser.add_argument("--prediction-adapter", type=Path, required=True, help="registration used by the prediction")
    parser.add_argument("--adapter", type=Path, help="trusted source-run registration (default: bundled course adapter)")
    parser.add_argument("--output", type=Path, required=True, help="new directory for baselines and release brief")
    args = parser.parse_args(argv)
    try:
        print(write_report(args.measurements, args.prediction, args.prediction_adapter, args.output, source_adapter=args.adapter))
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Course release report failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
