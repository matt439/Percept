from unittest import TestCase
from unittest.mock import patch

from percept.footer_count_evidence import read_pairs


class FooterCountEvidenceTests(TestCase):
    def test_pair_requires_same_starting_footer_and_both_controls(self):
        def geometry():
            return dict(footer_before_grouping_sha256="matching-footer", buttons={"Apply": [16, 796, 343, 44]})

        pair = dict(geometry={arm: geometry() for arm in ("current", "together")})
        for arm in ("current", "together"):
            pair[arm] = dict(boxes=dict(native=[16, 744, 86, 44], secondary=[16, 444, 86, 44])), []
        with patch("percept.footer_count_evidence.read_preview_pairs", return_value=[pair]):
            self.assertEqual([pair], read_pairs("study", 375, "default"))
            together = pair["geometry"]["together"]
            together["footer_before_grouping_sha256"] = "different-footer"
            with self.assertRaisesRegex(ValueError, "same measured footer"):
                read_pairs("study", 375, "default")
            together["footer_before_grouping_sha256"] = "matching-footer"
            pair["together"][0]["boxes"]["secondary"][1] += 1
            with self.assertRaisesRegex(ValueError, "Undo placements"):
                read_pairs("study", 375, "default")
