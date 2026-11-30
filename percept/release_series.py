"""Locate measured changes in required release paths across ordered local revisions."""

import argparse
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

from .history_store import build_snapshot, load_baseline
from .release_review import EXIT_CODES, review_paths, validate_requirements


def _read_manifest(path, baseline_revision):
    manifest = json.loads(path.read_bytes())
    if (not isinstance(manifest, dict) or set(manifest) != {"revisions"}
            or not isinstance(manifest["revisions"], list) or not manifest["revisions"]):
        raise ValueError("Provide a nonempty ordered list of revisions after the baseline")
    seen = {baseline_revision}
    entries = []
    for item in manifest["revisions"]:
        if (not isinstance(item, dict) or not {"revision", "matrix"} <= item.keys()
                or item.keys() - {"revision", "matrix", "label"}):
            raise ValueError("Each revision needs a commit and a matrix path or null, with an optional label")
        revision = item["revision"]
        if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision) or revision in seen:
            raise ValueError("Each revision must be a unique full lowercase Git commit after the baseline")
        seen.add(revision)
        label = item.get("label", revision[:12])
        matrix = item["matrix"]
        if not isinstance(label, str) or not label.strip():
            raise ValueError("A revision label must contain text")
        if matrix is not None and (not isinstance(matrix, str) or not matrix.strip()):
            raise ValueError("Use a matrix filename or null for an unmeasured revision")
        entries.append((revision, label, path.parent / matrix if matrix is not None else None))
    return entries


def _observation(row, revision, label, directory):
    def href(link):
        return f"{directory}/{link.removeprefix('current/')}" if link else None

    evidence = []
    for witness in row["driving_milestones"]:
        if witness["current_href"]:
            evidence.append(dict(label=witness["label"], href=href(witness["current_href"])))
    observation = dict(revision=revision, label=label, status=row["status"],
                       issues=row["issues"], reason_codes=row["reason_codes"], evidence=evidence,
                       fixture_qualified=row["current_fixture_qualified"], verified_success=row["current_verified_success"])
    if row.get("reading_cost"):
        reading = row["reading_cost"]["current"]
        observation["reading_cost"] = dict(reading, href=href(reading["href"]))
        if reading["href"]:
            reason = "First target reading" if reading["state"] == "read" else "End of target search"
            evidence.append(dict(label=reason, href=href(reading["href"])))
    return observation


def _path_changes(observations):
    """Bracket each measured state change by the nearest comparable results on this path."""
    previous = None
    lost_before = False
    gaps, transitions, pending = [], [], []
    for current in observations:
        if current["status"] == "inconclusive":
            pending.append(current["revision"])
            continue
        if pending:
            gaps.append(dict(after_revision=previous["revision"] if previous else None,
                             before_revision=current["revision"], revisions=pending))
        failed = current["status"] == "lost"
        if previous and (previous["status"] == "lost") != failed:
            if failed:
                kind = "relapse" if lost_before else "loss"
            else:
                kind = "recovery"
            transitions.append(dict(kind=kind, from_revision=previous["revision"],
                                    to_revision=current["revision"], unmeasured_revisions=pending))
        lost_before = lost_before or failed
        pending = []
        previous = current
    if pending:
        gaps.append(dict(after_revision=previous["revision"] if previous else None,
                         before_revision=None, revisions=pending))
    return transitions, gaps


def _review_revision(matrix, revision, baseline, requirements, adapter, destination):
    if matrix is None:
        return None, "unmeasured", "No matrix was supplied for this revision."
    # An unverifiable run must leave no replay that could be mistaken for this commit's evidence.
    with TemporaryDirectory(dir=destination.parent) as temporary:
        replay = Path(temporary) / "replay"
        try:
            current = build_snapshot(matrix, replay, allow_controls_only=True, adapter=adapter)
            if current["application_revision"] != revision:
                return None, "revision-mismatch", "The verified matrix identifies a different application commit."
            result = review_paths(baseline, current, "application-revision", requirements)
        except FileNotFoundError:
            return None, "missing-evidence", "The matrix or one of its required evidence files is missing."
        except OSError:
            return None, "unreadable-evidence", "The matrix or one of its required files could not be read."
        except ValueError:
            return None, "invalid-evidence", "The matrix or its evidence failed verification against the frozen run."
        replay.rename(destination)
    return result, None, None


def write_series(manifest_path, store, baseline_name, requirements, output, *, adapter=None):
    """Build a self-contained report. Only comparable observations can bracket a change."""
    from .release_series_report import render

    validate_requirements(requirements)
    baseline, baseline_replay = load_baseline(store, baseline_name)
    pin = baseline["application_revision"]
    entries = _read_manifest(Path(manifest_path), pin)
    output = Path(output).absolute()
    if output.exists() or output.resolve().is_relative_to(Path(store).resolve()):
        raise ValueError("Choose a fresh report directory outside the baseline store")
    output.parent.mkdir(parents=True, exist_ok=True)
    paths = [dict(requirement, observations=[]) for requirement in requirements["paths"]]
    revisions = []

    def add_revision(revision, label, directory, result, code=None, issue=None):
        verdict = result["verdict"] if result else "inconclusive"
        revisions.append(dict(revision=revision, label=label, verdict=verdict, exit_code=EXIT_CODES[verdict],
                              replay_href=f"{directory}/index.html" if result else None))
        for index, path in enumerate(paths):
            if result:
                observation = _observation(result["paths"][index], revision, label, directory)
            else:
                observation = dict(revision=revision, label=label, status="inconclusive", reason_codes=[code],
                                   issues=[issue], fixture_qualified=None, verified_success=None, evidence=[])
            path["observations"].append(observation)

    with TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "series"
        (stage / "baseline").mkdir(parents=True)
        shutil.copyfile(baseline_replay, stage / "baseline" / "index.html")
        add_revision(pin, baseline_name, "baseline", review_paths(baseline, baseline, "unchanged", requirements))
        for index, (revision, label, matrix) in enumerate(entries, 1):
            directory = f"revision-{index}"
            result, code, issue = _review_revision(matrix, revision, baseline, requirements, adapter, stage / directory)
            add_revision(revision, label, directory, result, code, issue)
        for path in paths:
            path["transitions"], path["unmeasured_intervals"] = _path_changes(path["observations"])
        latest = revisions[-1]
        report = dict(version=1, name=requirements["name"], application=requirements["application"],
                      baseline_name=baseline_name, baseline_revision=pin, revisions=revisions, paths=paths,
                      verdict=latest["verdict"], exit_code=latest["exit_code"])
        (stage / "series.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (stage / "index.html").write_text(render(report), encoding="utf-8")
        stage.rename(output)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", type=Path, help="ordered revision manifest, with paths relative to it")
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, help="trusted local Python registration for an external app")
    parser.add_argument("--output", type=Path, required=True, help="fresh directory for the portable series")
    args = parser.parse_args(argv)
    try:
        from .suite_adapters import load_registration

        adapter = load_registration(args.adapter) if args.adapter else None
        result = write_series(args.series, args.store, args.baseline, json.loads(args.requirements.read_bytes()),
                              args.output, adapter=adapter)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        print(f"Release series failed · {exc}", file=sys.stderr)
        return 2
    print(f'{result["verdict"]} at {result["revisions"][-1]["revision"]} · {args.output / "index.html"}')
    return result["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
