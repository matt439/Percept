import unittest

from percept.auradream_policy import AuraBrowser, CAPTION_TASKS, GalleryCaptionPolicy, GalleryCaptionRowPolicy
from percept.core import Box, Episode
from percept.demo import BASELINE, load_persona


def bin_scene(requested_x=430, *, below=True, ambiguous=False, clickable_name=False):
    other_x = 590 if requested_x == 430 else 430
    controls = []
    text = []
    for x, label in ((requested_x, "Lighthouse"), (other_x, "Harbour")):
        width = 140
        controls.append({"bounds": dict(x=x, y=158, width=width, height=184), "disabled": False})
        word = dict(x=x+10, y=345 if below else 315, width=72, height=16)
        text.append(dict(source_node=label, font_css_px=16, words=[dict(text=label, source_index=0, box=word)]))
        if clickable_name:
            controls.append({"bounds": dict(x=word["x"] - 2, y=word["y"] - 1, width=76, height=18),
                             "disabled": False, "label": label})
    if ambiguous:
        controls.append(controls[0].copy())
    return dict(width=960, height=720, controls=controls, text=text, target_sources=["Lighthouse"])


class GalleryCaptionPolicyTest(unittest.TestCase):
    def start(self, scene, task, *, full=False, policy_type=GalleryCaptionPolicy):
        adapter = AuraBrowser(task, lambda operation, **data: scene)
        episode = Episode(adapter, load_persona(BASELINE), 0, full_view=full)
        policy = policy_type(task)
        policy.stage = 1  # Bin has already opened in this unit fixture.
        return episode, policy

    def test_paid_look_above_a_read_caption_obtains_current_thumbnail_ref(self):
        episode, policy = self.start(bin_scene(), CAPTION_TASKS[0])
        look = policy.next(episode.view)
        self.assertEqual("look", look["type"])
        episode.apply(look)
        self.assertEqual(1, episode.private_metrics["looks_before_target_read"])
        caption = next(r for r in episode.view["observed_regions"] if r["observed_text_chunks"] == ["Lighthouse"])
        self.assertEqual("none", caption["pointer_permission"])
        next_look = policy.next(episode.view)
        self.assertEqual("look", next_look["type"])
        self.assertLess(next_look["point_css_px"]["y"], caption["bounds_css_px"]["y"])
        episode.apply(next_look)
        click = policy.next(episode.view)
        self.assertEqual("pointer", click["type"])
        self.assertEqual(episode.view["view_id"], click["view_id"])
        thumbnail = next(r for r in episode.view["observed_regions"] if r["ref"] == click["perceived_ref"])
        self.assertIsNone(thumbnail["observed_text_chunks"])
        self.assertTrue(Box(430, 158, 140, 184).contains(**click["point_css_px"]))

    def test_labelled_or_adjacent_thumbnail_in_either_order(self):
        for task, x in zip(CAPTION_TASKS, (430, 590)):
            for below in (False, True):
                with self.subTest(task=task, below=below):
                    episode, policy = self.start(bin_scene(x, below=below), task, full=True)
                    click = policy.next(episode.view)
                    self.assertEqual("pointer", click["type"])
                    self.assertTrue(Box(x, 158, 140, 184).contains(**click["point_css_px"]))
                    self.assertEqual(0, episode.private_metrics["looks_before_target_read"])

    def test_search_continues_after_an_ambiguous_or_misaligned_caption(self):
        ambiguous = bin_scene(ambiguous=True)
        misaligned = bin_scene()
        misaligned["text"][0]["words"][0]["box"]["x"] += 85
        for scene in (ambiguous, misaligned):
            episode, policy = self.start(scene, CAPTION_TASKS[0], full=True)
            self.assertEqual("look", policy.next(episode.view)["type"])

    def test_same_word_from_an_unrelated_source_is_not_a_target_read(self):
        scene = bin_scene()
        scene["target_sources"] = ["other"]
        episode, _ = self.start(scene, CAPTION_TASKS[0], full=True)
        self.assertNotIn("target_read_evidence", episode.private_metrics)

    def test_paid_reading_gives_current_ref_for_clickable_name(self):
        task = "gallery-caption-action"
        self.assertIn(task, CAPTION_TASKS)
        episode, policy = self.start(bin_scene(clickable_name=True), task)
        first = policy.next(episode.view)
        self.assertEqual("look", first["type"])
        episode.apply(first)
        self.assertEqual(1, episode.private_metrics["looks_before_target_read"])
        click = policy.next(episode.view)
        self.assertEqual(("pointer", episode.view["view_id"]), (click["type"], click["view_id"]))
        recipient = next(r for r in episode.view["observed_regions"] if r["ref"] == click["perceived_ref"])
        self.assertEqual(["Lighthouse"], recipient["observed_text_chunks"])
        self.assertTrue(Box(438, 344, 76, 18).contains(**click["point_css_px"]))

    def test_capture_only_button_label_cannot_select_requested_image(self):
        task = "gallery-caption-action-reversed"
        self.assertIn(task, CAPTION_TASKS)
        scene = bin_scene(590, clickable_name=True)
        scene["text"] = [row for row in scene["text"] if row["source_node"] != "Lighthouse"]
        episode, policy = self.start(scene, task, full=True)
        self.assertNotIn("target_read_evidence", episode.private_metrics)
        self.assertEqual("look", policy.next(episode.view)["type"])

    def test_row_inspection_pays_to_read_an_unlabelled_neighbour_on_either_side(self):
        for x in (312, 565):
            for clickable in (False, True):
                with self.subTest(x=x, clickable=clickable):
                    episode, policy = self.start(bin_scene(x, clickable_name=clickable),
                                                 "gallery-caption-action-reversed", policy_type=GalleryCaptionRowPolicy)
                    episode.apply(policy.next(episode.view))
                    shown = episode.view["observed_regions"]
                    self.assertEqual([["Harbour"]], [r["observed_text_chunks"] for r in shown if r["observed_text_chunks"]])
                    unread = next(r for r in shown if r["reading_availability"] == "look_again")
                    point = Box(**unread["bounds_css_px"]).centre()
                    self.assertNotIn("target_read_evidence", episode.private_metrics)
                    look = policy.next(episode.view)
                    self.assertEqual(("look", dict(zip(("x", "y"), point))), (look["type"], look["point_css_px"]))
                    episode.apply(look)
                    self.assertEqual(2, episode.private_metrics["looks_before_target_read"])
                    if not clickable:
                        above_caption = policy.next(episode.view)
                        self.assertEqual("look", above_caption["type"])
                        episode.apply(above_caption)
                    click = policy.next(episode.view)
                    self.assertEqual(("pointer", episode.view["view_id"]), (click["type"], click["view_id"]))
                    target = next(r for r in episode.view["observed_regions"] if r["ref"] == click["perceived_ref"])
                    self.assertEqual(["Lighthouse"] if clickable else None, target["observed_text_chunks"])
                    expected = Box(x+8, 344, 76, 18) if clickable else Box(x, 158, 140, 184)
                    self.assertTrue(expected.contains(**click["point_css_px"]))

    def test_row_inspection_still_requires_the_named_target_in_the_new_view(self):
        scene = bin_scene(565, clickable_name=True)
        scene["text"][0]["words"][0]["text"] = "Lookout"
        episode, policy = self.start(scene, "gallery-caption-action-reversed", policy_type=GalleryCaptionRowPolicy)
        episode.apply(policy.next(episode.view))
        episode.apply(policy.next(episode.view))
        self.assertTrue(any(r["observed_text_chunks"] == ["Lookout"] for r in episode.view["observed_regions"]))
        self.assertEqual("look", policy.next(episode.view)["type"])
        self.assertNotIn("target_read_evidence", episode.private_metrics)

    def test_unread_region_in_another_row_does_not_change_the_coverage_search(self):
        scene = bin_scene(565)
        scene["text"][0]["words"][0]["box"]["y"] += 28
        task = "gallery-caption-action-reversed"
        episode, row_search = self.start(scene, task, policy_type=GalleryCaptionRowPolicy)
        baseline = GalleryCaptionPolicy(task)
        baseline.stage = 1
        first = row_search.next(episode.view)
        self.assertEqual(baseline.next(episode.view), first)
        episode.apply(first)
        self.assertEqual(baseline.next(episode.view), row_search.next(episode.view))


if __name__ == "__main__":
    unittest.main()
