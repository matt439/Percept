"""Check whether changing one DeckLab status label's contrast supports a cited answer."""
from math import isclose

from .demo import BASELINE, load_persona
from .reading_benchmark import STATUS_TEXT, read_status


FOREGROUNDS = {"muted-status": 170, "strong-status": 68}
STATUS = "1 of 99 cards outside the command zone. " + STATUS_TEXT
# Rounded fixations from steps 13–14 of the previously qualified 125% preview.
LOOKS = ((108, 566), (141, 566))


def _check_capture(capture, shade, threshold):
    rows = capture["text"]
    sources = {row.get("source_node") for row in rows}
    targets = []
    for source in sources:
        indices = [i for i, row in enumerate(rows) if row.get("source_node") == source]
        words = [w for i in indices for w in rows[i]["words"]]
        if type(source) is int and [w["text"] for w in words] == STATUS.split():
            targets.append(indices)
    selected = targets[0] if len(targets) == 1 else []
    words = [w for i in selected for w in rows[i]["words"]]
    # Independent expected luminance for opaque sRGB gray on white.
    luminance = ((shade / 255 + .055) / 1.055) ** 2.4
    expected_ratio = 1.05 / (luminance + .05)
    ratios = [rows[i].get("resolved_contrast") for i in selected]
    checks = dict(
        enlarged_preview=capture["scope"] == "open dialog"
        and (capture["width"], capture["height"], capture["dpr"]) == (393, 852, 2)
        and bool(selected) and all(rows[i]["font_css_px"] == 20 for i in selected),
        unique_status_source=len(targets) == 1 and [w.get("source_index") for w in words] == list(range(len(words))),
        planted_paint=bool(selected) and all(
            rows[i].get("fg") == f"rgb({shade}, {shade}, {shade})"
            and rows[i].get("contrast_background") == "rgb(255, 255, 255)" for i in selected),
        measured_ratio=bool(ratios) and all(type(ratio) in (float, int)
            and isclose(ratio, expected_ratio, rel_tol=1e-6) for ratio in ratios),
        expected_side_of_threshold=(expected_ratio >= threshold) == (shade == FOREGROUNDS["strong-status"]),
    )
    # Only two fields on the target may differ. Check every captured box, source,
    # non-target color and control, including the target's resolved backing.
    unchanged = dict(capture, text=[{k: v for k, v in row.items() if k not in ("fg", "resolved_contrast")}
                                    if i in selected else row for i, row in enumerate(rows)])
    return checks, unchanged, ratios


def evaluate_pair(records):
    """Evaluate the immutable preview captures separately from fixture qualification."""
    threshold = load_persona(BASELINE)["enforced_sensor"]["reading"]["min_contrast_ratio"]
    versions = [records[name]["browser"] for name in FOREGROUNDS]
    checks = {"fixtures_qualified": all(records[name]["qualified"] is True for name in FOREGROUNDS),
              "same_browser": bool(versions[0]) and versions[0] == versions[1]}
    matched, ratios, traces, trials, findings = {}, {}, {}, {}, []
    for name, shade in FOREGROUNDS.items():
        record = records[name]
        verified, matched[name], ratios[name] = _check_capture(record["capture"], shade, threshold)
        checks.update({f"{name}_{key}": value for key, value in verified.items()})
        trial, trace = read_status(record, LOOKS)
        trials[name], traces[name] = trial, trace
        observed, evaluation = trial["observed_chunks"], trial["evaluation"]
        budget = [step["view"]["budgets"]["looks_remaining"] for step in trace]
        trial["checks"]["acquisition_charged"] = (observed[0] == [] and len(budget) == 3
                                                   and budget == [budget[0] - i for i in range(3)])
        if name == "strong-status":
            fragments = ("98 open", "open slots")
            trial["checks"]["supported_answer"] = (
                evaluation["answer_verdict"] == "verified" and evaluation["answer"] == 98
                and list(evaluation["cited_chunks"]) == list(fragments)
                and len(evaluation["evidence"]) == 2
                and all(ref["view_id"] == step["view"]["view_id"]
                        and any(region["ref"] == ref["ref"] and chunk in (region["observed_text_chunks"] or ())
                                for region in step["view"]["observed_regions"])
                        for chunk, ref, step in zip(fragments, evaluation["evidence"], trace[1:])))
        else:
            trial["checks"]["withheld_answer"] = (
                evaluation["answer_verdict"] == "unanswered" and evaluation["answer"] is None
                and not evaluation["evidence"] and not evaluation["cited_chunks"]
                and not any(set(chunk.split()).intersection(("98", "open", "slots"))
                            for view in observed for chunk in view))
    checks["only_status_foreground_changed"] = matched["strong-status"] == matched["muted-status"]
    qualified = all(checks.values())
    passed = all(all(trial["checks"].values()) for trial in trials.values())
    if qualified and passed:
        findings.append(dict(condition="Muted status at 125%", outcome="Unanswered after two looks",
                             explanation="Neither prescribed look exposed the count or its qualifier.",
                             trace=["muted-status"], step=3))
        findings.append(dict(condition="Stronger status at 125%", outcome="First look revealed the count",
                             explanation="The reference reader retained the fragment ‘98 open’.",
                             trace=["strong-status"], step=2))
        findings.append(dict(condition="Stronger status at 125%", outcome="Verified answer of 98",
                             explanation="Use the stronger status for this preview and reader. The second paid look "
                                         "added ‘open slots’, completing the evidence for the answer.",
                             trace=["strong-status"], step=3))
    return (dict(profile=BASELINE, look_points_css_px=LOOKS, min_contrast_ratio=threshold,
                 measured_status_ratios=ratios, browser_version=versions[0], scene_qualification=qualified,
                 qualification=checks, policy_checks_passed=passed, trials=trials, findings=findings,
                 first_read_looks_delta=None), traces)
