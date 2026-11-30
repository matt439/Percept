import unittest

from percept.auradream_policy import AuraBrowser, CAPTION_TASKS, GalleryCaptionPolicy
from percept.core import Box, Episode
from percept.demo import BASELINE, load_persona


def bin_scene(requested_x=430, *, below=True, ambiguous=False):
    other_x = 590 if requested_x == 430 else 430
    controls = []
    text = []
    for x, label in ((requested_x, "Lighthouse"), (other_x, "Harbour")):
        width = 140
        controls.append({"bounds": dict(x=x, y=158, width=width, height=184), "disabled": False})
        word = dict(x=x+10, y=345 if below else 315, width=72, height=16)
        text.append(dict(source_node=label, font_css_px=16, words=[dict(text=label, source_index=0, box=word)]))
    if ambiguous:
        controls.append(controls[0].copy())
    return dict(width=960, height=720, controls=controls, text=text, target_sources=["Lighthouse"])


class GalleryCaptionPolicyTest(unittest.TestCase):
    def start(self, scene, task, *, full=False):
        adapter = AuraBrowser(task, lambda operation, **data: scene)
        episode = Episode(adapter, load_persona(BASELINE), 0, full_view=full)
        policy = GalleryCaptionPolicy(task)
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


if __name__ == "__main__":
    unittest.main()
