"""Export paired Undo traces and open them in a portable offline viewer."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlencode

from .core import validator
from .decklab import SCAN_STRATEGIES, SUITE
from .demo import BASELINE, NARROW
from .matrix import CANDIDATES, PROFILES, RENDERINGS
from .undo_evidence import load_matrix


VERSION = 1
BUNDLE_KIND = "percept-replay"
FINDINGS_KIND = "percept-replay-findings"
HEX_ID = re.compile(r"[a-f0-9]{64}")
MILESTONES = ("apply", "first_read", "restore", "end")
VERDICTS = ("applied", "restored", "success")


def _read(path):
    return json.loads(Path(path).read_bytes())


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value):
    return sha256(_encode(value).encode("ascii")).hexdigest()


def _object(value, fields):
    return isinstance(value, dict) and set(value) == set(fields)


def _identifier(value, pattern=HEX_ID):
    return isinstance(value, str) and bool(pattern.fullmatch(value))


def _public_condition(matrix, layout, profile, trace):
    candidate = matrix.get("candidate", "raised-undo")
    condition = dict(
        engine=matrix.get("policy_engine", "deterministic"),
        strategy=matrix.get("scan_strategy"),
        rendering=matrix.get("rendering", "default"),
        candidate=candidate,
        translation_y=matrix.get("expected_undo_displacement_y", -300) if candidate == "raised-undo" else None,
        layout=layout,
        profile=profile,
        persona=trace.get("profile"),
        seed=trace.get("seed"),
        full_view=trace.get("full_view"),
    )
    if not _valid_condition(condition):
        raise ValueError("Invalid replay run condition")
    return condition


def _valid_condition(condition):
    return (
        _object(condition, ("engine", "strategy", "rendering", "candidate", "translation_y", "layout", "profile",
                            "persona", "seed", "full_view"))
        and condition["engine"] in ("deterministic", "llm")
        and condition["strategy"] in SCAN_STRATEGIES
        and condition["rendering"] in RENDERINGS
        and condition["candidate"] in CANDIDATES
        and (condition["translation_y"] in (-300, 0) if condition["candidate"] == "raised-undo"
             else condition["translation_y"] is None)
        and condition["layout"] in ("native", condition["candidate"])
        and condition["profile"] in PROFILES
        and condition["persona"] == (NARROW if condition["profile"] == "narrow" else BASELINE)
        and condition["full_view"] is (condition["profile"] == "full")
        and type(condition["seed"]) is int
    )


def _public_steps(trace):
    steps = trace["trace"]
    if not isinstance(steps, list):
        raise ValueError("Expected projected steps")
    public = []
    for step in steps:
        if not isinstance(step, dict) or not {"view", "action", "receipt"} <= step.keys():
            raise ValueError("Missing a recorded view, action or receipt")
        action = step["action"]
        if not validator("action").is_valid(action):
            # A rejected proposal can contain arbitrary model output.
            action = None
        public.append(dict(view=step["view"], action=action, receipt=step["receipt"]))
    return public


def _valid_steps(steps):
    if not isinstance(steps, list):
        return False
    next_view = None
    for index, step in enumerate(steps):
        if not _object(step, ("view", "action", "receipt")):
            return False
        view, action, receipt = step["view"], step["action"], step["receipt"]
        if (not validator("view").is_valid(view)
                or not validator("action-result").is_valid(receipt)
                or (index and view["view_id"] != next_view)):
            return False
        if action is None:
            if (receipt["status"] != "rejected" or receipt["feedback_code"] != "invalid_action"
                    or receipt["view_id"] != view["view_id"]):
                return False
        elif (not validator("action").is_valid(action) or action["action_id"] != receipt["action_id"]
              or action["view_id"] != receipt["view_id"]
              or (receipt["status"] != "stale" and action["view_id"] != view["view_id"])):
            return False
        next_view = receipt["new_view_id"]
    return True


def _identity(condition, steps):
    return _digest(dict(condition=condition, steps=steps))


def _read_episode(matrix_path, matrix, layout, profile):
    if not isinstance(matrix, dict) or layout not in ("native", *CANDIDATES) or profile not in PROFILES:
        raise ValueError("Invalid replay episode location")
    trace = _read(matrix_path.parent / f"{layout}-{profile}" / SUITE / "policy-trace.json")
    if not isinstance(trace, dict) or "trace" not in trace:
        raise ValueError("Expected a saved policy trace")
    condition = _public_condition(matrix, layout, profile, trace)
    steps = _public_steps(trace)
    if not _valid_steps(steps):
        raise ValueError("Invalid or discontinuous projected trace")
    return condition, steps


def replay_run_id(matrix_path, layout, profile):
    """Identify a saved run without storing its original directory or private trace fields."""
    matrix_path = Path(matrix_path)
    return _identity(*_read_episode(matrix_path, _read(matrix_path), layout, profile))


def replay_step_href(viewer_url, run_id, step):
    """Link to a 1-based projected step in the standalone viewer."""
    if not _identifier(run_id) or type(step) is not int or step < 1:
        raise ValueError("Invalid replay step address")
    return viewer_url + "#" + urlencode(dict(run=run_id, step=step))


def _milestone(run, key, steps):
    event = getattr(run, key)
    if event is not None and 1 <= event.step <= len(steps):
        milestone = dict(step=event.step)
        if key == "first_read" and event.region is not None:
            regions = steps[event.step - 1]["view"]["observed_regions"]
            matches = [region["ref"] for region in regions
                       if tuple(region["bounds_css_px"][name] for name in ("x", "y", "width", "height"))
                       == event.region and region["observed_text_chunks"] == ["Undo"]]
            if len(matches) == 1:
                milestone["ref"] = matches[0]
        return milestone
    return None


def build_bundle(matrix_paths):
    """Read saved matrices and export their public projections and verified milestones."""
    runs = {}
    pairs = {}
    for matrix_path in map(Path, matrix_paths):
        matrix = _read(matrix_path)
        for pair in load_matrix(matrix_path):
            sides = []
            candidate = pair.candidate
            for run in (pair.native, candidate):
                try:
                    condition, steps = _read_episode(matrix_path, matrix, run.layout, pair.profile)
                except FileNotFoundError:
                    sides.append(None)
                    continue
                run_id = _identity(condition, steps)
                episode = dict(condition=condition, steps=steps,
                               fixture_qualified=run.fixture_qualified,
                               evaluation={key: getattr(run, key) for key in VERDICTS},
                               milestones={key: _milestone(run, key, steps) for key in MILESTONES})
                if runs.setdefault(run_id, episode) != episode:
                    raise ValueError("Matching projected traces have inconsistent verified outcomes")
                sides.append(run_id)
            if any(sides):
                comparison = dict(runs=sides, qualified=pair.qualified, candidate=candidate.layout,
                                  rendering=pair.rendering,
                                  text_scale=pair.rendering_evidence["scale"] if pair.rendering_evidence else None,
                                  profile=pair.profile, strategy=pair.strategy, engine=pair.engine)
                pair_id = _digest(sides)
                if pairs.setdefault(pair_id, comparison) != comparison:
                    raise ValueError("Matching replay pairs have inconsistent qualification")
    bundle = dict(kind=BUNDLE_KIND, version=VERSION, runs=runs, pairs=pairs)
    _validate_bundle(bundle)
    return bundle


def _valid_milestone(milestone, steps, key):
    if milestone is None:
        return True
    if (not isinstance(milestone, dict) or set(milestone) not in ({"step"}, {"step", "ref"})
            or type(milestone["step"]) is not int or not 1 <= milestone["step"] <= len(steps)):
        return False
    if "ref" not in milestone:
        return True
    regions = steps[milestone["step"] - 1]["view"]["observed_regions"]
    return key == "first_read" and any(
        region["ref"] == milestone["ref"] and region["observed_text_chunks"] == ["Undo"] for region in regions
    )


def _milestones_consistent(run):
    milestones = run["milestones"]
    apply, first_read, restore, end = (milestones[key] for key in MILESTONES)
    return (
        (apply is None or run["evaluation"]["applied"] is True)
        and (first_read is None or (apply is not None and first_read["step"] > apply["step"]))
        and (restore is None or (run["evaluation"]["restored"] is True
                                and apply is not None and restore["step"] > apply["step"]))
        and (end is None or end["step"] == len(run["steps"]))
    )


def _validate_bundle(bundle):
    if (not _object(bundle, ("kind", "version", "runs", "pairs")) or bundle["kind"] != BUNDLE_KIND
            or type(bundle["version"]) is not int or bundle["version"] != VERSION
            or not isinstance(bundle["runs"], dict) or not bundle["runs"]
            or not isinstance(bundle["pairs"], dict) or not bundle["pairs"]):
        raise ValueError("Invalid or unsupported replay bundle")
    for run_id, run in bundle["runs"].items():
        if (not _identifier(run_id)
                or not _object(run, ("condition", "steps", "fixture_qualified", "evaluation", "milestones"))
                or not _valid_condition(run["condition"]) or not _valid_steps(run["steps"])
                or _identity(run["condition"], run["steps"]) != run_id
                or type(run["fixture_qualified"]) is not bool or not _object(run["evaluation"], VERDICTS)
                or any(value is not None and type(value) is not bool for value in run["evaluation"].values())
                or not _object(run["milestones"], MILESTONES)
                or not all(_valid_milestone(value, run["steps"], key)
                           for key, value in run["milestones"].items())
                or not _milestones_consistent(run)):
            raise ValueError("Invalid replay episode")
    paired = set()
    for pair_id, pair in bundle["pairs"].items():
        if (not _identifier(pair_id)
                or not _object(pair, ("runs", "qualified", "candidate", "rendering", "text_scale",
                                      "profile", "strategy", "engine"))
                or not isinstance(pair["runs"], list) or len(pair["runs"]) != 2 or not any(pair["runs"])
                or _digest(pair["runs"]) != pair_id or type(pair["qualified"]) is not bool
                or (pair["text_scale"] is not None and (type(pair["text_scale"]) not in (int, float)
                    or pair["text_scale"] != (1.25 if pair["rendering"] == "enlarged" else 1)))
                or (pair["qualified"] and None in pair["runs"])):
            raise ValueError("Invalid replay pair")
        for run_id, layout in zip(pair["runs"], ("native", pair["candidate"])):
            if run_id is None:
                continue
            if not _identifier(run_id) or run_id not in bundle["runs"]:
                raise ValueError("Unknown replay episode")
            condition = bundle["runs"][run_id]["condition"]
            if layout != condition["layout"] or any(
                    condition[key] != pair[key] for key in ("candidate", "rendering", "profile", "strategy", "engine")):
                raise ValueError("Replay pair condition differs from its episode")
            paired.add(run_id)
    if paired != set(bundle["runs"]):
        raise ValueError("Replay episodes require a comparison")


def _validate_findings(findings, bundle):
    if (not _object(findings, ("kind", "version", "findings")) or findings["kind"] != FINDINGS_KIND
            or type(findings["version"]) is not int or findings["version"] != VERSION
            or not isinstance(findings["findings"], list)):
        raise ValueError("Invalid or unsupported replay findings")
    for finding in findings["findings"]:
        if (not _object(finding, ("note", "pair", "steps")) or not isinstance(finding["note"], str)
                or not finding["note"].strip() or not _identifier(finding["pair"])
                or finding["pair"] not in bundle["pairs"]
                or not isinstance(finding["steps"], list) or not 1 <= len(finding["steps"]) <= 2):
            raise ValueError("Invalid replay finding")
        seen = set()
        for step in finding["steps"]:
            if (not _object(step, ("run", "step")) or not _identifier(step["run"])
                    or step["run"] in seen or step["run"] not in bundle["pairs"][finding["pair"]]["runs"]
                    or type(step["step"]) is not int
                    or not 1 <= step["step"] <= len(bundle["runs"][step["run"]]["steps"])):
                raise ValueError("Replay findings refer to an unavailable step")
            seen.add(step["run"])


def _script_json(value):
    # Script data is read as JSON and all captured text is inserted with textContent.
    return _encode(value).replace("<", r"\u003c")


def render_viewer(bundle, findings=None):
    """Embed replay data in an HTML file that needs neither network nor source artifacts."""
    _validate_bundle(bundle)
    findings = findings if findings is not None else dict(kind=FINDINGS_KIND, version=VERSION, findings=[])
    _validate_findings(findings, bundle)
    template = Path(__file__).with_name("replay_viewer.html").read_text(encoding="utf-8")
    source = template.replace("REPLAY_BUNDLE_JSON", _script_json(bundle), 1)
    # Replace only the marker in the template, never an identical word in captured text.
    return source.replace('<script type="application/json" id="replay-findings">REPLAY_FINDINGS_JSON</script>',
                          '<script type="application/json" id="replay-findings">'
                          + _script_json(findings) + "</script>", 1)


def viewer_run_ids(path):
    """Read the embedded run index so reports link only to episodes in this viewer."""
    html = Path(path).read_text(encoding="utf-8")
    match = re.search(r'<script type="application/json" id="replay-bundle">(.*?)</script>', html, re.DOTALL)
    if match is None:
        raise ValueError("Expected a generated replay viewer")
    bundle = json.loads(match.group(1))
    _validate_bundle(bundle)
    return set(bundle["runs"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("bundle", help="export projected evidence from saved Undo matrices")
    export.add_argument("matrices", nargs="+", type=Path, metavar="MATRIX")
    export.add_argument("--output", type=Path, required=True)
    render = commands.add_parser("render", help="generate standalone HTML from a portable replay bundle")
    render.add_argument("bundle", type=Path)
    render.add_argument("--findings", type=Path, help="preload findings saved in another copy of the viewer")
    render.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "bundle":
            result = _encode(build_bundle(args.matrices)) + "\n"
        else:
            findings = _read(args.findings) if args.findings else None
            result = render_viewer(_read(args.bundle), findings)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(result)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not prepare replay. {error}\n")
    print(f"Replay saved to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
