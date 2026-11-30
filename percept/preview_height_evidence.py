"""Verify what a policy read in the enlarged preview before its first Apply."""
from .core import Episode
from .decklab import SUITE
from .demo import BASELINE, NARROW, load_persona
from .draft_wrap import read
from .reading_benchmark import ReadingScene
from .step_evidence import _accepted
from .suite_matrix import _digest
from .undo_placement import _read_trial


def _count_positions(capture):
    """Locate the unique consecutive phrase corroborated by the browser's status measurement."""
    phrase = ("98", "open", "slots")
    words = {(line["source_node"], word["source_index"]): word["text"]
             for line in capture["text"] for word in line["words"]}
    starts = [(source, index) for source, index in words
              if all(words.get((source, index + offset)) == text for offset, text in enumerate(phrase))]
    if len(starts) != 1:
        raise ValueError("Expected one source for the measured 98 open slots phrase")
    source, index = starts[0]
    return {(0, source, index + offset, text) for offset, text in enumerate(phrase)}


def _reading_evidence(capture, profile, steps, count_steps, apply_step):
    """Reproject the saved looks to identify the source words behind each projected citation."""
    positions = _count_positions(capture)
    persona = load_persona(NARROW if profile == "narrow" else BASELINE)
    episode = Episode(ReadingScene(capture), persona, full_view=profile == "full")
    end = apply_step or len(steps)
    claims = [item for item in steps[-1]["action"]["answer_items"] if item["question_key"] == "slots"]
    wanted = set()
    if count_steps:
        if len(claims) != 1 or claims[0]["value"] != 98:
            raise ValueError("The supported count lacks a submitted answer of 98")
        wanted = {(r["view_id"], r["ref"]) for r in claims[0]["evidence"]}
    cited, cited_words, partial = {}, set(), {}
    for index, step in enumerate(steps[:end], 1):
        if episode.view != step["view"]:
            raise ValueError(f"Preview capture does not reproduce the projected reading at step {index}")
        for key, reading in episode._current_readings.items():
            seen = positions.intersection(reading.source_words)
            if seen:
                citation = dict(step=index, view_id=key[0], ref=key[1], chunks=list(reading.chunks))
                if key in wanted:
                    cited[key] = citation
                    cited_words.update(seen)
                for word in seen:
                    partial[word] = citation
        if index < end and (not _accepted(step, "look") or episode.apply(step["action"]) != step["receipt"]):
            raise ValueError(f"Expected the recorded paid look before Apply or stop at step {index}")
    if count_steps:
        if (set(cited) != wanted or cited_words != positions
                or sorted({citation["step"] for citation in cited.values()}) != count_steps):
            raise ValueError("Submitted preview citations do not cover all three measured status words")
        return list(cited.values()), []
    last_by_ref = {(c["step"], c["ref"]): c for c in partial.values()}
    return [], [last_by_ref[key] for key in sorted(last_by_ref)]


def read_height_trial(block, trial, wrap, code):
    """Read one isolated fixture. Only projected steps and citations are published."""
    row, steps = _read_trial(block, trial, 375, "enlarged", code, reader="follow-line", wrap=wrap)
    directory = block / trial.name
    evidence = directory / SUITE
    summary, capture = read(evidence, "summary.json"), read(evidence, "preview.json")
    envelope = read(directory, "run.json")
    answer, applied = row["milestones"][:2]
    apply_step = next(iter(applied["steps"]), None)
    if not _accepted(steps[-1], "stop") or steps[-1]["receipt"]["new_view_id"] is not None:
        raise ValueError("Expected an accepted terminal stop")
    citations, partial = _reading_evidence(capture, trial.profile, steps, answer["steps"], apply_step)
    paid = sum(_accepted(step, "look") for step in steps)
    remaining = steps[-1]["view"]["budgets"]["looks_remaining"]
    if paid != row["looks"] or paid + remaining != 40:
        raise ValueError("Paid looks disagree with the recorded remaining budget")
    first = steps[0]["view"]
    fixed = dict(original=read(evidence, "draft-wrap-original.json"), fixture=summary["fixture"],
                 original_measurement=summary["draft_wrap"]["preview"]["original"],
                 profile=trial.profile, scan=trial.search, reader=summary["policy"]["draft_reader"],
                 viewport=first["viewport_css_px"], fixation=first["fixation_css_px"],
                 persona=load_persona(NARROW if trial.profile == "narrow" else BASELINE),
                 controls=capture["controls"], undo=row["boxes"], seed=row["seed"],
                 source=envelope["source"]["digest"], fixture_dependencies=envelope.get("toolchain", {}),
                 browser=row["browser_version"], playwright=row["playwright_version"])
    row.update(wrap=wrap, count_citations=citations, partial_readings=partial,
               apply_step=apply_step, looks_remaining_at_apply=(
                   steps[apply_step - 1]["view"]["budgets"]["looks_remaining"] if apply_step else None),
               end_step=len(steps), looks_remaining_at_stop=remaining,
               initial_fixation=first["fixation_css_px"], fixed_sha256=_digest(fixed))
    return row, steps
