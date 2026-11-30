"""Qualify the label-only edit and attribute the policy's readings and click to its preview button."""
from .decklab import SUITE
from .demo import BASELINE, NARROW, load_persona
from .draft_wrap import read, status_words
from .matrix import measured_box
from .preview_height import TRIALS
from .preview_height_evidence import preview_readings
from .preview_width_geometry import _status_start
from .route_evidence import APPLY_READINGS, _route_readings
from .step_evidence import _accepted, _looks_before
from .suite_matrix import _digest
from .undo_evidence import _click
from .undo_placement import _read_trial


ARMS = {"ordinary": "Use this draft", "short": "Apply"}


def _without_label(capture, label, bounds):
    """Isolate the label word boxes and preserve everything else for a whole-preview comparison."""
    box = measured_box(bounds)
    if not box:
        raise ValueError("Missing Apply button bounds")
    controls = capture["controls"]
    targets = [i for i, control in enumerate(controls)
               if control["label"] == label and control["bounds"] == bounds and control["disabled"] is False]
    if len(targets) != 1:
        raise ValueError("Expected a unique enabled Apply button in the measured position")
    text = capture["text"]
    rows = [i for i, line in enumerate(text) if [w["text"] for w in line["words"]] == label.split()]
    if len(rows) != 1:
        raise ValueError("The visible label words must come from one line inside the Apply button")
    words = text[rows[0]]["words"]
    boxes = [measured_box(w["box"]) for w in words]
    if any(w["source_index"] != i or not b or not box.fits(b) for i, (w, b) in enumerate(zip(words, boxes))):
        raise ValueError("The Apply button must contain all its label words in order")
    left, right = boxes[0], boxes[-1]
    measured = dict(x=left.x, y=left.y, width=right.x + right.width - left.x, height=left.height)
    masked = dict(capture, controls=[dict(c, label=None) if i == targets[0] else c for i, c in enumerate(controls)],
                  text=[dict(line, words=[]) if i == rows[0] else line for i, line in enumerate(text)])
    return masked, measured


def _recipient_matches(witness, label, point, ordinal):
    # Chromium can report the containing integer pixel for a fractional CSS click.
    return (isinstance(witness, dict) and witness["recipient"] == "draft-apply" and witness["label"] == label
            and type(witness["pointer_index"]) is int and witness["pointer_index"] == ordinal
            and all(type(witness[k]) in (int, float) and witness[k] in (point[k], int(point[k])) for k in ("x", "y")))


def _geometry(original, preview, summary, row, arm):
    proof = summary["apply_label"]
    ordinary, actual, bounds = ARMS["ordinary"], ARMS[arm], proof["bounds"]
    if (proof["arm"] != arm or proof["original"] != ordinary or proof["actual"] != actual
            or preview["scope"] != "open dialog" or len(original["controls"]) != 4
            or {c["label"] for c in original["controls"] if c["disabled"] is False}
            != {"×", "Cancel", "Preview draft", ordinary}):
        raise ValueError("The measured Apply label or ordinary preview controls differ from the declared arm")
    before, before_words = _without_label(original, ordinary, bounds)
    after, after_words = _without_label(preview, actual, bounds)
    if before != after or arm == "ordinary" and original != preview:
        raise ValueError("The preview changed beyond the Apply label")
    measure = summary["rendering"]["actual"]["labels"]["apply"]
    old, new = measured_box(before_words), measured_box(after_words)
    if (measure["bounds"] != after_words or measure["lines"] != 1 or measure["clipped"] is not False
            or abs(old.centre()[0] - new.centre()[0]) > .05 or old.y != new.y or old.height != new.height
            or arm == "short" and new.width >= old.width):
        raise ValueError("The Apply label must retain its position and match the visible word rectangles")
    probe = summary["treatment"]["route_probes"]["native"]["apply_label"]
    centre = dict(zip(("x", "y"), measured_box(bounds).centre()))
    if (any(probe[k] != proof[k] for k in ("arm", "original", "actual", "bounds"))
            or not _recipient_matches(probe["activation"], actual, centre, 1)):
        raise ValueError("The independent native route probe did not activate the same preview button")
    status = summary["draft_wrap"]["preview"]["actual"]
    if (status["padding_inline_css_px"] != 0 or status["padding_inline_end_css_px"] != 0
            or row["preview_lines"] != {"original_lines": ["98 open slots"], "actual_lines": ["98 open slots"]}
            or set(row["boxes"]) != {"native"}):
        raise ValueError("Expected the ordinary one-line count and native Undo alone")
    _status_start(preview, status)
    return dict(apply_button=bounds, ordinary_words=status_words(preview, status), native_undo=row["boxes"]["native"],
                original_preview_sha256=_digest(original))


def _label_evidence(steps, profile, proof, applied, apply_step):
    """Join projected words, admitted input, DOM click recipient and independently measured editor state."""
    label, witness = proof["actual"], proof["activation"]
    button = measured_box(proof["bounds"])
    if type(applied) is not bool or applied != (apply_step is not None) or applied != (witness is not None):
        raise ValueError("The policy's measured draft change, Apply step and click recipient disagree")
    aperture = load_persona(NARROW if profile == "narrow" else BASELINE)["enforced_sensor"]["field"]["aperture"]
    words = label.lower().split()
    fragments = {" ".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, len(words) + 1)}
    readings, click, first = [], None, None
    for index, step in enumerate(steps[:apply_step], 1):
        view = step["view"]
        refs = _route_readings(view, {"apply": button}, fragments, aperture, profile == "full")
        if "apply" not in refs:
            continue
        ref = refs["apply"]
        chunks = next(r["observed_text_chunks"] for r in view["observed_regions"] if r["ref"] == ref)
        readings.append(dict(step=index, ref=ref, chunks=chunks, looks_remaining=view["budgets"]["looks_remaining"]))
        recognized = any(chunk in APPLY_READINGS[label] for chunk in chunks)
        if recognized and first is None:
            first = index
        if index == apply_step:
            action = step["action"]
            point = action["point_css_px"]
            ordinal = sum(s["action"] is not None and s["action"]["type"] == "pointer"
                          and s["action"].get("operation") == "click" and s["receipt"]["status"] in ("applied", "no_effect")
                          for s in steps[:index])
            if (not recognized or not _accepted(step, "pointer") or action.get("perceived_ref") != ref
                    or not _click(step, button, view, step["receipt"])
                    or not _recipient_matches(witness, label, point, ordinal)):
                raise ValueError("The Apply click disagrees with its projected label, point or trusted recipient")
            click = dict(step=index, recipient=witness["recipient"], label=label, ref=ref, point_css_px=point,
                         event_css_px={k: witness[k] for k in ("x", "y")})
    if applied and click is None:
        raise ValueError("The draft changed without a click on the observed Apply label")
    return dict(observations=readings, click=click, draft_changed=applied, first_read_step=first,
                first_read_looks=_looks_before(steps, first) if first is not None else None)


def _starting_budgets(view, profile):
    # The full structured control pays for its first projection before the policy acts.
    # Reconcile the actual word debit so both arms are compared on the configured allowance.
    budgets = view["budgets"]
    allowance = load_persona(BASELINE)["enforced_sensor"]["reading"]["max_words_per_look"] if profile == "full" else 0
    visible = sum(len(chunk.split()) for region in view["observed_regions"]
                  for chunk in region["observed_text_chunks"] or ())
    if budgets["read_words_remaining"] + visible != allowance or profile != "full" and visible:
        raise ValueError("The first projection does not account for the configured word allowance")
    return dict(budgets, read_words_remaining=allowance)


def _read_arm(block, trial, code, arm):
    row, steps = _read_trial(block, trial, 375, "enlarged", code, reader="word-following", wrap="native")
    directory = block / trial.name
    evidence = directory / SUITE
    summary, preview = read(evidence, "summary.json"), read(evidence, "preview.json")
    original = read(evidence, "draft-wrap-original.json")
    geometry = _geometry(original, preview, summary, row, arm)
    row.update(preview_readings(preview, trial.profile, row, steps))
    if not row["fixture_qualified"] or row["initial_fixation"] != {"x": 187.5, "y": 426}:
        raise ValueError(f"{directory}: the fixture or initial fixation differs from the declaration")
    applied = summary["policy"]["evaluation"]["applied"]
    if applied != (evidence / "applied.json").is_file() or applied and (
            read(evidence, "applied.json") != read(evidence, "route-proof-native-applied.json")):
        raise ValueError("The policy's draft change lacks a matching post-click editor capture")
    row["label_evidence"] = _label_evidence(steps, trial.profile, summary["apply_label"], applied, row["apply_step"])
    row["label_evidence"]["label_word_bounds"] = summary["rendering"]["actual"]["labels"]["apply"]["bounds"]
    envelope = read(directory, "run.json")
    row["fixed_sha256"] = _digest(dict(
        geometry=geometry, fixture=summary["fixture"], source=envelope["source"]["digest"],
        fixture_dependencies=envelope.get("toolchain", {}), browser=row["browser_version"],
        playwright=row["playwright_version"], profile=trial.profile, search=trial.search, reader="word-following",
        seed=row["seed"], fixation=row["initial_fixation"], budgets=_starting_budgets(steps[0]["view"], trial.profile),
        wrap="native", layout=trial.layout))
    return (row, steps), geometry


def read_pairs(folder):
    """Read all six matched trials, rejecting missing or changed fixture conditions before comparison."""
    codes = read(folder, "exit-codes.json")
    if (codes != {arm: {t.name: 0 for t in TRIALS} for arm in ARMS}
            or any(type(v) is not int for block in codes.values() for v in block.values())):
        raise ValueError("Expected twelve successful Apply-label fixtures")
    pairs, versions = [], set()
    for trial in TRIALS:
        pair = dict(profile=trial.profile, search=trial.search)
        for arm in ARMS:
            pair[arm], geometry = _read_arm(folder / arm, trial, codes[arm][trial.name], arm)
            row = pair[arm][0]
            versions.add((row["browser_version"], row["playwright_version"]))
            if pair.setdefault("geometry", geometry) != geometry:
                raise ValueError(f"{trial.name}: the ordinary preview or button bounds differ across arms")
        left, right = [pair[arm][0] for arm in ARMS]
        if left["fixed_sha256"] != right["fixed_sha256"]:
            raise ValueError(f"{trial.name}: the paired fixture, reader or budgets differ")
        before, after = [row["label_evidence"]["first_read_looks"] for row in (left, right)]
        pair["difference_in_looks_to_actionable_label"] = after - before if None not in (before, after) else None
        pairs.append(pair)
    if len(versions) != 1 or any(p["geometry"] != pairs[0]["geometry"] for p in pairs):
        raise ValueError("The browser dependencies, ordinary preview or geometry changed across the study")
    return pairs
