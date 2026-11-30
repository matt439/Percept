"""Select release requirements from the measured paths in a saved baseline."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .history import CONDITION, _issues, compare_snapshots
from .history_store import _file_digest, load_baseline
from .release_review import _witness, validate_requirements
from .replay import _script_json


def catalog(snapshot):
    """Return each reviewable outcome and its replay witness, retaining qualified misses."""
    check = compare_snapshots(snapshot, snapshot, "unchanged")
    if check["verdict"] != "unchanged":
        raise ValueError(f"Select a qualified, input-stable baseline. {_issues(check)}")
    options = []
    for episode in snapshot["episodes"]:
        condition = {key: episode[key] for key in CONDITION}
        if episode.get("recovery_condition") is not None:
            condition["recovery_condition"] = episode["recovery_condition"]
        labels = [None, *(m["label"] for m in episode["milestones"])]
        for index, milestone in enumerate(labels):
            suffix = f"m{index}" if index else "complete"
            option_id = f'{episode["ordinal"]}-{episode["side"]}:{suffix}'
            name = f'{episode["task_title"]} · {milestone or "Independent completion"} ({option_id})'
            path = dict(name=name, **condition)
            if milestone is not None:
                path["milestone"] = milestone
            verified, href = _witness(episode, milestone, "baseline")
            if verified is None:
                reason = "The supporting replay evidence is unavailable."
            elif not verified:
                reason = "The baseline did not establish this outcome."
            elif milestone is None:
                reason = "The independent evaluator verified completion."
            else:
                reason = "The baseline verified this milestone."
            options.append(dict(id=option_id, path=path, established=verified is True, href=href, reason=reason))
    return options


def select_requirements(snapshot, name, picks):
    """Select by baseline-local option ID; an optional '=name' gives the path a release-specific title."""
    options = {option["id"]: option for option in catalog(snapshot)}
    paths, seen = [], set()
    for pick in picks:
        option_id, named, title = pick.partition("=")
        if option_id not in options:
            raise ValueError(f"Unknown baseline option {option_id!r}. Inspect this baseline to list its paths.")
        if option_id in seen:
            raise ValueError(f"Option {option_id} was selected more than once.")
        option = options[option_id]
        if not option["established"]:
            raise ValueError(f'{option_id}: {option["reason"]}')
        path = dict(option["path"])
        if named:
            path["name"] = title
        paths.append(path)
        seen.add(option_id)
    document = dict(name=name, application=snapshot["application"], paths=paths)
    validate_requirements(document)
    return document


def _fresh_output(path, store):
    output = Path(path).resolve()
    if output.exists() or output.is_relative_to(Path(store).resolve()):
        raise ValueError("Choose a fresh output outside the baseline store.")
    output.parent.mkdir(exist_ok=True, parents=True)
    return output


def write_selector(snapshot, baseline_name, replay, options, output):
    """Publish the selector and a verified copy of its standalone replay together."""
    data = dict(baseline_name=baseline_name, application=snapshot["application"],
                application_revision=snapshot["application_revision"], options=options)
    template = Path(__file__).with_name("release_selection.html").read_text(encoding="utf-8")
    with TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp) / "selector"
        directory = staging / "baseline"
        directory.mkdir(parents=True)
        copied = directory / "index.html"
        shutil.copyfile(replay, copied)
        if _file_digest(copied) != snapshot["replay_sha256"]:
            raise ValueError("Baseline replay changed during export.")
        html = template.replace("__SELECTION_DATA__", _script_json(data), 1)
        (staging / "index.html").write_text(html, encoding="utf-8")
        staging.rename(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    inspect = subcommands.add_parser("inspect", help="list paths, outcomes and evidence in a saved baseline")
    inspect.add_argument("--output", type=Path, help="fresh directory for a portable interactive selector and replay")
    export = subcommands.add_parser("export", help="write selected paths for percept.history review")
    export.add_argument("--output", required=True, type=Path, help="new requirements JSON file")
    export.add_argument("--name", required=True, help="release requirements title")
    export.add_argument("--pick", action="append", required=True, metavar="ID[=NAME]",
                        help="one established option from inspect; repeat for each required outcome")
    for command in (inspect, export):
        command.add_argument("--store", required=True, type=Path, help="directory of named baselines")
        command.add_argument("--baseline", required=True, help="saved baseline name")
    args = parser.parse_args(argv)
    try:
        snapshot, replay = load_baseline(args.store, args.baseline)
        if args.command == "export":
            document = select_requirements(snapshot, args.name, args.pick)
            output = _fresh_output(args.output, args.store)
            with output.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(document, indent=2, ensure_ascii=False) + "\n")
            print(output)
        else:
            options = catalog(snapshot)
            print(f"Baseline replay: {replay}")
            for option in options:
                path = option["path"]
                condition = " / ".join(path[key] for key in (*CONDITION, "recovery_condition") if key in path)
                label = path.get("milestone", "Independent completion")
                anchor = "  #" + option["href"].split("#", 1)[1] if option["href"] else ""
                print(f'{option["id"]}  {condition}  {label}  {option["reason"]}{anchor}')
            if args.output:
                output = _fresh_output(args.output, args.store)
                write_selector(snapshot, args.baseline, replay, options, output)
                print(output / "index.html")
        return 0
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.exit(2, f"Baseline selection failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
