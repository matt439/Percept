"""Register application-owned launchers, tasks and implementation fingerprints."""
from dataclasses import dataclass, field, replace
from importlib import import_module
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re
import sys
from uuid import uuid4

from .suite_types import DesignChoice, Scenario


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
    launcher: str | None = None
    conformance_task: str | None = None
    registration: Path | None = None
    choices: dict[str, DesignChoice] = field(default_factory=dict)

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
        if self.registration:
            script = self.registration.parent / self.launcher
            args = [sys.executable, "-B", "-m", "percept.external_launcher", str(script), "--source", str(checkout)]
        else:
            args = [sys.executable, "-m", f"percept.{self.id}", f"--{self.id}", str(checkout)]
        args.extend(("--fixture-python", str(fixture_python), "--output", str(destination),
                     "--task", spec.task.id, "--policy", spec.profile, "--scan-strategy", spec.scan_strategy,
                     "--layout", layout, "--rendering", spec.rendering))
        if self.registration or self.accepts_revisions:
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
        raise ValueError(f"Unknown application {application}. Supply its trusted registration with --adapter.")
    launcher = import_module(f".{application}", __package__)
    catalog = import_module(f".{application}_tasks", __package__)
    settings = dict(id=application, pin=launcher.PIN, evidence_dir=launcher.SUITE,
                    scenarios=catalog.SCENARIOS, primary=catalog.PRIMARY_SCENARIOS)
    if application == "decklab":
        focused_edit = ("focused_edit.py", "focused_edit_scene.cjs", "benchmark_io.py", "benchmark_worker.cjs")
        return ApplicationAdapter(**settings, title="DeckLab", conformance_task="csv-guidance",
                                  fixture_files=("decklab.py", "decklab_worker.cjs", "csv_treatment.cjs",
                                                 "commander_treatment.cjs", "commander_correction.cjs",
                                                 "decklab_undo_routes.cjs", *focused_edit),
                                  policy_files=("browser_policy.py", "external_policy.py", "llm_policy.py",
                                                "commander_correction_policy.py", "focused_edit.py"),
                                  evaluator_files=("decklab_worker.cjs", "suite_evidence.py", "undo_evidence.py",
                                                   "csv_template_evidence.py", "csv_treatment.cjs",
                                                   "decklab_tasks.py", "commander_correction.cjs",
                                                   "decklab_undo_routes.cjs", "route_evidence.py", "route_fixture.py",
                                                   "commander_correction_evidence.py", "commander_correction_checks.py",
                                                   *focused_edit))
    return ApplicationAdapter(**settings, title="AuraDream", conformance_task="gallery-restore",
                              accepts_revisions=True, accepts_look_limit=True,
                              accepts_playwright=True, fixture_files=("auradream.py", "auradream_server.py",
                                                                     "auradream*.cjs"),
                              policy_files=("auradream_policy.py", "auradream_tasks.py", "browser_policy.py"),
                              evaluator_files=("auradream*.cjs", "auradream_tasks.py", "auradream_policy.py",
                                               "auradream_selection_evidence.py", "auradream_selection_fixture.py",
                                               "auradream_caption_evidence.py", "auradream_caption_search_evidence.py",
                                               "route_evidence.py", "route_fixture.py", "suite_evidence.py", "undo_evidence.py",
                                               "auradream_viewport.py"))


def load_registration(path):
    """Load the Python registration explicitly selected by the caller, as a package for sibling imports."""
    path = Path(path).resolve(strict=True)
    if path.suffix != ".py" or not path.is_file():
        raise ValueError("Choose a local Python registration file")
    name = f"_percept_registration_{uuid4().hex}"
    spec = spec_from_file_location(name, path, submodule_search_locations=[str(path.parent)])
    module = module_from_spec(spec)
    sys.modules[name] = module
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        exec(compile(path.read_bytes(), str(path), "exec"), module.__dict__)
    finally:
        sys.dont_write_bytecode = previous
    adapter = getattr(module, "ADAPTER", None)
    if not isinstance(adapter, ApplicationAdapter):
        raise ValueError("The registration must export ADAPTER as an ApplicationAdapter")
    if (not re.fullmatch(r"[a-z][a-z0-9_-]*", adapter.id) or adapter.id in APPLICATIONS
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", adapter.evidence_dir)):
        raise ValueError("Choose a distinct application ID and a single evidence directory name")
    if (not adapter.primary or not set(adapter.primary).issubset(adapter.scenarios)
            or any(key != scenario.id or not re.fullmatch(r"[a-z][a-z0-9_-]*", key)
                   or scenario.candidate not in scenario.task.layouts or scenario.task.baseline not in scenario.task.layouts
                   for key, scenario in adapter.scenarios.items())
            or adapter.conformance_task not in adapter.tasks):
        raise ValueError("Expected a scenario catalog, primary scenarios and a registered conformance task")
    if not adapter.launcher or Path(adapter.launcher).suffix != ".py":
        raise ValueError("Declare a Python launcher relative to the registration")
    script = (path.parent / adapter.launcher).resolve()
    if Path(adapter.launcher).anchor or not script.is_relative_to(path.parent) or not script.is_file():
        raise ValueError("The fixture launcher must be a file inside the registration directory")
    adapter.validate(adapter.pin, None, None)
    return replace(adapter, registration=path)
