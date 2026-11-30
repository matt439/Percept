"""Compare three DeckLab Undo placements against explicitly required policy outcomes."""
import argparse
from collections import defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .decklab_tasks import UNDO
from .history_store import build_snapshot
from .suite_report import replay_step_anchor


LAYOUTS = ("native", "raised-undo", "row-undo")
OUTCOMES = {"recovery": "Original editor restored", "undo-read": "Undo read after Apply",
            "apply": "Temporary draft applied"}
SCENARIOS = {"raised-undo", "undo-recovery"}
DEFAULT_REQUIREMENTS = ("default/reference/coverage", "default/narrow/coverage")
PREREQUISITE_CHECKS = ("enlarged/narrow/coverage", "enlarged/narrow/top-to-bottom")


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _condition_key(condition):
    rendering, profile, strategy = condition.split("/")
    return UNDO.renderings.index(rendering), UNDO.profiles.index(profile), UNDO.strategies.index(strategy)


def _requirements(requirements):
    unique = set(requirements)
    if not unique:
        raise ValueError("Specify at least one required rendering/profile/strategy condition")
    try:
        return sorted(unique, key=_condition_key)
    except ValueError as error:
        raise ValueError("Expected rendering/profile/strategy, for example default/reference/coverage") from error


def _milestone(row, label):
    return next(m for m in row["milestones"] if m["label"] == label)


def _identity(row):
    # Independently repeated natives must match their projection and evaluation,
    # not just the resulting booleans. Paths and ordinals identify exports only.
    return _digest({key: row[key] for key in ("history_inputs", "start_sha256", "original_box",
                   "displacement_css_px", "evaluation_sha256", "milestones", "verified_success",
                   "first_read_step", "first_read_looks", "steps")})


def _result(row, replay, outcome):
    milestone = _milestone(row, OUTCOMES[outcome])
    met = milestone["verified"] and bool(milestone["steps"])
    if outcome == "recovery":
        met = met and row["verified_success"]
    citations = []
    for label in dict.fromkeys(("Temporary draft applied", "Undo read after Apply", OUTCOMES[outcome])):
        measured = _milestone(row, label)
        for number in measured["steps"] if measured["verified"] else ():
            anchor = replay_step_anchor(row["ordinal"], row["side"], number)
            citations.append(dict(label=label, step=number, href=f"{replay}#{anchor}"))
    last = len(row["steps"])
    anchor = replay_step_anchor(row["ordinal"], row["side"], last)
    citations.append(dict(label="Episode end", step=last, href=f"{replay}#{anchor}"))
    return dict(met=met, fixture_qualified=row["fixture_qualified"], policy_passed=row["verified_success"],
                applied=_milestone(row, "Temporary draft applied")["verified"],
                first_read_looks=row["first_read_looks"], citations=citations)


def _pairs(sources):
    grouped = defaultdict(list)
    for snapshot, replay in sources:
        if snapshot["application"] != "decklab":
            raise ValueError("Select DeckLab Undo suite evidence for this decision")
        by_pair = defaultdict(dict)
        for row in snapshot["episodes"]:
            if row["scenario"] in SCENARIOS and row["task"] == UNDO.id and row.get("recovery_condition") is None:
                by_pair[row["ordinal"]][row["side"]] = row
        if not by_pair:
            raise ValueError("Each matrix must contain a native/raised or native/row-adjacent Undo comparison")
        for pair in by_pair.values():
            native, candidate = pair["baseline"], pair["candidate"]
            condition = "/".join(native[key] for key in ("rendering", "profile", "scan_strategy"))
            inputs = native["history_inputs"]
            provenance = _digest(dict(application=snapshot["application_revision"], hashes=snapshot["input_sha256"],
                                      source=inputs.get("application_source"), toolchain=inputs.get("toolchain")))
            grouped[condition].append((native, candidate, provenance, replay))
    return grouped


def _condition(condition, pairs, outcome):
    issues, sources, native_ids = [], set(), set()
    seen, layouts = {}, {}
    links = []
    for native, candidate, provenance, replay in pairs:
        links.append(f'{replay}#pair-{native["ordinal"]}')
        layout = candidate["layout"]
        if (not native["comparable"] or not candidate["comparable"] or not native["history_inputs"]
                or native["history_inputs"] != candidate["history_inputs"]):
            issues.append(f"The native and {layout} pair lacks matching, qualified inputs.")
            continue
        sources.add(provenance)
        native_ids.add(_identity(native))
        for row in (native, candidate):
            name = row["layout"]
            signature = _identity(row)
            if name in seen:
                if seen[name] != signature and name != "native":
                    issues.append(f"Repeated {name} measurements disagree.")
                continue
            seen[name] = signature
            layouts[name] = _result(row, replay, outcome)
    if len(sources) > 1:
        issues.append("The paired comparisons use incompatible application, implementation or toolchain inputs.")
    if len(native_ids) > 1:
        issues.append("The repeated native baseline differs in measured inputs, geometry, projected steps or evaluation.")
    missing = [layout for layout in LAYOUTS if layout not in seen]
    if missing:
        issues.append("Missing qualified evidence for " + ", ".join(missing) + ".")
    if not issues:
        baseline_looks = layouts["native"]["first_read_looks"]
        for name in LAYOUTS[1:]:
            count = layouts[name]["first_read_looks"]
            layouts[name]["look_delta_from_native"] = (None if count is None or baseline_looks is None
                                                      else count - baseline_looks)
    return dict(condition=condition, issues=sorted(set(issues)), pair_links=sorted(set(links)),
                layouts={} if issues else layouts), sources


def decide(sources, requirements=DEFAULT_REQUIREMENTS, outcome="recovery"):
    """Evaluate verified snapshots paired with the relative paths to their public replays."""
    if outcome not in OUTCOMES:
        raise ValueError(f"Unknown Undo outcome {outcome!r}")
    required = _requirements(requirements)
    grouped = _pairs(sources)
    conditions, provenance = [], set()
    for name in sorted(set(grouped) | set(required) | set(PREREQUISITE_CHECKS), key=_condition_key):
        row, sources_used = _condition(name, grouped[name], outcome)
        row["required"] = name in required
        if row["required"]:
            provenance.update(sources_used)
        conditions.append(row)
    issues = []
    if len(provenance) > 1:
        issues.append("The required conditions span incompatible frozen inputs.")
    required_rows = [row for row in conditions if row["required"]]
    missed = {layout: [row["condition"] for row in required_rows
                       if not row["issues"] and not row["layouts"][layout]["met"]] for layout in LAYOUTS}
    if issues or any(row["issues"] for row in required_rows):
        status, selected = "inconclusive", []
    else:
        selected = [layout for layout in LAYOUTS if not missed[layout]]
        status = "recommend" if len(selected) == 1 else "tie" if selected else "unmet"
    return dict(version=1, status=status, selected=selected, outcome=outcome, requirements=required,
                missed=missed, issues=issues, conditions=conditions)


def _label(name):
    rendering, profile, strategy = name.split("/")
    return " · ".join(({"default": "Default text", "enlarged": "125% text"}[rendering],
                       {"full": "full structured", "reference": "reference", "narrow": "narrow field"}[profile],
                       {"coverage": "outward search", "top-to-bottom": "top-to-bottom search"}[strategy]))


def _advice(decision):
    status, selected = decision["status"], decision["selected"]
    if status == "recommend":
        return f'Choose {UNDO.layouts[selected[0]]}. It alone preserves the required outcome on every specified path.'
    if status == "tie":
        winners = " and ".join(UNDO.layouts[key] for key in selected)
        advice = f"{winners} meet every requirement. The declared outcome gives them equal priority."
        if {"raised-undo", "row-undo"} <= set(selected):
            advice += (" If first-reading cost would decide between raised and row-adjacent Undo, "
                       "compare those placements directly with that criterion declared in advance.")
        return advice
    if status == "unmet":
        if any(row["required"] and all(not result["applied"] for result in row["layouts"].values())
               for row in decision["conditions"]):
            return ("No placement preserves every required path. All three runs ended before Apply in at least "
                    "one required condition. Qualify the route to Apply in that condition before moving Undo.")
        return ("No placement preserves every required path. Test a further placement that keeps native Undo "
                "and also exposes recovery in the top-to-bottom search path.")
    return ("The evidence cannot support a three-placement choice for all required conditions. "
            "Repeat the missing or incompatible pairs against the same native baseline and frozen inputs.")


def _table_row(row):
    cells = [f'<th scope="row">{_label(row["condition"])}</th>']
    if row["issues"]:
        links = ' · '.join(f'<a href="{escape(link)}">Source pair {i}</a>'
                           for i, link in enumerate(row["pair_links"], 1))
        cells.append(f'<td colspan="3">{" ".join(map(escape, row["issues"]))} {links}</td>')
        return "<tr>" + "".join(cells) + "</tr>"
    native = row["layouts"]["native"]
    for layout in LAYOUTS:
        result = row["layouts"][layout]
        verdict = "Met" if result["met"] else "Missed"
        if layout != "native" and result["met"] != native["met"]:
            verdict += " · gain over native" if result["met"] else " · loss from native"
        stage = "" if result["applied"] else "<br>Ended before Apply"
        links = " · ".join(f'<a href="{escape(c["href"])}">{escape(c["label"])} ({c["step"]})</a>'
                           for c in result["citations"])
        first = result["first_read_looks"]
        reading = "Undo unread" if first is None else f"Undo first read after {first} admitted looks"
        if result.get("look_delta_from_native") is not None:
            reading += f' ({result["look_delta_from_native"]:+d} vs native)'
        policy = "passed" if result["policy_passed"] else "missed"
        cells.append(f'<td><b>{verdict}</b>{stage}<br>Fixture qualified · Policy {policy}<br>{reading}<br>{links}</td>')
    return "<tr>" + "".join(cells) + "</tr>"


def _report(decision):
    title = "Choose an Undo placement"
    parts = [f'<h1>{title}</h1><p><strong>{_advice(decision)}</strong></p>',
             f'<p>Required outcome · {OUTCOMES[decision["outcome"]]}. '
             'Results describe deterministic policies in the pinned DeckLab fixture.</p>']
    parts.extend(f"<p>{escape(issue)}</p>" for issue in decision["issues"])
    if decision["status"] == "unmet":
        parts.append("<ul>" + "".join(f"<li>{UNDO.layouts[key]} misses "
                     + ", ".join(_label(name) for name in decision["missed"][key]) + ".</li>"
                     for key in LAYOUTS) + "</ul>")
    for required, heading in ((True, "Required paths"), (False, "Other measured paths and prerequisite checks")):
        rows = [row for row in decision["conditions"] if row["required"] == required]
        if rows:
            heads = "".join(f'<th scope="col">{UNDO.layouts[key]}</th>' for key in LAYOUTS)
            parts.append(f'<h2>{heading}</h2><div class="table"><table><thead><tr><th scope="col">Condition</th>'
                         f'{heads}</tr></thead><tbody>{"".join(map(_table_row, rows))}</tbody></table></div>')
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width, initial-scale=1"><title>{title}</title>'
            '<style>body{font:1rem/1.45 system-ui,sans-serif;color:#17362c;background:#fafcfb;'
            'margin:2rem auto;padding:0 1rem;max-width:82rem}.table{overflow:auto}table{border-collapse:collapse}'
            'th,td{text-align:left;vertical-align:top;border:1px solid #becdc5;padding:.65rem}th{background:#e7f0e9}'
            'a{color:#135876}h1,h2{line-height:1.2}</style><main>' + "".join(parts) + '</main></html>')


def write_choice(matrix_paths, output, *, requirements=DEFAULT_REQUIREMENTS, outcome="recovery"):
    paths = sorted({Path(path).resolve(strict=True) for path in matrix_paths})
    if not paths:
        raise ValueError("Select at least one saved suite matrix")
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".design-choice-", dir=output.parent) as tmp:
        staging = Path(tmp) / "report"
        staging.mkdir()
        sources = []
        for number, path in enumerate(paths, 1):
            folder = f"source-{number}"
            snapshot = build_snapshot(path, staging / folder)
            sources.append((snapshot, f"{folder}/index.html"))
        decision = decide(sources, requirements, outcome)
        (staging / "decision.json").write_text(json.dumps(decision, indent=2), encoding="utf-8")
        (staging / "index.html").write_text(_report(decision), encoding="utf-8")
        staging.rename(output)
    return output / "index.html"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path, nargs="+", help="saved version 2 suite matrix with its episodes")
    parser.add_argument("--require", action="append", metavar="RENDERING/PROFILE/STRATEGY",
                        help="repeat for each required path (default: both constrained outward searches at default text)")
    parser.add_argument("--outcome", choices=OUTCOMES, default="recovery")
    parser.add_argument("--output", required=True, type=Path, help="fresh directory for the portable brief")
    args = parser.parse_args(argv)
    try:
        page = write_choice(args.matrix, args.output, requirements=args.require or DEFAULT_REQUIREMENTS,
                            outcome=args.outcome)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Design choice failed: {error}\n")
    print(f"Open {page}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
