"""Qualify DeckLab's native UI walkthroughs on its pinned disposable fixture."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


REVISION = "da755bb38f82f5a5c64bc62a51fd58971abf0994"
MODULE = Path(__file__).resolve()
ROOT = MODULE.parents[1]
PRELOAD = MODULE.with_suffix(".cjs")
REVIEW_TOOL = Path("decklab/ui_review")
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".bmp", ".tif", ".tiff"}
LIMITATIONS = (
    "These are trusted scripted Chromium checks with synthetic fixture data and selected server adapters.",
    "Page and locator screenshot requests do not capture or save images. Native filenames identify intended capture stages only.",
    "Native zoom still checks actual browser zoom, DOM geometry, actions and saved-state stability. "
    "Its compositor screenshot dimension assertions are skipped.",
    "A native case pass establishes the assertions in that case. It does not establish observation-only discoverability, "
    "pixel appearance, live data, real simulator results, or physical-device acceptance.",
)
NAMED_CHECKS = {
    "deck-evaluation": ("personal_missing_after_add", "home_collection.visit_report", "manual_move",
                        "mana_swaps_from_analysis", "commander_disclosures", "identical_findings", "home_test",
                        "home_test.earlier_duel", "paired_evidence", "deck_records", "proxy_sheet", "history_recovery"),
    "precon-ideas": ("spaces.home.discovery_idea", "spaces.home.commander_idea", "spaces.home.owned",
                     "spaces.home.legacy_tested_list"),
    "draft-recovery": ("recovered", "game_history"),
    "wishlist-checks": ("wishlist.homeSaveRecovered", "wishlist.sameBrowserPrivateIsolation"),
    "buying-list": ("results.0.home", "results.0.queueVisibleAfterAdding", "results.0.recoveredChecklistSave",
                    "results.0.recoveredPartialArrival", "results.0.printingsAfterPartial", "results.0.received"),
    "packing-checklist": ("results.0.storageCapacity", "results.0.savedStorageAuditWithoutChangingCopies",
                          "results.0.reviewedScanFindingsOnPhone", "results.0.correctedBoxAndReleasedCopy",
                          "results.0.confirmedTransfer", "results.0.reviewedBoxOnPhone", "results.0.resumed"),
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    pending.replace(path)


def adapt_native_fixture(path, edits, reason):
    before = path.read_bytes()
    script = before.decode("utf-8").replace("\r\n", "\n")
    for old, new in edits:
        if script.count(old) != 1:
            raise ValueError(f"Pinned native review diagnostic does not match {path.name}: {old.splitlines()[0].strip()}")
        script = script.replace(old, new)
    after = script.replace("\n", "\r\n").encode("utf-8") if b"\r\n" in before else script.encode("utf-8")
    path.write_bytes(after)
    return {"path": (REVIEW_TOOL / path.name).as_posix(), "reason": reason,
            "source_sha256": hashlib.sha256(before).hexdigest(), "diagnostic_sha256": hashlib.sha256(after).hexdigest()}


def diagnostic_adjustments(tool, suites):
    """Use current synthetic entry/response setup and capture focus around the native resize."""
    adjusted = []
    if "shopping-reviews" in suites:
        adjusted.append(adapt_native_fixture(tool / "shopping-reviews.js", [
            ("      if(mode==='reference'){", "      if(mode==='reference'){\n"
             "        await page.locator('.shop-queue-panel > summary').click();"),
            ("        await dialog.locator('[data-order-fulfils=\"1\"]').check();",
             "        await dialog.getByText('Apply this order to the purchase queue',{exact:true}).click();\n"
             "        await dialog.locator('[data-order-fulfils=\"1\"]').check();"),
            ("preview:'synthetic-order',tables:", "preview:'synthetic-order',order:body.record.id,tables:"),
        ], "Open both queue disclosures and return the proposed order ID in the fixture's preview receipt."))
    if "order-queue-undo" in suites:
        adjusted.append(adapt_native_fixture(tool / "order-queue-undo.js", [
            ("      const tables={written:[],needs_attention:false};\n", ""),
            ("restored:next,queue,reason_required:true,tables};", "restored:next,queue,reason_required:true};"),
            ("summary:'Synthetic order and queue restored',tables};", "summary:'Synthetic order and queue restored'};"),
        ], "Remove obsolete tables fields from simulated preview and save replies to match the current exact receipts."))
    if "shopping-queue-cards" in suites:
        before = """      await move.focus(); result.density_identity = [];
      for (const width of [1000, 1440, spec.width < 1000 ? spec.width : 393]) {
        await page.setViewportSize({width, height: 1000}); await page.waitForTimeout(100);
        result.density_identity.push({width, rows: await sameNodes(page, originals, width < 1000)});
        geometry(await metrics(page));
        assert.equal(await page.evaluate(originals => document.activeElement === originals.find(row => row.id === '1').move, originals), true,
          'Density change lost the original focused Move control');
      }"""
        after = """      const densityFocus = () => page.evaluate(saved => {
        const move = saved.find(row => row.id === '1').move;
        const active = document.activeElement;
        const brief = node => ({tag: node.tagName, label: node.getAttribute('aria-label'),
          text: node.matches('body') ? null : node.textContent.trim().slice(0, 100),
          className: node.className, queueRow: node.closest('[data-shop-queue]')?.dataset.shopQueue ?? null});
        return {width: innerWidth, rootFont: getComputedStyle(document.documentElement).fontSize,
          originalMove: brief(move), connected: move.isConnected, visible: move.checkVisibility(),
          sameActive: active === move, active: brief(active)};
      }, originals);
      await move.focus();
      result.initial_focus = await densityFocus();
      result.density_identity = [];
      result.density_focus = [];
      for (const width of [1000, 1440, spec.width < 1000 ? spec.width : 393]) {
        await page.setViewportSize({width, height: 1000}); await page.waitForTimeout(100);
        result.density_identity.push({width, rows: await sameNodes(page, originals, width < 1000)});
        geometry(await metrics(page));
        result.density_focus.push(await densityFocus());
      }"""
        verdict = "      result.status = 'captured';"
        adjusted.append(adapt_native_fixture(tool / "shopping-queue-cards.js", [
            (before, after),
            (verdict, "      assert(result.initial_focus.sameActive, 'Initial Move focus was not established');\n"
             "      assert(result.density_focus.every(row => row.sameActive),\n"
             "        'Density change lost the original focused Move control');\n" + verdict),
            ("    if (result.status !== 'captured') throw new Error('Shopping queue-card review failed: ' + result.error);\n"
             "    review.checkCancelled();\n  }",
             "    review.checkCancelled();\n  }\n"
             "  assert(review.report.results.every(row => row.status === 'captured'), 'Shopping queue-card review failed');"),
        ], "Measure the actual focused element around every native responsive resize and retain all case verdicts."))
    return adjusted


def prepare_snapshot(source, temp):
    archive, snapshot = temp / "source.zip", temp / "source"
    subprocess.run(["git", "-C", str(source), "archive", "--format=zip", "-o", str(archive), REVISION],
                   check=True, timeout=120)
    with ZipFile(archive) as files:
        files.extractall(snapshot)

    tool = snapshot / REVIEW_TOOL
    locked = read_json(tool / "package-lock.json")["packages"]
    for name, entry in locked.items():
        if not name:
            continue
        installed = source / REVIEW_TOOL / name
        if not (installed / "package.json").is_file() or read_json(installed / "package.json")["version"] != entry["version"]:
            raise ValueError(f"Missing or mismatched DeckLab review dependency {name} {entry['version']}")
        shutil.copytree(installed, tool / name)
    shutil.copy2(PRELOAD, tool / PRELOAD.name)

    # The pinned zoom worker is the only native worker that requests a CDP
    # compositor screenshot and asserts against its file header. Skip precisely
    # that function so the rest of the real CDP/DOM zoom checks still execute.
    zoom = tool / "zoom.js"
    script = zoom.read_text(encoding="utf-8")
    original = re.compile(r"async function screenshot\(review,page,name\) \{\n.*?\n\}\n(?=\nasync function metrics)", re.S)
    geometry_only = """async function screenshot(review,page,name) {
  review.report.screenshot_free.compositor_requests_skipped++;
  return {name, skipped: 'Percept screenshot-free qualification'};
}
"""
    script, replacements = original.subn(geometry_only, script)
    if replacements != 1 or "Page.captureScreenshot" in script:
        raise ValueError("Pinned zoom screenshot implementation did not match the reviewed function")
    zoom.write_text(script, encoding="utf-8", newline="\n")
    return snapshot


def case_reports(summary):
    results = summary.get("results")
    if not isinstance(results, list) or not results:
        if not summary:
            return []
        return [{"name": "Scripted workflow assertions", "status": "pass" if summary.get("completed") else "fail",
                 "failure": summary.get("failure")}]

    checks = []
    for position, result in enumerate(results, 1):
        spec = result.get("spec") or {}
        label_fields = (spec.get(k) for k in ("task", "mode", "state", "name", "width", "height", "theme"))
        label = ", ".join(str(value) for value in label_fields if value is not None)
        name = result.get("name") or result.get("id") or label or f"Case {position}"
        failure = result.get("error") or result.get("failure") or next(iter(result.get("page_errors") or ()), None)
        state = result.get("status")
        if failure or state in ("fail", "failed", "error"):
            status = "fail"
        elif state in ("captured", "pass", "passed", "complete", "completed", "verified") or summary.get("completed"):
            status = "pass"
        else:
            status = "unchecked"
        checks.append({"name": name, "status": status, "failure": failure})
    return checks


def named_case_reports(suite, summary, qualified):
    """Link selected asserted subworkflows to the corresponding native evidence."""
    checks = []
    for name in NAMED_CHECKS.get(suite, ()):
        value = summary
        try:
            for key in name.split("."):
                value = value[int(key)] if isinstance(value, list) else value[key]
        except (KeyError, IndexError, TypeError):
            continue
        checks.append({"name": name, "status": "pass" if qualified else "unchecked"})
    return checks


def totals(runs):
    return {"suites": len(runs), "qualified": sum(row["qualified"] for row in runs),
            "checks": dict(Counter(check["status"] for row in runs for check in row["checks"]))}


def consolidate(output, retries=()):
    """Index preferred receipts and keep the earlier attempts addressable."""
    output = Path(output).resolve()
    indexes = [output / "index.json", *(output / path / "index.json" for path in retries)]
    destination = output / "qualified-index.json"
    if destination.exists():
        raise ValueError("Use a qualification directory without a consolidated index")
    initial = read_json(indexes[0])
    attempts = {suite: [] for suite in initial["suite_order"]}
    for path in indexes:
        index = read_json(path)
        if (index["pinned_revision"] != initial["pinned_revision"] or index["complete"] is not True
                or index["smoke"] != initial["smoke"]):
            raise ValueError("Consolidation requires complete indexes with the same fixture revision and smoke setting")
        for raw in index["runs"]:
            row = dict(raw)
            row["strict_console"] = index["strict_console"]
            if adjustment := next((item for item in index.get("diagnostic_adjustments", ())
                                   if item["path"].endswith(f"/{row['suite']}.js")), None):
                row["diagnostic_adjustment"] = adjustment
            summary_path = path.parent / row["summary"] if row.get("summary") else None
            summary = read_json(summary_path) if summary_path else {}
            row["named_checks"] = named_case_reports(row["suite"], summary, row["qualified"])
            guard = summary.get("screenshot_free", {}).get("guard_sha256")
            row["screenshot_guard_sha256"] = guard or index.get("wrapper_sha256", {}).get(PRELOAD.name)
            for key in ("run", "summary"):
                if row.get(key):
                    row[key] = (path.parent / row[key]).relative_to(output).as_posix()
            attempts[row["suite"]].append(row)

    selected = []
    for suite, rows in attempts.items():
        if not rows:
            raise ValueError(f"No result retained for {suite}")
        qualified = [row for row in rows if row["qualified"]]
        preferred = next((row for row in reversed(qualified) if row["strict_console"]),
                         qualified[-1] if qualified else rows[-1])
        selected.append({**preferred, "attempts": rows} if len(rows) > 1 else preferred)
    merged = {**initial, "runs": selected, "totals": totals(selected), "limits": LIMITATIONS,
              "mixed_console_conditions": len({row["strict_console"] for row in selected}) > 1,
              "input_indexes": [path.relative_to(output).as_posix() for path in indexes]}
    write_json(destination, merged)
    return merged


def qualification_worker(config):
    """Run inside the pinned DeckLab snapshot using its fixture interpreter."""
    from decklab.ui_review import runner

    original_spawn = runner._spawn

    def spawn(command, runtime, label):
        if label in runner.SUITES:
            command = [command[0], "--require", str(runner.TOOL / PRELOAD.name), *command[1:]]
        return original_spawn(command, runtime, label)

    runner._spawn = spawn
    settings = runner._requirements(config["browser"])
    output = runner.prepare_output(config["output"])
    suites = config["suites"]
    if not suites:
        inventory = (runner.ROOT / "decklab/design/feature-inventory.md").read_text(encoding="utf-8")
        ranked = inventory.split("### Walk through the 18 workflows", 1)[1].split("\n## ", 1)[0]
        first = ["ui-priorities", *(name for name in re.findall(r"`([a-z-]+)`", ranked) if name in runner.SUITES)]
        suites = list(dict.fromkeys([*first, *runner.SUITES]))
    unknown = set(suites) - set(runner.SUITES)
    if unknown or len(suites) != len(set(suites)):
        raise ValueError(f"Select distinct native suites. Unknown suites: {sorted(unknown)}")

    def run(suite):
        directory = runner.prepare_output(output / suite)
        relative = Path(suite) / suite / "summary.json"
        summary_path = output / relative
        try:
            receipt = runner.run_review(directory, settings["browser"], settings["node"], suite=suite,
                                        smoke=config["smoke"], timeout=config["timeout"],
                                        strict_console=config["strict_console"])
            failure = receipt.get("error")
        except Exception as exc:
            receipt = {}
            failure = f"{type(exc).__name__} before the DeckLab runner could write a receipt"
        summary = read_json(summary_path) if summary_path.is_file() else {}
        cleanup = receipt.get("cleanup", {})
        browser_cleanup = summary.get("cleanup", {})
        screenshot = summary.get("screenshot_free", {})
        images = sorted(file.relative_to(directory).as_posix() for file in directory.rglob("*")
                        if file.is_file() and file.suffix.lower() in IMAGE_TYPES)
        cleaned = (cleanup.get("complete") is True and cleanup.get("fixture_temporary_data_removed") is True
                   and browser_cleanup.get("contexts_closed") is True and browser_cleanup.get("controls_restored") is True)
        complete = receipt.get("completed") is True and summary.get("completed") is True
        screenshot_free = bool(screenshot and not screenshot.get("unexpected_cdp_requests") and not images)
        qualified = complete and cleaned and screenshot_free and summary.get("synthetic") is True
        if not qualified and not failure:
            failure = summary.get("failure") or "Missing or incomplete browser, fixture cleanup or screenshot-free evidence"

        if receipt:
            receipt["source"]["pinned_archive_commit"] = REVISION
            receipt["screenshot_free"] = {**screenshot, "image_artifacts": images, "qualified": screenshot_free}
            receipt["limits"] = [*receipt.get("limits", []), *LIMITATIONS]
            receipt["diagnostic_adjustments"] = [item for item in config["diagnostic_adjustments"]
                                                 if item["path"].endswith(f"/{suite}.js")]
            write_json(directory / "run.json", receipt)
            (directory / "README.md").write_text(
                f"# {suite}\n\nScreenshot-free DeckLab fixture qualification.\n\n"
                f"Qualified: {qualified}. Cleanup complete: {cleaned}.\n\n"
                f"[Fixture receipt](run.json) · [Scripted case data]({suite}/summary.json)\n",
                encoding="utf-8",
            )
        return {
            "suite": suite, "qualified": qualified, "completed": complete, "cleaned_up": cleaned,
            "fixture_temporary_data_removed": cleanup.get("fixture_temporary_data_removed") is True,
            "scope": summary.get("scope"), "checks": case_reports(summary), "failure": failure,
            "named_checks": named_case_reports(suite, summary, qualified),
            "run": f"{suite}/run.json" if receipt else None,
            "summary": relative.as_posix() if summary else None,
            "screenshot_free": screenshot_free,
            "screenshot_attempts_suppressed": screenshot.get("page_requests_suppressed", 0),
            "compositor_assertions_skipped": screenshot.get("compositor_requests_skipped", 0),
            "browser_version": summary.get("browser_version"),
        }

    ordered = dict.fromkeys(suites)
    index = {"schema": 1, "pinned_revision": REVISION, "suite_order": suites, "runs": [],
             "smoke": config["smoke"], "strict_console": config["strict_console"],
             "diagnostic_adjustments": config["diagnostic_adjustments"],
             "limits": LIMITATIONS, "wrapper_sha256": config["wrapper_sha256"], "complete": False}
    index_path = output / "index.json"
    write_json(index_path, index)
    with ThreadPoolExecutor(max_workers=config["jobs"]) as pool:
        work = {pool.submit(run, suite): suite for suite in suites}
        for finished in as_completed(work):
            suite = work[finished]
            try:
                row = finished.result()
            except Exception as exc:
                row = {"suite": suite, "qualified": False, "completed": False, "cleaned_up": False,
                       "checks": [], "failure": f"{type(exc).__name__} indexing qualification evidence"}
            ordered[suite] = row
            index["runs"] = [item for item in ordered.values() if item is not None]
            write_json(index_path, index)
            print(f"{suite}: {'qualified' if row['qualified'] else 'failed'} ({len(row['checks'])} case reports)", flush=True)

    index["complete"] = True
    index["totals"] = totals(index["runs"])
    write_json(index_path, index)
    return int(index["totals"]["qualified"] != len(suites))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", type=Path, required=True)
    parser.add_argument("--fixture-python", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--suite", action="append", default=[], help="Repeat to select native suites (default: all)")
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=600, help="Seconds for each fixture suite")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--relaxed-console", action="store_true", help="Keep uncaught page-error checks; omit strict console checks")
    parser.add_argument("--diagnose-native-drift", action="store_true",
                        help="Refresh stale Shopping or Undo fixture setup and record density focus around resize")
    args = parser.parse_args(argv)
    source, output = args.decklab.resolve(), args.output.absolute()
    if args.jobs < 1 or args.timeout < 1:
        parser.error("Jobs and timeout must be positive")
    diagnostic_suites = {"shopping-reviews", "shopping-queue-cards", "order-queue-undo"}
    if args.diagnose_native_drift and (not args.suite or set(args.suite) - diagnostic_suites):
        parser.error("Select shopping-reviews, shopping-queue-cards or order-queue-undo for fixture diagnosis")
    if output.resolve().is_relative_to(source):
        parser.error("Write evidence outside the DeckLab checkout")
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONUTF8"] = "1"
    env.pop("NODE_OPTIONS", None)
    interpreter = str(args.fixture_python.resolve())
    wrapper = {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in (MODULE, PRELOAD)}
    config = {"output": str(output), "browser": str(args.browser.resolve()) if args.browser else None,
              "suites": args.suite, "smoke": args.smoke, "timeout": args.timeout, "jobs": args.jobs,
              "strict_console": not args.relaxed_console, "wrapper_sha256": wrapper}
    with TemporaryDirectory(prefix="percept-decklab-review-") as temp:
        snapshot = prepare_snapshot(source, Path(temp))
        adjustments = diagnostic_adjustments(snapshot / REVIEW_TOOL, args.suite) if args.diagnose_native_drift else []
        config["diagnostic_adjustments"] = adjustments
        parents = [str(ROOT)]
        if os.name == "nt":
            # DeckLab proves the fixture's PID. Bypass the Windows venv process
            # trampoline while retaining the pinned fixture dependencies.
            probe = "import json, sys, sysconfig; print(json.dumps([sys._base_executable, sysconfig.get_path('purelib')]))"
            interpreter, purelib = json.loads(subprocess.check_output([interpreter, "-c", probe], cwd=snapshot,
                                                                     env=env, text=True, timeout=15))
            parents.append(purelib)
        env["PYTHONPATH"] = os.pathsep.join(parents)
        child = """import json, sys
from percept.decklab_review_qualification import qualification_worker
raise SystemExit(qualification_worker(json.loads(sys.argv[1])))
"""
        return subprocess.run([interpreter, "-c", child, json.dumps(config)], cwd=snapshot, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())
