"""Compare the enlarged DeckLab status at native and shorter line lengths with Undo held fixed."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from .benchmark import save
from .benchmark_report import write_report
from .core import ROOT
from .decklab import PIN, SUITE
from .decklab_tasks import UNDO
from .demo import NARROW
from .matrix import fingerprint, rendering_verified
from .reading_benchmark import read_status
from .replay import _public_steps
from .step_evidence import _looks_before
from .suite_matrix import _digest, _toolchain, read_episode
from .suite_types import Scenario, SuiteCase


WRAPS = ("native", "after-open")
PATHS = [(profile, search) for profile in ("narrow", "reference")
         for search in ("coverage", "top-to-bottom")] + [("full", "coverage")]
PRIORITY = ("Prefer the wrap if a narrow search gains an independently supported count and temporary Apply "
            "while existing paths preserve both. A prescribed reading is a separate diagnostic.")


def inputs():
    extra = ("draft_wrap.py", "draft_wrap.cjs", "reading_benchmark.py", "suite_types.py", "suite_matrix.py",
             "decklab_tasks.py", "suite_evidence.py", "step_evidence.py", "undo_evidence.py", "replay.py",
             "benchmark.py", "benchmark_report.py", "benchmark_viewer.html")
    return {**fingerprint(), **{"percept/" + name: sha256((ROOT / "percept" / name).read_bytes()).hexdigest()
                                for name in extra}}


def read(directory, name):
    return json.loads((directory / name).read_bytes())


def status_words(capture, measurement):
    """Corroborate the independent range measurements against visible consecutive same-node words."""
    words = measurement["words"]
    index = next((i for i, w in enumerate(words) if w["text"] == "98"), len(words))
    phrase = words[index:index + 3]
    if [w["text"] for w in phrase] != ["98", "open", "slots"]:
        raise ValueError("Missing measured count or qualifier")
    captured = [(row["source_node"], w) for row in capture["text"] for w in row["words"]]
    for offset in range(len(captured) - 2):
        found = captured[offset:offset + 3]
        if len({source for source, _ in found}) != 1:
            continue
        first = found[0][1]["source_index"]
        if all(w["text"] == m["text"] and w["source_index"] == first + i
               and all(abs(w["box"][k] - m[k]) < .05 for k in ("x", "y", "width", "height"))
               for i, ((_, w), m) in enumerate(zip(found, phrase))):
            return phrase
    raise ValueError("The same visible status did not supply the measured words")


def qualified_route_preview(directory, width, layout="after-open", *, rendering="enlarged"):
    """Check the measured status against the policy and independent per-button previews."""
    evidence = Path(directory) / SUITE
    case = read(evidence, "summary.json")
    proofs = case["draft_wrap"]
    proof = proofs["preview"]
    routes = case["treatment"]["route_probes"]
    phases = {f"route-proof-{route}-preview" for route in routes}
    if "native" not in routes or set(proofs) != {"preview", *phases}:
        raise ValueError("Missing route preview measurements")
    capture = read(evidence, "preview.json")
    if any(proofs[phase] != proof or read(evidence, phase + ".json") != capture for phase in phases):
        raise ValueError("A fresh Undo probe used a different preview")
    before, after = proof["original"], proof["actual"]
    original = read(evidence, "draft-wrap-original.json")
    if any((scene["width"], scene["height"], scene["dpr"]) != (width, 852, 2)
           for scene in (original, capture)):
        raise ValueError("Preview viewport differs from the requested condition")
    font_size = {"default": 16, "enlarged": 20}[rendering]
    if (proof["qualified"] is not True or proof["layout"] != layout
            or before["font_css_px"] != font_size or after["font_css_px"] != font_size or before["font"] != after["font"]
            or [w["text"] for w in before["words"]] != [w["text"] for w in after["words"]]):
        raise ValueError("Unqualified draft status or changed wording or font")
    if layout in ("after-open", "after-open-high"):
        if not (after["padding_inline_css_px"] == after["padding_inline_end_css_px"] == 60
                and 0 < after["content_width_css_px"] < before["content_width_css_px"]):
            raise ValueError("The enlarged status did not receive the frozen three-em padding")
    elif layout != "native" or before != after:
        raise ValueError("Unexpected status layout or changed native geometry")

    def lines(words):
        groups = []
        for word in words:
            if not groups or abs(word["y"] - groups[-1][-1]["y"]) >= .5:
                groups.append([])
            groups[-1].append(word)
        return [" ".join(word["text"] for word in group) for group in groups]

    original_lines = lines(status_words(original, before))
    phrase = status_words(capture, after)
    actual_lines = lines(phrase)
    if layout == "after-open-high":
        if actual_lines != ["98 open", "slots"] or not same_wrap_higher(proof):
            raise ValueError("The raised status did not preserve the wrapped text and preview buttons")
    if width == 393 and rendering == "enlarged":
        expected = ["98 open slots"] if layout == "native" else ["98 open", "slots"]
        slots = phrase[-1]
        first_on_line = next(w for w in after["words"] if abs(w["y"] - slots["y"]) < .5)
        if (original_lines != ["98 open slots"] or actual_lines != expected
                or layout != "native" and (first_on_line != slots or slots["x"] >= phrase[0]["x"])):
            raise ValueError("The original width did not reproduce the qualified status lines")
    return dict(original_lines=original_lines, actual_lines=actual_lines)


def same_wrap_higher(proof):
    wrapped, actual = proof["wrapped"], proof["actual"]
    before, after = wrapped["words"], actual["words"]
    shift = before[0]["y"] - after[0]["y"]
    return (shift > 0 and len(before) == len(after)
            and all(wrapped[key] == actual[key] for key in wrapped if key != "words")
            and all(dict(word, y=word["y"] - shift) == moved for word, moved in zip(before, after))
            and proof["buttons_before"] == proof["buttons_after"]
            and any(button["text"] == "Use this draft" for button in proof["buttons_after"]))


def measure(directory, profile, search, wrap, code):
    evidence = directory / SUITE
    case, trace = read(evidence, "summary.json"), read(evidence, "policy-trace.json")
    spec = SuiteCase(Scenario("preview", "Draft status", UNDO, "native"), profile, "enlarged", search)
    episode = read_episode(directory, directory.name, spec, "native", code)
    if not episode["policy_valid"] or episode["evidence_errors"]:
        raise ValueError(f"{directory.name}: {episode['evidence_errors']}")
    original, capture = read(evidence, "draft-wrap-original.json"), read(evidence, "preview.json")
    proof = case["draft_wrap"]["preview"]
    status_words(original, proof["original"])
    count, open_word, slots = status_words(capture, proof["actual"])
    baseline = proof["original"]
    checks = {
        "fixture_and_native_undo": episode["fixture_qualified"],
        "enlarged": rendering_verified(case["rendering"], "enlarged"),
        "same_treatment_in_fresh_editor": proof == case["draft_wrap"]["layout-proof-preview"],
        "word_order_and_font": [w["text"] for w in baseline["words"]] ==
                               [w["text"] for w in proof["actual"]["words"]]
                               and baseline["font"] == proof["actual"]["font"],
        "measured_wrap": (proof["qualified"] and proof["layout"] == wrap
                          and count["y"] == open_word["y"] and
                          (proof["actual"] == baseline if wrap == "native" else
                           slots["y"] > open_word["y"] and
                           next(w for w in proof["actual"]["words"] if w["y"] == slots["y"]) == slots)),
        "no_persistent_writes": case["unexpected_write_requests"] == [],
    }
    steps = _public_steps(trace)
    answer, apply = episode["milestones"][:2]
    checks["supported_milestones"] = all(bool(m["steps"]) == m["verified"] for m in (answer, apply))
    first = max(answer["steps"]) if answer["steps"] else None
    envelope = read(directory, "run.json")
    initial = steps[0]["view"]
    fixed = dict(original=original, original_measurement=baseline, fixture=case["fixture"],
                 native_undo=case["treatment"]["after"],
                 source=envelope["source"]["digest"], runtime=envelope.get("toolchain"),
                 browser=case["browser_version"], playwright=case["playwright_core_version"],
                 fixation=initial["fixation_css_px"], run_budget=initial["budgets"]["looks_remaining"],
                 actions=initial["budgets"]["actions_remaining"], seed=trace["seed"])
    row = dict(profile=profile, search=search, wrap=wrap, directory=directory.name, checks=checks,
               fixed_sha256=_digest(fixed), browser=case["browser_version"],
               count_steps=answer["steps"], apply_steps=apply["steps"], restored=trace["evaluation"]["restored"],
               end_step=len(steps), looks=trace["metrics"]["looks"],
               looks_to_supported_count=_looks_before(steps, first) if first else None)
    return row, steps


def prescribed(directory):
    evidence = directory / SUITE
    capture = read(evidence, "preview.json")
    proof = read(evidence, "summary.json")["draft_wrap"]["preview"]
    count, open_word, slots = status_words(capture, proof["actual"])
    # Select the midpoint of the count fragment and then the centre of the qualifier.
    # The prescribed reader receives only the two points and ordinary projections.
    points = [((count["x"] + open_word["x"] + open_word["width"]) / 2, count["y"] + count["height"] / 2),
              (slots["x"] + slots["width"] / 2, slots["y"] + slots["height"] / 2)]
    trial, trace = read_status({"capture": capture}, points, profile=NARROW)
    return trial, _public_steps({"trace": trace})


def recommendation(pairs):
    if not all(p["qualified"] for p in pairs):
        return "Inconclusive. A matched fixture pair did not qualify."
    gained, lost = [], []
    for pair in pairs:
        before, after = [all(row[k] for k in ("count_steps", "apply_steps")) for row in pair["runs"]]
        if after and not before:
            gained.append(pair["profile"])
        if before and not after:
            lost.append(pair["profile"])
    if "narrow" in gained and not lost:
        return "Use the shorter status line for the measured preview. It gained a narrow count and Apply path."
    if lost:
        return "Keep the native status for the required paths. The shorter line lost a working count and Apply path."
    return "Keep the native status for ordinary search. The shorter line gained no narrow count and Apply path."


def decision_findings(pairs, decision):
    """Link both arms of every outcome that determines the recommendation."""
    def reached(row):
        return bool(row["count_steps"] and row["apply_steps"])

    changed = [pair for pair in pairs if reached(pair["runs"][0]) != reached(pair["runs"][1])]
    findings = []
    for pair in changed or [item for item in pairs if item["profile"] == "narrow"]:
        if not pair["qualified"]:
            continue
        for row in pair["runs"]:
            success = reached(row)
            explanation = ("The evaluator verified the cited count and the temporary edit."
                           if success else f"The search used {row['looks']} looks and ended before temporary Apply.")
            outcome = "Verified count and Apply" if success else "Ended before verified count and Apply"
            findings.append(dict(trace=[row["directory"]], step=row["apply_steps"][0] if success else row["end_step"],
                                 condition=row["directory"], outcome=outcome if findings else decision,
                                 explanation=explanation))
    return findings


def run(decklab, fixture_python, output, jobs=2, browser=None):
    if jobs < 1:
        raise ValueError("Choose at least one fixture worker")
    output = output.resolve()
    if output.is_relative_to(decklab.resolve()):
        raise ValueError("Choose a fresh output directory outside the DeckLab checkout")
    output.mkdir(parents=True, exist_ok=False)
    frozen, toolchain = inputs(), _toolchain(fixture_python)
    conditions = [(profile, search, wrap) for profile, search in PATHS for wrap in WRAPS]
    save(output / "frozen-inputs.json", dict(application_revision=PIN, priority=PRIORITY, paths=conditions,
         rendering="enlarged", undo="native", input_sha256=frozen, toolchain=toolchain))

    def launch(condition):
        profile, search, wrap = condition
        folder = output / f"{profile}-{search}-{wrap}"
        command = [sys.executable, "-m", "percept.decklab", "--decklab", str(decklab),
                   "--fixture-python", str(fixture_python), "--output", str(folder), "--task", "marwyn",
                   "--policy", profile, "--scan-strategy", search, "--layout", "native",
                   "--rendering", "enlarged", "--draft-wrap", wrap]
        if browser:
            command.extend(["--browser", str(browser)])
        return subprocess.run(command, cwd=ROOT, check=False).returncode

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        codes = dict(zip(conditions, pool.map(launch, conditions)))
    stable = inputs() == frozen and _toolchain(fixture_python) == toolchain
    pairs, findings, traces, diagnostics = [], [], {}, {}
    for profile, search in PATHS:
        rows = []
        for wrap in WRAPS:
            name = f"{profile}-{search}-{wrap}"
            row, traces[name] = measure(output / name, profile, search, wrap, codes[profile, search, wrap])
            rows.append(row)
            for step in row["count_steps"]:
                findings.append(dict(trace=[name], step=step, condition=name, outcome="Verified count of 98",
                                     explanation="The cited projection contributed to the source-verified status answer."))
            for step in row["apply_steps"]:
                findings.append(dict(trace=[name], step=step, condition=name, outcome="Applied the temporary draft",
                                     explanation="The ordinary coordinate click installed the expected cards."))
            if not row["apply_steps"]:
                findings.append(dict(trace=[name], step=row["end_step"], condition=name, outcome="Stopped before Apply",
                                     explanation=f"The search used {row['looks']} looks. The editor was never changed."))
        left, right = rows
        looks = [row["looks_to_supported_count"] for row in rows]
        pairs.append(dict(profile=profile, search=search, runs=rows,
                          qualified=stable and all(all(row["checks"].values()) for row in rows)
                                    and left["fixed_sha256"] == right["fixed_sha256"],
                          difference_in_looks_to_supported_count=None if None in looks else looks[1] - looks[0]))
    for wrap in WRAPS:
        name = f"prescribed-{wrap}"
        diagnostic, traces[name] = prescribed(output / f"narrow-coverage-{wrap}")
        verdict = diagnostic["evaluation"]["answer_verdict"]
        diagnostics[wrap] = diagnostic
        for index, step in enumerate(traces[name], 1):
            if index > 1:
                findings.append(dict(trace=[name], step=index, condition=name, outcome=f"Diagnostic answer {verdict}",
                                     explanation="The narrow reader used the measured count and qualifier points."))
    qualified = all(p["qualified"] for p in pairs)
    policy_checked = all(all(d["checks"].values()) and d["evaluation"]["answer_verdict"] != "unsupported"
                         for d in diagnostics.values())
    decision = recommendation(pairs)
    findings = decision_findings(pairs, decision) + findings
    summary = dict(priority=PRIORITY, recommendation=decision, stable_inputs=stable, application_revision=PIN,
                   pairs=pairs, diagnostics=diagnostics, scene_qualification=qualified,
                   policy_checks_passed=policy_checked, browser_version=pairs[0]["runs"][0]["browser"], findings=findings)
    component = output / "enlarged-draft"
    component.mkdir()
    save(component / "projected-traces.json", traces)
    save(output / "summary.json", summary)
    write_report(output, {component.name: summary})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path)
    parser.add_argument("--fixture-python", default=sys.executable)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", default=2, type=int)
    parser.add_argument("--browser")
    args = parser.parse_args()
    report = run(args.decklab, args.fixture_python, args.output, args.jobs, args.browser)
    print(report["recommendation"])
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
