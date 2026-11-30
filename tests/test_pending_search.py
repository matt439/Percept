import unittest

from percept.pending_search_evidence import _fixture_checks


class OutOfOrderSearchTest(unittest.TestCase):
    def setUp(self):
        requests = [dict(query="Birch", ms=0), dict(query="Cedar", ms=0)]
        responses = [dict(query="Cedar", ms=100, accepted=True),
                     dict(query="Birch", ms=200, accepted=False)]
        correction = dict(query="Cedar", ms=0, trusted=True)

        def state(time, corrected):
            ready = time >= 100
            row = None if corrected else "birch"
            if ready:
                row = "cedar"
            return dict(ms=time, query="Cedar" if corrected else "Birch", focus="query", selection=[0, 5],
                        requests=requests if corrected else requests[:1], inputs=[correction] if corrected else [],
                        responses=[r for r in responses if r["ms"] <= time],
                        clicks=[], opened=None, rows=[row] if row else [], pending=not ready,
                        row_bounds=dict(x=130, y=278, width=140, height=44) if row else None,
                        hit_row=row, pending_label="" if ready else "Searching")

        self.spec = dict(schedule="out-of-order", variant="clear")
        self.record = dict(initial=state(0, False), corrected=state(0, True), disposed=True,
                           checkpoints={str(ms): state(ms, True) for ms in (1, 100, 200)},
                           final=state(200, True))

    def test_original_refresh_cannot_be_accepted_after_correction(self):
        self.assertTrue(all(_fixture_checks(self.spec, self.record).values()))
        self.record["final"]["responses"][-1]["accepted"] = True
        self.assertFalse(_fixture_checks(self.spec, self.record)["responses"])

    def test_require_witness_at_first_cedar_delivery_even_after_early_click(self):
        del self.record["checkpoints"]["100"]
        self.assertFalse(_fixture_checks(self.spec, self.record)["responses"])

    def test_clear_requires_cached_row_to_lose_its_hit_target(self):
        self.record["corrected"]["hit_row"] = "birch"
        self.assertFalse(_fixture_checks(self.spec, self.record)["corrected"])
