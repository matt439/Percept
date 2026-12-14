from copy import deepcopy
import unittest

from percept.bin_caption_evidence import _first_caption, _geometry, _input_contexts, placement_decision
from percept.bin_return_seed import LABELS


def box(x, y, w, h):
    return dict(x=x, y=y, width=w, height=h)


def placement_fixture(placement):
    rows = []
    for i, caption in enumerate(LABELS):
        x, y = i % 2 * 160, i // 2 * 160 + 10
        rows.append(dict(id=i + 1, caption=caption, image=box(x, y, 160, 100),
                         label=box(x + 8, y + 50, 74, 22), word=box(x + 10, y + 52, 70, 16)))
    original = dict(rows=rows, grid=box(0, 10, 320, 400), start=100, maximum=1200)
    geometry = deepcopy(original)
    overlay = placement == "overlay"
    if not overlay:
        for row in geometry["rows"]:
            for field in ("label", "word"):
                row[field]["y"] += 50
    word = geometry["rows"][0]["word"]
    image_id = 1 if overlay else None
    click = dict(x=45, y=word["y"] + 8, trusted=True, opened_id=image_id,
                 recipient=dict(role="image" if overlay else "other", id=image_id))
    controls = dict(caption="Harbour", id=1, image_id=image_id, visible=True, word=word, input=click,
                    recipient="image" if overlay else "plain", covered_excluded=True, clipped_excluded=True,
                    clipped_word=dict(word, y=5), restored=True)
    return dict(caption_placement=placement, original_geometry=original, geometry=geometry,
                treatment=dict(caption_controls=controls))


class BinCaptionEvidenceTests(unittest.TestCase):
    def test_caption_qualification_uses_unchanged_images_actual_words_and_input(self):
        for placement in ("overlay", "below"):
            _geometry(placement_fixture(placement), placement)
        for mutate in (lambda s: s["geometry"]["rows"][1]["image"].update(y=30),
                       lambda s: s["geometry"]["rows"][1]["word"].update(x=45),
                       lambda s: s["treatment"]["caption_controls"]["input"].update(opened_id=1),
                       lambda s: s["treatment"]["caption_controls"]["clipped_word"].update(y=15)):
            with self.subTest(mutation=mutate):
                summary = placement_fixture("below")
                mutate(summary)
                with self.assertRaises(ValueError):
                    _geometry(summary, "below")

    def test_first_post_close_reading_is_paid_and_at_the_measured_scrolled_word(self):
        geometry = dict(start=100, grid=box(0, 10, 320, 400),
                        rows=[dict(caption="Lighthouse", word=box(40, 170, 70, 16))])
        look = dict(view=dict(view_id="v2", budgets=dict(looks_remaining=9)),
                    action=dict(type="look", action_id="a2", view_id="v2", point_css_px=dict(x=60, y=130)),
                    receipt=dict(status="applied", action_id="a2", view_id="v2", new_view_id="v3"))
        view = dict(view_id="v3", budgets=dict(looks_remaining=8), fixation_css_px=dict(x=60, y=130),
                    observed_regions=[dict(observed_text_chunks=["Lighthouse"], bounds_css_px=box(38, 119, 74, 20))])
        steps = [{}, dict(look, view=dict(look["view"], observed_regions=[])), dict(view=view)]
        contexts = [None, (150, 10), (150, 10)]
        self.assertEqual(_first_caption(steps, 1, "Lighthouse", geometry, contexts), 3)
        with self.assertRaisesRegex(ValueError, "visible bin caption"):
            _first_caption(steps, 1, "Lighthouse", geometry, [None, (100, 10), (100, 10)])
        with self.assertRaisesRegex(ValueError, "charged look"):
            view["budgets"]["looks_remaining"] = 9
            _first_caption(steps, 1, "Lighthouse", geometry, contexts)

    def test_no_effect_wheel_still_needs_a_matching_native_scroll_witness(self):
        geometry = dict(start=100, maximum=1200, grid=box(0, 10, 320, 400))
        wheel = dict(trusted=True, x=50, y=27, dx=0, dy=144, before=100, after=100,
                     grid_y_before=10, grid_y_after=10)
        summary = dict(geometry=geometry, clicks=[], scrolls=[wheel])
        step = dict(action=dict(type="scroll", at_css_px=dict(x=50, y=27), delta_x_css_px=0,
                                delta_y_css_px=144), receipt=dict(status="no_effect"))
        self.assertEqual(_input_contexts(summary, [step]), ([(100, 10)], []))
        with self.assertRaisesRegex(ValueError, "wheel input"):
            _input_contexts(dict(summary, scrolls=[dict(wheel, dy=45)]), [step])
        with self.assertRaisesRegex(ValueError, "no corresponding"):
            _input_contexts(summary, [])

    def test_outside_wheel_finding_requires_range_and_an_unambiguous_projected_button_to_name_it(self):
        geometry = dict(start=100, maximum=400, grid=box(100, 10, 320, 400))
        wheel = dict(trusted=True, x=50, y=27, dx=0, dy=144, before=100, after=100,
                     grid_y_before=10, grid_y_after=10)
        button = dict(perceived_affordance="button_like", pointer_permission="click_and_hover",
                      geometry_quality="rounded", observed_text_chunks=["Generate"], bounds_css_px=box(35, 20, 50, 40))
        step = dict(action=dict(type="scroll", at_css_px=dict(x=50, y=27), delta_x_css_px=0, delta_y_css_px=144),
                    receipt=dict(status="no_effect"), view=dict(observed_regions=[button]))
        summary = dict(geometry=geometry, clicks=[], scrolls=[wheel])
        outside = _input_contexts(summary, [step])[1]
        self.assertEqual(outside, [dict(step=1, x=50, y=27, dy=144, offset=100, remaining=300,
                                       button_label="Generate")])
        step["view"]["observed_regions"].append(dict(button, observed_text_chunks=None))
        self.assertIsNone(_input_contexts(summary, [step])[1][0]["button_label"])
        geometry["maximum"] = 100
        self.assertEqual(_input_contexts(summary, [step])[1], [])

    def test_farther_gain_requires_preservation_of_adjacent_recovery(self):
        def record(success, looks):
            return dict(recovered=success, looks_after_close=looks)

        trials = {"fixed-overlay": record(True, 11), "fixed-below": record(True, 8),
                  "farther-overlay": record(False, None), "farther-below": record(True, 16)}
        decision, comparisons = placement_decision(trials)
        self.assertEqual(decision, "below")
        self.assertIsNone(comparisons["farther"]["below_minus_overlay_looks"])
        self.assertEqual(comparisons["fixed"]["below_minus_overlay_looks"], -3)
        trials["fixed-below"] = record(False, None)
        self.assertEqual(placement_decision(trials)[0], "open")
