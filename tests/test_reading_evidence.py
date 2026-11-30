import json
import unittest
from unittest.mock import patch

from percept.browser_policy import LiveBrowser
from percept.core import Episode
from percept.demo import BASELINE, load_persona


# These test captures use the trusted worker format. Only projected observations
# can supply citations to a stop action.
def row(node, words, y=300):
    return dict(source_node=node, font_css_px=20, words=[
        dict(text=text, source_index=index, box=dict(x=x, y=y, width=width, height=20))
        for text, index, x, width in words
    ])


COUNT = [("98", 0, 68, 24), ("open", 1, 97, 45)]
SLOTS = ("slots", 2, 148, 42)
PRIVATE_NODE = 882311


class ReadingEvidenceTest(unittest.TestCase):
    def start(self, rows, *, controls=(), memory_items=8, full=False):
        scene = dict(width=393, height=600, text=rows, controls=controls)
        with patch("percept.browser_policy.exchange", return_value=scene):
            self.browser = LiveBrowser("undo")
        persona = load_persona(BASELINE)
        persona["memory"]["max_items"] = memory_items
        self.ep = Episode(self.browser, persona, full_view=full)
        self.step = 0

    def perform(self, kind, **fields):
        self.step += 1
        return self.ep.apply(dict(schema_version="0.1", kind="action", type=kind,
                                  action_id=f"action-{self.step:08x}", view_id=self.ep.view["view_id"],
                                  **fields))

    def look(self, x):
        return self.perform("look", point_css_px=dict(x=x, y=310), dwell_ms=250)

    def citation(self, *chunks):
        observed = [region for region in self.ep.view["observed_regions"]
                    if region["observed_text_chunks"] == list(chunks)]
        self.assertEqual(1, len(observed))
        return dict(view_id=self.ep.view["view_id"], ref=observed[0]["ref"])

    def stop(self, refs):
        answer = dict(question_key="slots", value=98, evidence=refs)
        return self.perform("stop", report_status="complete", summary="Read the status.",
                            answer_items=[answer], evidence=[])

    def supported(self):
        with patch("percept.browser_policy.exchange") as exchange:
            self.browser.evaluate(self.ep.reports, self.ep.answer_proof, word_evidence=self.ep.answer_word_evidence)
        self.assertEqual(("evaluate",), exchange.call_args.args)
        self.assertEqual({"slots": 98}, exchange.call_args.kwargs["answers"])
        return exchange.call_args.kwargs["slots_supported"]

    def test_retained_and_current_citations_support_consecutive_tokens(self):
        self.start([row(PRIVATE_NODE, COUNT + [SLOTS])])
        self.assertEqual("applied", self.look(196)["status"])
        suffix = self.citation("slots")
        self.ep.retain(suffix)
        self.assertEqual("applied", self.look(120)["status"])
        prefix = self.citation("98 open")
        self.assertEqual([dict(**suffix, text=["slots"])], self.ep.retained_context())
        self.assertEqual("applied", self.stop([prefix, suffix])["status"])
        self.assertTrue(self.supported())
        self.assertEqual(2, self.ep.private_metrics["looks"])

    def test_omitted_token_in_capture_breaks_source_continuity(self):
        # After clipping, the next delivered row from this node starts at 3.
        self.start([row(PRIVATE_NODE, COUNT), row(PRIVATE_NODE, [("slots", 3, 148, 42)])])
        self.look(120)
        prefix = self.citation("98 open")
        self.ep.retain(prefix)
        self.look(196)
        self.assertEqual("applied", self.stop([prefix, self.citation("slots")])["status"])
        self.assertFalse(self.supported())

    def test_gaps_between_chunks_in_one_citation_do_not_support_the_phrase(self):
        # All three rows belong to a single visible control. Only the middle row
        # is out of the fovea during this look.
        bounds = dict(x=30, y=160, width=185, height=185)
        self.start([row(PRIVATE_NODE, COUNT),
                    row(PRIVATE_NODE, [("unread-middle", 2, 80, 85)], y=175),
                    row(PRIVATE_NODE, [("slots", 3, 98, 42)], y=325)],
                   controls=[dict(bounds=bounds, disabled=False)])
        self.look(120)
        ref = self.citation("98 open", "slots")
        self.assertEqual("applied", self.stop([ref])["status"])
        self.assertEqual(("98 open", "slots"), self.ep.answer_proof["slots"])
        self.assertFalse(self.supported())

    def test_neighbouring_text_nodes_in_one_control_do_not_prove_a_phrase(self):
        # The public control label reads as a phrase although the suffix came
        # from a different text node with coincidentally consecutive numbering.
        bounds = dict(x=55, y=296, width=106, height=28)
        self.start([row(PRIVATE_NODE, COUNT), row(PRIVATE_NODE + 1, [("slots", 2, 145, 13)])],
                   controls=[dict(bounds=bounds, disabled=False)])
        self.look(112)
        self.assertEqual("applied", self.stop([self.citation("98 open slots")])["status"])
        self.assertFalse(self.supported())

    def test_compact_control_projection_preserves_missing_words_wraps_and_visual_spacing(self):
        bounds = dict(x=58, y=285, width=110, height=58)
        control = dict(bounds=bounds, disabled=False)
        first = row(PRIVATE_NODE, [("Undo", 0, 66, 30)])
        cases = [
            # A covered middle word is absent from capture. The assembled
            # control must not imply that its two surviving words were adjacent.
            (row(PRIVATE_NODE, [("change", 2, 103, 45)]), ["Undo", "change"]),
            (row(PRIVATE_NODE, [("change", 1, 66, 45)], y=323), ["Undo", "change"]),
            (row(PRIVATE_NODE + 1, [("change", 0, 120, 45)]), ["Undo", "change"]),
            (row(PRIVATE_NODE + 1, [("change", 0, 103, 45)]), ["Undo change"]),
        ]
        for full in (False, True):
            for suffix, expected in cases:
                with self.subTest(full=full, suffix=suffix):
                    self.start([first, suffix], controls=[control], full=full)
                    if not full:
                        self.assertFalse(any(r["observed_text_chunks"] for r in self.ep.view["observed_regions"]))
                        self.assertEqual("applied", self.look(112)["status"])
                    self.citation(*expected)

    def test_same_node_and_indexes_from_different_revisions_do_not_match(self):
        self.start([row(PRIVATE_NODE, COUNT + [SLOTS])])
        self.look(120)
        prefix = self.citation("98 open")
        self.ep.retain(prefix)
        self.browser.revision += 1
        self.assertEqual("stale", self.look(196)["status"])
        self.assertEqual("applied", self.look(196)["status"])
        self.assertEqual("applied", self.stop([prefix, self.citation("slots")])["status"])
        self.assertFalse(self.supported())

    def test_eviction_removes_citation_and_public_context_contains_only_projected_text(self):
        self.start([row(PRIVATE_NODE, COUNT + [SLOTS, ("undisclosed", 3, 350, 40)])], memory_items=1)
        self.look(120)
        evicted = self.citation("98 open")
        self.ep.retain(evicted)
        self.look(196)
        retained = self.citation("slots")
        self.ep.retain(retained)
        self.assertEqual([dict(**retained, text=["slots"])], self.ep.retained_context())
        public = json.dumps([self.ep.view, self.ep.receipts, self.ep.retained_context()])
        for private in (str(PRIVATE_NODE), "source_node", "source_index", "undisclosed"):
            self.assertNotIn(private, public)
        self.assertEqual("rejected", self.stop([evicted, retained])["status"])
        self.assertEqual("applied", self.stop([retained])["status"])
        self.assertFalse(self.supported())


if __name__ == "__main__":
    unittest.main()
