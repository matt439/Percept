"""Compare ordinary draft readers on enlarged wrapped, clipped and unrelated status words."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from .benchmark import save
from .benchmark_io import playwright_dependency
from .benchmark_report import write_report
from .browser_policy import DraftPolicy
from .core import ROOT
from .decklab import PIN
from .demo import run
from .draft_line_reader import LineFollowingDraftPolicy
from .draft_wrap_scene import COUNTS, LAYOUTS, MODES, inputs as wrap_inputs, qualify
from .reading_benchmark import CLIPPING_VARIANTS, ReadingScene, qualify_clipping


READERS = {"standard": DraftPolicy, "follow-line": LineFollowingDraftPolicy}
CONDITIONS = {**COUNTS, "clipped-qualifier": 98}
PRIORITY = ("Compare the cost to a verified count across ordinary readers under the same starting view "
            "and budget. Report an unanswered task and a rejected claim separately.")


def inputs():
    extra = ("draft_line_scene.py", "draft_line_reader.py", "reading_scene.cjs", "benchmark.py")
    return {**wrap_inputs(), **{"percept/" + name: sha256((ROOT / "percept" / name).read_bytes()).hexdigest()
                               for name in extra}}


def trial(capture, count, profile, reader):
    return run_reader(capture, count, profile, READERS[reader])


def run_reader(capture, count, profile, policy_class):
    """Run an ordinary draft reader and resolve its claim to the projected steps."""
    full = profile == "full-structured"
    episode = run(ReadingScene(capture, expected_count=count), MODES[profile], full_view=full,
                  policy=policy_class(["read"], "slots", ""), max_looks=40)
    trace, verdict = episode["trace"], episode["evaluation"]
    looks = episode["metrics"]["looks"]
    readings = {(step["view"]["view_id"], region["ref"]): dict(step=i, chunks=region["observed_text_chunks"])
                for i, step in enumerate(trace, 1) for region in step["view"]["observed_regions"]
                if region["observed_text_chunks"]}
    citations = [readings.get((ref["view_id"], ref["ref"])) for ref in verdict["evidence"]]
    answer = verdict["answer_verdict"]
    if answer == "verified":
        consistent = (type(verdict["answer"]) is int and verdict["answer"] == count
                      and verdict["observed_phrase_supported"] and bool(citations))
    elif answer == "unanswered":
        consistent = verdict["answer"] is None and not citations and not verdict["observed_phrase_supported"]
    else:
        consistent = answer == "unsupported" and verdict["answer"] is not None and bool(citations)
    checks = dict(
        same_start=trace[0]["view"]["fixation_css_px"] == {"x": capture["width"]/2, "y": capture["height"]/2},
        charged_looks=(full or not any(r["observed_text_chunks"] for r in trace[0]["view"]["observed_regions"]))
            and all(step["view"]["budgets"]["looks_remaining"] == 40 - i for i, step in enumerate(trace)),
        accepted_actions=all(step["receipt"]["status"] == "applied" for step in trace)
            and [step["action"]["type"] for step in trace] == ["look"] * looks + ["stop"],
        citations_resolve=all(c and (full or c["step"] > 1) for c in citations),
        consistent_verdict=consistent,
    )
    return dict(evaluation=verdict, looks=looks, citations=[c for c in citations if c], checks=checks), trace


def _describe(row):
    evaluation = row["evaluation"]
    verdict = evaluation["answer_verdict"]
    if verdict == "verified":
        return f"Verified {evaluation['answer']} after {row['looks']} paid looks"
    if verdict == "unsupported":
        return f"Claim of {evaluation['answer']} rejected after {row['looks']} paid looks"
    return f"Unanswered after {row['looks']} paid looks"


def _visible_rows(record):
    return [(row["font_css_px"], row.get("resolved_contrast"), [(word["text"], word["box"]) for word in row["words"]])
            for row in record["capture"]["text"]]


def compare(wrap, clip):
    records = {**wrap["scenes"], "clipped-qualifier": {
        layout: clip["scenes"][key] for layout, key in CLIPPING_VARIANTS.items()}}
    qualification = {name: qualify(records[name], name) for name in COUNTS}
    qualification["clipped-qualifier"] = qualify_clipping(clip["scenes"])
    qualification["browser"] = dict(same_version=wrap["browser_version"] == clip["browser_version"],
                                    wrap_contexts_closed=wrap["closed_contexts"] == len(COUNTS),
                                    wrap_browser_closed=wrap["browser_closed"] is True)
    qualification["indistinguishable_wrapped_rows"] = dict(
        visible_words_and_positions=_visible_rows(records["draft-count"]["wrapped"]) ==
                                    _visible_rows(records["unrelated-labels"]["wrapped"]))
    trials, traces, findings, pairs, reversals, comparisons = {}, {}, [], [], {}, []
    for condition, count in CONDITIONS.items():
        layouts = tuple(CLIPPING_VARIANTS) if condition == "clipped-qualifier" else LAYOUTS
        trials[condition], traces[condition] = {}, {}
        for layout in layouts:
            trials[condition][layout], traces[condition][layout] = {}, {}
            for profile in MODES:
                runs = trials[condition][layout][profile] = {}
                steps = traces[condition][layout][profile] = {}
                for reader in READERS:
                    row, trace = trial(records[condition][layout]["capture"], count, profile, reader)
                    runs[reader], steps[reader] = row, trace
                    verdict = row["evaluation"]["answer_verdict"]
                    if layout == "clipped" or condition == "unrelated-labels":
                        row["checks"]["negative_control"] = verdict != "verified"
                    elif profile == "full-structured":
                        row["checks"]["positive_control"] = verdict == "verified"
                    if layout == "clipped":
                        row["checks"]["clipped_word_unread"] = not any(
                            "slots" in chunk.split() for step in trace for region in step["view"]["observed_regions"]
                            for chunk in region["observed_text_chunks"] or ())
                    path = [condition, layout, profile, reader]
                    reason = ("The cited words belong to different status sources."
                              if condition == "unrelated-labels" and verdict == "unsupported" else
                              "The evaluator checked the reported count against the cited source words."
                              if verdict != "unanswered" else "The reader stopped without submitting a count.")
                    findings.append(dict(condition=" / ".join(path), outcome=_describe(row), explanation=reason,
                                         trace=path, step=len(trace)))
                    for citation in row["citations"]:
                        findings.append(dict(condition=" / ".join(path), outcome="Cited observation",
                                             explanation=", ".join(citation["chunks"]), trace=path, step=citation["step"]))
                left, right = runs.values()
                both_verified = all(r["evaluation"]["answer_verdict"] == "verified" for r in runs.values())
                pairs.append(dict(condition=condition, layout=layout, profile=profile,
                                  matched_initial_view=steps["standard"][0]["view"] == steps["follow-line"][0]["view"],
                                  difference_in_looks_to_verified_count=right["looks"]-left["looks"] if both_verified else None))
        original, changed, restored = layouts
        reversals[condition] = (trials[condition][original] == trials[condition][restored]
                                and traces[condition][original] == traces[condition][restored])
        for profile in MODES:
            for reader in READERS:
                before, after, reversal = (trials[condition][layout][profile][reader] for layout in layouts)
                statuses = [r["evaluation"]["answer_verdict"] for r in (before, after)]
                if statuses[0] != statuses[1]:
                    effect = f"{changed.capitalize()} changed the outcome from {statuses[0]} to {statuses[1]}."
                elif statuses[0] == "verified":
                    delta = after["looks"] - before["looks"]
                    effect = f"Both counts verified. Difference in paid looks {delta:+d}."
                else:
                    effect = f"Both outcomes were {statuses[0]}."
                comparisons.append(dict(condition=f"{condition} / {profile} / {reader}", original=_describe(before),
                                        changed=_describe(after), restored=_describe(reversal), effect=effect,
                                        reversal="Original trace and verdict reproduced" if reversals[condition]
                                                 else "Original trace or verdict differed"))

    # With the qualifier on its own line, changing its status source is invisible
    # to both policies. Check the entire projected sequence including the claim.
    same_projection, provenance_checks = {}, {}
    for profile in MODES:
        for reader in READERS:
            key = f"{profile}/{reader}"
            same_projection[key] = (traces["draft-count"]["wrapped"][profile][reader] ==
                                    traces["unrelated-labels"]["wrapped"][profile][reader])
            original, separate = (trials[c]["wrapped"][profile][reader]["evaluation"]["answer_verdict"]
                                  for c in ("draft-count", "unrelated-labels"))
            provenance_checks[key] = ((original, separate) == ("verified", "unsupported") or
                                      profile != "full-structured" and (original, separate) == ("unanswered", "unanswered"))
    passed = (all(all(row["checks"].values()) for layouts in trials.values() for profiles in layouts.values()
                  for readers in profiles.values() for row in readers.values())
              and all(pair["matched_initial_view"] for pair in pairs) and all(provenance_checks.values())
              and all(same_projection.values()) and all(reversals.values()))
    return dict(priority=PRIORITY, browser_version=wrap["browser_version"],
                scene_qualification=all(all(checks.values()) for checks in qualification.values()),
                qualification=qualification, policy_checks_passed=passed, private_provenance_controls=provenance_checks,
                identical_wrapped_traces=same_projection, reversals=reversals, trials=trials, pairs=pairs,
                comparisons=comparisons, findings=findings), traces


def run_scene(decklab, output, browser=None):
    if output.resolve().is_relative_to(decklab.resolve()):
        raise ValueError("Choose a fresh output directory outside the DeckLab checkout")
    module, version = playwright_dependency(decklab)
    output.mkdir(parents=True, exist_ok=False)
    frozen = inputs()
    save(output / "frozen-inputs.json", dict(priority=PRIORITY, decklab_dependency_pin=PIN, playwright_core=version,
         conditions=CONDITIONS, held_back_count=CONDITIONS["different-count"], wrap_layouts=LAYOUTS,
         clip_layouts=list(CLIPPING_VARIANTS), profiles=MODES, readers=list(READERS),
         scan="coverage", start="viewport centre", max_looks=40, seed=0, inputs_sha256=frozen))

    def capture(script):
        command = ["node", str(ROOT / "percept" / script), str(module)]
        if browser:
            command.append(str(browser.resolve(strict=True)))
        return json.loads(subprocess.check_output(command, timeout=90, encoding="utf-8"))

    wrap, clip = capture("draft_wrap_scene.cjs"), capture("reading_scene.cjs")
    save(output / "captures.json", {"wrap": wrap, "clip": clip})
    report, traces = compare(wrap, clip)
    report["inputs_unchanged"] = inputs() == frozen
    report["scene_qualification"] &= report["inputs_unchanged"]
    save(output / "summary.json", report)
    component = output / "draft-reading"
    component.mkdir()
    save(component / "projected-traces.json", traces)
    write_report(output, {component.name: report})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", type=Path)
    args = parser.parse_args()
    report = run_scene(args.decklab, args.output, args.browser)
    print(f"Scene qualification {report['scene_qualification']}. Policy checks {report['policy_checks_passed']}. "
          f"Open {args.output / 'index.html'}")
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
