from copy import deepcopy
import unittest

from percept.core import Episode
from percept.demo import BASELINE, NARROW, load_persona
from percept.preview_height_evidence import _reading_evidence
from percept.reading_benchmark import ReadingScene


def preview():
    def line(source, first, text, x, y):
        words = []
        for offset, word in enumerate(text.split()):
            width = 10 * len(word)
            words.append(dict(text=word, source_index=first + offset, box=dict(x=x, y=y, width=width, height=20)))
            x += width + 5
        return dict(source_node=source, words=words, font_css_px=20)
    return dict(width=375, height=852, controls=[], text=[
        line(0, 0, "98 open", 211, 580), line(0, 2, "slots", 76, 610),
        line(1, 0, "slots", 170, 420)])


class PreviewHeightEvidenceTests(unittest.TestCase):
    def test_citations_identify_the_source_as_well_as_the_projected_words(self):
        capture = preview()
        ep = Episode(ReadingScene(capture), load_persona(BASELINE), full_view=True)
        regions = ep.view["observed_regions"]

        def cite(i):
            return {"view_id": ep.view["view_id"], "ref": regions[i]["ref"]}

        claim = dict(question_key="slots", value=98, evidence=[cite(0), cite(1)])
        step = dict(view=ep.view, action={"answer_items": [claim]})
        cited, partial, rejected = _reading_evidence(capture, "full", [step], [1], 1)
        self.assertFalse(partial)
        self.assertFalse(rejected)
        self.assertEqual([dict(step=1, **cite(i), chunks=[label]) for i, label in enumerate(["98 open", "slots"])],
                         cited)
        claim["evidence"][1] = cite(2)  # Same displayed text, from the unrelated label.
        with self.assertRaisesRegex(ValueError, "three measured status words"):
            _reading_evidence(capture, "full", [step], [1], 1)
        _, _, rejected = _reading_evidence(capture, "full", [step], [], 1)
        self.assertEqual(98, rejected[0]["value"])
        self.assertEqual(cite(2)["ref"], rejected[0]["citations"][-1]["ref"])
        self.assertIn("consecutive", rejected[0]["reason"])

    def test_a_partial_reading_requires_an_admitted_look_at_the_status(self):
        capture = preview()
        ep = Episode(ReadingScene(capture), load_persona(NARROW))
        steps = []
        for n, (x, y) in enumerate([(190, 430), (92, 620)], 1):
            action = dict(schema_version="0.1", kind="action", type="look", action_id=f"action-{n:08x}",
                          view_id=ep.view["view_id"], point_css_px=dict(x=x, y=y), dwell_ms=250)
            view = ep.view
            steps.append(dict(view=view, action=action, receipt=ep.apply(action)))
        steps.append(dict(view=ep.view, action={"answer_items": []}))
        self.assertIn(["slots"], [r["observed_text_chunks"] for r in steps[1]["view"]["observed_regions"]])
        cited, partial, rejected = _reading_evidence(capture, "narrow", steps, [], None)
        self.assertFalse(cited)
        self.assertFalse(rejected)
        self.assertEqual([(3, ["slots"])], [(c["step"], c["chunks"]) for c in partial])
        edited = deepcopy(steps)
        edited[2]["view"]["observed_regions"][0]["observed_text_chunks"] = ["98 open slots"]
        with self.assertRaisesRegex(ValueError, "projected reading at step 3"):
            _reading_evidence(capture, "narrow", edited, [], None)


if __name__ == "__main__":
    unittest.main()
