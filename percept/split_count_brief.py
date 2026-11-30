"""Export the ordinary-preview study and its supported 375-pixel Undo decision."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .benchmark import save
from .decklab import PIN
from .undo_placement_brief import LAYOUT_NAMES, PATHS, SEARCH_NAMES, _condition, _episode, _link, _page, _replay, _section


def _native_paths(folder, preview, condition):
    inputs = {(p["profile"], p["search"]): p for p in preview["paths"]}
    if len(preview["paths"]) != len(PATHS) or set(inputs) != set(PATHS):
        raise ValueError("Expected six ordinary native preview paths at 375 px")
    measured = {(p["profile"], p["search"]): p["layouts"]["native"] for p in condition["paths"]} if condition else {}
    paths = []
    for profile, search in PATHS:
        p = inputs[profile, search]
        row, steps = p["row"], p["steps"]
        if (row["layout"] != "native" or not row["fixture_qualified"] or not row["fixture_intact"]
                or not row["policy_valid"] or steps[0]["view"]["viewport_css_px"] != {"width": 375, "height": 852}):
            raise ValueError("Native preview needs a qualified 375 px fixture and an evaluable policy")
        filename = f"replay/w375-default-{profile}-{search}-native.html"
        run = _episode(row, steps, filename)
        if condition:
            # Native episodes are shared with the layout pairs. Publish a single replay per fixture.
            native = measured[profile, search]
            if any(native[k] != value for k, value in run.items()):
                raise ValueError("The placement baseline disagrees with its native preview")
        else:
            _replay(folder, row, steps, run, f"375 px · native Undo · {profile} {SEARCH_NAMES[search]}", "preview")
        paths.append(dict(profile=profile, search=search, **run))
    return paths


def _preview_section(paths):
    rows = []
    for p in paths:
        evidence = ", ".join(_link(p, n, str(n)) for n in p["count_steps"]) or "Unverified"
        applied = ", ".join(_link(p, n, str(n)) for n in p["apply_steps"])
        budget = p["looks_left_at_apply"]
        if applied:
            opportunity = f"{applied} · {budget} paid looks left"
        else:
            opportunity = _link(p, p["end_step"], f'Ended at step {p["end_step"]} before Apply')
        name = f'{p["profile"].capitalize()} {SEARCH_NAMES[p["search"]]}'
        rows.append(f'<tr><th scope="row">{name}</th><td data-layout="Count citations">{evidence}</td>'
                    f'<td data-layout="Apply">{opportunity}</td></tr>')
    return ('<section id="preview"><h2>Reading the ordinary preview with native Undo</h2>'
            '<p>The count appears at the end of one line and “open slots” begins the next. '
            'The cited steps are the observations accepted by the evaluator for the count. '
            'Each search starts with 40 paid looks. Apply opens the editor where the placements differ.</p>'
            '<div class="scroll"><table><thead><tr><th scope="col">Search</th>'
            '<th scope="col">Count citations</th><th scope="col">Apply and remaining budget</th>'
            '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div></section>')


def _heading_raised_costs(condition):
    if not condition or condition["issues"]:
        return []
    costs = []
    required = [p for p in condition["paths"] if p["profile"] != "full"]
    for path in required:
        layouts = path["layouts"]
        if layouts["native-plus-heading"]["recovered"] != layouts["native-plus-raised"]["recovered"]:
            return []
        if path["search"] != "top-to-bottom" or not layouts["native-plus-heading"]["recovered"]:
            continue
        sample = {"profile": path["profile"], "search": path["search"]}
        for placement in ("heading", "raised"):
            run = layouts["native-plus-" + placement]
            first = min((r["first_read_step"] for r in run["routes"].values() if r["first_read_step"] is not None),
                        default=None)
            cited_step = first if first is not None else run["end_step"]
            sample[placement] = dict(looks=run["first_read_looks"], step=first, href=f'{run["replay"]}#step-{cited_step}')
        heading, raised = sample["heading"]["looks"], sample["raised"]["looks"]
        sample["heading_minus_raised"] = heading - raised if None not in (heading, raised) else None
        costs.append(sample)
    return costs


def _cost_section(costs):
    if not costs:
        return ""
    rows = []
    for sample in costs:
        def citation(layout):
            obs = sample[layout]
            label = "unread" if obs["step"] is None else f'{obs["looks"]} paid looks (step {obs["step"]})'
            return f'<a href="{escape(obs["href"])}">{label}</a>'
        delta = sample["heading_minus_raised"]
        difference = ('The difference is unset.' if delta is None else
                      f'Heading saved {-delta} looks.' if delta < 0 else
                      f'Raised saved {delta} looks.' if delta > 0 else 'The two placements took the same number of looks.')
        rows.append(f'<li>{sample["profile"].capitalize()} from the top · heading {citation("heading")} · '
                    f'raised {citation("raised")}. {difference}</li>')
    return ('<section><h2>Finding Undo with heading and raised placements</h2>'
            '<p>The two layouts preserved the same required recoveries. These costs run from the start '
            'of the episode through the first reading of either Undo on a recovered path.</p><ul>'
            + "".join(rows) + '</ul></section>')


def _outcome_changes(run):
    before, after = run["before"], run["after"]
    rows = []
    def add(label, old, new):
        rows.append(f'<li>{escape(label)} · {escape(str(old))} → {escape(str(new))}</li>')
    if "verified_success" in before:
        add("Independent policy verdict", "passed" if before["verified_success"] else "missed",
            "passed" if after["verified_success"] else "missed")
    for key, label in (("first_read_looks", "Paid looks to first Undo reading"), ("looks", "Total paid looks")):
        if key in before:
            add(label, "unread" if before[key] is None else before[key], "unread" if after[key] is None else after[key])
    if "milestones" in before:
        def result(milestone):
            return "verified at " + ", ".join(str(n) for n in milestone["steps"]) if milestone["verified"] else "missed"
        for old, new in zip(before["milestones"], after["milestones"]):
            if result(old) != result(new):
                add(old["label"], result(old), result(new))
    if "routes" in before:
        for route in sorted(set(before["routes"]) | set(after["routes"])):
            old, new = before["routes"].get(route, {}), after["routes"].get(route, {})
            for field, label in (("first_read_step", "first read step"), ("first_read_looks", "paid looks to first reading"),
                                 ("activation_step", "activation step")):
                if old.get(field) != new.get(field):
                    add(f'{route.capitalize()} Undo {label}', old.get(field) if old.get(field) is not None else "none",
                        new.get(field) if new.get(field) is not None else "none")
    return "<ul>" + "".join(rows) + "</ul>" if rows else ""


def _compatibility_section(compatibility):
    episodes, steps = compatibility["episodes"], compatibility["steps"]
    reader = escape(compatibility["reader"])
    mismatches = [run for run in compatibility["comparisons"] if not run["matched"]]
    outcome = (f'All {episodes} episodes reproduced the recorded projected steps and independent outcomes.'
               if compatibility["matched"] else f'{len(mismatches)} of {episodes} episodes differed from the saved release.')
    changed = []
    for run in mismatches:
        change = ", ".join(escape(f) for f in run["changed_fields"])
        if run["first_changed_step"] is not None:
            change += f' · first changed step {run["first_changed_step"]}'
        name = " · ".join(escape(run[k]) for k in ("profile", "search", "layout"))
        changed.append(f'<li>{name} · {change}{_outcome_changes(run)}</li>')
    details = "<ul>" + "".join(changed) + "</ul>" if changed else ""
    return (f'<section id="compatibility"><h2>393 px default-text compatibility</h2><p>{outcome} '
            f'The {reader} reader contributed {steps} projected steps across both search strategies, '
            f'three profiles and four designs.</p>{details}</section>')


def write_brief(output, summary, compatibility, preview):
    """Write an offline report, including the native episodes when the preview prevents comparison."""
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the split-count brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".split-count-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        condition = None
        if summary is not None:
            if (summary["width"], summary["rendering"]) != (375, "default"):
                raise ValueError("Expected the ordinary 375 px default-text study")
            condition = _condition(folder, summary, expected_reader="split-count")
            if (condition["status"] == "prerequisite"
                    and set(condition["ruled_out_after_apply"]) == set(LAYOUT_NAMES)):
                condition.update(status="unmet", recommendation=(
                    "Every placement missed a required recovery after Apply. "
                    "Other paths lacked a verified count and Apply."))
            elif condition["status"] == "prerequisite":
                condition["recommendation"] = (
                    "Some searches did not verify both the count and Apply. Placement remains unassessed on those paths.")
        paths = _native_paths(folder, preview, condition)
        eligible = any(p["assessed"] for p in paths if p["profile"] != "full")
        if eligible != (condition is not None):
            raise ValueError("The layout comparison must follow a supported constrained Apply on native Undo")
        if condition:
            verdict = {key: condition[key] for key in ("status", "recommendation", "recommended_layouts")}
            placements = _section(condition)
        else:
            verdict = dict(status="prerequisite", recommendation=(
                "No constrained search verified both the count and Apply. Undo placement remains unassessed at 375 px."),
                recommended_layouts=[])
            placements = ""
        commands = (summary or preview).get("reproduction", [])
        costs = _heading_raised_costs(condition)
        decision = dict(version=1, application_revision=PIN, width=375, rendering="default", reader="split-count",
                        **verdict, native_preview=paths, condition=condition, heading_vs_raised=costs, compatibility=compatibility,
                        reproduction=commands)
        overview = ('<section><h2>Choosing Undo at 375 px</h2>'
                    f'<p><strong>{escape(verdict["recommendation"])}</strong></p>'
                    '<p>The four required paths cross reference and narrow profiles with searches outward '
                    'from Apply or from the top. Both full structured searches serve as controls. '
                    'Among layouts that restore the editor on every required path, the decision favors '
                    'native alone, then the current raised button. The paired cost compares paid looks '
                    'up to the first reading of either Undo when both layouts yielded a reading.</p></section>')
        reproduce = (f'<section><h2>Reproduce</h2><p>DeckLab revision <code>{PIN}</code> · '
                     '375 × 852 CSS px · DPR 2 · default text · split-count reader</p>'
                     + "".join(f'<pre>{escape(cmd)}</pre>' for cmd in commands) + '</section>')
        html = overview + _cost_section(costs) + _preview_section(paths) + placements + _compatibility_section(compatibility) + reproduce
        save(folder / "decision.json", decision)
        (folder / "index.html").write_text(_page("DeckLab Undo after reading a split count", html), encoding="utf-8")
        folder.rename(output)
    return decision
