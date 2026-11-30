"""Compare clickable cached rows with clearing the list during a corrected search."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from .benchmark import passed, save
from .benchmark_io import SceneWorker, playwright_dependency
from .benchmark_report import write_report
from .browser_adapter import BrowserAdapter
from .core import Box, Episode, ROOT
from .decklab import PIN
from .demo import BASELINE, ScanPolicy, load_persona
from .pending_schedules import CHECKPOINTS, SCHEDULES
from .pending_search_evidence import classify


PRIORITY = ("Preserve correct selection of Cedar for readers who use the first readable result "
            "and for readers who check the name. Compare selection times and paid looks separately.")
VARIANTS = ("keep", "clear")
PROFILES = ("reference", "full")
POLICIES = ("first-row", "named")


def cases():
    trials = {}
    for schedule in SCHEDULES:
        for variant in VARIANTS:
            for profile in PROFILES:
                for policy in POLICIES:
                    name = f"{schedule}-{variant}-{profile}-{policy}"
                    trials[name] = dict(schedule=schedule, variant=variant, profile=profile,
                                        policy=policy, repeat=False)
    for variant in VARIANTS:
        name = f"delayed-{variant}-reference-first-row"
        trials[name + "-repeat"] = dict(trials[name], repeat=True)
    trials["delayed-keep-reference-stale"] = dict(
        schedule="delayed", variant="keep", profile="reference", policy="stale", repeat=False)
    return trials


def _hashes():
    files = ("pending_search.py", "pending_search_scene.cjs", "pending_search_evidence.py",
             "pending_schedules.py", "timing_clock.cjs", "browser_adapter.py", "core.py", "demo.py",
             "benchmark.py", "benchmark_io.py", "benchmark_worker.cjs", "decklab_worker.cjs", "decklab.py",
             "benchmark_report.py", "benchmark_viewer.html", "navigation_benchmark.py", "replay.py")
    paths = [ROOT / "percept" / name for name in files]
    paths.extend(sorted(ROOT.glob("contracts/*.schema.json")))
    paths.append(ROOT / "contracts" / "personas" / f"{BASELINE}.json")
    return {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest() for p in paths}


class _Scene(BrowserAdapter):
    def __init__(self, request):
        super().__init__(request)
        self.ms = 0
        self.checkpoints = {}

    @staticmethod
    def matches_target(chunk):
        return False

    def advance(self, ms):
        observation = self.request("advance", ms=ms)
        self.ms = ms
        self.checkpoints[str(ms)] = observation["state"]
        if observation["scene"] != self.scene:
            self.scene = observation["scene"]
            self.revision += 1

    def wait(self, duration_ms):
        self.advance(self.ms + duration_ms)


class _RowReader(ScanPolicy):
    """Read the centered result location at each opportunity, optionally checking its name."""

    def __init__(self, selection):
        super().__init__((), None, "")
        self.selection = selection
        self.typed = False
        self.checkpoint = -1
        self.looked = False
        self.clicked = False
        self.stale_attempted = False

    def next(self, view):
        if self.clicked:
            return self._action(view, "stop", report_status="complete", summary="Opened a search result.",
                                answer_items=[], evidence=[])
        if not self.typed:
            if not any(r["ref"] == view["focus_ref"] and r["can_type_if_focused"]
                       for r in view["observed_regions"]):
                return self._action(view, "stop", report_status="confused", summary="Search field missed.",
                                    answer_items=[], evidence=[])
            return self._action(view, "type_text", text="Cedar")
        if self.checkpoint == -1:
            return self._action(view, "wait", duration_ms=CHECKPOINTS[0])
        for region in view["observed_regions"]:
            chunks = region["observed_text_chunks"] or ()
            if region["perceived_affordance"] != "button_like" or not chunks:
                continue
            if ("Cedar" in chunks or self.selection == "first-row"
                    or self.selection == "stale" and not self.stale_attempted):
                x, y = Box(**region["bounds_css_px"]).centre()
                return self._action(view, "pointer", operation="click", perceived_ref=region["ref"],
                                    point_css_px=dict(x=x, y=y))
        if not self.looked:
            point = {axis: view["viewport_css_px"][dimension] / 2
                     for axis, dimension in (("x", "width"), ("y", "height"))}
            return self._action(view, "look", point_css_px=point, dwell_ms=250)
        if self.checkpoint + 1 < len(CHECKPOINTS):
            duration = CHECKPOINTS[self.checkpoint + 1] - CHECKPOINTS[self.checkpoint]
            return self._action(view, "wait", duration_ms=duration)
        return self._action(view, "stop", report_status="confused", summary="The requested result was missed.",
                            answer_items=[], evidence=[])

    def accept(self, action, receipt):
        kind, status = action["type"], receipt["status"]
        if kind == "wait" and status in ("applied", "no_effect"):
            self.checkpoint += 1
            self.looked = False
        elif kind == "look" and status == "applied":
            self.looked = True
        elif kind == "type_text" and status == "applied":
            self.typed = True
        elif kind == "pointer":
            self.clicked = status == "applied"
            if status == "stale":
                self.stale_attempted = True
                self.looked = False


def _measure(worker, spec):
    start = worker.request("start", variant=spec["variant"], schedule=SCHEDULES[spec["schedule"]])
    corrected = None
    try:
        adapter = _Scene(worker.request)
        episode = Episode(adapter, load_persona(BASELINE), full_view=spec["profile"] == "full",
                          initial_fixation=(200, 222))
        reader = _RowReader(spec["policy"])
        steps = []
        while episode.actions_left and episode.reports is None:
            view = episode.view
            action = reader.next(view)
            if spec["policy"] == "stale" and action["type"] == "pointer" and adapter.ms == 1:
                # Delivery races with dispatch of the already formed proposal. The old button
                # occupied precisely the new button's hit area, so coordinates alone are unsafe.
                adapter.advance(100)
            receipt = episode.apply(action)
            steps.append(dict(view=view, action=action, receipt=receipt))
            reader.accept(action, receipt)
            if action["type"] == "type_text":
                corrected = worker.request("inspect")
        for ms in CHECKPOINTS:
            if ms > adapter.ms:
                adapter.advance(ms)
        final = worker.request("inspect")
    finally:
        cleanup = worker.request("finish")
    return dict(initial=start["initial"], corrected=corrected, checkpoints=adapter.checkpoints, final=final,
                disposed=cleanup == {"contexts_remaining": 0}, browser_version=start["browser"]), steps


def summarize(manifest, witnesses, traces):
    declared = cases()
    if set(witnesses) != set(declared) or set(traces) != set(declared):
        raise ValueError("Missing or extra pending-search trials")
    trials, findings = {}, []
    for name, spec in declared.items():
        row, citations = classify(name, spec, witnesses[name], traces[name])
        trials[name] = dict(**spec, **row)
        findings.extend(citations)
    paired = {}
    for schedule in SCHEDULES:
        for profile in PROFILES:
            for policy in POLICIES:
                suffix = f"{profile}-{policy}"
                left, right = (trials[f"{schedule}-{variant}-{suffix}"] for variant in VARIANTS)
                looks = [row["looks_to_first_read"] for row in (left, right)]
                paired[f"{schedule}-{suffix}"] = dict(
                    correct_keep=left["verified_correct"], correct_clear=right["verified_correct"],
                    click_ms_keep=left["click_ms"], click_ms_clear=right["click_ms"],
                    looks_difference_clear_minus_keep=looks[1] - looks[0] if None not in looks else None)
    repeated = all(traces[name] == traces[name.removesuffix("-repeat")]
                   and witnesses[name] == witnesses[name.removesuffix("-repeat")]
                   for name in declared if declared[name]["repeat"])
    starts_match = all(witness["initial"] == next(iter(witnesses.values()))["initial"]
                       for witness in witnesses.values())
    versions = {row["browser_version"] for row in witnesses.values()}
    qualified = (manifest["inputs_sha256"] == _hashes() and manifest["cases"] == declared
                 and manifest["schedules"] == SCHEDULES and manifest["checkpoints"] == list(CHECKPOINTS)
                 and manifest["priority"] == PRIORITY and manifest["decklab_pin"] == PIN
                 and starts_match and repeated and len(versions) == 1
                 and all(row["fixture_qualified"] for row in trials.values()))
    checked = all(row["policy_checked"] for row in trials.values())
    if not (qualified and checked):
        decision = "Inconclusive. Inspect the failed fixture or policy checks."
    elif all(pair["correct_clear"] for pair in paired.values()) and not all(
            pair["correct_keep"] for pair in paired.values()):
        decision = ("Clear cached rows when a search changes. Clearing preserved correct selection "
                    "in every required case and prevented opening Birch while Cedar was pending.")
    elif all(pair["correct_keep"] for pair in paired.values()):
        if all(pair["correct_clear"] for pair in paired.values()):
            decision = "Both layouts preserved correct selection in every tested condition."
        else:
            decision = "Keep cached rows. Only that layout preserved every required correct selection."
    else:
        decision = "Neither layout met every required correct-selection condition."
    findings.insert(0, dict(condition="Pending results", outcome=decision, explanation=PRIORITY,
                            trace=["delayed-keep-reference-first-row"],
                            step=trials["delayed-keep-reference-first-row"]["clicked_step"] or 1))
    return dict(scene_qualification=qualified, policy_checks_passed=checked,
                browser_version=next(iter(sorted(versions))), schedules=SCHEDULES,
                unchanged_repeats=repeated, matched_starts=starts_match, trials=trials,
                pairs=paired, decision=decision, findings=findings)


def recheck_scene(output):
    directory = Path(output) / "pending-search"
    def read(name):
        return json.loads((directory / f"{name}.json").read_bytes())
    traces = read("projected-traces")
    report = summarize(read("frozen-inputs"), read("private-witness"), traces)
    if report != read("summary"):
        raise ValueError("Saved pending-search report differs from the supplied evidence or current inputs")
    return report, traces


def run_scene(decklab, output, browser=None):
    decklab, output = Path(decklab).resolve(strict=True), Path(output).resolve()
    if output.is_relative_to(decklab):
        raise ValueError("Choose a new evidence directory outside the DeckLab checkout")
    module, playwright = playwright_dependency(decklab)
    output.mkdir(parents=True, exist_ok=False)
    directory = output / "pending-search"
    directory.mkdir()
    manifest = dict(priority=PRIORITY, decklab_pin=PIN, playwright_core=playwright,
                    inputs_sha256=_hashes(), schedules=SCHEDULES, checkpoints=list(CHECKPOINTS), cases=cases())
    save(directory / "frozen-inputs.json", manifest)
    witnesses, traces = {}, {}
    with SceneWorker("pending_search_scene.cjs", module, browser) as worker:
        for name, spec in cases().items():
            witnesses[name], traces[name] = _measure(worker, spec)
    save(directory / "private-witness.json", witnesses)
    save(directory / "projected-traces.json", traces)
    report = summarize(manifest, witnesses, traces)
    save(directory / "summary.json", report)
    write_report(output, {"pending-search": report})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", type=Path, required=True)
    parser.add_argument("--browser", type=Path, help="optional Chromium executable")
    parser.add_argument("--output", type=Path, required=True, help="new directory for evidence and replay")
    args = parser.parse_args()
    report = run_scene(args.decklab, args.output, args.browser)
    print(report["decision"], f"Open {args.output / 'index.html'}")
    return 0 if passed(report) else 1


if __name__ == "__main__":
    raise SystemExit(main())
