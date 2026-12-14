"""Measure the first Library Preview click on two DeckLab layouts at two text sizes."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
from io import BytesIO
from itertools import product
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from . import decklab_review as review
from .suite_matrix import _digest, _toolchain


NAMED_REVISION = "05be3fec83a026932b5d3b2881047befd13c743d"
ASSETS = ("decklab/web/library.js", "decklab/web/library.css")
LAYOUTS = ("original", "named")
SCALES = (100, 125)
SEARCHES = ("label", "row")
TITLE = "Synthetic home woodland deck"
TARGETS = ["Preview", f"Preview {TITLE}", f"{TITLE} Preview"]


def plans():
    original = next(scene for scene in review.read_json(review.SCENARIOS) if scene["id"] == "library-preview")
    return {
        f"{layout}-{scale}-{search}": {
            "revision": review.REVISION, "conditions": list(review.CONDITIONS), "text_scale": scale,
            "scenarios": [{**original, "id": f"library-preview-{search}", "target": TARGETS,
                           "library_preview": {"layout": layout, "policy": search, "title": TITLE}}],
        } for layout, scale, search in product(LAYOUTS, SCALES, SEARCHES)
    }


def _prepare(decklab, scratch):
    original = review._archive(decklab, scratch)
    helper = review.ROOT / "percept" / "library_preview.cjs"
    shutil.copy2(helper, original / "decklab/ui_review" / helper.name)
    named = scratch / "named"
    shutil.copytree(original, named)
    archive = subprocess.check_output(["git", "-C", str(decklab), "archive", "--format=zip",
                                       NAMED_REVISION, *ASSETS], timeout=60)
    with ZipFile(BytesIO(archive)) as source:
        for name in ASSETS:
            (named / name).write_bytes(source.read(name))
    snapshots = {"original": original, "named": named}
    hashes = {layout: {name: sha256((snapshot / name).read_bytes()).hexdigest() for name in ASSETS}
              for layout, snapshot in snapshots.items()}
    if any(hashes["original"][name] == hashes["named"][name] for name in ASSETS):
        raise ValueError("Both named Library source files must differ from the original fixture")
    return snapshots, hashes


def _inputs():
    # Normalize Git's checkout line endings. Browser fixture byte hashes are recorded separately.
    paths = set(review._frozen_inputs()) | {
        "percept/suite_matrix.py", "percept/library_preview.py", "percept/library_preview.cjs",
        "percept/library_preview_policy.py", "percept/library_preview_evidence.py", "percept/library_preview_report.py",
        "percept/benchmark_report.py", "percept/undo_placement_brief.py", "percept/suite_viewer.html",
    }
    return {name: sha256((review.ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for name in sorted(paths)}


def _manifest(assets, toolchain):
    return dict(version=1, base_revision=review.REVISION, named_library_revision=NAMED_REVISION,
                assets=assets, plans=plans(), toolchain=toolchain, inputs=_inputs())


def _receipt(root, frozen):
    """Bind exactly these measured traces and owned fixture reports to the frozen source pair."""
    evidence = {}
    common_source = None
    for name, plan in frozen["plans"].items():
        directory = root / "discovery" / name / "attempt-01"
        envelope = directory / "run.json"
        summary = directory / review.SUITE / "summary.json"
        run, worker = review.read_json(envelope), review.read_json(summary)
        if (run["headless"] is not True or run["desktop_input"] is not False or run["completed"] is not True
                or run["source_changed_during_run"] is not False or run["results"][review.SUITE] != worker
                or worker["synthetic"] is not True or worker["headless"] is not True or worker["no_native_input"] is not True
                or not all(run["cleanup"][k] is True for k in ("complete", "runtime_removed", "browsers_closed",
                                                              "fixture_temporary_data_removed"))):
            raise ValueError(f"{name}: the fixture envelope, source stability, or cleanup did not qualify")
        layout = plan["scenarios"][0]["library_preview"]["layout"]
        contents = run["source"]["files"]
        if {asset: contents[asset] for asset in ASSETS} != frozen["assets"][layout]:
            raise ValueError(f"{name}: the fixture did not run the declared Library sources")
        rest = {path: digest for path, digest in contents.items() if path not in ASSETS}
        if common_source is None:
            common_source = rest
        if rest != common_source:
            raise ValueError(f"{name}: fixture source changed beyond the two Library files")
        for path in [envelope, summary, *((summary.parent / "traces").glob("*.json"))]:
            evidence[path.relative_to(root).as_posix()] = sha256(path.read_bytes()).hexdigest()
    return dict(frozen_sha256=_digest(frozen), raw_sha256=evidence, archive_removed=True)


def _write_brief(output, root, frozen):
    from .library_preview_evidence import verified_rows
    from .library_preview_report import write_report

    rows = verified_rows(root, frozen["plans"])
    return write_report(output, rows, root)


def run(args):
    checkout = args.decklab.resolve()
    if args.output.exists() or args.jobs < 1:
        raise ValueError("Choose a fresh study directory and a positive job count")
    root = review._evidence_root(args.output, checkout)
    env = review._clean_env()
    with TemporaryDirectory(prefix="percept-library-preview-") as tmp:
        scratch = Path(tmp)
        snapshots, assets = _prepare(checkout, scratch)
        fixture_python = args.fixture_python.resolve()
        frozen = _manifest(assets, _toolchain(fixture_python))
        review.write_json(root / "frozen-inputs.json", frozen)
        interpreter = review._interpreter(fixture_python, snapshots["original"], env)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            pending = {}
            for name, plan in frozen["plans"].items():
                scene = plan["scenarios"][0]
                snapshot = snapshots[scene["library_preview"]["layout"]]
                future = pool.submit(review._run_batch, snapshot, scratch, interpreter, env, args, root,
                                     name, scene.get("fixture", "standard"), plan)
                pending[future] = name
            for future in as_completed(pending):
                name = pending[future]
                batch = future.result()
                print(f"{name}: {len(batch['trials'])} episodes, cleaned={batch['clean']}", flush=True)
                if not batch["complete"] or any(row["state"] != "qualified" for row in batch["trials"]):
                    raise ValueError(f"{name}: an episode failed qualification; see {root / 'discovery' / name}")
    if scratch.exists() or frozen != _manifest(assets, _toolchain(fixture_python)):
        raise ValueError("The source archive or frozen study inputs did not pass final verification")
    receipt = _receipt(root, frozen)
    result = _write_brief(root / "brief", root, frozen)
    review.write_json(root / "measurement.json", receipt)
    return result


def replay(study, output):
    root = Path(study).resolve()
    frozen = review.read_json(root / "frozen-inputs.json")
    if frozen != _manifest(frozen["assets"], frozen["toolchain"]):
        raise ValueError("The current study inputs differ from the frozen Library comparison")
    if review.read_json(root / "measurement.json") != _receipt(root, frozen):
        raise ValueError("The completed measurement differs from its raw fixture evidence")
    return _write_brief(Path(output), root, frozen)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    measure = sub.add_parser("run", help="measure 24 policy episodes in eight disposable fixture batches")
    measure.add_argument("--decklab", type=Path, required=True)
    measure.add_argument("--fixture-python", type=Path, required=True)
    measure.add_argument("--output", type=Path, required=True)
    measure.add_argument("--jobs", type=int, default=4, choices=range(1, 9))
    measure.add_argument("--browser")
    measure.add_argument("--timeout", type=int, default=480)
    export = sub.add_parser("replay", help="verify a saved study and rebuild its brief offline")
    export.add_argument("study", type=Path)
    export.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.action == "run":
        run(args)
    else:
        replay(args.study, args.output)
    print(f"Library Preview comparison saved in {args.output}", flush=True)


if __name__ == "__main__":
    main()
