"""Render the required paths and their evidence from a machine-readable release review."""

from html import escape


VERDICTS = {
    "preserved": "The revision preserves every required path.",
    "trace-changed": "The revision preserves the required outcomes. The projected steps changed.",
    "lost": "The revision lost a required outcome.",
    "inconclusive": "The available evidence cannot establish release readiness.",
}
PATH_STATUS = {
    "preserved": "Preserved",
    "trace-changed": "Outcome preserved with different steps",
    "lost": "Required outcome lost",
    "inconclusive": "Inconclusive",
}


def _issues(messages):
    if not messages:
        return ""
    return "<ul>" + "".join(f"<li>{escape(message)}</li>" for message in messages) + "</ul>"


def _step(href, side):
    if href is None:
        return f"{side} step unavailable"
    number = href.rsplit("-", 1)[-1]
    return f'<a href="{escape(href, quote=True)}">{side} step {escape(number)}</a>'


def _outcome(evidence, side):
    label = side.capitalize()
    verified = evidence[f"{side}_verified"]
    result = {True: "verified", False: "unverified at episode end", None: "unavailable"}[verified]
    return f'{_step(evidence[f"{side}_href"], label)} ({result})'


def _path(row):
    condition = [row["scenario"]]
    if row["task"] != row["scenario"]:
        condition.append(f'task {row["task"]}')
    condition += [f'{row["layout"]} ({row["side"]} layout)', f'{row["profile"]} profile',
                  f'{row["rendering"]} rendering', f'{row["scan_strategy"]} search']
    if row.get("recovery_condition"):
        condition.append(row["recovery_condition"])
    conditions = " · ".join(escape(item) for item in condition)
    parts = [
        f'<section><h2>{escape(row["name"])}</h2>',
        f'<p class="condition">{conditions}</p>',
        f'<p><strong>{PATH_STATUS[row["status"]]}</strong> · '
        f'{escape(row.get("milestone") or "Independent completion")}</p>',
        _issues(row["issues"]),
    ]
    for side in ("baseline", "current"):
        fixture = {True: "qualified", False: "unqualified", None: "unavailable"}[row.get(f"{side}_fixture_qualified")]
        policy = {True: "passed", False: "missed", None: "unavailable"}[row.get(f"{side}_verified_success")]
        parts.append(f'<p><strong>{side.capitalize()}</strong> · Fixture {fixture} · Independent policy verdict {policy}</p>')
    if "reading_cost" in row:
        cost = row["reading_cost"]
        parts.append(f'<h3>First reading of {escape(cost["target_label"])}</h3>'
                     f'<p>The requirement allows up to {row["max_first_read_looks"]} paid looks.</p>')
        for side in ("baseline", "current"):
            reading = cost[side]
            detail = {"unread": "target unread at episode end", "unavailable": "trace evidence unavailable",
                      "read": f'{reading["looks"]} paid looks before first reading'}[reading["state"]]
            parts.append(f'<p>{_step(reading["href"], side.capitalize())} · {detail}</p>')
    divergence = row["first_divergence"]
    if divergence:
        parts.append(f'<h3>First divergence</h3><p>{escape(divergence["description"])} '
                     f'{_step(divergence["baseline_href"], "Baseline")} · '
                     f'{_step(divergence["current_href"], "Current")}</p>')
    if row["driving_milestones"]:
        parts.append("<h3>Evidence for the required outcome</h3>")
    for milestone in row["driving_milestones"]:
        parts.append(f'<p>{escape(milestone["label"])} · {_outcome(milestone, "baseline")} · '
                     f'{_outcome(milestone, "current")}</p>')
    return "".join([*parts, "</section>"])


def render(review):
    """Build an offline brief whose links address the two bundled suite replays."""
    name = escape(review["name"])
    application = escape(review["application"])
    change = {"unchanged": "unchanged repeat", "application-revision": "application revision"}[review["expected"]]
    paths = "".join(_path(row) for row in review["paths"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>{name} · {application} release review</title>
<style>
:root {{ font: 1rem/1.55 'Atkinson Hyperlegible Next', system-ui, sans-serif; color: #18302e; background: #f5f7f4 }}
main {{ max-width: 62rem; margin: auto; padding: 1rem }} header,section {{ background: white;
margin: 1rem 0; padding: clamp(1rem, 3vw, 2rem); border-top: .2rem solid #24705a; overflow-wrap: anywhere }}
h1,h2,h3 {{ line-height: 1.25 }} h2,h3 {{ margin-bottom: .3rem }} h3 {{ font-size: 1rem }}
h3 + p,.condition {{ margin-top: .3rem }} a {{ color: #145975 }} a:focus-visible {{ outline: .18rem solid #146356 }}
</style></head><body><main><header><h1>{name}</h1>
<p>{application} release review · {change}</p><h2>{VERDICTS[review["verdict"]]}</h2>
{_issues(review["issues"])}
<p><a href="baseline/index.html">Baseline replay</a> · <code>{escape(review["baseline_revision"])}</code><br>
<a href="current/index.html">Current replay</a> · <code>{escape(review["current_revision"])}</code></p>
<p><a href="review.json">Machine-readable review</a> · Exit code {int(review["exit_code"])}</p></header>
{paths}</main></body></html>"""
