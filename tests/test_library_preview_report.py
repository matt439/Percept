from itertools import product
import unittest

from percept.library_preview_report import decide, LAYOUTS, PROFILES, SCALES, SEARCHES


class LibraryDecisionTests(unittest.TestCase):
    def test_eventual_recovery_and_no_click_do_not_qualify_as_correct_first(self):
        rows = [dict(layout=layout, search=search, profile=profile, text_scale=scale,
                     fixtures_qualified=True, first_correct=True, first_click={"step": 1}, eventual_success=True)
                for layout, search, profile, scale in product(LAYOUTS, SEARCHES, PROFILES, SCALES)]
        generic = next(r for r in rows if r["layout"] == "original" and r["search"] == "label")
        generic["first_correct"] = False
        named = next(r for r in rows if r["layout"] == "named" and r["search"] == "row")
        named.update(first_correct=None, first_click=None, eventual_success=False)
        choice = decide(rows)
        self.assertEqual(choice["eligible_by_search"], {"label": ["named"], "row": ["original"]})
        self.assertEqual(choice["totals"]["label"]["original"], dict(correct_first=5, wrong_first=1,
                                                                    no_click=0, eventual_success=6))
        self.assertEqual(choice["totals"]["row"]["named"]["no_click"], 1)
        self.assertTrue(choice["recommendation"].startswith("Neither layout"))
        with self.assertRaises(ValueError):
            decide(rows[:-1] + [rows[0]])
