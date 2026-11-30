"""Portable decision and projected steps for the DeckLab Resume placement experiment."""
from html import escape
from pathlib import Path

from .benchmark_report import _render_step
from .replay import _public_steps, _valid_steps


SEARCHES = {("full", "coverage"): "Full structured control",
            ("reference", "coverage"): "Reference outward search",
            ("reference", "top-to-bottom"): "Reference top-to-bottom search"}
PLACEMENTS = {"interrupted": "Centered Resume", "apply-point": "Resume at Apply",
              "uninterrupted": "No notice"}


def _restoration(row):
    matches = [item for item in row["milestones"] if item["label"] == "Original editor restored"]
    if len(matches) != 1 or type(matches[0]["verified"]) is not bool:
        if row["qualified"]:
            raise ValueError("A qualified fixture needs its independent editor restoration milestone")
        return None, None
    milestone = matches[0]
    if milestone["verified"] and len(milestone["steps"]) != 1:
        raise ValueError("Verified editor recovery requires its projected Undo activation")
    return milestone["verified"], next(iter(milestone["steps"]), None)


def _advice(index, qualified):
    required = {(*search, condition) for search in SEARCHES for condition in PLACEMENTS}
    if (not qualified or set(index) != required
            or any(not row["qualified"] or row["verified_success"] is None
                   or not (row.get("recovery") or {}).get("checkpoint_step") for row in index.values())):
        return "Decision open. All three matched searches and their no-notice controls need qualified evidence through Apply."
    gains, losses, reference_recovered = [], [], False
    for search, title in SEARCHES.items():
        centered, moved = (_restoration(index[(*search, condition)])[0]
                           for condition in ("interrupted", "apply-point"))
        if search[0] == "reference" and (centered or moved):
            reference_recovered = True
        if moved and not centered:
            gains.append(title.lower())
        if centered and not moved:
            losses.append(title.lower())
    if gains and losses:
        return ("Placement depends on the search. Resume at Apply preserves recovery for " + " and ".join(gains)
                + ". Centered Resume preserves recovery for " + " and ".join(losses) + ".")
    if not reference_recovered:
        return "Decision open. Neither reference search restored the editor on either interrupted layout."
    if gains:
        return ("Place Resume at the preceding Apply point. It gains verified editor recovery for "
                + " and ".join(gains) + " and preserves every recovery with the centered button.")
    if losses:
        return "Keep centered Resume. Moving it loses verified editor recovery for " + " and ".join(losses) + "."
    return "Keep centered Resume. Editor recovery ties on both placements and a reference search restores the editor."


def _looks(steps):
    return sum((step["action"] or {}).get("type") == "look" and step["receipt"]["status"] == "applied"
               for step in steps)


def _episode(row, anchor, search_title, section):
    steps = _public_steps({"trace": row["steps"]})
    if not _valid_steps(steps) or (row["qualified"] and not steps):
        raise ValueError("Invalid or discontinuous projected Resume trace")
    recovery = row["recovery"] or {}
    condition = row["condition"]
    title = PLACEMENTS[condition]

    def link(number, label):
        if type(number) is not int or not 1 <= number <= len(steps):
            raise ValueError("Resume finding cites an unavailable projected step")
        return f'<a href="#{anchor}-{number}">{label} (step {number})</a>'

    qualified, verdict = row["qualified"], row["verified_success"]
    if type(qualified) is not bool or (verdict is not None and type(verdict) is not bool):
        raise ValueError("Invalid fixture qualification or independent policy verdict")
    task_result = {True: "passed", False: "missed", None: "unavailable"}[verdict]
    parts = [f'<div><h3>{title}</h3><p>Fixture {"qualified" if qualified else "unqualified"}'
             f' · Independent task verdict {task_result}.</p>']
    citations = []
    for key, label in (("checkpoint_step", "Apply"), ("modal_step", "Notice shown"),
                       ("first_resume_step", "First Resume reading"), ("dismiss_step", "Notice dismissed"),
                       ("resume_step", "Editor after dismissal" if condition != "uninterrupted" else "Editor after Apply")):
        number = recovery.get(key)
        if number is not None:
            citations.append(link(number, label))
    if condition != "uninterrupted" and recovery.get("modal_step") and recovery.get("dismiss_step") is None:
        citations.append("Notice stayed open")
    if row["first_read_step"] is not None:
        citations.append(link(row["first_read_step"], "First Undo reading"))
    elif recovery.get("resume_step"):
        citations.append("Undo unread")
    restored, undo = _restoration(row)
    if restored:
        citations.append(link(undo, "Verified editor recovery"))
    elif steps:
        citations.append(link(len(steps), "Final step without verified editor recovery"))
    if citations:
        parts.append("<ul>" + "".join(f"<li>{citation}</li>" for citation in citations) + "</ul>")

    phases = recovery.get("phase_looks")
    if phases:
        values = [phases[key] for key in ("through_apply", "on_notice", "after_dismiss")]
        total = _looks(steps)
        if any(type(v) is not int or v < 0 for v in values) or sum(values) != total:
            raise ValueError("Resume phase counts disagree with the admitted look total")
        if recovery.get("checkpoint_step") is None:
            text = f"{total} before the search ended without Apply"
        elif condition == "uninterrupted":
            text = f"{values[0]} through Apply and {values[2]} after Apply"
        elif recovery.get("dismiss_step") is None:
            text = f"{values[0]} through Apply and {values[1]} on the notice through episode end"
        else:
            text = f"{values[0]} through Apply, {values[1]} on the notice and {values[2]} after dismissal"
        parts.append(f"<p>Admitted looks · {text} ({total} total).</p>")
    parts.append("</div>")
    replay = "".join(_render_step(anchor, f"{search_title} · {title}", i, steps, section)
                     for i in range(len(steps)))
    modal, first = recovery.get("modal_step"), recovery.get("first_resume_step")
    resume_looks = _looks(steps[modal - 1:first - 1]) if modal is not None and first is not None else None
    undo_looks = row["first_read_looks"]
    if ((undo_looks is None) != (row["first_read_step"] is None)
            or (undo_looks is not None and (type(undo_looks) is not int
                or undo_looks != _looks(steps[:row["first_read_step"] - 1])))):
        raise ValueError("First Undo reading disagrees with its admitted look count")
    return "".join(parts), replay, (resume_looks, undo_looks)


def _difference(baseline, candidate, target, start):
    if baseline is None or candidate is None:
        return f"First {target} reading · paired difference unavailable."
    delta = candidate - baseline
    if not delta:
        return f"First {target} reading · both placements used {baseline} looks {start}."
    count = abs(delta)
    difference = f'{count} {"fewer" if delta < 0 else "more"} look' + ("s" if count != 1 else "")
    return (f"First {target} reading · centered {baseline}, at Apply {candidate}. "
            f"Resume at Apply used {difference} {start}.")


def _dismissal_changes(index):
    paragraphs = []
    for (profile, strategy), title in SEARCHES.items():
        centered, moved = (index.get((profile, strategy, condition)) for condition in ("interrupted", "apply-point"))
        if not centered or not moved or not all((r.get("recovery") or {}).get("modal_step") for r in (centered, moved)):
            continue
        left, right = centered["recovery"]["dismiss_step"], moved["recovery"]["dismiss_step"]
        if (left is None) == (right is None):
            continue
        returned, waiting = (centered, moved) if left is not None else (moved, centered)
        success, miss = returned["condition"], waiting["condition"]
        dismiss, final = returned["recovery"]["dismiss_step"], len(waiting["steps"])
        anchor = f"{profile}-{strategy}"
        descriptions = {"interrupted": "centered Resume", "apply-point": "Resume at Apply"}
        paragraphs.append(f'<p>The {title.lower()} dismissed {descriptions[success]} '
                          f'(<a href="#{anchor}-{success}-{dismiss}">step {dismiss}</a>). With {descriptions[miss]}, '
                          f'it ended on the notice (<a href="#{anchor}-{miss}-{final}">step {final}</a>).</p>')
    return "".join(paragraphs)


def write_resume_report(matrix, output):
    """Export an evaluated matrix to a fresh directory containing one offline page."""
    index = {}
    for row in matrix["episodes"]:
        key = row["profile"], row["strategy"], row["condition"]
        if key in index or key[:2] not in SEARCHES or key[2] not in PLACEMENTS:
            raise ValueError("Duplicate or unexpected Resume condition")
        index[key] = row
    qualified = matrix["qualified"] and matrix["omitted_placement_rejected"] is True
    advice = _advice(index, qualified)
    rule = escape(matrix["plan"]["decision_rule"])
    control = ("The fixture rejected the centered button when placement at Apply was requested."
               if matrix["omitted_placement_rejected"] is True else "The omitted-placement check is unverified.")
    issues = "".join(f"<li>{escape(issue)}</li>" for issue in matrix.get("issues", []))
    dismissal = _dismissal_changes(index) if qualified else ""
    sections = [f'<section id="decisions"><h2>Where should Resume appear after Apply?</h2>'
                f'<p><strong>{advice}</strong></p>{dismissal}<p>Native Undo, default text and pointer input.</p>'
                f'<details><summary>Decision rule and qualification</summary><p>{rule}</p><p>{control}</p>'
                + (f"<ul>{issues}</ul>" if issues else "") + "</details></section>"]
    timelines = []
    for (profile, strategy), title in SEARCHES.items():
        section = f"{profile}-{strategy}"
        cards, readings = [], {}
        for condition, label in PLACEMENTS.items():
            row = index.get((profile, strategy, condition))
            if row is None:
                cards.append(f"<div><h3>{label}</h3><p>Episode missing.</p></div>")
                continue
            card, timeline, counts = _episode(row, f"{section}-{condition}", title, section)
            cards.append(card)
            timelines.append(timeline)
            if row["qualified"]:
                readings[condition] = counts
        comparison = []
        if qualified and "interrupted" in readings and "apply-point" in readings:
            for metric, (target, start) in enumerate((("Resume", "from notice onset"), ("Undo", "from episode start"))):
                comparison.append(_difference(readings["interrupted"][metric], readings["apply-point"][metric],
                                              target, start))
        sections.append(f'<section id="{section}"><h2>{title}</h2>' + "".join(f"<p>{s}</p>" for s in comparison)
                        + f'<div class="layouts">{"".join(cards)}</div></section>')
    template = Path(__file__).with_name("suite_viewer.html").read_text("utf-8")
    html = template.replace("<!-- APPLICATION -->", "DeckLab Resume").replace(
        "<!-- REPORT -->", "".join(sections + timelines), 1)
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=False)
    page = directory / "index.html"
    page.write_text(html, encoding="utf-8")
    return page
