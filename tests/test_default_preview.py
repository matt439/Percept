from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from percept import default_preview as study
from percept.benchmark import save
from percept.default_preview_brief import decision
from percept.default_preview_evidence import read_pairs
from percept.draft_wrap import read


WIDTHS = (375, 393)
PATHS = tuple(product(("reference", "narrow", "full"), ("coverage", "top-to-bottom")))


def public_paths():
    recovered = dict(
        count_citations=[dict(step=2)], label_evidence=dict(draft_changed=True, click=dict(step=3)),
        recovered=True, actual_route="native", policy_passed=True,
    )
    return {width: [dict(profile=p, search=s, ordinary=deepcopy(recovered), revised=deepcopy(recovered))
                    for p, s in PATHS] for width in WIDTHS}


class DefaultPreviewTests(TestCase):
    def test_deltas_need_two_readings_and_matching_untreated_inputs(self):
        arms = ("ordinary", "revised")
        codes = {arm: {f"{p}-{s}-native-plus-raised": 0 for p, s in PATHS} for arm in arms}
        fixed = dict.fromkeys(arms, "same-original-inputs")

        def measured(block, trial, placement, code, width, *, rendering, label_arm):
            arm = block.name
            full = trial.profile == "full"
            cost = 0 if full else (8 if arm == "ordinary" else 5)
            undo = cost
            if trial.profile == "narrow" and arm == "ordinary":
                # One search stops before the count, the other after Apply but before reading Undo.
                if trial.search == "coverage":
                    cost = None
                undo = None
            row = dict(browser_version="b", playwright_version="p", fixed_sha256=fixed[arm],
                       looks_to_supported_count=cost, first_read_looks=undo)
            return (row, []), dict(source_preview="original", placement=placement)

        with TemporaryDirectory() as tmp, patch("percept.default_preview_evidence.read_count_trial",
                                                 side_effect=measured):
            block = Path(tmp)
            save(block / "exit-codes.json", codes)
            for pair in read_pairs(block, width=375):
                delta = 0 if pair["profile"] == "full" else -3
                missed_count = (pair["profile"], pair["search"]) == ("narrow", "coverage")
                self.assertEqual(None if missed_count else delta, pair["difference_in_looks_to_supported_count"])
                self.assertEqual(None if pair["profile"] == "narrow" else delta,
                                 pair["difference_in_looks_to_first_undo"])
            fixed["revised"] = "another-original"
            with self.assertRaises(ValueError):
                read_pairs(block, width=375)

    def test_each_width_runs_the_same_six_searches_on_both_declared_previews(self):
        pairs = [dict(profile=p, search=s) for p, s in PATHS]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "study"
            with (patch.object(study, "_toolchain", return_value={}),
                  patch("percept.preview_comparison._toolchain", return_value={}),
                  patch("percept.undo_placement.subprocess.run") as launch,
                  patch.object(study, "read_pairs", return_value=pairs),
                  patch.object(study, "write_brief") as write_brief,
                  redirect_stdout(StringIO())):
                launch.return_value.returncode = 0
                study.run(root / "decklab", "fixture-python", output, jobs=1)
                conditions = []
                for call in launch.call_args_list:
                    command = call.args[0]
                    self.assertEqual(command[2], "percept.decklab")
                    flags = dict(zip(command[3::2], command[4::2]))
                    width = int(flags["--viewport-width"])
                    arm = Path(flags["--output"]).parent.name
                    expected = {"ordinary": ("ordinary", "current"), "revised": ("short", "beside-actions")}
                    self.assertEqual(expected[arm], (flags["--apply-label"], flags["--count-placement"]))
                    for flag, value in (("--rendering", "default"), ("--layout", "native-plus-raised"),
                                        ("--task", "undo-routes"), ("--draft-reader", "word-following"),
                                        ("--draft-wrap", "native")):
                        self.assertEqual(value, flags[flag])
                    p, s = flags["--policy"], flags["--scan-strategy"]
                    self.assertEqual(output / f"w{width}-default" / arm / f"{p}-{s}-native-plus-raised",
                                     Path(flags["--output"]))
                    conditions.append((width, arm, (p, s)))
                self.assertCountEqual(conditions, product(WIDTHS, ("ordinary", "revised"), PATHS))
                for width in WIDTHS:
                    block = output / f"w{width}-default"
                    frozen = read(block, "frozen-inputs.json")
                    self.assertEqual(([width, 852], [width / 2, 426], 40),
                                     (frozen["viewport_css_px"], frozen["fixation_css_px"], frozen["max_looks"]))
                    self.assertEqual(12, read(block, "measurement.json")["qualified_episodes"])
                rebuilt = root / "rebuilt"
                study.replay(output, rebuilt)
                write_brief.assert_called_with(rebuilt, {width: pairs for width in WIDTHS})
                # Substituting another width's otherwise valid declaration invalidates the experiment.
                (output / "w393-default" / "frozen-inputs.json").write_bytes(
                    (output / "w375-default" / "frozen-inputs.json").read_bytes())
                with self.assertRaises(ValueError):
                    study.replay(output, root / "mixed")

    def test_shared_preview_requires_citations_apply_recipient_and_actual_restoration(self):
        data = public_paths()
        self.assertEqual("use-revised", decision(data)["status"])
        for missing in (dict(count_citations=[]), dict(label_evidence=dict(draft_changed=True, click=None)),
                        dict(label_evidence=dict(draft_changed=False, click=dict(step=3))),
                        dict(actual_route=None), dict(recovered=False)):
            with self.subTest(missing=missing):
                changed = deepcopy(data)
                changed[393][0]["revised"].update(missing)
                self.assertEqual("keep-ordinary", decision(changed)["status"])
        full = next(path for path in data[375] if path["profile"] == "full")
        full["revised"]["policy_passed"] = False
        self.assertEqual("keep-ordinary", decision(data)["status"])
        data[393][0]["ordinary"]["recovered"] = False
        self.assertEqual("inconclusive", decision(data)["status"])

    def test_missing_width_or_duplicate_path_cannot_stand_in_for_the_other_control(self):
        data = public_paths()
        with self.assertRaises(ValueError):
            decision({375: data[375]})
        data[393][-1] = deepcopy(data[393][-2])
        with self.assertRaises(ValueError):
            decision(data)
