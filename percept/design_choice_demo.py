"""Exercise the three-Undo decision and its controls from archived DeckLab runs."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .benchmark import save
from .history_store import _check_episode_files, _frozen_run
from .suite_adapters import get_adapter


OUTWARD = ("default/reference/coverage", "default/narrow/coverage")
BOTH_SEARCHES = OUTWARD + ("default/reference/top-to-bottom", "default/narrow/top-to-bottom")


def _extract(source, destination, include):
    """Copy selected, unmodified pairs and their matching plans into disposable inputs."""
    source = Path(source).resolve(strict=True)
    matrix = json.loads(source.read_bytes())
    frozen = _frozen_run(source.parent, matrix)
    adapter = get_adapter("decklab")
    rows, plans, used = [], [], set()
    destination.mkdir()
    for row, plan in zip(matrix["pairs"], frozen["pairs"]):
        if not include(row):
            continue
        for field in ("baseline", "candidate_run"):
            relative = row[field]["directory"]
            path = _check_episode_files(source.parent, relative, adapter, used)
            shutil.copytree(path, destination / path.relative_to(source.parent), symlinks=True)
        rows.append(row)
        plans.append(plan)
    if not rows:
        raise ValueError(f"No matching Undo comparisons in {source}")
    # This demonstration extracts design pairs, never authoring controls.
    qualified = matrix["unchanged_inputs"] and all(row["comparable"] for row in rows)
    save(destination / "matrix.json", dict(matrix, pairs=rows, qualified_suite=qualified))
    save(destination / "frozen-inputs.json", dict(frozen, pairs=plans))
    return destination / "matrix.json"


def run_demo(source, incompatible, output):
    from .design_choice import write_choice

    def substituted_pair(row):
        return (row["scenario"], row["rendering"], row["profile"], row["scan_strategy"]) == (
            "raised-undo", "default", "reference", "coverage")

    def exercise(name, sources, requirements, expected_status, expected_selected, *, outcome="recovery"):
        destination = output / name
        write_choice(sources, destination, requirements=requirements, outcome=outcome)
        decision = json.loads((destination / "decision.json").read_bytes())
        if (decision["status"], decision["selected"]) != (expected_status, expected_selected):
            raise ValueError(f"{name} produced {decision['status']} with {decision['selected']}")
        return decision

    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(prefix="percept-undo-designs-") as temporary:
        root = Path(temporary)
        row = _extract(source, root / "row", lambda r: r["scenario"] == "undo-recovery")
        raised = _extract(source, root / "raised", lambda r: r["scenario"] == "raised-undo")
        missing = _extract(source, root / "missing", lambda r: r["scenario"] == "raised-undo"
                           and not substituted_pair(r))
        alternate = _extract(incompatible, root / "alternate", substituted_pair)
        original = exercise("outward", [row, raised], OUTWARD, "recommend", ["native"])
        both = exercise("both-searches", [row, raised], BOTH_SEARCHES, "unmet", [])
        exercise("apply-tie", [row, raised], BOTH_SEARCHES, "tie",
                 ["native", "raised-undo", "row-undo"], outcome="apply")
        expected_misses = {"native": set(BOTH_SEARCHES) - set(OUTWARD),
                           "raised-undo": set(OUTWARD), "row-undo": set(BOTH_SEARCHES)}
        if any(set(both["missed"][layout]) != missed for layout, missed in expected_misses.items()):
            raise ValueError("The both-searches report lost a measured trade-off")
        for condition in ("enlarged/narrow/coverage", "enlarged/narrow/top-to-bottom"):
            diagnostic = next(item for item in both["conditions"] if item["condition"] == condition)
            if (set(diagnostic["layouts"]) != expected_misses.keys()
                    or any(result["applied"] or result["first_read_looks"] is not None
                           for result in diagnostic["layouts"].values())):
                raise ValueError("The enlarged narrow runs must retain their pre-Apply evidence")
        reordered = exercise("reordered", [raised, row], OUTWARD, "recommend", ["native"])
        if original != reordered:
            raise ValueError("Reordering candidates changed the decision or its citations")
        for name, sources, reason in (
            ("missing", [row, missing], "Missing qualified evidence for raised-undo"),
            ("incompatible", [row, missing, alternate], "incompatible"),
        ):
            control = exercise(name, sources, OUTWARD, "inconclusive", [])
            affected = next(item for item in control["conditions"] if item["condition"] == OUTWARD[0])
            if not any(reason in issue for issue in affected["issues"]):
                raise ValueError(f"{name} failed to identify its missing or incompatible measurement")
    return output / "outward" / "index.html"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path, help="suite v2 matrix with both complete Undo scenarios")
    parser.add_argument("--incompatible", required=True, type=Path,
                        help="a separately frozen default/reference/coverage raised-Undo comparison "
                             "with different experiment inputs")
    parser.add_argument("--output", required=True, type=Path, help="fresh directory for six offline briefs")
    args = parser.parse_args(argv)
    try:
        report = run_demo(args.matrix, args.incompatible, args.output)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Design choice demonstration failed: {exc}\n")
    print(f"Open {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
