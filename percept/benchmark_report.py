"""Generate a standalone benchmark report from verdicts and cited policy projections."""
from html import escape
import json
from pathlib import Path
import re

from .replay import _public_steps, _valid_steps


def _text(record, key):
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected nonempty {key}")
    return value


def _dump(value):
    return escape(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False))


def _cited_trace(traces, path):
    value = traces
    for key in path:
        if not isinstance(value, dict) or key not in value:
            raise ValueError(f"Unavailable projected trace {path!r}")
        value = value[key]
    steps = _public_steps({"trace": value})
    if not _valid_steps(steps):
        raise ValueError(f"Invalid or discontinuous projected trace {path!r}")
    return steps


def _render_step(prefix, title, index, steps, component_anchor):
    step = steps[index]
    view, action, receipt = step["view"], step["action"], step["receipt"]
    number = index + 1
    links = [f'<a href="#{component_anchor}">Back to findings</a>']
    if index:
        links.append(f'<a href="#{prefix}-{number - 1}">Previous step</a>')
    if number < len(steps):
        links.append(f'<a href="#{prefix}-{number + 1}">Next step</a>')
    chunks = [
        f'<li><code>{escape(region["ref"])}</code> {escape(chunk)}</li>'
        for region in view["observed_regions"] for chunk in region["observed_text_chunks"] or ()
    ]
    fixation, budget = view["fixation_css_px"], view["budgets"]
    action_type = escape(action["type"]) if action else "Invalid proposal"
    return f"""
<article class="step" id="{prefix}-{number}" tabindex="-1">
  <nav aria-label="Replay navigation">{' '.join(links)}</nav>
  <h2>{title}</h2>
  <p>Step {number} of {len(steps)} · {action_type} · {escape(receipt['status'])}</p>
  <h3>Projected view before the action</h3>
  <p>Fixation ({fixation['x']}, {fixation['y']}) CSS px · Focus {escape(view['focus_ref'] or 'unobserved')}</p>
  <p>Remaining budget · {budget['actions_remaining']} actions · {budget['looks_remaining']} looks · {budget['read_words_remaining']} words</p>
  <h4>Observed text</h4>
  {'<ul>' + ''.join(chunks) + '</ul>' if chunks else '<p>No text in this view.</p>'}
  <details><summary>Complete projected view</summary><pre>{_dump(view)}</pre></details>
  <h3>Action and receipt</h3>
  <div class="pair"><pre>{_dump(action)}</pre><pre>{_dump(receipt)}</pre></div>
</article>"""


def _component(name, report, traces, anchor):
    if not isinstance(report, dict) or any(type(report.get(key)) is not bool for key in
                                          ("scene_qualification", "policy_checks_passed")):
        raise ValueError("Expected separate fixture qualification and policy checks")
    browser = escape(_text(report, "browser_version"))
    qualified, passed = report["scene_qualification"], report["policy_checks_passed"]
    findings = report.get("findings")
    if not isinstance(findings, list) or (qualified and passed and not findings):
        raise ValueError("Expected findings with cited projected steps")
    warning = ""
    if not qualified:
        warning = '<p class="warning">Inconclusive. The fixture did not qualify.</p>'
    elif not passed:
        warning = '<p class="warning">Inconclusive. The policy checks did not all pass.</p>'
    runs, rows, replays = {}, [], []
    for finding in findings:
        if not isinstance(finding, dict):
            raise ValueError("Expected a finding object")
        condition, outcome, reason = (escape(_text(finding, key))
                                      for key in ("condition", "outcome", "explanation"))
        path = finding.get("trace")
        if not isinstance(path, list) or not path or not all(isinstance(p, str) and p for p in path):
            raise ValueError("Expected the string keys of a cited projected trace")
        key = tuple(path)
        if key not in runs:
            steps = _cited_trace(traces, path)
            prefix = f"{anchor}-run-{len(runs) + 1}"
            runs[key] = prefix, steps
            title = " / ".join(escape(part) for part in [name, *path])
            replays.extend(_render_step(prefix, title, i, steps, anchor) for i in range(len(steps)))
        prefix, steps = runs[key]
        number = finding.get("step")
        if type(number) is not int or not 1 <= number <= len(steps):
            raise ValueError(f"Unavailable step {number!r} in projected trace {path!r}")
        rows.append(f'<tr><th scope="row">{condition}</th><td>{outcome}</td><td>{reason}</td>'
                    f'<td><a href="#{prefix}-{number}">Step {number}</a></td></tr>')
    table = ('<div class="table-wrap"><table><thead><tr><th>Condition</th><th>Observed outcome</th>'
             '<th>Explanation</th><th>Replay</th></tr></thead><tbody>'
             + ''.join(rows) + '</tbody></table></div>') if rows else '<p>No findings were recorded.</p>'
    summary = f"""
<section id="{anchor}" aria-labelledby="{anchor}-title">
  <h2 id="{anchor}-title">{escape(name.replace('-', ' ').replace('_', ' ').capitalize())}</h2>
  <p>Fixture qualification <strong>{'passed' if qualified else 'failed'}</strong> ·
     Independent policy checks <strong>{'passed' if passed else 'failed'}</strong> · Browser {browser}</p>
  {warning}{table}
</section>"""
    return summary, ''.join(replays)


def _suite_status(suite, reports):
    if suite is None:
        return ""
    if not isinstance(suite, dict) or any(type(suite.get(key)) is not bool for key in
                                         ("benchmark_verified", "stable_inputs", "development_only")):
        raise ValueError("Expected suite verification, input stability and development status")
    held_back = escape(_text(suite, "held_back_status"))
    versions = suite.get("browser_versions")
    if not isinstance(versions, list) or not all(isinstance(v, str) and v for v in versions):
        raise ValueError("Expected suite browser versions")
    actual_versions = {report["browser_version"] for report in reports.values()}
    issues = []
    if suite["development_only"]:
        issues.append("Development-only run.")
    if not suite["stable_inputs"]:
        issues.append("Benchmark inputs changed during the run.")
    if len(actual_versions.union(versions)) > 1:
        issues.append("Mixed browser versions.")
    if set(versions) != actual_versions:
        issues.append("The suite browser record differs from the component reports.")
    if any(not (report["scene_qualification"] and report["policy_checks_passed"]) for report in reports.values()):
        issues.append("One or more component checks failed.")
    complete = suite["benchmark_verified"] and not issues
    title = "Benchmark verified" if complete else "Benchmark verification incomplete"
    names = ", ".join(escape(v) for v in sorted(actual_versions.union(versions)))
    return (f'<section aria-label="Suite verification"><h2>{title}</h2>'
            + ('' if complete else '<p class="warning">Inconclusive. ' + ' '.join(issues) + '</p>')
            + f'<p>Held-back variant · {held_back}</p><p>Browser versions · {names}</p></section>')


def _comparison_rows(name, report, anchor):
    comparisons = report.get("comparisons", [])
    if not isinstance(comparisons, list):
        raise ValueError("Expected a list of planted-change comparisons")
    rows = []
    for comparison in comparisons:
        if not isinstance(comparison, dict):
            raise ValueError("Expected a planted-change comparison")
        fields = ("condition", "original", "changed", "restored", "effect", "reversal")
        condition, original, changed, restored, effect, reversal = (escape(_text(comparison, key)) for key in fields)
        if not (report["scene_qualification"] and report["policy_checks_passed"]):
            effect = reversal = '<strong>Inconclusive</strong>'
        rows.append(f'<tr><th scope="row"><a href="#{anchor}">{escape(name)}</a></th><td>{condition}</td>'
                    f'<td>{original} → {changed} → {restored}</td><td>{effect}</td><td>{reversal}</td></tr>')
    return rows


def write_report(out: Path, reports: dict[str, dict], *, suite=None) -> Path:
    """Write index.html. All links stay inside the file, including after moving it."""
    if not reports:
        raise ValueError("Expected at least one benchmark component")
    sections, replays, comparisons = [], [], []
    for i, (name, report) in enumerate(reports.items(), 1):
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name):
            raise ValueError(f"Invalid benchmark component directory {name!r}")
        try:
            traces = json.loads((out / name / "projected-traces.json").read_bytes())
            anchor = f"component-{i}"
            summary, steps = _component(name, report, traces, anchor)
            comparisons.extend(_comparison_rows(name, report, anchor))
        except (OSError, ValueError) as error:
            raise ValueError(f"Cannot export {name}. {error}") from error
        sections.append(summary)
        replays.append(steps)
    overview = _suite_status(suite, reports)
    if comparisons:
        overview += ('<section><h2>Planted changes</h2><div class="table-wrap"><table><thead><tr>'
                     '<th>Fixture</th><th>Condition</th><th>Original → changed → restored</th>'
                     '<th>Detected change</th><th>Reversal</th></tr></thead><tbody>'
                     + ''.join(comparisons) + '</tbody></table></div></section>')
    template = Path(__file__).with_name("benchmark_viewer.html").read_text(encoding="utf-8")
    page = template.replace("<!-- REPORT -->", "\n".join([overview, *sections, *replays]), 1)
    target = out / "index.html"
    target.write_text(page, encoding="utf-8")
    return target
