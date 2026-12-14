from copy import deepcopy
import unittest

from percept.count_placement_geometry import _geometry, _verify_label_change


def box(x, y, width, height):
    return dict(x=x, y=y, width=width, height=height)


def line(source, words, x, y, *, first=0, font=20):
    result = []
    for index, text in enumerate(words.split(), first):
        width = 8 * len(text)
        result.append(dict(source_index=index, text=text, box=box(x, y, width, 24)))
        x += width + 4
    return dict(source_node=source, font_css_px=font, words=result)


def preview(beside, font=20, apply_label="Apply"):
    top = 686 if beside else 553
    first_button = 582 if beside else 692
    status_text = ("1 of 99 cards outside the command", "zone. 98 open slots (38 lands, 60", "spells).")
    if font == 16:
        status_text = ("1 of 99 cards outside the command zone. 98", "open slots (38 lands, 60 spells).")
    status = []
    offset = 0
    for index, words in enumerate(status_text):
        status.append(line(6 if beside else 3, words, 16, top + 3 + index * 30, first=offset, font=font))
        offset += len(status[-1]["words"])
    controls = [dict(label=label, bounds=bounds, disabled=False) for label, bounds in (
        ("×", box(323, 115, 44, 44)), ("Cancel", box(16, first_button, 343, 44)),
        ("Preview draft", box(16, first_button + 52, 343, 44)), (apply_label, box(16, 796, 343, 44)))]
    title = [line(0, "Build", 16, 122), line(1, "×", 340, 125), line(2, "Marwyn,", 16, 190)]
    label_width = 8 * sum(map(len, apply_label.split())) + 4 * (len(apply_label.split()) - 1)
    buttons = [line(i + (3 if beside else 4), c["label"], x, c["bounds"]["y"] + 10, font=font * .9375)
               for i, (c, x) in enumerate(zip(controls[1:], (163.5, 137.5, 187.5 - label_width / 2)))]
    buttons[-1]["source_node"] = 7
    rows = title + (buttons[:2] + status if beside else status + buttons[:2]) + buttons[-1:]
    capture = dict(width=375, height=852, dpr=2, scope="open dialog", controls=controls, text=rows)
    sample = dict(status=box(16, top, 343, 30 * len(status)), font=f"{font}px / 30px Figtree", font_css_px=font,
                  immediately_before_apply=beside, buttons=[dict(text=c["label"], **c["bounds"]) for c in controls],
                  words=[dict(text=w["text"], **w["box"]) for row in status for w in row["words"]])
    return capture, sample


def trial(arm, font=20, label_arm="short"):
    apply_label = {"short": "Apply", "ordinary": "Use this draft"}[label_arm]
    original, before = preview(False, font, apply_label)
    actual, after = preview(arm == "beside-actions", font, apply_label)
    proof = dict(arm=arm, original=before, actual=after, qualified=True, other_dom_unchanged=True)
    apply = actual["controls"][-1]["bounds"]
    click = dict(recipient="draft-apply", label=apply_label, pointer_index=1, x=187, y=818)
    label = dict(arm=label_arm, original="Use this draft", actual=apply_label, bounds=apply, activation=None)
    label_words = actual["text"][-1]["words"]
    first, last = (label_words[index]["box"] for index in (0, -1))
    apply_words = dict(first, width=last["x"] + last["width"] - first["x"])
    phrase = after["words"][8:11]
    x, y = min(w["x"] for w in phrase), phrase[0]["y"]
    slots = box(x, y, max(w["x"] + w["width"] for w in phrase) - x,
                phrase[-1]["y"] + phrase[-1]["height"] - y)
    labels = dict(apply=dict(bounds=apply_words, font_css_px=font * .9375, clipped=False, lines=1),
                  slots=dict(bounds=slots, font_css_px=font, clipped=False, lines=len({w["y"] for w in phrase})))
    native = dict(words=after["words"], padding_inline_css_px=0, padding_inline_end_css_px=0)
    summary = dict(count_placement={"preview": proof, "route-proof-native-preview": deepcopy(proof)},
                   draft_wrap=dict(preview=dict(actual=native)),
                   apply_label=label, rendering=dict(actual=dict(labels=labels)),
                   treatment=dict(route_probes=dict(native=dict(apply_label=dict(label, activation=click)))))
    row = dict(boxes=dict(native=box(16, 744, 86, 44)))
    return original, actual, summary, row


class CountPlacementGeometryTests(unittest.TestCase):
    def test_grouped_footer_needs_one_unclipped_line_in_the_capture_and_label_probe(self):
        orig, actual, summary, row = trial("beside-actions")
        for proof in summary["count_placement"].values():
            proof["arm"] = "beside-actions-together"
            proof["actual"]["count_clip_bounds"] = proof["actual"]["status"].copy()
            proof["footer_before_grouping"] = deepcopy(proof["actual"])
        measured = _geometry(orig, actual, summary, row, "beside-actions-together")
        self.assertEqual(["98 open slots"], measured["count_lines"])
        self.assertFalse(measured["count_clipped"])

        for field, value in (("lines", 2), ("clipped", True), ("bounds", box(0, 0, 10, 10))):
            altered = deepcopy(summary)
            altered["rendering"]["actual"]["labels"]["slots"][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "clipping bounds"):
                _geometry(orig, actual, altered, row, "beside-actions-together")
        # A clipping ancestor that hides part of the last word invalidates a positive browser verdict.
        for proof in summary["count_placement"].values():
            slots = measured["count_words"][-1]
            clip = proof["actual"]["count_clip_bounds"]
            clip["width"] = slots["x"] + slots["width"] - clip["x"] - 1
        with self.assertRaisesRegex(ValueError, "clipping bounds"):
            _geometry(orig, actual, summary, row, "beside-actions-together")

        orig, actual, summary, row = trial("beside-actions", font=16)
        for proof in summary["count_placement"].values():
            proof["arm"] = "beside-actions-together"
        with self.assertRaisesRegex(ValueError, "one line"):
            _geometry(orig, actual, summary, row, "beside-actions-together", rendering="default")

    def test_default_font_preserves_split_count_with_each_declared_apply_label(self):
        for arm, label_arm in (("current", "ordinary"), ("beside-actions", "short")):
            args = trial(arm, font=16, label_arm=label_arm)
            measured = _geometry(*args, arm, rendering="default", label_arm=label_arm)
            count, qualifier, slots = measured["count_words"]
            self.assertLess(count["y"], qualifier["y"])
            self.assertEqual(qualifier["y"], slots["y"])
            with self.assertRaises(ValueError):
                _geometry(*args, arm, rendering="enlarged", label_arm=label_arm)
            _, _, summary, _ = args
            probe = summary["treatment"]["route_probes"]["native"]
            probe["apply_label"]["activation"]["label"] = "Cancel"
            with self.assertRaises(ValueError):
                _geometry(*args, arm, rendering="default", label_arm=label_arm)

    def test_shortening_the_button_must_start_from_the_same_ordinary_preview(self):
        ordinary, _ = preview(False, font=16, apply_label="Use this draft")
        short, _ = preview(False, font=16, apply_label="Apply")
        bounds = ordinary["controls"][-1]["bounds"]
        _verify_label_change(ordinary, ordinary, bounds, "ordinary")
        _verify_label_change(ordinary, short, bounds, "short")
        with self.assertRaises(ValueError):
            _verify_label_change(short, short, bounds, "short")
        short["text"][0]["words"][0]["box"]["x"] += 1
        with self.assertRaises(ValueError):
            _verify_label_change(ordinary, short, bounds, "short")

    def test_each_preview_capture_must_match_the_declared_width(self):
        original, actual, summary, row = trial("beside-actions")
        original["width"] = actual["width"] = 393
        _geometry(original, actual, summary, row, "beside-actions", width=393)
        for capture in (original, actual):
            capture["width"] = 375
            with self.assertRaisesRegex(ValueError, "393 px preview"):
                _geometry(original, actual, summary, row, "beside-actions", width=393)
            capture["width"] = 393

    def test_reports_measured_count_and_buttons_in_each_preview(self):
        for arm, y, preview_button_y in (("current", 586, 744), ("beside-actions", 719, 634)):
            with self.subTest(arm=arm):
                geometry = _geometry(*trial(arm), arm)
                self.assertEqual([("98", y), ("open", y), ("slots", y)],
                                 [(w["text"], w["y"]) for w in geometry["count_words"]])
                self.assertEqual(preview_button_y, geometry["buttons"]["Preview draft"]["y"])
                self.assertEqual(796, geometry["buttons"]["Apply"]["y"])

    def test_separate_sources_or_another_copy_cannot_substantiate_the_count(self):
        for corruption in ("split", "duplicate"):
            original, actual, summary, row = trial("beside-actions")
            sample_line = next(line for line in actual["text"] if any(w["text"] == "98" for w in line["words"]))
            if corruption == "split":
                sample_line["source_node"] += 10
            else:
                actual["text"].append(line(19, "98 open slots", 16, 420))
            with self.subTest(corruption=corruption), self.assertRaises(ValueError):
                _geometry(original, actual, summary, row, "beside-actions")

    def test_fresh_native_probe_must_capture_the_same_placement_as_the_policy(self):
        original, actual, summary, row = trial("beside-actions")
        summary["count_placement"]["route-proof-native-preview"]["actual"]["status"]["y"] -= 12
        with self.assertRaises(ValueError):
            _geometry(original, actual, summary, row, "beside-actions")

    def test_moved_status_matches_the_width_of_the_action_row(self):
        original, actual, summary, row = trial("beside-actions")
        for proof in summary["count_placement"].values():
            proof["actual"]["status"]["width"] -= 16
        with self.assertRaises(ValueError):
            _geometry(original, actual, summary, row, "beside-actions")

    def test_both_fixtures_must_preserve_the_rest_of_the_dialog(self):
        original, actual, summary, row = trial("beside-actions")
        for proof in summary["count_placement"].values():
            proof["other_dom_unchanged"] = False
        with self.assertRaises(ValueError):
            _geometry(original, actual, summary, row, "beside-actions")

    def test_consistent_measurements_of_an_unchanged_count_do_not_qualify_the_moved_arm(self):
        original, actual, summary, row = trial("current")
        for proof in summary["count_placement"].values():
            proof["arm"] = "beside-actions"
            proof["actual"]["immediately_before_apply"] = True
        with self.assertRaises(ValueError):
            _geometry(original, actual, summary, row, "beside-actions")
