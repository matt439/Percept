"""Run and judge screenshot-free DeckLab episodes in fresh fixtures."""
import argparse
import hashlib
import itertools
import json
from math import isfinite
from pathlib import Path
import subprocess
import sys

from .core import ROOT, Box
from .decklab import PIN, SCAN_STRATEGIES, SUITE
from .external_policy import add_llm_arguments, llm_settings

PROFILES = ("full", "reference", "narrow")
CANDIDATES = ("raised-undo", "row-undo")
RENDERINGS = ("default", "enlarged")
POLICY_PROTOCOL_FIELDS = {"task", "seed", "schema_version", "viewport_css_px", "fixation_css_px", "budgets", "recent_turns"}
INPUTS = ("percept/core.py", "percept/demo.py", "percept/browser_adapter.py", "percept/browser_policy.py",
          "percept/decklab_worker.cjs", "percept/decklab.py", "percept/matrix.py",
          "percept/csv_treatment.cjs",
          "contracts/action.schema.json", "contracts/action-result.schema.json",
          "contracts/persona.schema.json", "contracts/view.schema.json",
          "contracts/personas/attentive-foveated-baseline.json", "contracts/personas/narrow-field-only.json")


def fingerprint(policy_engine="deterministic"):
    files = INPUTS + (("percept/external_policy.py", "percept/llm_policy.py") if policy_engine == "llm" else ())
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files}


def measured_box(value):
    fields = ("x", "y", "width", "height")
    if isinstance(value, dict) and all(_number(value.get(key)) for key in fields):
        if value["width"] > 0 and value["height"] > 0:
            return Box(*(value[key] for key in fields))
    return None


def _number(value):
    return type(value) is int or (type(value) is float and isfinite(value))


def shifted(before, after, dy):
    return bool(before and after and all(abs(offset) < 1 for offset in (
        after.x - before.x, after.y - before.y - dy,
        after.width - before.width, after.height - before.height,
    )))


def row_placement_verified(treatment):
    if not isinstance(treatment, dict) or treatment.get("adjacent") is not True:
        return False
    before, after, row, anchor = (measured_box(treatment.get(key)) for key in ("before", "after", "row", "anchor"))
    if not all((before, after, row, anchor)):
        return False
    gap = after.x - anchor.x - anchor.width
    return (not shifted(before, after, 0) and abs(after.width - before.width) < 1
            and abs(after.height - before.height) < 1 and row.fits(after) and row.fits(anchor)
            and abs(gap - 8) < 1 and abs(after.centre()[1] - anchor.centre()[1]) < 1)


def rendering_verified(proof, name):
    if name not in RENDERINGS or not isinstance(proof, dict):
        return False
    scale = 1 if name == "default" else 1.25
    if (proof.get("name") != name or proof.get("qualified") is not True
            or not _number(proof.get("scale")) or proof["scale"] != scale):
        return False
    labels_to_check = ("apply", "slots", "explanation")
    samples = []
    for key in ("default", "actual"):
        sample = proof.get(key)
        if not isinstance(sample, dict):
            return False
        viewport, root, labels = (sample.get(part) for part in ("viewport", "root_font_css_px", "labels"))
        if (not isinstance(viewport, dict) or not all(_number(viewport.get(dim)) and viewport[dim] > 0
                                                      for dim in ("width", "height", "dpr"))
                or not _number(root) or root <= 0 or not isinstance(labels, dict)):
            return False
        for label in labels_to_check:
            measure = labels.get(label)
            if (not isinstance(measure, dict) or not measured_box(measure.get("bounds"))
                    or not _number(measure.get("font_css_px")) or measure["font_css_px"] <= 0
                    or type(measure.get("lines")) is not int or measure["lines"] < 1
                    or type(measure.get("clipped")) is not bool):
                return False
        samples.append(sample)
    default, actual = samples
    if name == "default":
        return actual == default
    return (actual["viewport"] == default["viewport"]
            and abs(actual["root_font_css_px"] - default["root_font_css_px"] * scale) < 0.05
            and all(abs(actual["labels"][label]["font_css_px"]
                        - default["labels"][label]["font_css_px"] * scale) < 0.05 for label in labels_to_check))


def evaluate_pair(native, candidate):
    """Do not turn a censored look count or missing oracle into a performance delta."""
    plain, moved = (measured_box(run.get("undo_box")) for run in (native, candidate))
    candidate_layout = candidate.get("layout", "raised-undo")
    if candidate_layout == "row-undo":
        treatment = candidate.get("undo_treatment")
        manipulation_verified = (row_placement_verified(treatment)
                                 and shifted(plain, measured_box(treatment["before"]), 0)
                                 and shifted(moved, measured_box(treatment["after"]), 0))
    else:
        manipulation_verified = shifted(plain, moved, -300)
    rendering = native.get("rendering")
    measured_pair = candidate_layout == "row-undo" or rendering is not None or candidate.get("rendering") is not None
    conditions_match = (not measured_pair or (
        rendering == candidate.get("rendering")
        and rendering_verified(native.get("rendering_evidence"), rendering)
        and native.get("rendering_evidence") == candidate.get("rendering_evidence")
        and native.get("start_sha256") is not None and native["start_sha256"] == candidate.get("start_sha256")
    ))
    model_pair = native.get("policy_engine") == "llm" or candidate.get("policy_engine") == "llm"
    configuration_matches = not model_pair or all((
        native.get("configuration_matches"), candidate.get("configuration_matches"),
        native.get("model_settings") == candidate.get("model_settings"),
        native.get("reported_model") == candidate.get("reported_model"),
        native.get("policy_protocol") == candidate.get("policy_protocol"),
        native.get("preview_sha256") == candidate.get("preview_sha256"),
    ))
    policy_runs_completed = not model_pair or all((native.get("policy_completed"), candidate.get("policy_completed")))
    comparable = bool(native["qualified"] and candidate["qualified"] and manipulation_verified
                      and conditions_match and configuration_matches and policy_runs_completed)
    n, r = native.get("looks_before_undo"), candidate.get("looks_before_undo")
    pair = dict(comparable=comparable, manipulation_verified=manipulation_verified,
                native_success=native.get("success"), candidate_success=candidate.get("success"),
                observed_look_delta=(r-n if comparable and n is not None and r is not None else None))
    if candidate_layout == "raised-undo":
        pair["raised_success"] = pair["candidate_success"]
    if measured_pair:
        pair["conditions_match"] = conditions_match
    if model_pair:
        pair.update(configuration_matches=configuration_matches, policy_runs_completed=policy_runs_completed)
    return pair


def read_run(path, layout, profile, code, task="marwyn", scan_strategy="coverage", *, model_settings=None,
             rendering=None):
    row = dict(task=task, layout=layout, profile=profile, scan_strategy=scan_strategy,
               returncode=code, qualified=False)
    if model_settings is not None:
        row.update(policy_engine="llm", policy_completed=False, configuration_matches=False)
    try:
        envelope = json.loads((path / "run.json").read_text(encoding="utf-8"))
        case = json.loads((path / SUITE / "summary.json").read_text(encoding="utf-8"))
        treatment = case.get("undo_treatment", {})
        raw_images = any(p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
                         for p in path.rglob("*"))
        proof = (code == 0 and envelope["completed"] and envelope["cleanup"]["complete"]
                 and envelope["cleanup"]["fixture_temporary_data_removed"]
                 and envelope["source"]["pinned_archive_commit"] == PIN
                 and case["task"] == task and case["layout"] == layout
                 and case["milestones"]["no_persistent_write_requested"] and not raw_images)
        policy = case["policy"]
        profile_matches = policy["profile"] == profile and policy.get("scan_strategy") == scan_strategy
        if model_settings is not None:
            protocol = policy.get("protocol")
            failure = policy.get("failure")
            reported_model = policy.get("reported_model")
            row.update(qualified=bool(proof), policy_protocol=protocol, reported_model=reported_model,
                       policy_failure=failure)
            # DeckLab sanitizes origins in its browser summary. The trusted broker
            # trace preserves the endpoint used by the isolated policy subprocess.
            external = json.loads((path / SUITE / "policy-trace.json").read_text(encoding="utf-8"))["external"]
            settings = external["settings"]
            summary_settings = policy.get("settings")
            configuration_matches = (policy.get("engine") == "llm" and profile_matches
                                     and isinstance(protocol, dict) and POLICY_PROTOCOL_FIELDS <= protocol.keys()
                                     and isinstance(settings, dict)
                                     and settings == model_settings
                                     and summary_settings in (settings, {**settings, "endpoint": "[external origin]"})
                                     and all(external.get(key) == policy.get(key)
                                             for key in ("engine", "protocol", "failure", "reported_model")))
            row.update(preview_sha256=hashlib.sha256((path / SUITE / "preview.json").read_bytes()).hexdigest(),
                       model_settings=settings, configuration_matches=configuration_matches)
        else:
            proof = proof and profile_matches
        if rendering is not None:
            rendering_evidence = case.get("rendering")
            row.update(rendering=rendering, rendering_evidence=rendering_evidence)
            if rendering_verified(rendering_evidence, rendering):
                trace = json.loads((path / SUITE / "policy-trace.json").read_text(encoding="utf-8"))
                preview_bytes = (path / SUITE / "preview.json").read_bytes()
                preview = json.loads(preview_bytes)
                if rendering_evidence["actual"]["viewport"] == {key: preview[key] for key in ("width", "height", "dpr")}:
                    start = dict(preview_sha256=hashlib.sha256(preview_bytes).hexdigest(), seed=trace["seed"],
                                 initial_view=trace["trace"][0]["view"], fixture=case["fixture"],
                                 source=envelope["source"]["digest"], browser=case["browser_version"],
                                 playwright=case["playwright_core_version"])
                    row["start_sha256"] = hashlib.sha256(json.dumps(start, sort_keys=True).encode("utf-8")).hexdigest()
        evaluation = policy["evaluation"]
        metrics = policy["metrics"]
        if task == "csv-guidance":
            milestones = case["milestones"]
            proof = (proof and milestones["empty_collection_verified"] is True
                     and milestones["download_requested"] is False and milestones["file_picker_opened"] is False)
            row.update(disclosure_opened=evaluation["disclosure_opened"], template_visible=evaluation["template_visible"],
                       set_code_supported=evaluation["set_code_supported"],
                       collector_number_supported=evaluation["collector_number_supported"],
                       template_observation_supported=evaluation["template_observation_supported"],
                       scroll_attempts=metrics["scroll_attempts"], scrolls_applied=metrics["scrolls_applied"])
        else:
            row.update(answer_correct=evaluation["answer_correct"], applied=evaluation["applied"],
                       restored=evaluation["restored"], undo_box=treatment.get("after"),
                       undo_treatment=treatment,
                       looks_before_undo=metrics["looks_before_target_read"])
        row.update(qualified=bool(proof), success=evaluation["verified_success"], looks=metrics["looks"])
        if model_settings is not None:
            row.update(policy_completed=failure is None and isinstance(reported_model, str) and bool(reported_model),
                       undo_read=row["looks_before_undo"] is not None)
    except (OSError, KeyError, ValueError, TypeError, IndexError, AttributeError) as exc:
        row["evidence_error"] = type(exc).__name__
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path)
    parser.add_argument("--fixture-python", default=sys.executable)
    parser.add_argument("--browser")
    parser.add_argument("--task", choices=("marwyn", "csv-guidance"), default="marwyn")
    parser.add_argument("--scan-strategy", choices=SCAN_STRATEGIES, default="coverage",
                        help="Undo search strategy for the Marwyn comparison")
    parser.add_argument("--candidate", choices=CANDIDATES, default="raised-undo",
                        help="Undo placement to compare with native Undo")
    parser.add_argument("--rendering", choices=RENDERINGS, default="default",
                        help="text rendering for both layouts in a Marwyn comparison")
    parser.add_argument("--profile", choices=PROFILES, help="LLM profile for both layouts (default: reference)")
    add_llm_arguments(parser)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.task == "csv-guidance" and args.scan_strategy != "coverage":
        parser.error("Alternate scan strategies are only available for marwyn")
    if args.task != "marwyn" and (args.candidate != "raised-undo" or args.rendering != "default"):
        parser.error("Undo layout and text rendering comparisons require the Marwyn task")
    model_args = []
    model_settings = llm_settings(parser, args)
    profiles = PROFILES
    if model_settings is not None:
        if args.task != "marwyn" or args.scan_strategy != "coverage":
            parser.error("LLM pairs require the Marwyn task with the default scan setting")
        model_args = ["--policy-engine", "llm"]
        for key in ("model", "endpoint", "temperature", "timeout", "max_output_tokens"):
            model_args.extend(("--" + key.replace("_", "-"), str(model_settings[key])))
        profiles = (args.profile or "reference",)
    elif args.profile:
        parser.error("--profile requires --policy-engine llm")
    out = args.output.absolute()
    source = args.decklab.resolve()
    if source in (out.resolve(), *out.resolve().parents):
        parser.error("Use an output directory outside DeckLab")
    if any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (out,*out.parents)):
        parser.error("Do not use linked evidence directories")
    if out.exists():
        parser.error("Choose a fresh directory for the paired experiment")
    out.mkdir(parents=True)
    start = fingerprint(args.policy_engine)
    rows = []
    layouts = ("native", args.candidate) if args.task == "marwyn" else ("native",)
    rendering = args.rendering if args.task == "marwyn" else None
    for layout, profile in itertools.product(layouts, profiles):
        case = out / f"{layout}-{profile}"
        cmd = [sys.executable, "-m", "percept.decklab", "--decklab", str(source),
               "--fixture-python", args.fixture_python, "--output", str(case),
               "--task", args.task, "--policy", profile, "--layout", layout,
               "--scan-strategy", args.scan_strategy, *model_args]
        if args.browser:
            cmd += ["--browser", args.browser]
        if rendering is not None:
            cmd += ["--rendering", rendering]
        # Each worker owns and enforces the fixture timeout and process cleanup.
        code = subprocess.run(cmd, cwd=ROOT, check=False).returncode
        rows.append(read_run(case, layout, profile, code, args.task, scan_strategy=args.scan_strategy,
                             model_settings=model_settings, rendering=rendering))
    stable = start == fingerprint(args.policy_engine)
    completeness = stable and all(r["qualified"] for r in rows)
    report = dict(task=args.task, scan_strategy=args.scan_strategy, pinned_decklab=PIN, input_sha256=start,
                  unchanged_inputs=stable, qualified_matrix=completeness, runs=rows)
    if args.task == "marwyn":
        report.update(candidate=args.candidate, rendering=args.rendering)
        lookup = {(r["layout"], r["profile"]): r for r in rows}
        report["pairs"] = {p: evaluate_pair(lookup["native", p], lookup[args.candidate, p]) for p in profiles}
        if model_settings is not None:
            pair = report["pairs"][profiles[0]]
            completeness = completeness and pair["comparable"]
            report.update(policy_engine="llm", requested_model_settings=model_settings, completed_experiment=completeness)
        else:
            completeness = report["qualified_matrix"] = completeness and all(
                pair["comparable"] for pair in report["pairs"].values())
    (out / "matrix.json").write_text(json.dumps(report, indent=2)+"\n",encoding="utf-8")
    print(f"Isolated {args.task} evidence: {out / 'matrix.json'}")
    return 0 if completeness else 1


if __name__ == "__main__":
    raise SystemExit(main())
