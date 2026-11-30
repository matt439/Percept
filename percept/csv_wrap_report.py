"""Export the CSV field-wrap comparison with portable projected-step citations."""
from html import escape
from pathlib import Path

from .benchmark_report import _render_step


_LAYOUTS = {
    "entry-guidance": "Original wrapping",
    "entry-field-together": "Keep collector number together",
    "entry-wrap-restored": "Restored wrapping",
}
_PROFILES = {"full": "Full structured", "reference": "Foveated reference", "narrow": "Narrow field"}
_RENDERINGS = {"default": "Default text", "enlarged": "125% text"}
_CITATIONS = (
    ("Set code supported by observed words", "Set code answer"),
    ("Collector number supported by observed words", "Collector number answer"),
    ("Blank template label acquired", "Blank template label acquired"),
    ("Blank template identified from cited words", "Blank template identified in the answer"),
)


def _measurements(proof):
    if not proof or proof.get("qualified") is not True:
        return "<p>Field wrapping measurements unavailable.</p>"
    actual, natural = proof["actual"], proof["natural"]
    tops = ", ".join(f"{word} {actual['words'][word]['y']:.1f}" for word in ("set", "code", "collector", "number"))
    template, original = actual["template"], natural["template"]
    line_widths = ", ".join(f"{row['width']:.1f}" for row in actual["lines"])
    return (f"<p>Word tops in CSS px · {tops}. The guide occupies {actual['guide_lines']:d} lines "
            f"({natural['guide_lines']:d} with natural wrapping). Their widths in CSS px are {line_widths}. "
            f"The template starts at ({template['x']:.1f}, {template['y']:.1f}) CSS px. "
            f"Its vertical displacement from natural wrapping is {template['y'] - original['y']:+.1f} CSS px.</p>")


def _episode(run, steps, condition_id, condition_label):
    layout = run["layout"]
    title = _LAYOUTS[layout]
    prefix = f"{condition_id}-{layout}"

    def link(number):
        if type(number) is not int or not 1 <= number <= len(steps):
            raise ValueError("CSV finding cites an unavailable projected step")
        return f'<a href="#{prefix}-{number}">Step {number}</a>'

    fixture = "qualified" if run["fixture_qualified"] else "unqualified"
    verdict = {True: "passed", False: "missed", None: "unavailable"}[run["verified_success"]]
    sheet = {True: "The policy reached the import sheet.", False: "The episode ended before the import sheet.",
             None: "The sheet-opening evidence is unavailable."}[run["treatment_reached"]]
    empty = ("The fixture verified that the collection stayed empty." if run["empty_collection_verified"]
             else "The empty collection check is unverified.")
    card = [f"<div><h3>{title}</h3><p>Fixture <strong>{fixture}</strong> · "
            f"Independent policy verdict <strong>{verdict}</strong>.</p><p>{sheet} {empty}</p>",
            _measurements(run["field_wrap"])]
    if steps:
        card.append(f"<p>Final action and receipt · {link(len(steps))}</p>")
    if run["field_projection_step"] is not None:
        card.append(f"<p>Projected field wording · {link(run['field_projection_step'])}</p>")
    milestones = {item["label"]: item for item in run["milestones"]}
    card.append("<ul>")
    for key, label in _CITATIONS:
        event = milestones.get(key)
        found = event and event["verified"]
        evidence = " · ".join(link(n) for n in event["steps"]) if found else ""
        if found and not evidence:
            raise ValueError("A verified CSV reading or answer requires a projected citation")
        card.append(f"<li>{label} · {evidence or 'Unverified'}</li>")
    card.append("</ul></div>")
    timeline = "".join(_render_step(prefix, f"{condition_label} · {title}", i, steps, condition_id)
                       for i in range(len(steps)))
    return "".join(card), timeline


def render_report(matrix, traces, output: Path) -> Path:
    """Write one offline HTML file from requalified rows and validated public projections."""
    sections, timelines, decisions = [], [], []
    for ordinal, condition in enumerate(matrix["conditions"], 1):
        anchor = f"condition-{ordinal}"
        label = f"{_RENDERINGS[condition['rendering']]} · {_PROFILES[condition['profile']]}"
        decisions.append(f'<li><a href="#{anchor}">{label}</a> · {escape(condition["decision"])}</li>')
        qualification = "qualified" if condition["qualified"] else "unqualified"
        delta = condition["first_template_looks_delta"]
        difference = ("Paired difference in looks to first template reading is unavailable." if delta is None else
                      f"Keeping the field together changed looks to first template reading by {delta:+d} "
                      "relative to original wrapping.")
        cards = []
        for run in condition["episodes"]:
            card, timeline = _episode(run, traces[run["directory"]], anchor, label)
            cards.append(card)
            timelines.append(timeline)
        # The qualification rules supply authored reasons. Raw fixture errors stay in the local evidence.
        reasons = "".join(f"<li>{escape(reason)}</li>" for reason in condition["reasons"])
        issues = f"<ul>{reasons}</ul>" if reasons else ""
        sections.append(f'<section id="{anchor}"><h2>{label}</h2><p>Comparison <strong>{qualification}</strong>. '
                        f'{difference}</p>{issues}<div class="layouts">{"".join(cards)}</div>'
                        '<a href="#decisions">Back to design decisions</a></section>')
    verdict = "qualified" if matrix["qualified"] else "incomplete"
    stable = "unchanged" if matrix["unchanged_inputs"] else "changed during the run"
    intro = (f'<section id="decisions"><h2>Should the printing field name stay on one line?</h2>'
             f'<p>Both layouts put the guidance at the CSV entry. The control restores the original wrapping. '
             f'Experiment {verdict} · Inputs {stable} · DeckLab '
             f'<code>{escape(matrix["application_revision"][:12])}</code>.</p><ul>{"".join(decisions)}</ul></section>')
    template = Path(__file__).with_name("suite_viewer.html").read_text(encoding="utf-8")
    page = template.replace("<!-- APPLICATION -->", "DeckLab CSV").replace(
        "<!-- REPORT -->", intro + "".join(sections) + "".join(timelines), 1)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    path = output / "index.html"
    path.write_text(page, encoding="utf-8")
    return path
