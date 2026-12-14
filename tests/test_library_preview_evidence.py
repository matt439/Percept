import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from percept import library_preview_evidence as evidence
from percept.library_preview_evidence import INITIAL, TARGET, _clicks, _title_readings, verified_rows


TITLE = "Synthetic home woodland deck"


def box(x, y, width, height):
    return dict(x=x, y=y, width=width, height=height)


def selection(deck, title):
    return dict(pane_id=deck, pane_title=title, route="#/library?deck=" + deck,
                pressed_ids=[deck], selected_ids=[deck])


def title_step(n, bounds, text, action):
    region = dict(ref=f"ref-{n}", perceived_affordance="button_like", bounds_css_px=bounds,
                  observed_text_chunks=[text], pointer_permission="click_and_hover")
    view = dict(view_id=f"view-{n}", observed_regions=[region], geometry_grid_css_px=4,
                fixation_css_px=dict(x=640, y=426))
    return dict(view=view, action=action, receipt=dict(status="applied"))


class LibraryEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = {INITIAL: dict(label="Preview", title="Woodland Council"),
                     TARGET: dict(label="Preview", title=TITLE, link_bounds=box(100, 300, 200, 80),
                                  title_words=[dict(text=w, **box(103 + 40*i, 310, 32, 20))
                                               for i, w in enumerate(TITLE.split())])}

    def test_first_wrong_no_effect_is_distinct_from_later_correct_click(self):
        control = box(500, 512, 40, 32)
        steps, hits = [], []
        for n, deck in enumerate((INITIAL, TARGET), 1):
            action = dict(type="pointer", operation="click", perceived_ref=f"ref-{n}", point_css_px=dict(x=520, y=528))
            step = title_step(n, control, "Preview", action)
            if n == 1:
                step["receipt"]["status"] = "no_effect"
            steps.append(step)
            event = dict(trusted=True, hit_recipient=True, control_bounds=control, click_index=n,
                         client_x=520, client_y=528, preview_id=deck,
                         row_id=deck, control_label="Preview")
            hits.append(dict(library_event=event, library_after=selection(deck, self.rows[deck]["title"]),
                             x=520, y=528, label="Preview", expected_target=(deck == TARGET)))
        self.assertEqual([INITIAL, TARGET], [c["recipient"] for c in _clicks(steps, hits, self.rows)])
        for change in ("drop", "wrong-pane", "wrong-row", "different-point", "untrusted"):
            with self.subTest(change=change):
                bad = deepcopy(hits)
                if change == "drop":
                    bad.pop(0)
                elif change == "wrong-pane":
                    bad[1]["library_after"]["pane_id"] = INITIAL
                elif change == "wrong-row":
                    bad[1]["library_event"]["row_id"] = INITIAL
                elif change == "different-point":
                    bad[0]["x"] += 4
                else:
                    bad[1]["library_event"]["trusted"] = False
                with self.assertRaises(ValueError):
                    _clicks(steps, bad, self.rows)

    def test_named_button_cannot_supply_its_own_row_title(self):
        title = self.rows[TARGET]
        step = title_step(1, title["link_bounds"], TITLE, dict(type="stop"))
        claim = dict(trace_step=1, view_id="view-1", ref="ref-1", observed_text=TITLE, look=0)
        evidence = {"policy": {"title_readings": [claim]}}
        trial = dict(library_policy="row", condition="full", library_scrolls=[])
        citations, complete = _title_readings([step], trial, evidence, self.rows, None)
        self.assertTrue(complete)
        self.assertEqual(1, citations[0]["step"])
        step["view"]["observed_regions"][0]["bounds_css_px"] = box(100, 380, 200, 35)
        with self.assertRaisesRegex(ValueError, "requested deck title"):
            _title_readings([step], trial, evidence, self.rows, None)
        trial["library_policy"] = "label"
        self.assertEqual(([], False), _title_readings([step], trial, evidence, self.rows, None))

    def test_wrong_first_still_records_a_later_verified_success(self):
        steps, clicks = [], []
        for n, deck in enumerate((INITIAL, TARGET, None), 1):
            action = dict(type="pointer" if deck else "stop")
            steps.append(dict(action=action, receipt={"status": "applied"},
                              view=dict(viewport_css_px={"width": 1280, "height": 852},
                                        fixation_css_px={"x": 640, "y": 426}, budgets={"actions_remaining": 61 - n})))
            if deck:
                clicks.append(dict(step=n, recipient=deck, detail_pane=deck))
        trace = dict(trace=steps, policy={}, metrics=dict(looks=0, actions=3))
        trial = dict(library_layout="original", library_policy="label", condition="full", text_scale=100,
                     viewport_width=1280, viewport_height=852, theme="light", trace="public.json",
                     rendering=dict(width=1280, height=852, dpr=2, root_font_px=16, horizontal_overflow_px=0),
                     policy=dict(metrics=trace["metrics"], stopped=True),
                     proof=dict(actual_clicks=[], before=dict(met=False), after=dict(met=True), passed=False),
                     library_final=selection(TARGET, TITLE))
        with (patch.object(evidence, "_start", return_value=self.rows),
              patch.object(evidence.review, "read_json", return_value=trace),
              patch.object(evidence, "_clicks", return_value=clicks),
              patch.object(evidence, "_title_readings", return_value=([], False))):
            result = evidence._record(Path("."), trial, "original", "label", 100, TITLE)
        self.assertFalse(result["first_correct"])
        self.assertTrue(result["eventual_success"])
        self.assertEqual(2, result["success_step"])

    def test_row_click_needs_title_after_a_scroll_that_moved_the_page(self):
        title = self.rows[TARGET]
        first = title_step(1, title["link_bounds"], TITLE,
                           dict(type="scroll", at_css_px={"x": 150, "y": 320}, delta_x_css_px=0, delta_y_css_px=450))
        second = title_step(2, box(390, 400, 60, 30), "Preview", dict(type="pointer"))
        wheel = dict(x=150, y=320, dx=0, dy=450, moved=True, rows=[dict(title, id=TARGET)])
        trial = dict(library_policy="row", condition="full", library_scrolls=[wheel])
        evidence = {"policy": {"title_readings": [dict(trace_step=1, view_id="view-1", ref="ref-1",
                                                      observed_text=TITLE, look=0)]}}
        with self.assertRaisesRegex(ValueError, "current scroll position"):
            _title_readings([first, second], trial, evidence, self.rows, 2)

    def test_no_click_reports_earlier_title_exposure_after_retained_citation_is_lost(self):
        bounds = self.rows[TARGET]["link_bounds"]
        steps = [title_step(1, bounds, "Synthetic home", dict(type="look")),
                 title_step(2, bounds, TITLE, dict(type="look")),
                 title_step(3, box(400, 210, 100, 30), "Preview", dict(type="stop"))]
        for index, step in enumerate(steps):
            step["view"].update(viewport_css_px={"width": 1280, "height": 852},
                                budgets={"actions_remaining": 60 - index})
        trace = dict(trace=steps, policy={"title_readings": []}, metrics=dict(looks=2, actions=3))
        trial = dict(library_layout="named", library_policy="row", condition="full", text_scale=125,
                     viewport_width=1280, viewport_height=852, theme="light", trace="public.json", library_scrolls=[],
                     rendering=dict(width=1280, height=852, dpr=2, root_font_px=20, horizontal_overflow_px=0),
                     policy=dict(trace["policy"], metrics=trace["metrics"], stopped=True),
                     proof=dict(actual_clicks=[], before=dict(met=False), after=dict(met=False), passed=False),
                     library_final=selection(INITIAL, self.rows[INITIAL]["title"]))
        with (patch.object(evidence, "_start", return_value=self.rows),
              patch.object(evidence.review, "read_json", return_value=trace)):
            result = evidence._record(Path("."), trial, "named", "row", 125, TITLE)
        self.assertEqual("no-click", result["outcome"])
        self.assertEqual("projection", result["title_basis"])
        self.assertEqual(["Synthetic home", TITLE], [r["observed_text"] for r in result["title_evidence"]])
        self.assertTrue(result["title_complete"])
        self.assertEqual(2, result["whole_title_step"])
        with self.assertRaisesRegex(ValueError, "complete title evidence"):
            _title_readings(steps, trial, trace, self.rows, 3)

    def test_matrix_requires_both_layouts_policies_and_text_sizes(self):
        with self.assertRaisesRegex(ValueError, "both Library policies"):
            verified_rows(".", {})
