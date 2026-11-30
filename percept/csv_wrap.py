"""Compare line wrapping of the collector number field in DeckLab's CSV guidance."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from .benchmark import save
from .core import ROOT
from .decklab_tasks import CSV, SCENARIOS
from .matrix import measured_box
from .replay import _public_steps
from .suite_adapters import get_adapter
from .suite_matrix import _digest, _toolchain, input_hashes, read_episode
from .suite_types import SuiteCase


LAYOUTS = {
    "entry-guidance": "natural",
    "entry-field-together": "together",
    "entry-wrap-restored": "restored",
}
PRIORITY = ("Keep collector number together only in conditions where it gains verified guidance "
            "and restoring the original wrapping reproduces the original outcome.")


def _plan():
    return [dict(profile=profile, rendering=rendering, layout=layout,
                 directory=f"{rendering}-{profile}/{layout}")
            for rendering in CSV.renderings for profile in CSV.profiles for layout in LAYOUTS]


def _inputs(adapter):
    inputs = input_hashes(adapter)
    for name in ("csv_wrap.py", "csv_wrap_report.py", "benchmark_report.py", "suite_viewer.html"):
        path = Path(__file__).with_name(name)
        inputs[f"percept/{name}"] = sha256(path.read_bytes()).hexdigest()
    return inputs


def _same_line(boxes):
    return abs(boxes["collector"]["y"] - boxes["number"]["y"]) < 1


def _geometry_valid(state, original):
    if not isinstance(state, dict):
        return False
    words, lines = state.get("words"), state.get("lines")
    return (isinstance(words, dict) and all(measured_box(words.get(word)) for word in ("set", "code", "collector", "number"))
            and measured_box(state.get("guide")) is not None and measured_box(state.get("template")) is not None
            and isinstance(lines, list) and bool(lines) and type(state.get("guide_lines")) is int
            and state["guide_lines"] == len(lines)
            and all(measured_box(line) and isinstance(line.get("text"), str) for line in lines)
            and " ".join(line["text"] for line in lines) == original)


def _wrap_valid(proof, layout):
    mode = LAYOUTS[layout]
    if (not isinstance(proof, dict) or proof.get("qualified") is not True
            or proof.get("mode") != mode or not isinstance(proof.get("original_text"), str)):
        return False
    original = proof["original_text"]
    needle = "set code, collector number"
    if original.count(needle) != 1:
        return False
    intended = original.replace(needle, "set code, collector\xa0number") if mode == "together" else original
    if proof.get("actual_text") != intended:
        return False
    natural, actual = proof.get("natural"), proof.get("actual")
    if not (_geometry_valid(natural, original) and _geometry_valid(actual, original)):
        return False
    if mode == "together":
        return _same_line(actual["words"])
    if actual != natural:
        return False
    if mode == "restored":
        prior = proof.get("treatment_before_restore")
        return _geometry_valid(prior, original) and _same_line(prior["words"])
    return True


def _field_projection(steps):
    # Cite a recognizable phrase or the two distinctive ends of its split in one
    # projected view. Separate stop-answer citations authenticate completed answers.
    for index, step in enumerate(steps, 1):
        chunks = [" ".join(re.findall(r"[a-z]+", text.lower()))
                  for region in step["view"]["observed_regions"]
                  if region["perceived_affordance"] == "text_block"
                  for text in region["observed_text_chunks"] or ()]
        if (any(re.search(r"\bcollector number\b", chunk) for chunk in chunks)
                or (any(chunk.endswith("code collector") for chunk in chunks)
                    and any(chunk.startswith("number and finish") for chunk in chunks))):
            return index
    return None


def _episode(root, item, code, manifest, adapter):
    folder = root / item["directory"]
    spec = SuiteCase(SCENARIOS["csv-guidance"], item["profile"], item["rendering"], "coverage")
    row = read_episode(folder, item["directory"], spec, item["layout"], code, adapter=adapter,
                       input_sha256=manifest["input_sha256"], toolchain=manifest["toolchain"])
    evidence = folder / adapter.evidence_dir
    steps = []
    if row["policy_valid"]:
        steps = _public_steps(json.loads((evidence / "policy-trace.json").read_bytes()))
    try:
        summary = json.loads((evidence / "summary.json").read_bytes())
        proof = summary["treatment"].get("field_wrap")
        empty = summary["milestones"].get("empty_collection_verified") is True
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        proof, empty = None, False
    wrap_verified = _wrap_valid(proof, item["layout"])
    if not wrap_verified:
        row["evidence_errors"].append("The measured entry-sheet wrapping did not match the requested layout.")
    row.update(field_wrap=proof if wrap_verified else None,
               fixture_qualified=row["fixture_qualified"] and wrap_verified,
               empty_collection_verified=empty, field_projection_step=_field_projection(steps))
    return row, steps


def _condition(profile, rendering, episodes, stable):
    baseline, candidate, restored = episodes
    reasons = []
    if not stable:
        reasons.append("The frozen inputs changed during the experiment.")
    if any(not (row["fixture_qualified"] and row["policy_valid"] and row["empty_collection_verified"])
           or row["evidence_errors"] for row in episodes):
        reasons.append("A fixture, wrapping measurement, empty collection or policy trace failed qualification.")
    if any(row["start_sha256"] is None or row["start_sha256"] != baseline["start_sha256"]
           or row["history_inputs"] is None or row["history_inputs"] != baseline["history_inputs"] for row in episodes):
        reasons.append("The initial collection, reader, rendering, budgets, source or toolchain differed.")
    if all(row["field_wrap"] for row in episodes):
        original, together, reversal = (row["field_wrap"] for row in episodes)
        if rendering == "default" and _same_line(original["actual"]["words"]):
            reasons.append("The original default rendering did not reproduce the line break inside collector number.")
        if (not all(proof["original_text"] == original["original_text"]
                    and proof["natural"] == original["actual"] for proof in (together, reversal))
                or reversal["actual"] != original["actual"]
                or reversal["treatment_before_restore"] != together["actual"]):
            reasons.append("The geometry or wording did not reproduce both the original and protected layouts.")
    repeat_keys = ("treatment_reached", "verified_success", "milestones", "first_read_step", "first_read_looks",
                   "evaluation_sha256")
    if any(restored.get(key) != baseline.get(key) for key in repeat_keys):
        reasons.append("Restoring the wrap did not reproduce the original readings and evaluator verdict.")
    delta = None
    if reasons:
        advice = "The comparison is inconclusive. Repeat the failed checks before choosing a wrap."
    elif not all(row["treatment_reached"] for row in episodes):
        advice = "The reader ended before opening the import sheet in at least one episode. The wrap decision remains open."
    elif candidate["verified_success"] and not baseline["verified_success"]:
        advice = "Keep collector number together for this condition. It gained verified guidance, and restoring the wrap reproduced the miss."
    elif baseline["verified_success"] and not candidate["verified_success"]:
        advice = "Keep the original wrapping for this condition. It preserved verified guidance and reproduced that completion when restored."
    elif candidate["verified_success"]:
        advice = "Both layouts verified the complete guidance. This condition gives no outcome-based reason to change the wrap."
    else:
        advice = "Neither layout verified the complete guidance after opening the sheet. The wrap decision remains open for this condition."
    if not reasons and baseline["first_read_looks"] is not None and candidate["first_read_looks"] is not None:
        delta = candidate["first_read_looks"] - baseline["first_read_looks"]
    return dict(profile=profile, rendering=rendering, qualified=not reasons, reasons=reasons, decision=advice,
                first_template_looks_delta=delta, episodes=episodes)


def _collect(root):
    manifest = json.loads((root / "frozen-inputs.json").read_bytes())
    results = json.loads((root / "fixture-exits.json").read_bytes())
    adapter = get_adapter()
    plan = _plan()
    if (manifest.get("application_revision") != adapter.pin or manifest.get("episodes") != plan
            or manifest.get("priority") != PRIORITY or type(results.get("unchanged_inputs")) is not bool
            or set(results["returncodes"]) != {item["directory"] for item in plan}
            or any(type(code) is not int for code in results["returncodes"].values())):
        raise ValueError("The saved selection differs from the declared CSV wrapping experiment")
    stable = results["unchanged_inputs"]
    traces, groups = {}, {}
    for item in plan:
        row, steps = _episode(root, item, results["returncodes"][item["directory"]], manifest, adapter)
        traces[item["directory"]] = steps
        groups.setdefault((item["profile"], item["rendering"]), []).append(row)
    conditions = [_condition(*key, rows, stable) for key, rows in groups.items()]
    return dict(application_revision=adapter.pin, unchanged_inputs=stable, priority=PRIORITY,
                qualified=all(item["qualified"] for item in conditions), conditions=conditions), traces


def run(args):
    root, checkout = args.output.absolute(), args.decklab.resolve(strict=True)
    if (args.jobs < 1 or root.resolve().is_relative_to(checkout)
            or any(path.is_symlink() or getattr(path, "is_junction", lambda: False)() for path in (root, *root.parents))):
        raise ValueError("Choose a positive job count and a fresh evidence directory outside the DeckLab checkout")
    adapter = get_adapter()
    inputs, toolchain, plan = _inputs(adapter), _toolchain(args.fixture_python), _plan()
    root.mkdir(parents=True, exist_ok=False)
    save(root / "frozen-inputs.json", dict(application_revision=adapter.pin, priority=PRIORITY, episodes=plan,
                                         input_sha256=inputs, toolchain=toolchain))

    def measure(item):
        spec = SuiteCase(SCENARIOS["csv-guidance"], item["profile"], item["rendering"], "coverage")
        cmd = adapter.command(checkout, root / item["directory"], spec, item["layout"], omit_placement=False,
                              fixture_python=args.fixture_python, browser=args.browser, revision=adapter.pin,
                              max_looks=None, playwright=None)
        return item["directory"], subprocess.run(cmd, check=False, cwd=ROOT).returncode

    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        codes = dict(executor.map(measure, plan))
    stable = _inputs(adapter) == inputs and _toolchain(args.fixture_python) == toolchain
    save(root / "fixture-exits.json", dict(unchanged_inputs=stable, returncodes=codes))
    matrix, traces = _collect(root)
    save(root / "matrix.json", matrix)
    return _export(matrix, traces, root / "replay")


def _export(matrix, traces, output):
    from .csv_wrap_report import render_report
    render_report(matrix, traces, output)
    print(f"Fixture and comparison checks passed = {matrix['qualified']}. Open {output / 'index.html'}")
    return 0 if matrix["qualified"] else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview", help="list the layouts, policy conditions and design priority")
    live = commands.add_parser("run", help="qualify the CSV wrap, protected field and restoration")
    live.add_argument("--decklab", type=Path, required=True)
    live.add_argument("--fixture-python", default=sys.executable)
    live.add_argument("--browser")
    live.add_argument("--jobs", type=int, default=1)
    live.add_argument("--output", type=Path, required=True)
    replay = commands.add_parser("replay", help="recheck the saved fixtures and rebuild the standalone report")
    replay.add_argument("evidence", type=Path)
    replay.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "preview":
            print(PRIORITY)
            plan = _plan()
            print(f"{len(plan)} fresh fixtures")
            for item in plan:
                print(item["rendering"], item["profile"], item["layout"])
            return 0
        if args.command == "run":
            return run(args)
        matrix, traces = _collect(args.evidence)
        if _digest(matrix) != _digest(json.loads((args.evidence / "matrix.json").read_bytes())):
            raise ValueError("The matrix differs from the verdicts and measurements rebuilt from the saved evidence")
        return _export(matrix, traces, args.output)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"CSV wrap {args.command} failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
