from dataclasses import replace
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.decklab import PIN, SUITE
from percept.matrix import fingerprint
from percept.report import main, recommendation, render_report
from percept.undo_evidence import load_matrix


VIEWPORT = {"width": 393, "height": 852}
FIXATION = {"x": 196.5, "y": 426}
PROFILES = {
    "full": "attentive-foveated-baseline",
    "reference": "attentive-foveated-baseline",
    "narrow": "narrow-field-only",
}
PROFILE_FIXTURE = {"commander": "Marwyn, the Nurturer", "pick": "Llanowar Elves", "expected_open_slots": 98}
MODEL_SETTINGS = {"provider": "llama-cpp", "model": "test-model", "endpoint": "http://127.0.0.1:8123",
                  "temperature": 0, "timeout": 60, "max_output_tokens": 512}


def box(x, y, width, height):
    return dict(x=x, y=y, width=width, height=height)


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def capture(path, scope, label=None, bounds=None, words=()):
    controls = [dict(label=label, bounds=bounds, disabled=False)] if label else []
    text = [dict(words=[dict(text=word, box=geometry) for word, geometry in words])] if words else []
    write_json(path, dict(**VIEWPORT, dpr=2, scope=scope, controls=controls, text=text))


def region(label, bounds, *, ref="ref-00000001"):
    return dict(ref=ref, bounds_css_px=bounds, observed_text_chunks=[label],
                perceived_affordance="button_like", pointer_permission="click_and_hover",
                reading_availability="readable_now", geometry_quality="rounded")


def trace_steps(profile, displaced_y, *, recovered, unrelated_undo, model):
    full = profile == "full"
    apply_button = region("Use this draft", box(16, 796, 361, 44))
    undo_button = region("Undo", box(16, displaced_y, 108, 44), ref="ref-00000002")
    decoy = region("Undo", box(240, 300, 48, 36), ref="ref-00000003")
    trace = []
    looks = 0
    fixation = FIXATION

    def step(kind, labels=(), *, accepted=True, **parameters):
        nonlocal fixation, looks
        index = len(trace)
        view_id = f"view-{index:08x}"
        action_id = f"action-{index:08x}"
        view = dict(schema_version="0.1", kind="view", channel="visual", view_id=view_id,
                    viewport_css_px=VIEWPORT, fixation_css_px=fixation, geometry_grid_css_px=4,
                    observed_regions=list(labels), peripheral_cues=[],
                    focus_ref=None, allowed_key_chords=[],
                    budgets=dict(actions_remaining=60 - index, looks_remaining=40 - looks,
                                 read_words_remaining=0, memory_items_remaining=8))
        action = dict(kind="action", schema_version="0.1", view_id=view_id, action_id=action_id,
                      type=kind, **parameters)
        receipt = dict(kind="action_result", schema_version="0.1", view_id=view_id, action_id=action_id,
                       status="applied" if accepted else "rejected",
                       feedback_code="accepted" if accepted else "budget_exhausted", new_view_id=f"view-{index + 1:08x}",
                       evidence_refs=[])
        trace.append(dict(view=view, action=action, receipt=receipt))
        if kind == "look" and accepted:
            looks += 1
            fixation = parameters["point_css_px"]

    if model:
        for count in range(60):
            step("look", point_css_px=FIXATION, dwell_ms=200, accepted=count < 40)
    else:
        if not full:
            step("look", point_css_px=dict(x=196, y=818), dwell_ms=200)
        step("pointer", [apply_button], operation="click", perceived_ref=apply_button["ref"],
             point_css_px=dict(x=196, y=818))
        if not full:
            step("look", point_css_px=dict(x=68, y=displaced_y + 22) if recovered else FIXATION, dwell_ms=200)
        if recovered:
            step("pointer", [undo_button], operation="click", perceived_ref=undo_button["ref"],
                 point_css_px=dict(x=68, y=displaced_y + 22))
        step("stop", [decoy] if unrelated_undo else (), report_status="complete" if recovered else "confused",
             summary="Test policy stopped", answer_items=[], evidence=[])
    claimed_read = looks if recovered or unrelated_undo else None
    metrics = dict(looks=looks, actions=len(trace), errors=20 if model else 0, looks_before_target_read=claimed_read,
                   scroll_attempts=0, scrolls_applied=0)
    return trace, metrics


class UndoReportTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.deterministic_fingerprint = fingerprint()

    def run_evidence(self, root, profile, layout, strategy, *, recovered, displacement,
                     missing_treatment, unrelated_undo, model):
        path = root / f"{layout}-{profile}"
        suite = path / SUITE
        suite.mkdir(parents=True)
        source = dict(pinned_archive_commit=PIN, digest="1" * 64)
        cleanup = dict(complete=True, fixture_temporary_data_removed=True, browsers_closed=True,
                       fixture_exited=True, runtime_removed=True, fixture_exit_code=0)
        envelope = dict(completed=True, interrupted=False, headless=True, desktop_input=False,
                        source=source, source_changed_during_run=False, cleanup=cleanup, suite=SUITE)
        native_y = 744
        displaced_y = native_y + (displacement if layout == "raised-undo" else 0)
        native_box = box(16, native_y, 105.25, 44)
        undo_box = box(16, displaced_y, 105.25, 44)
        undo_word = box(50.359375, displaced_y + 12.625, 36.53125, 18)
        evidence_trace, metrics = trace_steps(profile, displaced_y, recovered=recovered,
                                               unrelated_undo=unrelated_undo, model=model)
        evaluation = dict(applied=not model, restored=recovered, answer_correct=not model,
                          observed_answer_supported=not model, verified_success=recovered)
        summary_policy = dict(profile=profile, scan_strategy=strategy, metrics=metrics, evaluation=evaluation)
        trace = dict(trace=evidence_trace, metrics=metrics, evaluation=evaluation,
                     profile=PROFILES[profile], full_view=profile == "full", seed=0)
        summary = dict(schema_version=1, completed=True, suite=SUITE, fixture_type="decklab-ui-review-v1",
                       synthetic=True, headless=True, no_native_input=True, browser_closed=True,
                       task="marwyn", layout=layout, fixture=PROFILE_FIXTURE, policy=summary_policy,
                       browser_version="test-browser", playwright_core_version="test-playwright",
                       mode="live coordinate-only observation-policy trial", page_errors=[], http_errors=[],
                       unexpected_write_requests=[], milestones=dict(no_persistent_write_requested=True,
                                                                    open_slots_observed=98),
                       cleanup=dict(browser_closed=True, contexts_closed=True, controls_restored=True,
                                    cancelled=False), undo_box=undo_box)
        if not missing_treatment:
            summary["undo_treatment"] = dict(before=native_box, after=undo_box)

        preview_path = suite / "preview.json"
        capture(preview_path, "open dialog", "Use this draft", box(16, 796, 361, 44),
                [("Use", box(150, 808, 25, 18)), ("this", box(179, 808, 25, 18)),
                 ("draft", box(208, 808, 34, 18))])
        prefix = "layout-proof-" if model else ""
        capture(suite / f"{prefix}applied.json", "main", "Undo", undo_box, [("Undo", undo_word)])
        if recovered or model:
            capture(suite / f"{prefix}restored.json", "main")

        row = dict(task="marwyn", layout=layout, profile=profile, scan_strategy=strategy, qualified=True,
                   returncode=0, applied=not model, restored=recovered, success=recovered, undo_box=undo_box,
                   answer_correct=not model, looks=metrics["looks"], looks_before_undo=metrics["looks_before_target_read"])
        if model:
            summary["undo_treatment_source"] = "post-policy-private-proof"
            protocol = dict(task="Apply and undo the draft.", seed=0, schema_version="0.1", recent_turns=3,
                            viewport_css_px=VIEWPORT, fixation_css_px=FIXATION,
                            budgets=evidence_trace[0]["view"]["budgets"])
            common = dict(engine="llm", protocol=protocol, failure=None, reported_model=MODEL_SETTINGS["model"])
            summary_policy.update(common, settings=dict(MODEL_SETTINGS, endpoint="[external origin]"))
            trace["external"] = dict(common, settings=MODEL_SETTINGS)
            row.update(policy_engine="llm", policy_completed=True, configuration_matches=True,
                       model_settings=MODEL_SETTINGS, policy_protocol=protocol, policy_failure=None,
                       reported_model=MODEL_SETTINGS["model"], undo_read=False,
                       preview_sha256=hashlib.sha256(preview_path.read_bytes()).hexdigest())
            (suite / "layout-proof-preview.json").write_bytes(preview_path.read_bytes())
        envelope["results"] = {SUITE: summary}
        write_json(path / "run.json", envelope)
        write_json(suite / "summary.json", summary)
        write_json(suite / "policy-trace.json", trace)
        return row

    def matrix(self, strategy="coverage", *, displacement=-300, missing_treatment=None,
               unrelated_undo=None, model=False, profiles=None):
        if profiles is None:
            profiles = ["reference"] if model else list(PROFILES)
        folder = self.root / ("llm" if model else strategy)
        rows = []
        for profile in profiles:
            for layout in ("native", "raised-undo"):
                winner = "native" if strategy == "coverage" else "raised-undo"
                recovered = not model and (profile == "full" or displacement == 0 or layout == winner)
                key = (layout, profile)
                rows.append(self.run_evidence(folder, profile, layout, strategy, recovered=recovered,
                                              displacement=displacement, missing_treatment=key == missing_treatment,
                                              unrelated_undo=key == unrelated_undo, model=model))
        matrix = dict(task="marwyn", scan_strategy=strategy, pinned_decklab=PIN, unchanged_inputs=True,
                      input_sha256=fingerprint("llm") if model else self.deterministic_fingerprint,
                      qualified_matrix=True, runs=rows,
                      pairs={profile: {"comparable": True, "manipulation_verified": True} for profile in profiles})
        if displacement == 0:
            matrix["expected_undo_displacement_y"] = displacement
        if model:
            matrix.update(policy_engine="llm", requested_model_settings=MODEL_SETTINGS, completed_experiment=True)
        path = folder / "matrix.json"
        write_json(path, matrix)
        return path

    def test_recommendation_and_evidence_links_survive_reordered_layouts(self):
        coverage = self.matrix()
        top_to_bottom = self.matrix("top-to-bottom")
        evidence = load_matrix(coverage) + load_matrix(top_to_bottom)
        advice = recommendation(evidence)
        self.assertIn("Keep native Undo for now", advice)
        self.assertTrue(all(pair.qualified for pair in evidence), [pair.issues for pair in evidence])

        matrix = json.loads(coverage.read_text(encoding="utf-8"))
        matrix["runs"].reverse()
        write_json(coverage, matrix)
        self.assertEqual(advice, recommendation(load_matrix(top_to_bottom) + load_matrix(coverage)))

        report_path = self.root / "brief.html"
        self.assertEqual(0, main([str(coverage), str(top_to_bottom), "--output", str(report_path)]))
        document = ReportAnchors()
        document.feed(report_path.read_text(encoding="utf-8"))
        self.assertTrue(document.links)
        self.assertEqual(len(document.targets), len(set(document.targets)))
        self.assertLessEqual(set(document.links), set(document.targets))

    def test_identical_layouts_can_qualify_with_equal_policy_outcomes(self):
        evidence = (*load_matrix(self.matrix(displacement=0)),
                    *load_matrix(self.matrix("top-to-bottom", displacement=0)))
        for pair in evidence:
            with self.subTest(strategy=pair.strategy, profile=pair.profile):
                self.assertTrue(pair.qualified, pair.issues)
                self.assertEqual(0, pair.displacement)
                self.assertTrue(pair.native.success and pair.raised.success)
                self.assertEqual(0, pair.look_delta)
        self.assertIn("no reason to move", recommendation(evidence))

    def test_full_control_cannot_qualify_constrained_pair_with_missing_treatment(self):
        matrix = self.matrix(profiles=["full", "reference"], missing_treatment=("raised-undo", "reference"))
        evidence = load_matrix(matrix)
        pairs = {pair.profile: pair for pair in evidence}
        self.assertTrue(pairs["full"].qualified, pairs["full"].issues)
        self.assertFalse(pairs["reference"].qualified)
        self.assertTrue(pairs["reference"].raised.fixture_qualified)
        self.assertIsNone(pairs["reference"].look_delta)
        self.assertIn("incomplete", recommendation(evidence))
        html = render_report(evidence)
        self.assertIn("First Undo read unknown", html)
        self.assertNotIn("Undo unread", html)

    def test_changed_look_budget_invalidates_otherwise_matching_pair(self):
        matrix = self.matrix(profiles=["full", "reference"])
        path = matrix.parent / "raised-undo-reference" / SUITE / "policy-trace.json"
        trace = json.loads(path.read_text(encoding="utf-8"))
        for step in trace["trace"]:
            step["view"]["budgets"]["looks_remaining"] += 1
        write_json(path, trace)

        pairs = {pair.profile: pair for pair in load_matrix(matrix)}
        self.assertTrue(pairs["full"].qualified, pairs["full"].issues)
        self.assertFalse(pairs["reference"].qualified)
        self.assertTrue(pairs["reference"].raised.fixture_qualified)
        self.assertTrue(any("budgets did not match" in issue for issue in pairs["reference"].issues))
        self.assertIsNone(pairs["reference"].look_delta)

    def test_unrelated_undo_button_cannot_create_first_read_or_look_difference(self):
        evidence = load_matrix(self.matrix(profiles=["reference"], unrelated_undo=("raised-undo", "reference")))
        (pair,) = evidence
        self.assertTrue(pair.qualified, pair.issues)
        self.assertIsNotNone(pair.native.first_read)
        self.assertIsNone(pair.raised.first_read)
        self.assertIsNone(pair.look_delta)
        html = render_report(evidence)
        self.assertIn("Undo unread", html)
        self.assertIn("Unset", html)

    def test_applied_receipt_cannot_link_a_stale_apply_action(self):
        matrix = self.matrix(profiles=["reference"])
        path = matrix.parent / "native-reference" / SUITE / "policy-trace.json"
        trace = json.loads(path.read_text(encoding="utf-8"))
        first_click = next(step["action"] for step in trace["trace"] if step["action"]["type"] == "pointer")
        first_click["view_id"] = trace["trace"][0]["view"]["view_id"]
        write_json(path, trace)

        (pair,) = load_matrix(matrix)
        self.assertFalse(pair.qualified)
        self.assertTrue(pair.native.fixture_qualified)
        self.assertIsNone(pair.native.apply)
        self.assertIn("Projected trace could not be verified", pair.native.issues)

    def test_pre_apply_llm_has_qualified_layouts_but_no_placement_evidence(self):
        evidence = load_matrix(self.matrix(model=True))
        (pair,) = evidence
        self.assertTrue(pair.qualified, pair.issues)
        for run in (pair.native, pair.raised):
            self.assertTrue(run.fixture_qualified)
            self.assertFalse(run.applied)
            self.assertIsNone(run.first_read)
            self.assertEqual(40, run.looks)
            self.assertTrue(run.repeated_start_looks)
        self.assertIsNone(pair.look_delta)
        html = render_report(evidence)
        self.assertIn("40 admitted looks", html)
        self.assertIn("placement evidence", html)
        self.assertNotIn(MODEL_SETTINGS["endpoint"], html)

    def test_row_placement_decision_is_separate_for_each_rendering(self):
        raised = (*load_matrix(self.matrix()), *load_matrix(self.matrix("top-to-bottom")))
        default = []
        for pair in raised:
            recovery = pair.native if pair.strategy == "coverage" else pair.candidate
            default.append(replace(pair, candidate=replace(recovery, layout="row-undo"),
                                   horizontal_displacement=64))
        enlarged = [replace(pair, rendering="enlarged", native=replace(
                        pair.native, applied=False, restored=False, success=False, apply=None, restore=None,
                        first_read=None))
                    if pair.strategy == "coverage" and pair.profile == "reference"
                    else replace(pair, rendering="enlarged") for pair in default]

        html = render_report(enlarged + default)
        report = ReportAnchors()
        report.feed(html)
        self.assertIn("Place Undo beside the changed Marwyn row.", html)
        self.assertIn("The placement decision is inconclusive.", html)
        self.assertIn("Native Undo ended before Apply in Search outward from Apply · Foveated reference.", html)
        self.assertIn("comparison-row-undo-default", report.targets)
        self.assertIn("comparison-row-undo-enlarged", report.targets)
        self.assertEqual(len(report.targets), len(set(report.targets)))
        self.assertLessEqual(set(report.links), set(report.targets))
        self.assertIn("Enlarged text is untested", render_report(default))


class ReportAnchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.targets.append(attributes["id"])
        if tag == "a" and attributes.get("href", "").startswith("#"):
            self.links.append(attributes["href"][1:])
