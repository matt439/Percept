"""Run receipt, independent evaluation and fixture disposal checks against a local adapter."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import sys
from urllib.parse import urlsplit

from .core import Box, ROOT, validator


def check_trace(result):
    steps = result["trace"]
    if len(steps) != 5:
        raise ValueError("Expected a look, an old-view click, an old-ref click, a wheel and a stop")
    for i, step in enumerate(steps):
        view, action, receipt = (step[key] for key in ("view", "action", "receipt"))
        if not all(validator(schema).is_valid(value) for schema, value in (
                ("view", view), ("action", action), ("action-result", receipt))):
            raise ValueError(f"Invalid projection, action or receipt at step {i + 1}")
        next_id = steps[i + 1]["view"]["view_id"] if i + 1 < len(steps) else None
        if (action["action_id"] != receipt["action_id"] or action["view_id"] != receipt["view_id"]
                or receipt["new_view_id"] != next_id):
            raise ValueError(f"Receipt linkage failed at step {i + 1}")
    first, stale, rejected, wheel, stop = steps
    old = stale["action"]
    retry = rejected["action"]
    click_point = old["point_css_px"]
    admitted = any(region["ref"] == old["perceived_ref"] and region["pointer_permission"] == "click_and_hover"
                   and Box(**region["bounds_css_px"]).contains(**click_point)
                   for region in first["view"]["observed_regions"])
    dispatch = result["conformance_dispatch"]
    no_click = all(item["operation"] != "click" for item in dispatch)
    scroll = wheel["action"]
    expected_input = dict(operation="scroll", **scroll["at_css_px"],
                          dx=scroll["delta_x_css_px"], dy=scroll["delta_y_css_px"], moved=False)
    metrics = result["metrics"]
    return dict(
        stale_view=(first["action"]["type"] == "look" and first["receipt"]["status"] == "applied"
                    and old["type"] == "pointer" and old["operation"] == "click" and admitted and no_click
                    and first["view"]["view_id"] == old["view_id"] != stale["view"]["view_id"]
                    and stale["receipt"]["status"] == "stale"),
        rejected_ref=(retry["type"] == "pointer" and retry["operation"] == "click" and no_click
                      and retry["view_id"] == rejected["view"]["view_id"] and retry["point_css_px"] == click_point
                      and retry["perceived_ref"] == old["perceived_ref"]
                      and all(region["ref"] != retry["perceived_ref"] for region in rejected["view"]["observed_regions"])
                      and rejected["receipt"]["status"] == "rejected"),
        no_effect_input=(scroll["type"] == "scroll" and scroll["view_id"] == wheel["view"]["view_id"]
                         and wheel["receipt"]["status"] == "no_effect" and dispatch == [expected_input]
                         and metrics["scroll_attempts"] == 1 and metrics["scrolls_applied"] == 0),
        false_completion=(stop["action"]["type"] == "stop" and stop["action"]["report_status"] == "complete"
                          and stop["receipt"]["status"] == "applied" and result["evaluation"]["verified_success"] is False),
    )


def accepting_connections(address):
    split = urlsplit(address)
    if split.hostname != "127.0.0.1" or split.port is None:
        raise ValueError("Expected the owned test server's loopback endpoint")
    try:
        with socket.create_connection((split.hostname, split.port), timeout=4):
            return True
    except ConnectionRefusedError:
        return False


def interrupt_auradream(arguments):
    import psutil
    from .auradream import argument_parser, run_episode

    args = argument_parser().parse_args(arguments)
    resources, processes = {}, {}
    before = {}

    def resource_state():
        # psutil retains the original process identity even when the OS reuses its PID.
        return {**{role: process.is_running() for role, process in processes.items()},
                "listener": accepting_connections(resources["base_url"]),
                "temporary_data": Path(resources["scratch"]).is_dir()}

    def interrupt(ready):
        resources.update(ready)
        for role in ("browser", "worker", "server"):
            processes[role] = psutil.Process(ready[f"{role}_pid"])
        before.update(resource_state())
        raise KeyboardInterrupt

    code = run_episode(args, on_ready=interrupt)
    if not resources:
        raise ValueError("Interruption checkpoint was never reached with a live fixture")
    after = resource_state()
    envelope = json.loads((Path(args.output) / "run.json").read_bytes())
    cleanup = envelope["cleanup"]
    disposed = (code == 130 and bool(before) and all(before.values()) and not any(after.values())
                and envelope["completed"] is False and envelope["interrupted"] is True
                and all(cleanup[key] is True for key in ("complete", "browsers_closed", "fixture_temporary_data_removed")))
    return dict(passed=disposed, before=before, after=after, returncode=code, envelope="interrupted/run.json")


def run_checks(args):
    source, output = args.source.resolve(), args.output.absolute()
    if (source in (output.resolve(), *output.resolve().parents) or any(
            path.is_symlink() or getattr(path, "is_junction", lambda: False)() for path in (output, *output.parents))):
        raise ValueError("Choose a fresh evidence directory outside the application checkout without directory links")
    output.mkdir(parents=True, exist_ok=False)
    task = "csv-guidance" if args.app == "decklab" else "gallery-restore"
    opts = [f"--{args.app}", str(source), "--fixture-python", str(args.fixture_python), "--task", task,
            "--policy", "full", "--layout", "native", "--conformance"]
    if args.playwright:
        opts += ["--playwright", str(args.playwright)]
    if args.browser:
        opts += ["--browser", str(args.browser)]
    episode = output / "episode"
    cmd = [sys.executable, "-m", f"percept.{args.app}", *opts, "--output", str(episode)]
    code = subprocess.run(cmd, cwd=ROOT, check=False).returncode
    envelope = json.loads((episode / "run.json").read_bytes())
    subdir = episode / "percept-qualification"
    summary = json.loads((subdir / "summary.json").read_bytes())
    trace_path = subdir / "policy-trace.json"
    trace = json.loads(trace_path.read_bytes())
    cleanup = envelope["cleanup"]
    checks = check_trace(trace)
    if args.app == "auradream":
        from .auradream import PIN
    else:
        from .decklab import PIN
    qualified = (code == 0 and envelope["completed"] is True and envelope["interrupted"] is False
                 and envelope["source"]["pinned_archive_commit"] == PIN
                 and envelope["source_changed_during_run"] is False
                 and summary["completed"] is True and summary["task"] == task and summary["layout"] == "native"
                 and summary["treatment"]["qualified"] is True and summary["rendering"]["qualified"] is True
                 and all(cleanup[key] is True for key in ("complete", "browsers_closed", "fixture_temporary_data_removed"))
                 and all(summary["cleanup"][key] is True for key in ("browser_closed", "contexts_closed", "controls_restored"))
                 and summary["policy"]["evaluation"] == trace["evaluation"])
    report = dict(kind="percept-adapter-conformance", version=1, application=args.app, task=task,
                  revision=envelope["source"]["pinned_archive_commit"], fixture_qualified=qualified,
                  checks=checks, trace=trace_path.relative_to(output).as_posix(), envelope="episode/run.json")
    if args.app == "auradream":
        report["interruption"] = interrupt_auradream([*opts, "--output", str(output / "interrupted")])
        checks["interruption_cleanup"] = report["interruption"]["passed"]
    report["passed"] = qualified and all(checks.values())
    (output / "conformance.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", choices=("auradream", "decklab"), required=True)
    parser.add_argument("--source", required=True, type=Path, help="local application checkout containing the pinned commit")
    parser.add_argument("--output", required=True, type=Path, help="new evidence directory")
    parser.add_argument("--fixture-python", default=sys.executable)
    parser.add_argument("--playwright", type=Path, help="AuraDream's installed playwright-core directory")
    parser.add_argument("--browser", help="installed Chrome/Chromium executable")
    args = parser.parse_args(argv)
    if args.playwright and args.app != "auradream":
        parser.error("--playwright applies to the AuraDream adapter")
    try:
        report = run_checks(args)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Conformance check failed: {error}\n")
    print(f"Conformance {'passed' if report['passed'] else 'failed'}. Open {args.output / 'conformance.json'}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
