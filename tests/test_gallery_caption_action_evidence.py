from copy import deepcopy
import unittest

from percept.auradream_caption_evidence import _first_selection, caption_action_treatment


def box(x, y, width, height):
    return dict(x=x, y=y, width=width, height=height)


def sample(image_id, caption, x):
    return dict(id=image_id, caption=caption, image=box(x, 20, 80, 80), word=box(x + 4, 103, 42, 16),
                caption_box=box(x + 4, 103, 42, 16), caption_button=None,
                caption_style=dict(font="16px sans-serif", color="black", background="white", padding="0px"),
                word_in_capture=True, clickable_image_in_capture=True)


def measured(action=True, omit=False):
    original = [sample(2, "Lighthouse", 10), sample(1, "Harbour", 110)]
    placed = deepcopy(original)
    layout = "caption-action" if action else "caption-below"
    inputs = []
    for s in placed:
        active = action and not omit
        if active:
            s["caption_button"] = s["caption_box"]
        word = s["word"]
        inputs.append(dict(id=s["id"], caption=s["caption"], x=word["x"] + word["width"]/2,
                           y=word["y"] + word["height"]/2, recipient="caption" if active else "other",
                           trusted=True, opened_id=s["id"] if active else None))
    proof = dict(before=original[0]["word"], after=placed[0]["word"], before_captions=original,
                 after_captions=placed, layout=layout, order=["Lighthouse", "Harbour"],
                 qualified=not omit, reason="requested-activation-absent" if omit else None)
    probe = dict(correct_after=dict(active=[dict(id=2)], bin=[dict(id=1)]),
                 visible_captions=deepcopy(placed), caption_inputs=inputs,
                 policy_bin_captions=deepcopy(placed), policy_selections=[])
    return dict(layout=layout, task="gallery-caption-action", treatment=proof, selection_probe=probe,
                fixture=dict(caption_start=deepcopy(original)), input_witnesses={})


def click(n, bounds, label):
    point = dict(x=bounds["x"] + bounds["width"]/2, y=bounds["y"] + bounds["height"]/2)
    region = dict(ref=f"ref-{n}", perceived_affordance="button_like", pointer_permission="click_and_hover",
                  bounds_css_px=bounds, observed_text_chunks=[label])
    view = dict(view_id=f"view-{n}", observed_regions=[region])
    action = dict(type="pointer", operation="click", point_css_px=point, action_id=f"action-{n}",
                  view_id=view["view_id"], perceived_ref=region["ref"])
    receipt = dict(status="applied", view_id=view["view_id"], action_id=action["action_id"])
    return dict(view=view, action=action, receipt=receipt)


class CaptionActionEvidenceTest(unittest.TestCase):
    def test_both_plain_controls_and_witnessed_activations_are_required(self):
        self.assertEqual((True, False), caption_action_treatment(measured(False)))
        self.assertEqual((True, False), caption_action_treatment(measured()))
        self.assertEqual((False, True), caption_action_treatment(measured(omit=True)))
        s = measured()
        s["selection_probe"]["caption_inputs"][0]["opened_id"] = 1
        self.assertEqual((False, False), caption_action_treatment(s))
        s = measured(False)
        s["selection_probe"]["caption_inputs"][0]["opened_id"] = 2
        self.assertEqual((False, False), caption_action_treatment(s))

    def test_visual_treatment_drift_or_partial_activation_invalidates_the_pair(self):
        for change in ("word", "style", "one button", "frozen start"):
            with self.subTest(change=change):
                s = measured()
                placed = s["treatment"]["after_captions"][0]
                if change == "word":
                    placed["word"]["x"] += 1
                elif change == "style":
                    placed["caption_style"]["font"] = "12px serif"
                elif change == "one button":
                    placed["caption_button"] = None
                else:
                    s["fixture"]["caption_start"].reverse()
                self.assertEqual((False, False), caption_action_treatment(s))

    def test_first_clicked_identity_cannot_be_replaced_by_a_later_requested_opening(self):
        s = measured()
        samples = s["selection_probe"]["policy_bin_captions"]
        steps = [click(1, box(2, 2, 10, 10), "Bin 2"), click(2, samples[1]["caption_button"], "Harbour"),
                 click(3, samples[0]["caption_button"], "Lighthouse")]
        events = s["selection_probe"]["policy_selections"]
        for n, (step, image_id) in enumerate(zip(steps[1:], (1, 2)), 2):
            events.append(dict(**step["action"]["point_css_px"], pointer_index=n, id=image_id,
                               opened_id=image_id, route="caption", trusted=True))
        s["input_witnesses"]["requested_opened"] = dict(**steps[2]["action"]["point_css_px"], pointer_index=3)
        trace = dict(trace=steps)
        first, _ = _first_selection(trace, s, 1, 3)
        self.assertEqual(dict(image="Harbour", route="caption", step=2), first)
        events.pop(0)
        with self.assertRaisesRegex(ValueError, "earlier image click"):
            _first_selection(trace, s, 1, 3)

    def test_a_no_click_path_cannot_hide_an_admitted_image_click(self):
        s = measured(False)
        samples = s["selection_probe"]["policy_bin_captions"]
        steps = [click(1, box(2, 2, 10, 10), "Bin")]
        self.assertEqual((None, None), _first_selection(dict(trace=steps), s, 1, None))
        steps.append(click(2, samples[1]["image"], ""))
        with self.assertRaisesRegex(ValueError, "earlier image click"):
            _first_selection(dict(trace=steps), s, 1, None)
