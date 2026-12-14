"""Review the workflow inventory of a pinned DeckLab revision in disposable fixtures."""

import argparse
import hashlib
import json
import os
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .browser_adapter import BrowserAdapter


ROOT = Path(__file__).resolve().parents[1]
REVISION = "da755bb38f82f5a5c64bc62a51fd58971abf0994"
INVENTORY = "decklab/design/feature-inventory.md"
SCENARIOS = Path(__file__).with_name("decklab_review_scenarios.json")
SUITE = "percept-ui-review"
CONDITIONS = ("full", "reference", "narrow")
FIXTURES = ("standard", "packing", "evaluation", "buying", "precon-ideas", "first-use", "card-viewer",
            "counter-kit", "wishlist-checks", "sharing-review", "game-history")
IDENTIFIER = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
IMAGE_SUFFIXES = {".avif", ".bmp", ".gif", ".jpeg", ".jpg", ".png", ".webp"}

BRIDGE = """
import sys
from pathlib import Path
from decklab.ui_review import runner

runner.SUITES += ('percept-ui-review',)
owned_spawn = runner._spawn

def spawn(command, runtime, label):
    if label == 'fixture' and sys.argv[3] != 'standard':
        command = [*command, '--' + sys.argv[3]]
    return owned_spawn(command, runtime, label)

runner._spawn = spawn
requirements = runner._requirements(sys.argv[2] or None)
report = runner.run_review(runner.prepare_output(Path(sys.argv[1])), requirements['browser'],
                           requirements['node'], 'percept-ui-review', timeout=int(sys.argv[4]))
if not report['completed']:
    print(report.get('error', 'Disposable fixture did not qualify'), file=sys.stderr)
raise SystemExit(0 if report['completed'] else 1)
"""


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value, *, replace=False):
    if replace:
        temporary = path.with_suffix(".tmp")
        write_json(temporary, value)
        temporary.replace(path)
        return
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


class ReviewBrowser(BrowserAdapter):
    """Collect policy-side readings without exposing the trusted evaluator."""

    word_font_sizes = True

    @staticmethod
    def matches_target(_chunk):
        return False

    @staticmethod
    def evaluate(_report, _proof=None, *, word_evidence=None):
        return {"verified_success": None}


def episode(public):
    from .decklab_review_policy import run_review_policy

    allowed = {"condition", "task", "target", "mode"}
    library_fields = {"library_title", "policy"}
    if not isinstance(public, dict) or set(public) not in (allowed, allowed | library_fields):
        raise ValueError("Unexpected public review episode fields")
    target = public["target"]
    labels = [target] if isinstance(target, str) else target
    if (public["condition"] not in CONDITIONS or public["mode"] not in {"click", "read"}
            or not isinstance(public["task"], str) or not isinstance(labels, list) or not labels
            or not all(isinstance(label, str) and label.strip() for label in labels)):
        raise ValueError("Invalid public review task")
    step = {"label": labels[0], "aliases": labels[1:], "mode": public["mode"]}
    row_title = None
    if "library_title" in public:
        title = public["library_title"]
        if (public["policy"] not in ("label", "row") or public["mode"] != "click"
                or not isinstance(title, str) or not title.strip() or not title.isprintable() or len(title) > 160):
            raise ValueError("Invalid public Library search")
        if public["policy"] == "row":
            row_title = title
    result = run_review_policy(ReviewBrowser(), [step], public["condition"], seed=0, row_title=row_title)
    print(json.dumps({"operation": "finish", "result": result}, ensure_ascii=True), flush=True)


def _archive(decklab, scratch):
    archive, snapshot = scratch / "source.zip", scratch / "source"
    subprocess.run(["git", "-C", str(decklab), "archive", "--format=zip", "-o", str(archive), REVISION],
                   check=True, timeout=90)
    with ZipFile(archive) as source:
        source.extractall(snapshot)
    worker = snapshot / "decklab" / "ui_review"
    lock = read_json(worker / "package-lock.json")["packages"]
    installed = decklab / "decklab" / "ui_review" / "node_modules"
    for name, spec in lock.items():
        if not name:
            continue
        relative = Path(name).relative_to("node_modules")
        version = read_json(installed / relative / "package.json")["version"]
        if version != spec["version"]:
            raise ValueError(f"Installed {relative} does not match the pinned DeckLab lockfile")
        shutil.copytree(installed / relative, worker / name)
    shutil.copy2(ROOT / "percept" / "decklab_review_browser.cjs", worker / f"{SUITE}.js")
    shutil.copy2(ROOT / "percept" / "decklab_worker.cjs", worker)
    return snapshot


def _clean_env():
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONHOME", "PYTHONPATH", "PERCEPT_LLM_API_KEY"}}
    env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1", PERCEPT_REVIEW_ROOT=str(ROOT),
               PERCEPT_REVIEW_PYTHON=sys.executable)
    return env


def _interpreter(executable, snapshot, env):
    if os.name != "nt":
        return executable
    # The Windows venv stub creates a second PID. The DeckLab fixture checks the owned PID.
    probe = "import sys, sysconfig, json; print(json.dumps([sys._base_executable, sys.prefix != sys.base_prefix, sysconfig.get_path('purelib')]))"
    interpreter, is_venv, purelib = json.loads(subprocess.check_output(
        [executable, "-c", probe], timeout=15, cwd=snapshot, env=env, text=True))
    if is_venv:
        env["PYTHONPATH"] = purelib
    return interpreter


def _plan(args):
    scenarios = read_json(SCENARIOS)
    names = [scene["id"] for scene in scenarios]
    if (len(names) != len(set(names)) or any(not IDENTIFIER.fullmatch(name) for name in names)
            or (not args.id and not args.rank and set(scene["rank"] for scene in scenarios) != set(range(1, 19)))):
        raise ValueError("The scenario catalog must uniquely name each scene and cover all 18 ranks")
    if set(args.id) - set(names):
        raise ValueError(f"Unknown scene: {', '.join(sorted(set(args.id) - set(names)))}")
    selected = [scene for scene in scenarios if (not args.id or scene["id"] in args.id)
                and (not args.rank or scene["rank"] in args.rank)]
    if not selected:
        raise ValueError("The selected review scenes are empty")
    for scene in selected:
        widths = scene.get("widths", [393])
        if (scene.get("fixture", "standard") not in FIXTURES or not widths
                or any(type(w) is not int or not 320 <= w <= 1920 for w in widths)
                or len(widths) != len(set(widths))):
            raise ValueError(f"Unknown fixture mode or invalid widths for {scene['id']}")
    return {"revision": REVISION, "conditions": list(dict.fromkeys(args.condition or CONDITIONS)),
            "scenarios": selected, "text_scale": args.text_scale}


def _batches(plan, size):
    groups = defaultdict(list)
    for scene in plan["scenarios"]:
        groups[scene.get("fixture", "standard")].append(scene)
    for fixture, scenes in groups.items():
        for index in range(0, len(scenes), size):
            yield f"{fixture}-{index // size + 1:02d}", fixture, {**plan, "scenarios": scenes[index:index + size]}


def _frozen_inputs():
    episode_sources = ("decklab_review.py", "decklab_review_browser.cjs", "decklab_review_scenarios.json",
                       "decklab_review_policy.py", "decklab_review_integrity.py", "decklab_worker.cjs",
                       "core.py", "demo.py", "browser_adapter.py", "replay.py")
    files = [*(ROOT / "percept" / name for name in episode_sources),
             *((ROOT / "contracts").rglob("*.schema.json")), *((ROOT / "contracts" / "personas").glob("*.json"))]
    return {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(files) if path.is_file()}


def _expected(plan):
    return {(scene["id"], profile, width, plan["text_scale"])
            for scene in plan["scenarios"] for profile in plan["conditions"] for width in scene.get("widths", [393])}


def _collect(directory, plan, root):
    from .decklab_review_integrity import validate_trial

    reported = directory / "run.json"
    summary = directory / SUITE / "summary.json"
    run = read_json(reported) if reported.is_file() else {}
    worker = read_json(summary) if summary.is_file() else {}
    screenshots = sum(p.suffix.lower() in IMAGE_SUFFIXES for p in directory.rglob("*"))
    cleanup = run.get("cleanup", {})
    clean = (cleanup.get("complete") is True and cleanup.get("fixture_temporary_data_removed") is True
             and cleanup.get("browsers_closed") is True and worker.get("no_persistent_write_requested") is True
             and not screenshots)
    expected = _expected(plan)
    trials = {}
    catalog = {scene["id"]: scene for scene in plan["scenarios"]}
    for row in worker.get("trials", []):
        key = row["scenario_id"], row["condition"], row["viewport_width"], row["text_scale"]
        if key not in expected or key in trials:
            raise ValueError(f"Unexpected or duplicate result in {directory.name}: {key}")
        trial = dict(row)
        scene = catalog[key[0]]
        trial["start"] = scene.get("start")
        policy = trial.pop("policy_outcome") or {}
        proof = trial.get("proof") or {}
        observation = proof.get("observation") or {}
        trial["policy"] = policy
        trial["policy_outcome"] = ("error" if trial["state"] != "qualified" else
                                   "pass" if proof.get("passed") and policy.get("completed") else
                                   "wrong-effect" if policy.get("completed") and proof.get("mode") == "click" else
                                   "read-only" if policy.get("sightings") else "miss")
        trial["steps"] = [{"target": scene["target"], "goal": scene["task"],
                           "looks": policy.get("metrics", {}).get("looks"),
                           "actions": policy.get("metrics", {}).get("actions"),
                           "verdict": trial["policy_outcome"], "evidence_step": observation.get("step"),
                           "proof": proof.get("passed")}]
        if trial["state"] == "qualified":
            measured = trial.get("rendering") or {}
            if (measured.get("width") != trial["viewport_width"] or measured.get("height") != scene.get("height", 852)
                    or measured.get("root_font_px") != 16 * trial["text_scale"] / 100):
                trial.update(state="unqualified", policy_outcome="error", error="The browser rendering differs from the plan.")
        if trace := trial.get("trace"):
            path = (directory / SUITE / trace).resolve()
            if not path.is_relative_to(directory / SUITE) or not path.is_file():
                raise ValueError(f"Could not find the projected trace for {key}")
            trial["trace"] = path.relative_to(root).as_posix()
            try:
                validate_trial(path, trial, scene)
            except (ValueError, AssertionError, KeyError, StopIteration, TypeError) as failure:
                trial.update(state="unqualified", policy_outcome="error", trace_error=str(failure))
            if not observation and policy.get("sightings"):
                first = policy["sightings"][0]["view_id"]
                projection = read_json(path)["trace"]
                trial["steps"][0]["evidence_step"] = next(
                    (index for index, step in enumerate(projection, 1) if step["view"]["view_id"] == first), None)
        elif trial["state"] == "qualified":
            trial.update(state="unqualified", policy_outcome="error", trace_error="A qualified episode has no projected trace.")
        if not clean or run.get("completed") is not True:
            trial.update(state="unqualified", policy_outcome="error")
        trial["steps"][0]["verdict"] = trial["policy_outcome"]
        trials[key] = trial
    missing = expected - set(trials)
    for name, profile, width, scale in sorted(missing):
        trials[(name, profile, width, scale)] = {
            "rank": catalog[name]["rank"], "scenario_id": name, "title": catalog[name]["task"],
            "condition": profile, "viewport_width": width, "text_scale": scale, "state": "error",
            "policy_outcome": "error", "error": "The browser did not return this planned trial."}
    return {"run": reported.relative_to(root).as_posix() if reported.is_file() else None,
            "worker": summary.relative_to(root).as_posix() if summary.is_file() else None,
            "directory": directory.relative_to(root).as_posix(), "clean": clean, "screenshots": screenshots,
            "complete": run.get("completed") is True and clean and not missing,
            "error": run.get("error"), "trials": [trials[key] for key in sorted(trials)]}


def _run_batch(snapshot, scratch, interpreter, env, args, root, name, fixture, plan):
    folder = root / "discovery" / name
    folder.mkdir(parents=True, exist_ok=True)
    attempts = sorted(folder.glob("attempt-*"))
    if attempts:
        last = _collect(attempts[-1], plan, root)
        if last["complete"] and all(row["state"] == "qualified" for row in last["trials"]):
            return last
    directory = folder / f"attempt-{len(attempts) + 1:02d}"
    specification = scratch / f"{name}.json"
    write_json(specification, plan)
    options = {**env, "PERCEPT_REVIEW_PLAN": str(specification)}
    with (folder / f"{directory.name}.log").open("xb") as log:
        subprocess.run([interpreter, "-c", BRIDGE, str(directory), args.browser or "", fixture, str(args.timeout)],
                       env=options, cwd=snapshot, stdout=log, stderr=subprocess.STDOUT, check=False)
    return _collect(directory, plan, root)


def _evidence_root(output, decklab):
    root = output.absolute()
    if decklab == root or decklab in root.parents:
        raise ValueError("Place evidence outside the DeckLab checkout")
    if any(path.is_symlink() or getattr(path, "is_junction", lambda: False)() for path in (root, *root.parents)):
        raise ValueError("The evidence directory and parents must not be links or junctions")
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def run(args, plan):
    from .decklab_review_inventory import load_inventory

    decklab = args.decklab.resolve()
    root = _evidence_root(args.output, decklab)
    batches = list(_batches(plan, args.scenarios_per_batch))
    frozen = {"plan": plan, "inputs": _frozen_inputs(), "batch_size": args.scenarios_per_batch}
    record = root / "discovery-plan.json"
    if record.exists():
        if not args.resume or read_json(record) != frozen:
            raise ValueError("Use a new output or resume with identical frozen discovery inputs")
    else:
        write_json(record, frozen)
    inventory_path = root / "inventory.json"
    if not inventory_path.exists():
        inventory = load_inventory(decklab, REVISION)
        inventory["source_archive"] = "feature-inventory.md"
        if not (root / "feature-inventory.md").exists():
            content = subprocess.check_output(["git", "-C", str(decklab), "show", f"{REVISION}:{INVENTORY}"], timeout=30)
            (root / "feature-inventory.md").write_bytes(content)
        write_json(inventory_path, inventory)
    print(f"Running {len(_expected(plan))} episodes across {len(batches)} disposable fixture batches.", flush=True)
    outcomes = {}
    with TemporaryDirectory(prefix="percept-decklab-review-") as temporary:
        scratch = Path(temporary)
        snapshot = _archive(decklab, scratch)
        env = _clean_env()
        interpreter = _interpreter(args.fixture_python.resolve(), snapshot, env)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            pending = {pool.submit(_run_batch, snapshot, scratch, interpreter, env, args, root, name, fixture, spec): name
                       for name, fixture, spec in batches}
            for future in as_completed(pending):
                name = pending[future]
                outcomes[name] = future.result()
                states = dict(Counter(row["state"] for row in outcomes[name]["trials"]))
                print(f"{name}: {states}, clean={outcomes[name]['clean']}", flush=True)
    trials = [trial for batch in outcomes.values() for trial in batch["trials"]]
    trials.sort(key=lambda trial: (trial["rank"], trial["scenario_id"], trial["viewport_width"], trial["condition"]))
    stable = _frozen_inputs() == frozen["inputs"]
    if not stable:
        for trial in trials:
            trial.update(state="unqualified", policy_outcome="error", error="Frozen Percept inputs changed during the review.")
    checks = {"inputs_stable": stable, "archive_removed": not scratch.exists(),
              "no_image_artifacts": not any(batch["screenshots"] for batch in outcomes.values())}
    combined = {"revision": REVISION, "trials": trials, "checks": checks,
                "batches": [{"batch": name, **{k: v for k, v in batch.items() if k != "trials"}}
                            for name, batch in sorted(outcomes.items())]}
    target = root / "discovery.json"
    write_json(target, combined, replace=target.exists())
    print(f"Recorded {len(trials)} episodes in {target}", flush=True)
    return int(not all(checks.values()) or any(row["state"] != "qualified" for row in trials))


def report(args):
    from .decklab_review_report import write_review

    root = args.output.resolve()
    inventory = read_json(root / "inventory.json")
    trials = {}
    links = []
    for index, supplied in enumerate([args.primary_discovery, *args.additional_discovery]):
        source = (root / supplied).resolve() if not supplied.is_absolute() else supplied.resolve()
        if not source.is_relative_to(root):
            raise ValueError("Discovery indexes must live under the review directory")
        discovery = read_json(source)
        if discovery["revision"] != inventory["revision"]:
            raise ValueError("Discovery indexes use different revisions")
        scales = "/".join(str(v) for v in sorted({row["text_scale"] for row in discovery["trials"]}))
        links.append((f"{scales}% discovery outcomes", source.relative_to(root).as_posix()))
        if (plan := source.with_name("discovery-plan.json")).is_file():
            links.append((f"{scales}% discovery plan and hashes", plan.relative_to(root).as_posix()))
        for row in discovery["trials"]:
            if trace := row.get("trace"):
                path = (source.parent / trace).resolve()
                if not path.is_relative_to(root) or not path.is_file():
                    raise ValueError("A discovery index points outside the review or to a missing trace")
                row["trace"] = path.relative_to(root).as_posix()
            key = row["scenario_id"], row["condition"], row["viewport_width"], row["text_scale"]
            if key in trials:
                if not index or not args.replace_unqualified:
                    raise ValueError("The report inputs contain duplicate trial conditions")
                original = trials[key]
                if original["state"] == "qualified" or row["state"] != "qualified":
                    continue
                row["prior_unqualified"] = {name: original.get(name) for name in ("state", "trace", "http_errors", "error")}
            trials[key] = row
    qualification = root / "qualification" / "qualified-index.json"
    if not qualification.is_file():
        qualification = qualification.with_name("index.json")
    suites = read_json(qualification) if qualification.is_file() else {}
    findings = read_json(args.findings) if args.findings else []
    print(write_review(root, inventory, {"revision": inventory["revision"], "trials": list(trials.values())},
                       suites, findings=findings, evidence_links=links))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    preview = commands.add_parser("preview", help="List the selected measurements and expected episode count")
    measure = commands.add_parser("run", help="Measure the selected workflows in isolated browser fixtures")
    for command in (preview, measure):
        command.add_argument("--id", action="append", default=[], help="Repeat to select individual scenes")
        command.add_argument("--rank", type=int, choices=range(1, 19), action="append", default=[])
        command.add_argument("--condition", choices=CONDITIONS, action="append")
        command.add_argument("--text-scale", type=int, choices=(100, 125, 200), default=100)
    measure.add_argument("--decklab", type=Path, required=True)
    measure.add_argument("--fixture-python", type=Path, required=True)
    measure.add_argument("--output", type=Path, required=True)
    measure.add_argument("--browser")
    measure.add_argument("--jobs", type=int, default=3, choices=range(1, 9))
    measure.add_argument("--scenarios-per-batch", type=int, default=4, choices=range(1, 11))
    measure.add_argument("--timeout", type=int, default=480, help="DeckLab-owned fixture time limit per batch")
    measure.add_argument("--resume", action="store_true", help="Reuse fully qualified batches with identical frozen inputs")
    assemble = commands.add_parser("report", help="Build the ranked review from the saved run evidence")
    assemble.add_argument("--output", type=Path, required=True)
    assemble.add_argument("--primary-discovery", type=Path, default=Path("discovery.json"))
    assemble.add_argument("--additional-discovery", type=Path, action="append", default=[])
    assemble.add_argument("--replace-unqualified", action="store_true",
                          help="Use qualified supplemental trials for previously unqualified conditions")
    assemble.add_argument("--findings", type=Path)
    child = commands.add_parser("episode", help=argparse.SUPPRESS)
    child.add_argument("task_specification")
    args = parser.parse_args(argv)
    if args.command == "episode":
        episode(json.loads(args.task_specification))
        return 0
    if args.command == "report":
        return report(args)
    plan = _plan(args)
    if args.command == "preview":
        for scene in plan["scenarios"]:
            print(f"{scene['rank']:02d}  {scene['id']}  {scene['task']}  {scene.get('widths', [393])}")
        print(f"{len(_expected(plan))} episodes at {plan['text_scale']}% root font")
        return 0
    return run(args, plan)


if __name__ == "__main__":
    raise SystemExit(main())
