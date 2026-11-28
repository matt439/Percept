import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.matrix import PIN, SUITE, evaluate_pair, read_run


class LlmEvidenceTest(unittest.TestCase):
    settings = dict(provider="llama-cpp", model="local-model", endpoint="http://127.0.0.1:8216",
                    temperature=0.0, timeout=30, max_output_tokens=768)

    def read_case(self, path, layout, *, failure=None, looks_before_undo=0, redact_endpoint=False,
                  trace_endpoint=None, **protocol_changes):
        path.mkdir()
        suite = path / SUITE
        suite.mkdir()
        protocol = dict(task="marwyn", seed=0, schema_version="0.1", viewport_css_px=dict(width=393, height=852),
                        fixation_css_px=dict(x=196.5, y=426), budgets=dict(looks_remaining=40), recent_turns=3)
        protocol.update(protocol_changes)
        run = dict(completed=True, cleanup=dict(complete=True, fixture_temporary_data_removed=True),
                   source=dict(pinned_archive_commit=PIN))
        summary_settings = {**self.settings, "endpoint": "[external origin]"} if redact_endpoint else self.settings
        metadata = dict(engine="llm", reported_model="local-model", protocol=protocol, failure=failure)
        case = dict(task="marwyn", layout=layout, milestones=dict(no_persistent_write_requested=True),
                    undo_treatment=dict(after=dict(x=16, y=744 if layout == "native" else 444, width=100, height=44)),
                    policy=dict(**metadata, profile="reference", scan_strategy="coverage", settings=summary_settings,
                                evaluation=dict(answer_correct=False, applied=True, restored=False, verified_success=False),
                                metrics=dict(looks=10, looks_before_target_read=looks_before_undo)))
        trace_settings = {**self.settings, "endpoint": trace_endpoint} if trace_endpoint else self.settings
        trace = dict(external=dict(**metadata, settings=trace_settings))
        (path / "run.json").write_text(json.dumps(run), encoding="utf-8")
        (suite / "summary.json").write_text(json.dumps(case), encoding="utf-8")
        (suite / "policy-trace.json").write_text(json.dumps(trace), encoding="utf-8")
        (suite / "preview.json").write_text("{}", encoding="utf-8")
        return read_run(path, layout, "reference", 0, model_settings=self.settings)

    def test_provider_failure_does_not_unqualify_fixture_or_create_a_pair_delta(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            native = self.read_case(path / "native", "native", failure="provider_timeout")
            raised = self.read_case(path / "raised", "raised-undo", looks_before_undo=4)

        self.assertTrue(native["qualified"])
        self.assertFalse(native["policy_completed"])
        self.assertEqual("provider_timeout", native["policy_failure"])
        pair = evaluate_pair(native, raised)
        self.assertTrue(pair["manipulation_verified"])
        self.assertFalse(pair["policy_runs_completed"])
        self.assertIsNone(pair["observed_look_delta"])

    def test_model_misses_are_retained_and_changed_protocol_prevents_comparison(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            native = self.read_case(path / "native", "native")
            raised = self.read_case(path / "raised", "raised-undo", looks_before_undo=None)
            other = self.read_case(path / "different", "raised-undo", fixation_css_px=dict(x=100, y=426))

        self.assertTrue(native["undo_read"])
        self.assertEqual(0, native["looks_before_undo"])
        self.assertFalse(raised["undo_read"])
        pair = evaluate_pair(native, raised)
        self.assertTrue(pair["comparable"])
        self.assertFalse(pair["raised_success"])
        self.assertIsNone(pair["observed_look_delta"])
        self.assertFalse(evaluate_pair(native, other)["configuration_matches"])

    def test_redacted_summary_endpoint_is_checked_against_trusted_trace(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            native = self.read_case(path / "native", "native", redact_endpoint=True)
            raised = self.read_case(path / "raised", "raised-undo", redact_endpoint=True)
            different = self.read_case(path / "different", "raised-undo", redact_endpoint=True,
                                       trace_endpoint="http://127.0.0.1:8217")

        self.assertTrue(evaluate_pair(native, raised)["configuration_matches"])
        self.assertTrue(different["qualified"])
        self.assertFalse(evaluate_pair(native, different)["configuration_matches"])
