"""Run and judge screenshot-free DeckLab episodes in fresh fixtures."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys

from .core import ROOT
from .decklab import PIN, SCAN_STRATEGIES, SUITE
from .external_policy import add_llm_arguments, llm_settings

PROFILES = ("full", "reference", "narrow")
LAYOUTS = ("native", "raised-undo")
POLICY_PROTOCOL_FIELDS = {"task", "seed", "schema_version", "viewport_css_px", "fixation_css_px", "budgets", "recent_turns"}
INPUTS = ("percept/core.py", "percept/demo.py", "percept/browser_policy.py",
          "percept/decklab_worker.cjs", "percept/decklab.py", "percept/matrix.py",
          "contracts/action.schema.json", "contracts/action-result.schema.json",
          "contracts/persona.schema.json", "contracts/view.schema.json",
          "contracts/personas/attentive-foveated-baseline.json", "contracts/personas/narrow-field-only.json")


def fingerprint(policy_engine="deterministic"):
    files = INPUTS + (("percept/external_policy.py", "percept/llm_policy.py") if policy_engine == "llm" else ())
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files}


def evaluate_pair(native, raised):
    """Do not turn a censored look count or missing oracle into a performance delta."""
    plain, moved = native.get("undo_box"), raised.get("undo_box")
    manipulation_verified = isinstance(plain, dict) and isinstance(moved, dict) and all(
        isinstance(plain.get(key), (int, float)) and isinstance(moved.get(key), (int, float))
        and abs(moved[key] - plain[key] - offset) < 1
        for key, offset in (("x", 0), ("y", -300), ("width", 0), ("height", 0)))
    model_pair = native.get("policy_engine") == "llm" or raised.get("policy_engine") == "llm"
    configuration_matches = not model_pair or all((
        native.get("configuration_matches"), raised.get("configuration_matches"),
        native.get("model_settings") == raised.get("model_settings"),
        native.get("reported_model") == raised.get("reported_model"),
        native.get("policy_protocol") == raised.get("policy_protocol"),
        native.get("preview_sha256") == raised.get("preview_sha256"),
    ))
    policy_runs_completed = not model_pair or all((native.get("policy_completed"), raised.get("policy_completed")))
    comparable = bool(native["qualified"] and raised["qualified"] and manipulation_verified
                      and configuration_matches and policy_runs_completed)
    n, r = native.get("looks_before_undo"), raised.get("looks_before_undo")
    pair = dict(comparable=comparable, manipulation_verified=manipulation_verified,
                native_success=native.get("success"), raised_success=raised.get("success"),
                observed_look_delta=(r-n if comparable and n is not None and r is not None else None))
    if model_pair:
        pair.update(configuration_matches=configuration_matches, policy_runs_completed=policy_runs_completed)
    return pair


def read_run(path, layout, profile, code, task="marwyn", scan_strategy="coverage", *, model_settings=None):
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
                       looks_before_undo=metrics["looks_before_target_read"])
        row.update(qualified=bool(proof), success=evaluation["verified_success"], looks=metrics["looks"])
        if model_settings is not None:
            row.update(policy_completed=failure is None and isinstance(reported_model, str) and bool(reported_model),
                       undo_read=row["looks_before_undo"] is not None)
    except (OSError, KeyError, ValueError, TypeError) as exc:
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
    parser.add_argument("--profile", choices=PROFILES, help="LLM profile for both layouts (default: reference)")
    add_llm_arguments(parser)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.task == "csv-guidance" and args.scan_strategy != "coverage":
        parser.error("Alternate scan strategies are only available for marwyn")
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
    layouts = LAYOUTS if args.task == "marwyn" else ("native",)
    for layout, profile in itertools.product(layouts, profiles):
        case = out / f"{layout}-{profile}"
        cmd = [sys.executable, "-m", "percept.decklab", "--decklab", str(source),
               "--fixture-python", args.fixture_python, "--output", str(case),
               "--task", args.task, "--policy", profile, "--layout", layout,
               "--scan-strategy", args.scan_strategy, *model_args]
        if args.browser:
            cmd += ["--browser", args.browser]
        # Each worker owns and enforces the fixture timeout and process cleanup.
        code = subprocess.run(cmd, cwd=ROOT, check=False).returncode
        rows.append(read_run(case, layout, profile, code, args.task, scan_strategy=args.scan_strategy, model_settings=model_settings))
    stable = start == fingerprint(args.policy_engine)
    completeness = stable and all(r["qualified"] for r in rows)
    report = dict(task=args.task, scan_strategy=args.scan_strategy, pinned_decklab=PIN, input_sha256=start,
                  unchanged_inputs=stable, qualified_matrix=completeness, runs=rows)
    if args.task == "marwyn":
        lookup = {(r["layout"], r["profile"]): r for r in rows}
        report["pairs"] = {p: evaluate_pair(lookup["native", p], lookup["raised-undo", p]) for p in profiles}
        if model_settings is not None:
            pair = report["pairs"][profiles[0]]
            completeness = completeness and pair["comparable"]
            report.update(policy_engine="llm", requested_model_settings=model_settings, completed_experiment=completeness)
        else:
            completeness = report["qualified_matrix"] = completeness and report["pairs"]["full"]["comparable"]
    (out / "matrix.json").write_text(json.dumps(report, indent=2)+"\n",encoding="utf-8")
    print(f"Isolated {args.task} evidence: {out / 'matrix.json'}")
    return 0 if completeness else 1


if __name__ == "__main__":
    raise SystemExit(main())
