"""Preserve complete, independently qualified pairs when continuing a frozen suite."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .benchmark import save
from .history_store import _file_digest
from .suite_types import SuiteCase


SIDES = ("baseline", "candidate")


def case_plan(case):
    scenario = case.scenario
    return dict(scenario=scenario.id, task=case.task.id, baseline=case.task.baseline, candidate=case.candidate,
                profile=case.profile, scan_strategy=case.scan_strategy, rendering=case.rendering, control=case.control,
                **({"route_priority": scenario.route_priority} if scenario.route_priority else {}),
                **({"control_for": scenario.control_for} if scenario.control_for else {}),
                **({"recovery_condition": case.recovery_condition} if case.recovery_condition else {}))


def load_frozen(previous):
    previous = Path(previous).resolve(strict=True)
    path = previous / "frozen-inputs.json"
    if path.resolve() != path:
        raise ValueError("Expected frozen inputs inside the previous suite directory")
    frozen = json.loads(path.read_bytes())
    required = ("application", "application_revision", "input_sha256", "toolchain", "max_looks")
    if (not isinstance(frozen, dict) or frozen.get("version") != 2 or not isinstance(frozen.get("pairs"), list)
            or any(key not in frozen for key in required)):
        raise ValueError("Expected version 2 frozen suite inputs and a pair plan")
    return frozen


def frozen_cases(frozen, adapter):
    try:
        cases = []
        for plan in frozen["pairs"]:
            scenario = adapter.scenarios[plan["scenario"]]
            case = SuiteCase(scenario, plan["profile"], plan["rendering"], plan["scan_strategy"],
                             recovery_condition=plan.get("recovery_condition"))
            if (case.profile not in case.task.profiles or case.rendering not in case.task.renderings
                    or case.strategy not in case.task.strategies or case_plan(case) != plan):
                raise ValueError("A frozen condition differs from the registered task")
            cases.append(case)
        return tuple(cases)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("The frozen plan has a missing or unknown condition") from exc


def pair_directory(number, case):
    suffix = f"-{case.recovery_condition}" if case.recovery_condition else ""
    return f"pair-{number + 1:03}-{case.scenario.id}{suffix}"


def _files(directory):
    """Hash all fixture files and reject links, including outside-directory evidence."""
    if directory.resolve(strict=True) != directory or not directory.is_dir():
        raise ValueError("Expected a local episode directory without links")
    result = {}
    for path in sorted(directory.rglob("*")):
        if path.resolve(strict=True) != path:
            raise ValueError("An episode contains linked evidence")
        if path.is_file():
            result[path.relative_to(directory).as_posix()] = _file_digest(path)
    return result


def _record_path(directory):
    return directory.with_suffix(".complete.json")


def _publish_record(directory, record):
    path = _record_path(directory)
    temporary = path.with_suffix(".tmp")
    save(temporary, record)
    temporary.replace(path)


def finish_episode(directory, relative, returncode, frozen_sha256):
    # A fixture can fail before making any files. Such an episode is rerun.
    if directory.is_dir():
        record = dict(directory=relative, returncode=returncode, files=_files(directory),
                      frozen_sha256=frozen_sha256, origin=str(directory))
        _publish_record(directory, record)


def _stage_pair(previous, output, folder, frozen_sha256, spec, read):
    """Read the copied bytes so a changing source cannot qualify a different copy."""
    from .suite_matrix import compare

    records = {}
    with TemporaryDirectory(prefix=".resume-", dir=output) as temporary:
        staging = Path(temporary) / folder
        rows = []
        for side in SIDES:
            relative = f"{folder}/{side}"
            source = previous / relative
            checkpoint = _record_path(source)
            if checkpoint.resolve(strict=True) != checkpoint:
                raise ValueError("The episode completion record is linked")
            record = json.loads(checkpoint.read_bytes())
            if (not isinstance(record, dict) or record.get("frozen_sha256") != frozen_sha256
                    or record.get("directory") != relative or type(record.get("returncode")) is not int
                    or not isinstance(record.get("origin"), str) or not record["origin"]):
                raise ValueError("The episode completion record does not match its frozen inputs")
            if _files(source) != record.get("files"):
                raise ValueError("Episode files differ from their completed measurements")
            destination = staging / side
            shutil.copytree(source, destination, symlinks=True)
            if _files(destination) != record["files"]:
                raise ValueError("Episode files changed while they were copied")
            rows.append(read(destination, relative, spec, side, record["returncode"]))
            _publish_record(destination, record)
            records[side] = dict(directory=relative, origin=record["origin"])
        pair = compare(spec, *rows, stable=True)
        if not (pair["control_expectation_met"] if spec.control else pair["comparable"]):
            raise ValueError("The saved pair no longer qualifies against its task and frozen conditions")
        staging.rename(output / folder)
    return rows, records


def inventory(previous, output, cases, frozen_sha256, read):
    reused, inventory_rows = {}, []
    for number, spec in enumerate(cases):
        folder = pair_directory(number, spec)
        try:
            rows, episodes = _stage_pair(previous, output, folder, frozen_sha256, spec, read)
        except FileNotFoundError:
            reason = "A completion record or fixture file is missing."
        except (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError) as exc:
            reason = str(exc)
        else:
            inventory_rows.append(dict(pair=number + 1, status="reused", reason="Both episodes requalified.",
                                       episodes=episodes))
            reused.update({(number, side): row for side, row in zip(SIDES, rows)})
            continue
        inventory_rows.append(dict(pair=number + 1, status="rerun", reason=reason,
                                   episodes={side: dict(directory=f"{folder}/{side}") for side in SIDES}))
    save(output / "resume.json", dict(source=str(previous), frozen_sha256=frozen_sha256, pairs=inventory_rows))
    return reused
