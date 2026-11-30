"""Render the release paths measured across an ordered series of local revisions."""

from html import escape

from .release_report import PATH_STATUS, VERDICTS


def _revision(observation):
    revision = observation["revision"]
    code = f'<code title="{escape(revision)}">{escape(revision[:12])}</code>'
    label = observation["label"]
    return code if label in (revision, revision[:12]) else f'{escape(label)} {code}'


def _evidence(observation):
    links = []
    for item in observation["evidence"]:
        if item["href"]:
            step = item["href"].rsplit("-", 1)[-1]
            label = item["label"] + (f" · step {step}" if step.isdecimal() else "")
            links.append(f'<a href="{escape(item["href"])}">{escape(label)}</a>')
    return " · ".join(links)


def _transitions(path, by_revision):
    titles = {
        "loss": ("First measured loss", "Last verified pass", "Earliest verified failure"),
        "recovery": ("Recovery", "Last verified failure", "First verified pass after the loss"),
        "relapse": ("Relapse", "Last verified pass", "First verified failure after recovery"),
    }
    entries = []
    for transition in path["transitions"]:
        title, earlier, later = titles[transition["kind"]]
        endpoints = []
        for field, label in (("from_revision", earlier), ("to_revision", later)):
            observation = by_revision[transition[field]]
            endpoints.append(f'<li>{label} · {_revision(observation)}<br>{_evidence(observation)}</li>')
        entries.append(f'<h3>{title}</h3><ul>{"".join(endpoints)}</ul>')
    if not entries:
        passes = [item for item in path["observations"] if item["status"] in ("preserved", "trace-changed")]
        if passes:
            latest = passes[-1]
            return (f'<p><strong>Last verified pass</strong> · {_revision(latest)}<br>{_evidence(latest)}</p>'
                    '<p>No measured revision lost this requirement.</p>')
    return "".join(entries)


def _gaps(path, by_revision):
    items = []
    for gap in path["unmeasured_intervals"]:
        revisions = ", ".join(_revision(by_revision[revision]) for revision in gap["revisions"])
        bounds = []
        for field, relation in (("after_revision", "after"), ("before_revision", "before")):
            if gap[field] is not None:
                bounds.append(f'{relation} {_revision(by_revision[gap[field]])}')
        where = " · " + " and ".join(bounds) if bounds else ""
        items.append(f"<li>{revisions}{where}</li>")
    return "<h3>Unmeasured intervals</h3><ul>" + "".join(items) + "</ul>" if items else ""


def _observation_row(observation):
    fixture = {True: "Qualified", False: "Unqualified", None: "Unavailable"}[observation["fixture_qualified"]]
    policy = {True: "Completed", False: "Missed", None: "Unavailable"}[observation["verified_success"]]
    outcome = PATH_STATUS[observation["status"]]
    cost = observation.get("reading_cost")
    if cost:
        if cost["state"] == "read":
            count = cost["looks"]
            outcome += f'<br>First reading after {int(count)} paid {"look" if count == 1 else "looks"}'
        elif cost["state"] == "unread":
            outcome += "<br>Target unread at episode end"
        else:
            outcome += "<br>First reading unavailable"
    details = _evidence(observation)
    for issue in observation["issues"]:
        details += f"<p>{escape(issue)}</p>"
    return (f'<tr><th scope="row">{_revision(observation)}</th><td data-label="Requirement">{outcome}</td>'
            f'<td data-label="Fixture">{fixture}</td><td data-label="Independent outcome">{policy}</td>'
            f'<td data-label="Evidence">{details or "Unavailable"}</td></tr>')


def _path(path):
    name = escape(path["name"])
    observations = path["observations"]
    indexed = {item["revision"]: item for item in observations}
    condition = [path["scenario"]]
    if path["task"] != path["scenario"]:
        condition.append(f'task {path["task"]}')
    condition.extend((f'{path["layout"]} ({path["side"]} layout)', f'{path["profile"]} profile',
                      f'{path["rendering"]} rendering', f'{path["scan_strategy"]} search'))
    if path.get("recovery_condition"):
        condition.append(path["recovery_condition"])
    required = escape(path.get("milestone") or "Independent completion")
    if path.get("max_first_read_looks") is not None:
        required += f' · Maximum paid looks to first reading {int(path["max_first_read_looks"])}'
    rows = "".join(_observation_row(item) for item in observations)
    return f"""<section><h2>{name}</h2><p>{' · '.join(map(escape, condition))}</p>
<p><strong>Release requirement</strong> · {required}</p>
{_transitions(path, indexed)}{_gaps(path, indexed)}
<table><caption>Measurements by revision</caption><thead><tr><th scope="col">Revision</th>
<th scope="col">Requirement</th><th scope="col">Fixture</th><th scope="col">Independent outcome</th>
<th scope="col">Evidence</th></tr></thead><tbody>{rows}</tbody></table></section>"""


def render(report):
    """Build a standalone brief with the supporting replay steps for each transition."""
    name = escape(report["name"])
    revisions = report["revisions"]
    replay_items = []
    for item in revisions:
        label = _revision(item)
        if item["replay_href"]:
            label = f'<a href="{escape(item["replay_href"])}">{label}</a>'
        replay_items.append(f'<li>{label} · {escape(item["verdict"])}</li>')
    sections = "".join(_path(path) for path in report["paths"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>{name} · Release history</title>
<style>
:root {{ font: 1rem/1.55 'Atkinson Hyperlegible Next', system-ui, sans-serif; color: #18302e; background: #f5f7f4 }}
main {{ max-width: 70rem; margin: auto; padding: clamp(.4rem, 2vw, 1rem) }}
header,section {{ background: white; margin: 1rem 0; padding: clamp(.85rem, 3vw, 2rem);
    border-top: .2rem solid #24705a; overflow-wrap: anywhere }}
h1,h2,h3 {{ line-height: 1.25 }} h3 {{ font-size: 1.05rem; margin-bottom: .3rem }} h3 + ul {{ margin-top: .3rem }}
li {{ margin-block: .4rem }} a {{ color: #145975 }} :focus-visible {{ outline: .18rem solid #146356 }}
table {{ margin: 1.3rem 0 .3rem; width: 100%; border-collapse: collapse }}
caption {{ font-weight: bold; text-align: left; padding-bottom: .5rem }} td,th {{ text-align: left;
    vertical-align: top; padding: .55rem; border-bottom: 1px solid #ccd8d3 }} thead {{ background: #edf3ef }}
td p {{ margin: .3rem 0 }}
@media(max-width: 45rem) {{
  thead {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%) }}
  table,tbody,tr,td,th[scope="row"] {{ display: block }} tr {{ padding-block: .4rem }}
  th[scope="row"] {{ background: #edf3ef }} td,th {{ border: 0; padding: .3rem .55rem }}
  td::before {{ content: attr(data-label) " · "; font-weight: bold }}
}}
</style></head><body><main><header><h1>{name}</h1>
<p>{escape(report['application'])} release history · Accepted baseline {escape(report['baseline_name'])}
<code>{escape(report['baseline_revision'])}</code></p><h2>Latest revision · {_revision(revisions[-1])}</h2>
<p><strong>{VERDICTS[report['verdict']]}</strong></p>
<p><a href="series.json">Machine-readable history</a> · Exit code {int(report['exit_code'])}</p>
<details><summary>Revision verdicts and replays</summary><ol>{''.join(replay_items)}</ol></details>
</header>{sections}</main></body></html>"""
