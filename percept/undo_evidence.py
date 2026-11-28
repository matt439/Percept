"""Read saved Marwyn Undo evidence without opening a fixture or a policy."""
from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re

from .core import Box, validator
from .decklab import PIN, SCAN_STRATEGIES, SUITE
from .demo import BASELINE, NARROW
from .matrix import POLICY_PROTOCOL_FIELDS, PROFILES


@dataclass(frozen=True)
class EvidenceEvent:
    step: int
    looks: int
    fixation: tuple[float, float]
    action: str
    receipt: str
    feedback: str
    point: tuple[float, float] | None
    region: tuple[float, float, float, float] | None


@dataclass(frozen=True)
class UndoRun:
    layout: str
    fixture_qualified: bool = False
    applied: bool | None = None
    restored: bool | None = None
    success: bool | None = None
    looks: int | None = None
    viewport: tuple[int, int] | None = None
    look_budget: int | None = None
    apply: EvidenceEvent | None = None
    first_read: EvidenceEvent | None = None
    restore: EvidenceEvent | None = None
    end: EvidenceEvent | None = None
    undo_top: float | None = None
    repeated_start_looks: bool = False
    rejected_looks: int = 0
    issues: tuple[str, ...] = ()


@dataclass(frozen=True)
class UndoPair:
    engine: str
    strategy: str
    profile: str
    native: UndoRun
    raised: UndoRun
    issues: tuple[str, ...]
    displacement: float | None
    expected_displacement: int
    look_delta: int | None
    comparison_key: str | None

    @property
    def qualified(self):
        return not self.issues


@dataclass(frozen=True)
class _RunEvidence:
    run: UndoRun
    start: dict | None = None
    undo_before: Box | None = None
    undo_after: Box | None = None


def _load(path):
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()


def _number(value):
    return type(value) is int or (type(value) is float and isfinite(value))


def _is_sha256(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))


def _box(value):
    fields = ("x", "y", "width", "height")
    if isinstance(value, dict) and all(_number(value.get(k)) for k in fields):
        if value["width"] > 0 and value["height"] > 0:
            return Box(*(value[k] for k in fields))
    return None


def _point(value):
    if isinstance(value, dict) and all(_number(value.get(k)) for k in ("x", "y")):
        return value["x"], value["y"]
    return None


def _shifted(before, after, dy):
    return bool(before and after and all(abs(offset) < 1 for offset in (
        after.x - before.x, after.y - before.y - dy,
        after.width - before.width, after.height - before.height,
    )))


def _captured_control(capture, label, expected=None):
    candidates = [_box(row["bounds"]) for row in capture["controls"]
                  if row["label"] == label and row["disabled"] is False]
    candidates = [box for box in candidates if box and (expected is None or _shifted(expected, box, 0))]
    return candidates[0] if len(candidates) == 1 else None


def _undo_target(capture, expected):
    button = _captured_control(capture, "Undo", expected)
    words = [_box(word["box"]) for line in capture["text"] for word in line["words"]
             if word["text"] == "Undo"]
    words = [word for word in words if button and word and button.fits(word)]
    return (button, words[0]) if len(words) == 1 else (None, None)


def _region(view, control, *, ref=None, word=None):
    if control is None:
        return None
    grid = view["geometry_grid_css_px"]
    width, height = (view["viewport_css_px"][key] for key in ("width", "height"))
    rounded = Box(**control.rounded(grid, Box(0, 0, width, height)))
    # Clipping by the projected field can remove parts of the control's box.
    # Require the measured word inside the surviving shape when claiming a read.
    matches = []
    for region in view["observed_regions"]:
        if not (region["perceived_affordance"] == "button_like"
                and region["pointer_permission"] == "click_and_hover"
                and (ref is None or region["ref"] == ref)):
            continue
        box = _box(region["bounds_css_px"])
        if (box and rounded.fits(box)
                and (word is None or (region["observed_text_chunks"] == ["Undo"] and box.fits(word)))):
            matches.append(box)
    return matches[0] if len(matches) == 1 else None


def _click(step, control, view, receipt):
    action = step["action"]
    point = _point(action.get("point_css_px"))
    if (control and point and control.contains(*point) and receipt["status"] == "applied"
            and action["type"] == "pointer" and action["operation"] == "click"):
        region = _region(view, control, ref=action.get("perceived_ref"))
        if region and region.contains(*point):
            return region
    return None


def _event(index, looks, view, action, receipt, region=None):
    box = (region.x, region.y, region.width, region.height) if region else None
    kind = action.get("type")
    if kind not in ("look", "pointer", "scroll", "key", "type_text", "back", "wait", "stop"):
        kind = "invalid action"
    return EvidenceEvent(index, looks, _point(view["fixation_css_px"]),
                         kind, receipt["status"], receipt["feedback_code"],
                         _point(action.get("point_css_px")), box)


def _trace_events(steps, evaluation, apply_control, undo_control, undo_word):
    apply = first_read = restore = end = None
    looks = rejected_looks = 0
    repeated_start = True
    first = steps[0]["view"]
    next_id = first["view_id"]
    initial_fixation = _point(first["fixation_css_px"])
    look_budget = first["budgets"]["looks_remaining"]
    action_budget = first["budgets"]["actions_remaining"]
    for index, step in enumerate(steps, 1):
        view, action, receipt = (step[key] for key in ("view", "action", "receipt"))
        if (view["view_id"] != next_id or not validator("action-result").is_valid(receipt)
                or _point(view["fixation_css_px"]) is None
                or view["viewport_css_px"] != first["viewport_css_px"]
                or view["geometry_grid_css_px"] != first["geometry_grid_css_px"]
                or view["budgets"]["looks_remaining"] != look_budget - looks
                or view["budgets"]["actions_remaining"] != action_budget - index + 1):
            raise ValueError("Discontinuous trace views, budgets or receipts")
        if receipt["status"] == "applied" and (
                not validator("action").is_valid(action) or action["action_id"] != receipt["action_id"]
                or action["view_id"] != next_id or receipt["view_id"] != next_id):
            raise ValueError("Applied receipt does not match the current action and view")
        next_id = receipt["new_view_id"]
        end = _event(index, looks, view, action, receipt)
        if end.action == "look":
            looks += receipt["status"] == "applied"
            rejected_looks += receipt["status"] == "rejected"
        repeated_start &= end.action == "look" and end.point == initial_fixation
        if end.action == "scroll" and receipt["status"] == "applied":
            raise ValueError("The saved coordinate-only workflow cannot match geometry across scroll")
        if apply is None and evaluation["applied"]:
            region = _click(step, apply_control, view, receipt)
            if region:
                apply = _event(index, looks, view, action, receipt, region)
        elif apply is not None and restore is None:
            if first_read is None and undo_word:
                region = _region(view, undo_control, word=undo_word)
                if region:
                    first_read = _event(index, end.looks, view, action, receipt, region)
            if evaluation["restored"]:
                region = _click(step, undo_control, view, receipt)
                if region:
                    restore = _event(index, looks, view, action, receipt, region)
    return dict(apply=apply, first_read=first_read, restore=restore, end=end, looks=looks,
                repeated_start_looks=repeated_start, rejected_looks=rejected_looks)


def _fixture_ok(root, row, envelope, summary, layout):
    if any(p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
           for p in root.rglob("*")):
        return False
    return (row["returncode"] == 0 and envelope["completed"] is True
            and envelope["interrupted"] is False and envelope["headless"] is True
            and envelope["desktop_input"] is False and envelope["source_changed_during_run"] is False
            and envelope["cleanup"]["complete"] is True
            and envelope["cleanup"]["fixture_temporary_data_removed"] is True
            and envelope["source"]["pinned_archive_commit"] == PIN
            and _is_sha256(envelope["source"]["digest"])
            and summary["task"] == "marwyn" and summary["layout"] == layout
            and all(summary[key] is True for key in ("synthetic", "headless", "no_native_input",
                                                    "completed", "browser_closed"))
            and summary["milestones"]["no_persistent_write_requested"] is True
            and summary["unexpected_write_requests"] == []
            and summary["page_errors"] == []
            and all(row["category"] != "unexpected_http_error" for row in summary["http_errors"]))


def _configuration(report, engine, strategy, profile, summary, trace):
    policy = summary["policy"]
    view = trace["trace"][0]["view"]
    if not (policy["profile"] == profile and policy["scan_strategy"] == strategy
            and policy.get("engine", "deterministic") == engine
            and trace["full_view"] is (profile == "full")
            and trace["profile"] == (NARROW if profile == "narrow" else BASELINE)
            and type(trace["seed"]) is int):
        raise ValueError("Recorded policy or profile differs from the comparison")
    config = dict(seed=trace["seed"], persona=trace["profile"], initial_view=view)
    if engine == "llm":
        external = trace["external"]
        settings = external["settings"]
        protocol = external["protocol"]
        if not (settings == report["requested_model_settings"]
                and policy["settings"] in (settings, {**settings, "endpoint": "[external origin]"})
                and POLICY_PROTOCOL_FIELDS <= protocol.keys()
                and all(external[key] == policy[key] for key in ("engine", "protocol", "failure", "reported_model"))
                and all(protocol[key] == view[key] for key in ("schema_version", "viewport_css_px",
                                                              "fixation_css_px", "budgets"))
                and protocol["seed"] == trace["seed"] and external["failure"] is None
                and bool(external["reported_model"])):
            raise ValueError("LLM protocol or completion could not be verified")
        config.update(settings=settings, protocol=protocol, model=external["reported_model"])
    return config


def _read_run(root, report, row, engine, strategy, profile, layout, expected):
    if row is None:
        return _RunEvidence(UndoRun(layout, issues=("Missing matrix run",)))
    issues = []
    fields = {}
    start = before = after = None
    try:
        run_root = root / f"{layout}-{profile}"
        suite = run_root / SUITE
        envelope = _load(run_root / "run.json")
        summary = _load(suite / "summary.json")
        fields["fixture_qualified"] = _fixture_ok(run_root, row, envelope, summary, layout)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return _RunEvidence(UndoRun(layout, issues=("Missing or invalid fixture proof",)))
    if not fields["fixture_qualified"]:
        issues.append("Fixture isolation, source or cleanup could not be verified")

    try:
        trace = _load(suite / "policy-trace.json")
        steps = trace["trace"]
        evaluation = trace["evaluation"]
        result_keys = ("applied", "restored", "verified_success", "answer_correct", "observed_answer_supported")
        if (summary["policy"]["evaluation"] != evaluation
                or any(type(evaluation[key]) is not bool for key in result_keys)
                or (evaluation["restored"] and not evaluation["applied"])
                or (evaluation["verified_success"] and not all(evaluation[key] for key in result_keys))):
            raise ValueError("Independent evaluator records disagree")
        fields.update(applied=evaluation["applied"], restored=evaluation["restored"],
                      success=evaluation["verified_success"])
        preview_path = suite / "preview.json"
        preview_bytes = preview_path.read_bytes()
        preview = json.loads(preview_bytes)
        first = steps[0]["view"]
        viewport = (first["viewport_css_px"]["width"], first["viewport_css_px"]["height"])
        look_budget = first["budgets"]["looks_remaining"]
        action_budget = first["budgets"]["actions_remaining"]
        grid = first["geometry_grid_css_px"]
        if (viewport != (preview["width"], preview["height"])
                or not all(type(size) is int and size > 0 for size in (*viewport, action_budget))
                or type(look_budget) is not int or look_budget < 0
                or not _number(grid) or grid <= 0):
            raise ValueError("Invalid starting viewport, projection grid or budgets")
        fields.update(viewport=viewport, look_budget=look_budget)
        start = _configuration(report, engine, strategy, profile, summary, trace)
        start.update(preview=sha256(preview_bytes).hexdigest(), fixture=summary["fixture"],
                     source=envelope["source"]["digest"], browser=summary["browser_version"],
                     playwright=summary["playwright_core_version"])
        apply_control = _captured_control(preview, "Use this draft")
        if apply_control is None:
            raise ValueError("No unique visible Apply control in the starting capture")
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        issues.append("Starting conditions, policy or independent evaluation could not be verified")
        return _RunEvidence(UndoRun(layout, issues=tuple(issues), **fields))

    undo = word = None
    try:
        treatment = summary["undo_treatment"]
        before, after = _box(treatment["before"]), _box(treatment["after"])
        proof_is_private = summary.get("undo_treatment_source") == "post-policy-private-proof"
        prefix = "layout-proof-" if proof_is_private else ""
        if not (_shifted(before, after, expected)
                and _shifted(after, _box(summary["undo_box"]), 0)
                and _shifted(after, _box(row["undo_box"]), 0)
                and proof_is_private is (not evaluation["applied"])):
            raise ValueError("Measured treatment does not match the intended translation")
        if proof_is_private and (suite / f"{prefix}preview.json").read_bytes() != preview_bytes:
            raise ValueError("Private layout proof used a different preview")
        capture = _load(suite / f"{prefix}applied.json")
        undo, word = _undo_target(capture, after)
        if undo is None or (capture["width"], capture["height"]) != fields["viewport"]:
            raise ValueError("Trusted Undo control or label could not be located")
        if evaluation["restored"] or proof_is_private:
            if _captured_control(_load(suite / f"{prefix}restored.json"), "Undo") is not None:
                raise ValueError("Restored capture still has an enabled Undo control")
        fields["undo_top"] = after.y
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        issues.append("Undo placement or trusted layout proof could not be verified")
        before = after = undo = word = None

    try:
        events = _trace_events(steps, evaluation, apply_control, undo, word)
        metrics = trace["metrics"]
        if not (summary["policy"]["metrics"] == metrics
                and metrics["looks"] == events["looks"] and metrics["actions"] == len(steps)):
            raise ValueError("Trace counts disagree with the saved run")
        fields.update(events)
        if ((fields["applied"] and not events["apply"])
                or (fields["restored"] and undo and not events["restore"])):
            issues.append("An independent outcome could not be linked to a matching trace click")
    except (ValueError, TypeError, KeyError, AttributeError, ZeroDivisionError):
        issues.append("Projected trace could not be verified")
    return _RunEvidence(UndoRun(layout, issues=tuple(issues), **fields), start, before, after)


def load_matrix(path):
    """Return an independently checked pair for each profile in a saved Undo matrix."""
    path = Path(path)
    report = _load(path)
    engine = report.get("policy_engine", "deterministic")
    strategy = report.get("scan_strategy")
    expected = report.get("expected_undo_displacement_y", -300)
    if (report.get("task") != "marwyn" or engine not in ("deterministic", "llm")
            or strategy not in SCAN_STRATEGIES or type(expected) is not int or expected not in (0, -300)):
        raise ValueError("Unsupported Undo matrix task, policy or treatment")

    rows = {}
    run_rows, pair_rows = report.get("runs"), report.get("pairs")
    if not isinstance(run_rows, list) or not isinstance(pair_rows, dict):
        raise ValueError("Expected saved matrix runs and pairs")
    for row in run_rows:
        if not isinstance(row, dict):
            raise ValueError("Expected a saved matrix run")
        layout, profile = row.get("layout"), row.get("profile")
        if layout not in ("native", "raised-undo") or profile not in PROFILES or (layout, profile) in rows:
            raise ValueError("Unknown or duplicate layout/profile run")
        rows[layout, profile] = row
    profiles = sorted({profile for _, profile in rows} | set(pair_rows))
    if not profiles or any(profile not in PROFILES for profile in profiles):
        raise ValueError("Unknown or missing Undo comparison profile")

    hashes = report.get("input_sha256")
    inputs_stable = (report.get("unchanged_inputs") is True and report.get("pinned_decklab") == PIN
                     and isinstance(hashes, dict) and bool(hashes)
                     and all(_is_sha256(value) for value in hashes.values()))
    pairs = []
    for profile in profiles:
        native = _read_run(path.parent, report, rows.get(("native", profile)),
                           engine, strategy, profile, "native", 0)
        raised = _read_run(path.parent, report, rows.get(("raised-undo", profile)),
                           engine, strategy, profile, "raised-undo", expected)
        issues = [f"{run.layout}: {issue}" for run in (native.run, raised.run) for issue in run.issues]
        if not inputs_stable:
            issues.append("Pinned capture inputs were missing or changed during the matrix")
        if native.start is None or native.start != raised.start:
            issues.append("Starting conditions, policy settings or budgets did not match")
        displacement = None
        if native.undo_after and raised.undo_after:
            displacement = raised.undo_after.y - native.undo_after.y
        if (not _shifted(native.undo_before, raised.undo_before, 0)
                or not _shifted(native.undo_after, raised.undo_after, expected)):
            issues.append("Matched Undo geometry was unavailable or differed from the declared treatment")
        n, r = native.run, raised.run
        if expected == 0 and engine == "deterministic" and (
                (n.applied, n.restored, n.success, n.looks, n.first_read) !=
                (r.applied, r.restored, r.success, r.looks, r.first_read)):
            issues.append("The unchanged control produced different deterministic outcomes")
        delta = r.first_read.looks - n.first_read.looks if not issues and n.first_read and r.first_read else None
        key = _digest(dict(start=native.start, hashes=hashes, engine=engine, profile=profile,
                           undo_before=vars(native.undo_before), undo_after=vars(raised.undo_after))) if not issues else None
        pairs.append(UndoPair(engine, strategy, profile, n, r, tuple(issues), displacement, expected, delta, key))
    return tuple(pairs)
