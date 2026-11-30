"""Compare where a scrollable list resumes after closing an item."""
import argparse
import hashlib
from pathlib import Path

from .benchmark import save
from .benchmark_io import SceneWorker, playwright_dependency
from .benchmark_report import write_report
from .browser_adapter import BrowserAdapter
from .core import Box, ROOT
from .decklab import PIN
from .demo import BASELINE, ScanPolicy, run
from .navigation_benchmark import passive_reading_check
from .replay import _valid_steps


FIRST, SECOND = "Harbour", "Lighthouse"
TASK = f"Open {FIRST}, close its detail view, then open {SECOND}."
LAYOUTS = ("previous", "top")
SIZES = ("long", "fits")
PROFILES = ("reference", "full")
PRIORITY = "Preserve both named selections, then minimize paid looks after Close through selection."


class ListSearch(ScanPolicy):
    """Read visible buttons, then wheel down from an observed row to search further."""
    def __init__(self):
        super().__init__((FIRST, "Close", SECOND), "", "")
        self.at_end = False

    def search(self, view, goal):
        if (self.at_end or view["budgets"]["actions_remaining"] <= 1
                or view["budgets"]["looks_remaining"] <= 0):
            return self._action(view, "stop", report_status="confused",
                                summary="Search ended before the next named control was found.",
                                evidence=[], answer_items=[])
        rows = [r for r in view["observed_regions"] if r["pointer_permission"] == "click_and_hover"]
        boxes = [r["bounds_css_px"] for r in rows if r["reading_availability"] != "readable_now"]
        boxes += [r["bounds_css_px"] for r in view["peripheral_cues"] if r["kind"] == "block"]
        for bounds in boxes:
            point = tuple(round(n / 4) * 4 for n in Box(**bounds).centre())
            if point not in self.visited:
                self.visited.add(point)
                return self._action(view, "look", point_css_px=dict(zip(("x", "y"), point)), dwell_ms=250)
        if goal != "Close" and rows:
            centre_row = rows[len(rows) // 2]
            x, y = Box(**centre_row["bounds_css_px"]).centre()
            return self._action(view, "scroll", at_css_px=dict(x=x, y=y),
                                delta_x_css_px=0, delta_y_css_px=round(view["viewport_css_px"]["height"] / 5))
        return super().search(view, goal)

    def accept(self, action, receipt):
        super().accept(action, receipt)
        if action["type"] == "scroll":
            if receipt["status"] == "applied":
                self.visited.clear()
            else:
                self.at_end = True


class ListBrowser(BrowserAdapter):
    def __init__(self, worker, layout, size):
        self.worker = worker
        opened = worker.request("start", layout=layout, size=size)
        self.records = [opened]
        self.scene = opened["scene"]
        self.viewport = Box(0, 0, self.scene["width"], self.scene["height"])
        self.revision = 0

    @staticmethod
    def matches_target(chunk):
        return chunk == SECOND

    def input(self, operation, **fields):
        reply = self.worker.request(operation, **fields)
        self.records.append(dict(operation=operation, requested=fields, **reply))
        if self.scene != reply["scene"]:
            self.revision += 1
            self.scene = reply["scene"]
        return reply

    def click(self, x, y):
        before = self.records[-1]["state"]
        after = self.input("click", x=x, y=y)["state"]
        return before["detail"] != after["detail"]

    def scroll(self, x, y, dx, dy):
        before = self.records[-1]["state"]["scroll_top"]
        return self.input("wheel", x=x, y=y, dy=dy)["state"]["scroll_top"] != before

    def evaluate(self, report, proof=None):
        state = self.records[-1]["state"]
        return dict(verified_success=state["open_history"] == [FIRST, SECOND]
                    and state["close_count"] == 1 and state["detail"] == SECOND,
                    claimed_complete=bool(report and report["report_status"] == "complete"))


def _delivered(record):
    fields = record["requested"]
    return record["dispatched"] and any(
        event["trusted"] and event["type"] == record["operation"]
        and abs(event["x"] - fields["x"]) < 1 and abs(event["y"] - fields["y"]) < 1
        and (record["operation"] != "wheel" or event["dy"] == fields["dy"])
        for event in record["events"])


def _start_valid(state, size):
    order = state["order"]
    return (state["detail"] is None and state["close_count"] == 0 and state["open_history"] == []
            and len(order) == len(set(order)) and FIRST in state["visible"] and SECOND in state["visible"]
            and (0 < state["scroll_top"] < state["scroll_max"] if size == "long"
                 else state["scroll_top"] == state["scroll_max"] == 0 and state["visible"] == order))


def _return_valid(opened_from, closed, layout):
    expected = opened_from["scroll_top"] if layout == "previous" else 0
    if (closed["scroll_top"] != expected or closed["detail"] is not None or closed["close_count"] != 1
            or closed["open_history"] != [FIRST] or closed["order"] != opened_from["order"]
            or closed["scroller_box"] != opened_from["scroller_box"]):
        return False
    delta = opened_from["scroll_top"] - expected
    return all(closed["row_boxes"][name] == dict(box, y=box["y"] + delta)
               for name, box in opened_from["row_boxes"].items())


def _probe_capture(record):
    state, scene = record["state"], record["scene"]
    if state["detail"] is None:
        controls = state["visible"]
        labels = controls
    else:
        controls, labels = ["Close"], [state["detail"], "Close"]
    captured = [" ".join(word["text"] for word in row["words"]) for row in scene["text"]]
    return captured == labels and [c["label"] for c in scene["controls"] if not c["disabled"]] == controls


def _probe(worker, layout, size):
    adapter = ListBrowser(worker, layout, size)
    start = adapter.records[0]["state"]
    try:
        adapter.click(*Box(**start["row_boxes"][FIRST]).centre())
        detail = adapter.records[-1]["state"]
        if detail["close_box"]:
            adapter.click(*Box(**detail["close_box"]).centre())
    finally:
        disposed = worker.request("finish")["closed"]
    closed = adapter.records[-1]["state"]
    qualified = (_start_valid(start, size) and detail["detail"] == FIRST and detail["open_history"] == [FIRST]
                 and all(_delivered(record) for record in adapter.records[1:])
                 and all(_probe_capture(record) for record in adapter.records)
                 and _return_valid(start, closed, layout) and disposed)
    return dict(records=adapter.records, qualified=qualified, disposed=disposed)


def _button_label(step, ref):
    return next((r["observed_text_chunks"] for r in step["view"]["observed_regions"]
                 if r["ref"] == ref and r["pointer_permission"] == "click_and_hover"), None)


def _reading(step, label):
    return any(label in (r["observed_text_chunks"] or ()) for r in step["view"]["observed_regions"]
               if r["pointer_permission"] == "click_and_hover")


def _paid_after_close(steps, close, target):
    if not (close and target):
        return None
    # A projected reading is visible before the cited action; the preceding look paid for it.
    return sum(step["action"]["type"] == "look" and step["receipt"]["status"] == "applied"
               for step in steps[close:target - 1])


def _measure(steps, records, verdict, profile, layout):
    if not steps or not _valid_steps(steps):
        raise ValueError("Invalid projected list-return trace")
    inputs = [(i, step) for i, step in enumerate(steps, 1) if step["action"]["type"] in ("pointer", "scroll")]
    if len(inputs) != len(records) - 1:
        raise ValueError("Browser input history differs from the projected trace")
    evidence = True
    first = close = second = None
    before_open = after_return = None
    for (number, step), previous, row in zip(inputs, records, records[1:]):
        action = step["action"]
        wheel = action["type"] == "scroll"
        point = action["at_css_px" if wheel else "point_css_px"]
        evidence &= (row["operation"] == ("wheel" if wheel else "click") and _delivered(row)
                     and all(point[k] == row["requested"][k] for k in ("x", "y")))
        before, after = previous["state"], row["state"]
        if wheel:
            evidence &= (action["delta_y_css_px"] == row["requested"]["dy"]
                         and (step["receipt"]["status"] == "applied") == (before["scroll_top"] != after["scroll_top"]))
            continue
        labels = _button_label(step, action.get("perceived_ref"))
        target = next((e["target"] for e in row["events"] if e["type"] == "click" and e["trusted"]), None)
        evidence &= (labels == [target] and step["receipt"]["status"] == "applied")
        if target == FIRST and after["detail"] == FIRST and after["open_history"] == [FIRST]:
            first, before_open = number, before
        elif target == "Close" and before_open and before["detail"] == FIRST and _return_valid(before_open, after, layout):
            close, after_return = number, after
        elif target == SECOND and close and after["detail"] == SECOND and after["open_history"] == [FIRST, SECOND]:
            second = number
    reading = next((n for n in range(close + 1, len(steps) + 1)
                    if _reading(steps[n - 1], SECOND)), None) if close else None

    proof = bool(first and close and second and reading and reading <= second)
    checked = (evidence and proof == verdict["verified_success"] and steps[-1]["action"]["type"] == "stop"
               and (profile == "full" or passive_reading_check(steps)))
    return dict(independent_success=verdict["verified_success"], policy_checks_passed=checked,
                claimed_complete=verdict["claimed_complete"], opened=records[-1]["state"]["open_history"],
                first_open=first, close=close, second_read=reading, second_open=second,
                offset_before_open=before_open["scroll_top"] if before_open else None,
                offset_after_close=after_return["scroll_top"] if after_return else None,
                looks_to_read_after_close=_paid_after_close(steps, close, reading),
                looks_to_select_after_close=_paid_after_close(steps, close, second),
                wheels_after_close=sum(n > close and step["action"]["type"] == "scroll"
                                       for n, step in inputs) if close else None)


def _choice(rows):
    passed = [layout for layout, row in rows.items() if row["independent_success"]]
    if len(passed) == 1:
        return passed[0]
    if not passed:
        return "unmet"
    previous, top = (rows[layout]["looks_to_select_after_close"] for layout in LAYOUTS)
    if previous == top:
        return "tie"
    return "previous" if previous < top else "top"


def _input_hashes():
    paths = [ROOT / "percept" / name for name in (
        "list_return.py", "list_return_scene.cjs", "core.py", "demo.py", "browser_adapter.py",
        "benchmark.py", "benchmark_worker.cjs", "decklab_worker.cjs", "benchmark_io.py", "navigation_benchmark.py",
        "replay.py", "benchmark_report.py", "benchmark_viewer.html")]
    paths += [ROOT / "contracts" / "personas" / (BASELINE + ".json"), *sorted((ROOT / "contracts").glob("*.schema.json"))]
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def compare(decklab, output, browser=None):
    if decklab.resolve() in (output.resolve(), *output.resolve().parents):
        raise ValueError("Choose a fresh evidence directory outside the DeckLab checkout")
    module, version = playwright_dependency(decklab)
    component = output / "list-return"
    output.mkdir(parents=True, exist_ok=False)
    component.mkdir()
    frozen = _input_hashes()
    save(output / "frozen-inputs.json", dict(task=TASK, priority=PRIORITY, profile=BASELINE, profiles=PROFILES,
         layouts=LAYOUTS, sizes=SIZES, seed=0, decklab_pin=PIN, playwright_core=version, sha256=frozen))
    trials, traces, probes, private = {}, {}, {}, {}
    with SceneWorker("list_return_scene.cjs", module, browser) as worker:
        for size in SIZES:
            for layout in LAYOUTS:
                probes[f"{size}-{layout}"] = _probe(worker, layout, size)
                for profile in PROFILES:
                    name = f"{size}-{profile}-{layout}"
                    adapter = ListBrowser(worker, layout, size)
                    try:
                        result = run(adapter, BASELINE, full_view=profile == "full", policy=ListSearch())
                    finally:
                        disposed = worker.request("finish")["closed"]
                    private[name] = dict(records=adapter.records, disposed=disposed)
                    traces[name] = result["trace"]
                    trials[name] = _measure(result["trace"], adapter.records, result["evaluation"], profile, layout)

    decisions, findings = {}, []
    matched = {}
    for size in SIZES:
        base = probes[f"{size}-previous"]["records"][0]
        starts = [probes[f"{size}-{layout}"]["records"][0] for layout in LAYOUTS]
        starts += [case["records"][0] for name, case in private.items() if name.startswith(size + "-")]
        matched[size] = all(item["scene"] == base["scene"] and item["state"] == base["state"]
                            and item["browser_version"] == base["browser_version"] for item in starts)
    qualified = (all(matched.values()) and all(p["qualified"] for p in probes.values())
                 and all(p["disposed"] for p in private.values()) and _input_hashes() == frozen)
    aligned = all(traces[f"fits-{profile}-previous"] == traces[f"fits-{profile}-top"] for profile in PROFILES)
    checks = all(row["policy_checks_passed"] for row in trials.values()) and aligned
    for size in SIZES:
        for profile in PROFILES:
            pair = {layout: trials[f"{size}-{profile}-{layout}"] for layout in LAYOUTS}
            decision = _choice(pair) if qualified and checks else "inconclusive"
            costs = [pair[layout]["looks_to_read_after_close"] for layout in LAYOUTS]
            decisions[f"{size}-{profile}"] = dict(choice=decision, priority=PRIORITY,
                top_minus_previous_looks_to_read=costs[1] - costs[0] if None not in costs else None)
            for layout, row in pair.items():
                name = f"{size}-{profile}-{layout}"
                if row["close"]:
                    findings.append(dict(condition=name, outcome="Closed first detail",
                        explanation=f"List offset before opening {FIRST} was {row['offset_before_open']} CSS px. "
                                    f"It returned at {row['offset_after_close']} CSS px.", trace=[name], step=row["close"]))
                if row["second_read"]:
                    findings.append(dict(condition=name, outcome=f"Read {SECOND} after closing {FIRST}",
                        explanation=f"First reading after {row['looks_to_read_after_close']} paid looks following Close.",
                        trace=[name], step=row["second_read"]))
                outcome = "Both named items opened" if row["independent_success"] else "Selection path incomplete"
                findings.append(dict(condition=name, outcome=outcome, trace=[name],
                    explanation=f"Browser opened {', '.join(row['opened']) or 'no item'}. "
                                f"Choice under the declared priority is {decision}.",
                    step=row["second_open"] or len(traces[name])))
    browser_version = probes["long-previous"]["records"][0]["browser_version"]
    report = dict(scene_qualification=qualified, policy_checks_passed=checks, browser_version=browser_version,
                  task=TASK, priority=PRIORITY, matched_starts=matched, fits_traces_identical=aligned,
                  probe_checks={name: p["qualified"] for name, p in probes.items()},
                  trials=trials, decisions=decisions, findings=findings)
    save(component / "projected-traces.json", traces)
    save(component / "private-witness.json", dict(probes=probes, trials=private))
    save(component / "summary.json", report)
    write_report(output, {"list-return": report})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", type=Path, required=True, help="checkout with pinned playwright-core")
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = compare(args.decklab, args.output, args.browser)
    print(f"Fixture qualified: {report['scene_qualification']}. Policy checks passed: {report['policy_checks_passed']}.")
    for name, decision in report["decisions"].items():
        print(f"{name}: {decision['choice']}")
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
