"""Render a revision decision and links into the two portable suite timelines."""
from html import escape
import json


def _condition(row):
    labels = [row["task_title"], row["layout_label"], row["profile"], row["rendering"], row["scan_strategy"]]
    if row.get("recovery_condition"):
        labels.append(row["recovery_condition"])
    return " · ".join(labels)


def _link(href, label):
    return f'<a href="{escape(href, quote=True)}">{escape(label)}</a>' if href else escape(label)


def _placement(observed):
    if not observed or not observed["target_origin_css_px"] or not observed["history_inputs"]:
        return ""
    x, y = (observed["target_origin_css_px"][axis] for axis in ("x", "y"))
    viewport = observed["history_inputs"]["rendering"]["viewport"]
    width, height = viewport["width"], viewport["height"]
    if y >= height:
        position = "below"
    elif x >= width:
        position = "to the right of"
    elif x < 0 or y < 0:
        position = "outside"
    else:
        position = "inside"
    return f"the target starts at ({x:g}, {y:g}) CSS px, {position} the {width:g} × {height:g} viewport"


def _summary(report):
    conditions, verdict = report["conditions"], report["verdict"]
    old, new = report["baseline_revision"][:12], report["current_revision"][:12]
    if verdict == "inconclusive":
        first = next((c for c in conditions if c["status"] == "inconclusive"), None)
        issues = (first["incompatibilities"] + first["fixture_issues"]) if first else report["suite_issues"]
        detail = f" {_condition(first)}. " if first else " "
        return ("The measurements leave the revision choice open.", detail + " ".join(issues),
                "Repeat the affected conditions with matched inputs and qualified fixtures.")
    if verdict == "trade-off":
        gained = next(c for c in conditions if c["status"] in ("improvement", "trade-off"))
        lost = next(c for c in conditions if c["status"] in ("regression", "trade-off"))
        return ("The revisions preserve different milestones.",
                f'{new} gains {", ".join(gained["gained"]) or "verified completion"} in {_condition(gained)}. '
                f'{old} preserves {", ".join(lost["lost"]) or "verified completion"} in {_condition(lost)}.',
                "A revision that preserves the gains and restores the losses would resolve this choice.")
    if verdict in ("improvement", "regression"):
        gain = verdict == "improvement"
        condition = next(c for c in conditions if c["status"] == verdict)
        labels = ", ".join(condition["gained" if gain else "lost"]) or "verified completion"
        choice, other = (new, old) if gain else (old, new)
        geometry = ""
        left, right = (_placement(condition[side]) for side in ("baseline", "current"))
        if left and right and left != right:
            geometry = f' For “{condition["target_label"]}”, {left} in {old}. In {new}, {right}.'
        return (f"Keep revision {choice} for {_condition(condition)}.",
                f"Only the run on {choice} verified {labels} in this condition." + geometry,
                f"A qualified run that recovers {labels} on the alternative while preserving the other "
                "verified milestones would remove this reason to prefer the recommended revision. "
                "An additional verified gain under the same conditions would favor the alternative.")
    if all(c["stable_repeat"] for c in conditions):
        return (f"Revision {old} reproduced its recorded results.",
                "The projected steps, evaluator results, measured geometry and reading counts matched in every selected condition.",
                "A qualified revision that gains or loses a milestone would reopen the design choice.")
    return ("The measured task outcomes give no reason to switch revisions.",
            "All selected conditions preserved their verified milestones and independent completion verdicts.",
            "A qualified revision that gains or loses a milestone would reopen the design choice.")


def _side(name, observed):
    if observed is None:
        return f"<p><strong>{name}</strong> · Condition absent.</p>"
    fixture = "qualified" if observed["fixture_qualified"] else "unqualified"
    task = {True: "complete", False: "missed", None: "unavailable"}[observed["verified_success"]]
    end = _link(observed["episode_end_href"], "Episode end")
    reading = "No verified first reading."
    if observed["first_read_looks"] is not None:
        reading = _link(observed["first_read_href"], f'First read after {observed["first_read_looks"]} looks')
    placement = _placement(observed)
    geometry = f' Measured placement · {escape(placement)}.' if placement else ""
    return f"<p><strong>{name}</strong> · Fixture {fixture} · Independent verdict {task}.{geometry} {reading} · {end}</p>"


def _section(row):
    contents = [f'<h2>{escape(_condition(row))}</h2>',
                f'<p>{escape(row["scenario"])} · {escape(row["side"])} layout · <strong>{escape(row["status"])}</strong></p>']
    contents.extend(_side(name, row[name.lower()]) for name in ("Baseline", "Current"))
    for issue in row["fixture_issues"] + row["incompatibilities"]:
        contents.append(f'<p>{escape(issue)}</p>')
    if row["stable_repeat"] is True:
        contents.append("<p>Deterministic repeat verified.</p>")
    if row["first_read_looks_delta"] is not None:
        contents.append(f'<p>First reading changed by {row["first_read_looks_delta"]:+d} looks (current minus baseline).</p>')
    else:
        contents.append("<p>Paired difference in looks to first reading unavailable.</p>")
    diff = row["first_divergence"]
    if diff:
        baseline = _link(diff["baseline_href"], "Open baseline step")
        current = _link(diff["current_href"], "Open current step")
        contents.append(f'<p><strong>{escape(diff["description"])}</strong> {baseline} · {current}</p>')
    items = []
    for change in row["milestone_changes"]:
        gain = change["change"] == "gained"
        verified = "Verified at cited step" if change["evidence_step"] else "Evaluator verified at episode end"
        left = _link(change["baseline_href"], "Baseline · " + ("episode end, milestone unverified" if gain else verified))
        right = _link(change["current_href"], "Current · " + (verified if gain else "episode end, milestone unverified"))
        items.append(f'<li>{escape(change["change"].capitalize())} · {escape(change["label"])}. {left} · {right}</li>')
    if items:
        contents.append("<ul>" + "".join(items) + "</ul>")
    settings = {side: row[side]["history_inputs"] for side in ("baseline", "current") if row[side] is not None}
    contents.append('<details><summary>Recorded revision, versions and settings</summary><pre>'
                    + escape(json.dumps(settings, indent=2, sort_keys=True)) + "</pre></details>")
    return "<section>" + "".join(contents) + "</section>"


def render(report):
    title, why, reversal = (escape(value) for value in _summary(report))
    application = escape(report["application"])
    baseline, current = escape(report["baseline_revision"]), escape(report["current_revision"])
    change = {"unchanged": "unchanged repeat", "application-revision": "application revision"}[report["expected"]]
    issues = "".join(f"<p>{escape(issue)}</p>" for issue in report["suite_issues"])
    sections = "".join(_section(row) for row in report["conditions"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>{application} · Revision comparison</title>
<style>
:root {{ font: 1rem/1.55 'Atkinson Hyperlegible Next', system-ui, sans-serif; color: #18302e; background: #f5f7f4 }}
main {{ max-width: 65rem; margin: auto; padding: 1rem }} h1,h2 {{ line-height: 1.2 }}
section,header {{ padding: clamp(1rem,3vw,2rem); background: white; margin: 1.2rem 0; border-top: 3px solid #24705a }}
p,li,code,h2,pre {{ overflow-wrap: anywhere }} pre {{ white-space: pre-wrap }} a {{ color: #145975 }}
a:focus-visible,summary:focus-visible {{ outline: .18rem solid #146356 }} details,li {{ margin-block: .7rem }}
</style></head><body><main><header><h1>{application} revision comparison</h1><h2>{title}</h2><p>{why}</p>
<p>{reversal}</p>{issues}<p>Declared change · {change}</p>
<p><a href="baseline/index.html">Baseline replay</a> · <code>{baseline}</code><br>
<a href="current/index.html">Current replay</a> · <code>{current}</code></p>
<a href="history.json">Comparison data and frozen input hashes</a></header>{sections}</main></body></html>"""
