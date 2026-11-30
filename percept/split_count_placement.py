"""Measure Undo on the ordinary 375 px preview with the qualified split-count reader."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import zip_longest
from pathlib import Path
import subprocess

from .benchmark import save
from .core import ROOT
from .decklab import PIN, SUITE
from .draft_wrap import read
from .suite_matrix import _digest, _toolchain
from .undo_placement import PRIORITY, _analyze, _inputs, _launch, _read_trial, trials
from .undo_placement_brief import _episode


READER = "split-count"
NATIVE = [t for t in trials() if t.layout == "native" and not t.control]
HISTORY = [t for t in trials() if not t.control]
FIELDS = ("browser_version", "playwright_version", "start_sha256", "budgets", "boxes",
          "fixture_qualified", "verified_success", "milestones", "routes", "first_read_looks", "looks")


def _study_inputs():
    names = set(_inputs()) | {"percept/split_count_reader.py", "percept/split_count_placement.py"}
    # Git can change line endings on checkout. These inputs are all text source or contracts.
    return {name: sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for name in sorted(names)}


def _scene_receipt(scene):
    from .split_count_scene import COUNTS, MODES, READERS, compare, input_hashes

    settings = read(scene, "frozen-inputs.json")
    if (settings["inputs_sha256"] != input_hashes() or settings["decklab_dependency_pin"] != PIN
            or settings["conditions"] != COUNTS or settings["profiles"] != MODES
            or settings["readers"] != list(READERS) or settings["scan"] != "coverage"
            or settings["max_looks"] != 40 or settings["seed"] != 0 or settings["start"] != "viewport centre"
            or settings["viewport_css_px"] != [375, 852] or settings["text_scale"] != 1
            or settings["device_scale_factor"] != 2):
        raise ValueError("The controlled scene declaration or source differs from the qualified condition")
    report = read(scene, "summary.json")
    captured = read(scene, "captures.json")
    rebuilt, traces = compare(captured)
    if (rebuilt["scene_qualification"] is not True or rebuilt["policy_checks_passed"] is not True
            or _digest(dict(rebuilt, inputs_unchanged=True)) != _digest(report)
            or read(scene / "split-count", "projected-traces.json") != traces):
        raise ValueError("The controlled scene did not qualify the split-count reader")
    return dict(settings_sha256=_digest(settings), report_sha256=_digest(report),
                captures_sha256=_digest(captured), traces_sha256=_digest(traces),
                reader_sha256=settings["inputs_sha256"]["percept/split_count_reader.py"])


def _fingerprint(row, steps):
    return dict(values={k: row[k] for k in FIELDS}, steps=[_digest(step) for step in steps])


def _historical_reference(folder):
    frozen = read(folder, "frozen-inputs.json")
    if (frozen["application_revision"] != PIN or frozen["renderings"]["default"] !=
            {"reader": "standard", "preview": "native"} or "w393-default" not in frozen["blocks"]
            or frozen["viewport_height"] != 852 or frozen["dpr"] != 2 or frozen["max_looks"] != 40
            or read(folder, "measurement.json") != dict(verified_manifest_sha256=_digest(frozen),
                                                       episodes=len(frozen["blocks"]) * len(frozen["trials"]))):
        raise ValueError("The supplied baseline lacks the completed standard-reader study at 393 px")
    block = folder / "w393-default"
    codes = read(block, "exit-codes.json")
    episodes = {}
    for trial in HISTORY:
        row, steps = _read_trial(block, trial, 393, "default", codes[trial.name])
        if not row["fixture_qualified"]:
            raise ValueError(f"The 393 px baseline did not qualify {trial.name}")
        episodes[trial.name] = _fingerprint(row, steps)
    return dict(reader="standard", frozen_sha256=_digest(frozen), episodes=episodes)


def _manifest(runtime, reference, scene):
    return dict(version=1, application_revision=PIN, reader=READER, preview="native", rendering="default",
                viewport_height=852, dpr=2, max_looks=40, priority=PRIORITY, toolchain=runtime,
                native_preview=[t.name for t in NATIVE], placement=[t.name for t in trials()],
                gate="Run the full 375 px placement block if a constrained native path verifies count and Apply.",
                compatibility=[t.name for t in HISTORY], compatibility_width=393, placement_width=375,
                scene=scene, baseline_sha256=_digest(reference), inputs=_study_inputs())


def _block_rows(folder, width, selected, codes_name="exit-codes.json"):
    block = folder / f"w{width}-default"
    codes = read(block, codes_name)
    return {t: _read_trial(block, t, width, "default", codes[t.name], reader=READER) for t in selected}


def _verify_wrap(capture, width):
    """Locate the measured status words in one visible text source across adjacent lines."""
    expected = (["98"], ["open", "slots"]) if width == 375 else (["98", "open"], ["slots"])
    for first, second in zip(capture["text"], capture["text"][1:]):
        if first["source_node"] != second["source_node"] or first["font_css_px"] != second["font_css_px"]:
            continue
        end, start = first["words"][-len(expected[0]):], second["words"][:len(expected[1])]
        if ([w["text"] for w in end], [w["text"] for w in start]) != expected:
            continue
        words = end + start
        if (all(w["source_index"] == words[0]["source_index"] + n for n, w in enumerate(words))
                and start[0]["box"]["y"] > end[-1]["box"]["y"]):
            return
    raise ValueError(f"The ordinary {width} px preview did not show the declared count line break")


def _preview(folder, commands):
    paths = []
    for trial, (row, steps) in _block_rows(folder, 375, NATIVE, "native-exit-codes.json").items():
        if not row["fixture_qualified"]:
            raise ValueError(f"The ordinary native preview failed qualification for {trial.name}")
        _verify_wrap(read(folder / row["directory"] / SUITE, "preview.json"), 375)
        run = _episode(row, steps, "")
        paths.append(dict(profile=trial.profile, search=trial.search, directory=row["directory"],
                          row=row, steps=steps, **{k: run[k] for k in (
                              "count_steps", "apply_steps", "looks_left_at_apply", "end_step")}))
    return dict(paths=paths, reproduction=commands)


def _compare_placements(preview):
    return any(p["profile"] != "full" and p["count_steps"] and p["apply_steps"] for p in preview["paths"])


def _compatibility(folder, reference):
    comparisons = []
    for trial, (row, steps) in _block_rows(folder, 393, HISTORY).items():
        if not row["fixture_qualified"]:
            raise ValueError(f"The 393 px comparison fixture did not qualify for {trial.name}")
        _verify_wrap(read(folder / row["directory"] / SUITE, "preview.json"), 393)
        prior = reference["episodes"][trial.name]
        current = _fingerprint(row, steps)
        fields = [k for k in FIELDS if current["values"][k] != prior["values"][k]]
        first = next((i for i, (a, b) in enumerate(zip_longest(prior["steps"], current["steps"]), 1)
                      if a != b), None)
        if first is not None:
            fields.append("projected_steps")
        outcome_changes = [k for k in ("verified_success", "milestones", "routes", "first_read_looks", "looks")
                           if k in fields]
        comparisons.append(dict(profile=trial.profile, search=trial.search, layout=trial.layout, matched=not fields,
                                changed_fields=fields, steps=len(steps), prior_steps=len(prior["steps"]),
                                before={k: prior["values"][k] for k in outcome_changes},
                                after={k: current["values"][k] for k in outcome_changes},
                                first_changed_step=first))
    changes = [c for c in comparisons if not c["matched"]]
    return dict(reader=READER, baseline_reader=reference["reader"], comparisons=comparisons,
                episodes=len(comparisons), steps=sum(c["steps"] for c in comparisons),
                matched=not changes, changes=changes)


def _check_codes(folder, width, selected):
    codes = read(folder / f"w{width}-default", "exit-codes.json")
    if (set(codes) != {t.name for t in selected} or any(type(code) is not int for code in codes.values())
            or any(codes[t.name] != int(t.control == "broken") for t in selected)):
        raise ValueError(f"Incomplete or unexpected fixture exits at {width} px")


def replay(folder, output):
    from .split_count_brief import write_brief

    folder = Path(folder).resolve()
    frozen = read(folder, "frozen-inputs.json")
    reference = read(folder, "393-standard-reference.json")
    if frozen != _manifest(frozen["toolchain"], reference, frozen["scene"]):
        raise ValueError("The source or baseline differs from the frozen split-count measurement")
    commands = read(folder, "reproduction.json")
    preview = _preview(folder, commands)
    compare = _compare_placements(preview)
    selected = trials() if compare else NATIVE
    _check_codes(folder, 375, selected)
    _check_codes(folder, 393, HISTORY)
    if read(folder / "w375-default", "native-exit-codes.json") != {t.name: 0 for t in NATIVE}:
        raise ValueError("The six qualified native fixtures require complete successful exits")
    if read(folder, "measurement.json") != dict(verified_manifest_sha256=_digest(frozen),
                                               episodes=len(selected) + len(HISTORY)):
        raise ValueError("The completed measurement does not match its native preview and frozen rules")
    summary = _analyze(folder, 375, "default", commands, reader=READER) if compare else None
    return write_brief(Path(output), summary, _compatibility(folder, reference), preview)


def run(checkout, fixture_python, baseline, scene, output, jobs=3, browser=None):
    checkout, output = Path(checkout).resolve(), Path(output).resolve()
    if jobs < 1 or output.is_relative_to(checkout):
        raise ValueError("Choose positive jobs and a fresh output directory outside DeckLab")
    reference = _historical_reference(Path(baseline))
    receipt = _scene_receipt(Path(scene))
    frozen = _manifest(_toolchain(fixture_python), reference, receipt)
    output.mkdir(parents=True, exist_ok=False)
    save(output / "frozen-inputs.json", frozen)
    save(output / "393-standard-reference.json", reference)
    cmd = ["python", "-m", "percept.split_count_placement", "run", "--decklab", str(checkout),
           "--fixture-python", str(fixture_python), "--scene", str(scene), "--baseline", str(baseline),
           "--output", "artifacts/my-split-count-placement", "--jobs", str(jobs)]
    if browser:
        cmd += ["--browser", str(browser)]
    commands = [subprocess.list2cmdline(cmd),
                "python -m percept.split_count_placement replay artifacts/my-split-count-placement "
                "--output artifacts/my-split-count-brief"]
    save(output / "reproduction.json", commands)

    def measure(width, selected):
        if frozen["inputs"] != _study_inputs():
            raise ValueError("The experiment inputs changed during measurement")
        block = output / f"w{width}-default"
        (block / "logs").mkdir(parents=True, exist_ok=True)
        def launch(trial):
            code = _launch(block, trial, width, "default", checkout, fixture_python, browser, reader=READER)
            print(f"{block.name} {trial.name} exit {code}", flush=True)
            return trial.name, code
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            codes = dict(pool.map(launch, selected))
        if any(codes[t.name] != int(t.control == "broken") for t in selected):
            raise ValueError(f"Unexpected fixture exit at {width} px. Inspect {block / 'logs'}")
        return codes

    codes = measure(375, NATIVE)
    save(output / "w375-default" / "native-exit-codes.json", codes)
    compare = _compare_placements(_preview(output, commands))
    if compare:
        codes.update(measure(375, [t for t in trials() if t not in NATIVE]))
    save(output / "w375-default" / "exit-codes.json", codes)
    save(output / "w393-default" / "exit-codes.json", measure(393, HISTORY))
    if frozen != _manifest(_toolchain(fixture_python), reference, receipt):
        raise ValueError("The study inputs or toolchain changed during measurement")
    save(output / "measurement.json", dict(verified_manifest_sha256=_digest(frozen),
                                           episodes=len(trials() if compare else NATIVE) + len(HISTORY)))
    return replay(output, output / "brief")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    measure = sub.add_parser("run")
    for flag in ("decklab", "fixture-python", "baseline", "scene", "output"):
        measure.add_argument("--" + flag, type=Path, required=True)
    measure.add_argument("--jobs", type=int, default=3)
    measure.add_argument("--browser", type=Path)
    review = sub.add_parser("replay")
    review.add_argument("folder", type=Path)
    review.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "run":
        run(args.decklab, args.fixture_python, args.baseline, args.scene, args.output, args.jobs, args.browser)
    else:
        replay(args.folder, args.output)


if __name__ == "__main__":
    main()
