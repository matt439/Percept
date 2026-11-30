"""Register application-owned launchers, tasks and implementation fingerprints."""
from dataclasses import dataclass
from importlib import import_module
import re
import sys

from .suite_types import Scenario


@dataclass(frozen=True)
class ApplicationAdapter:
    id: str
    title: str
    pin: str
    evidence_dir: str
    scenarios: dict[str, Scenario]
    primary: tuple[str, ...]
    fixture_files: tuple[str, ...]
    policy_files: tuple[str, ...]
    evaluator_files: tuple[str, ...]
    accepts_revisions: bool = False
    accepts_look_limit: bool = False
    accepts_playwright: bool = False

    @property
    def tasks(self):
        return {scenario.task.id: scenario.task for scenario in self.scenarios.values()}

    def validate(self, revision, max_looks, playwright):
        if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError("Pin the application to a full lowercase Git commit ID")
        if revision != self.pin and not self.accepts_revisions:
            raise ValueError(f"{self.title} requires its qualified revision {self.pin}")
        if max_looks is not None and (not self.accepts_look_limit or type(max_looks) is not int or max_looks < 1):
            raise ValueError("Choose a supported application and a positive look limit")
        if playwright is not None and not self.accepts_playwright:
            raise ValueError(f"{self.title} resolves Playwright from its fixture dependencies")

    def command(self, checkout, destination, spec, layout, *, omit_placement, fixture_python,
                browser, revision, max_looks, playwright):
        args = [sys.executable, "-m", f"percept.{self.id}", f"--{self.id}", str(checkout),
                "--fixture-python", str(fixture_python), "--output", str(destination),
                "--task", spec.task.id, "--policy", spec.profile, "--scan-strategy", spec.scan_strategy,
                "--layout", layout, "--rendering", spec.rendering]
        if self.accepts_revisions:
            args.extend(("--revision", revision))
        for flag, value in (("--browser", browser), ("--max-looks", max_looks), ("--playwright", playwright),
                            ("--recovery-condition", spec.recovery_condition),
                            ("--viewport-width", spec.scenario.viewport_width)):
            if value is not None:
                args.extend((flag, str(value)))
        if omit_placement:
            args.append("--broken-fixture")
        return args


APPLICATIONS = ("decklab", "auradream")
DEFAULT_APPLICATION = APPLICATIONS[0]


def get_adapter(application=DEFAULT_APPLICATION):
    if application not in APPLICATIONS:
        raise ValueError(f"Unknown application {application}")
    launcher = import_module(f".{application}", __package__)
    catalog = import_module(f".{application}_tasks", __package__)
    settings = dict(id=application, pin=launcher.PIN, evidence_dir=launcher.SUITE,
                    scenarios=catalog.SCENARIOS, primary=catalog.PRIMARY_SCENARIOS)
    if application == "decklab":
        focused_edit = ("focused_edit.py", "focused_edit_scene.cjs", "benchmark_io.py", "benchmark_worker.cjs")
        return ApplicationAdapter(**settings, title="DeckLab",
                                  fixture_files=("decklab.py", "decklab_worker.cjs", "csv_treatment.cjs",
                                                 "commander_treatment.cjs", "commander_correction.cjs", *focused_edit),
                                  policy_files=("browser_policy.py", "external_policy.py", "llm_policy.py",
                                                "commander_correction_policy.py", "focused_edit.py"),
                                  evaluator_files=("decklab_worker.cjs", "suite_evidence.py", "undo_evidence.py",
                                                   "decklab_tasks.py", "commander_correction.cjs",
                                                   "commander_correction_evidence.py", "commander_correction_checks.py",
                                                   *focused_edit))
    return ApplicationAdapter(**settings, title="AuraDream", accepts_revisions=True, accepts_look_limit=True,
                              accepts_playwright=True, fixture_files=("auradream.py", "auradream_server.py",
                                                                     "auradream*.cjs"),
                              policy_files=("auradream_policy.py", "auradream_tasks.py", "browser_policy.py"),
                              evaluator_files=("auradream*.cjs", "auradream_tasks.py", "auradream_policy.py",
                                               "auradream_selection_evidence.py", "auradream_selection_fixture.py",
                                               "auradream_viewport.py"))
