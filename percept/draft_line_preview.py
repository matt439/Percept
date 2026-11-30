"""Compare ordinary readers on two enlarged DeckLab draft previews with native Undo fixed."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
from pathlib import Path
import re
import subprocess
import sys

from .benchmark import save
from .benchmark_report import write_report
from .core import ROOT
from .decklab import PIN, SUITE
from .draft_wrap import PATHS, WRAPS, inputs as wrap_inputs, measure, read
from .step_evidence import _accepted
from .suite_matrix import _digest, _toolchain


READERS = ("standard", "follow-line")
CONDITIONS = [(reader, profile, search, wrap) for reader in READERS
              for profile, search in PATHS for wrap in WRAPS]
PRIORITY = ("For the follow-line reader, require a supported count and temporary Apply in both narrow "
            "searches, both reference searches and the full structured control. Prefer native if both "
            "layouts meet those requirements. Evaluate ordinary standard-reader paths separately.")


def inputs():
    hashes = wrap_inputs()
    for name in ("draft_line_preview.py", "draft_line_reader.py", "suite_adapters.py", "suite_resume.py"):
        path = ROOT / "percept" / name
        hashes["percept/" + name] = sha256(path.read_bytes()).hexdigest()
    return hashes


def _manifest(toolchain):
    return dict(application_revision=PIN, input_sha256=inputs(), toolchain=toolchain,
                conditions=[list(row) for row in CONDITIONS], rendering="enlarged", undo="native",
                priority=PRIORITY)


def _last_fragments(steps):
    """Cite the last occurrence of each requested word in projected text before an unsupported count."""
    words = {"98", "open", "slots"}
    last = {}
    for index, step in enumerate(steps, 1):
        for region in step["view"]["observed_regions"]:
            if region["perceived_affordance"] == "text_block":
                for chunk in region["observed_text_chunks"] or ():
                    for word in words.intersection(re.findall(r"\w+", chunk.casefold())):
                        last[word] = (index, chunk)
    return [dict(step=index, chunk=chunk) for index, chunk in sorted(set(last.values()))]


def _episode(directory, condition, code):
    reader, profile, search, wrap = condition
    row, steps = measure(directory, profile, search, wrap, code)
    evidence = directory / SUITE
    case, trace = read(evidence, "summary.json"), read(evidence, "policy-trace.json")
    # Both markers are recorded when the worker accepts the actual broker selection.
    if trace.get("draft_reader") != reader or case["policy"].get("draft_reader") != reader:
        raise ValueError(f"{directory.name}: the selected reader was not verified")
    row.update(reader=reader, preview_sha256=_digest(read(evidence, "preview.json")),
               trace_sha256=_digest(steps), evaluation_sha256=_digest(trace["evaluation"]),
               last_fragments=[] if row["count_steps"] else _last_fragments(steps))
    evaluation = trace["evaluation"]
    claimed = [item for item in steps[-1]["action"].get("answer_items", ()) if item["question_key"] == "slots"]
    row["policy_checks"] = dict(verified_stop=_accepted(steps[-1], "stop"),
        paid_looks=row["looks"] == sum(_accepted(s, "look") for s in steps),
        supported_count=(bool(row["count_steps"]) == bool(claimed)
                         and (not claimed or (evaluation["answer_correct"] is True
                                              and evaluation["observed_answer_supported"] is True))),
        verified_apply=bool(row["apply_steps"]) == evaluation["applied"],
        count_before_apply=(not row["apply_steps"] or
                            bool(row["count_steps"]) and max(row["count_steps"]) <= min(row["apply_steps"])))
    return row, steps


def _comparison(left, right, stable, *, same_preview=False):
    matched = left["fixed_sha256"] == right["fixed_sha256"]
    if same_preview:
        matched &= left["preview_sha256"] == right["preview_sha256"]
    qualified = stable and matched and all(all(row["checks"].values()) for row in (left, right))
    costs = [row["looks_to_supported_count"] for row in (left, right)]
    delta = costs[1] - costs[0] if qualified and None not in costs else None
    return dict(qualified=qualified, difference_in_looks_to_supported_count=delta,
                count_and_apply_change=(int(_reached(right)) - int(_reached(left)) if qualified else None))


def _reached(row):
    return bool(row["count_steps"] and row["apply_steps"])


def _selection(rows, verified):
    if verified:
        for wrap in WRAPS:
            if all(_reached(rows["follow-line", profile, search, wrap]) for profile, search in PATHS):
                return wrap
    return None


def _standard_tradeoff(rows):
    gains, losses = [], []
    for profile, search in PATHS:
        before, after = (_reached(rows["standard", profile, search, wrap]) for wrap in WRAPS)
        if before != after:
            (gains if after else losses).append(f"{profile} {search}")
    if not gains and not losses:
        return "The standard reader reached count and Apply on the same paths with both layouts."
    changes = []
    if gains:
        changes.append("gained " + ", ".join(gains))
    if losses:
        changes.append("lost " + ", ".join(losses))
    return "For the standard reader, wrapping " + " and ".join(changes) + " for count and Apply."


def _findings(row):
    condition = f"{row['reader']} / {row['profile']} / {row['search']} / {row['wrap']}"

    def citation(step, outcome, explanation):
        return dict(condition=condition, outcome=outcome, explanation=explanation, trace=[row["directory"]], step=step)

    findings = [citation(step, "Count supported", "This cited projection contributed words to the verified count of 98.")
                for step in row["count_steps"]]
    if row["apply_steps"]:
        findings.append(citation(row["apply_steps"][0], "Temporary draft applied",
                                 "The pointer click installed the expected Commander and deck cards."))
    else:
        for fragment in row["last_fragments"]:
            findings.append(citation(fragment["step"], "Partial reading",
                            f"The search read “{fragment['chunk']}”. Its final report lacked a supported count."))
        missing = "Temporary Apply" if row["count_steps"] else "A supported count"
        findings.append(citation(row["end_step"], f"{missing} missing",
                                 f"The policy stopped after {row['looks']} paid looks without a verified temporary edit."))
    return findings


def _analyze(output, frozen, codes, stable):
    rows, traces = {}, {}
    for condition in CONDITIONS:
        name = "-".join(condition)
        rows[condition], traces[name] = _episode(output / name, condition, codes[name])

    pairs, reader_pairs = [], []
    for profile, search in PATHS:
        for reader in READERS:
            sides = [rows[reader, profile, search, wrap] for wrap in WRAPS]
            pairs.append(dict(reader=reader, profile=profile, search=search, runs=sides,
                              **_comparison(*sides, stable)))
        for wrap in WRAPS:
            sides = [rows[reader, profile, search, wrap] for reader in READERS]
            reader_pairs.append(dict(wrap=wrap, profile=profile, search=search,
                                     runs=[row["directory"] for row in sides],
                                     **_comparison(*sides, stable, same_preview=True)))

    qualified = all(pair["qualified"] for pair in pairs + reader_pairs)
    policy_checked = all(all(row["policy_checks"].values()) for row in rows.values())
    selected = _selection(rows, qualified and policy_checked)
    if not qualified or not policy_checked:
        decision = "The preview comparison is inconclusive."
    else:
        if selected:
            choice = "native status" if selected == "native" else "status wrapped after ‘open’"
            decision = f"Use the {choice} with the follow-line reader for the enlarged Undo comparison."
        else:
            decision = ("Neither status supported count and Apply on every required follow-line path. "
                        "Enlarged Undo remains conditional.")
        decision += " " + _standard_tradeoff(rows)

    findings = []
    # Give the recommendation's first link to the deciding narrow path, or the first missing prerequisite.
    order = [(reader, wrap) for reader, wrap in product(reversed(READERS), WRAPS)]
    if selected:
        order.remove(("follow-line", selected))
        order.insert(0, ("follow-line", selected))
    for reader, wrap in order:
        paths = [rows[reader, profile, search, wrap] for profile, search in PATHS]
        misses = [row for row in paths if not _reached(row)]
        witness = next(iter(misses), paths[0])
        details = ", ".join(f"{r['profile']} {r['search']}" for r in misses)
        findings.append(dict(condition=f"{reader} / {wrap}", outcome=(decision if not findings else
                             f"{len(paths) - len(misses)} of {len(paths)} paths reached count and Apply"),
                             explanation=(f"Missing count or Apply on {details}." if misses else
                                          "Both constrained profiles and the full control verified count and Apply."),
                             trace=[witness["directory"]], step=(witness["end_step"] if misses else witness["apply_steps"][0])))
    for pair in reader_pairs:
        if pair["count_and_apply_change"] in (-1, 1):
            for reader in READERS:
                row = rows[reader, pair["profile"], pair["search"], pair["wrap"]]
                reached = _reached(row)
                findings.append(dict(condition=f"Reader comparison · {pair['profile']} / {pair['search']} / {pair['wrap']}",
                    outcome=f"{reader} {'reached' if reached else 'missed'} count and Apply",
                    explanation="The status layout, starting capture, search strategy and budgets matched across readers.",
                    trace=[row["directory"]], step=row["apply_steps"][0] if reached else row["end_step"]))
    for row in rows.values():
        findings.extend(_findings(row))
    return dict(**frozen, stable_inputs=stable, pairs=pairs, reader_pairs=reader_pairs, selected_wrap=selected,
                recommendation=decision, scene_qualification=qualified, policy_checks_passed=policy_checked,
                browser_version=next(iter(rows.values()))["browser"], findings=findings), traces


def verified_preview(directory):
    """Rebuild the decision from the frozen design and all 20 episode records before using its selected layout."""
    directory = Path(directory)
    frozen = read(directory, "frozen-inputs.json")
    if frozen != _manifest(frozen["toolchain"]):
        raise ValueError("The preview's frozen inputs differ from this implementation")
    codes = read(directory, "exit-codes.json")
    if set(codes) != {"-".join(c) for c in CONDITIONS} or any(type(code) is not int for code in codes.values()):
        raise ValueError("The preview lacks fixture exit codes for the frozen conditions")
    summary, _ = _analyze(directory, frozen, codes, True)
    if summary != read(directory, "summary.json"):
        raise ValueError("The saved preview decision differs from its episode evidence or input checks")
    return summary


def run(decklab, fixture_python, output, jobs=2, browser=None):
    if jobs < 1:
        raise ValueError("Choose at least one fixture worker")
    output = output.resolve()
    if output.is_relative_to(decklab.resolve()):
        raise ValueError("Choose a fresh output directory outside the DeckLab checkout")
    output.mkdir(parents=True, exist_ok=False)
    frozen = _manifest(_toolchain(fixture_python))
    save(output / "frozen-inputs.json", frozen)

    def launch(condition):
        reader, profile, search, wrap = condition
        name = "-".join(condition)
        command = [sys.executable, "-m", "percept.decklab", "--decklab", str(decklab),
                   "--fixture-python", str(fixture_python), "--output", str(output / name), "--task", "marwyn",
                   "--policy", profile, "--scan-strategy", search, "--layout", "native", "--rendering", "enlarged",
                   "--draft-wrap", wrap, "--draft-reader", reader]
        if browser:
            command.extend(["--browser", str(browser)])
        return name, subprocess.run(command, cwd=ROOT, check=False).returncode

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        codes = dict(pool.map(launch, CONDITIONS))
    save(output / "exit-codes.json", codes)
    summary, traces = _analyze(output, frozen, codes, frozen == _manifest(_toolchain(fixture_python)))
    component = output / "enlarged-preview"
    component.mkdir()
    save(component / "projected-traces.json", traces)
    save(output / "summary.json", summary)
    write_report(output, {component.name: summary})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path)
    parser.add_argument("--fixture-python", default=sys.executable)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", default=2, type=int)
    parser.add_argument("--browser", type=Path)
    args = parser.parse_args()
    result = run(args.decklab, args.fixture_python, args.output, args.jobs, args.browser)
    print(result["recommendation"])
    return 0 if result["scene_qualification"] and result["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
