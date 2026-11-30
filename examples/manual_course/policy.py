"""Find the checklist's clear button using the current projection."""
import argparse
import json

from percept.browser_adapter import BrowserAdapter
from percept.browser_policy import CoverageScan
from percept.conformance_policy import exercise
from percept.core import supports_phrase
from percept.demo import BASELINE, run


LABEL = "Clear the ticks"


class ChecklistBrowser(BrowserAdapter):
    """Trusted side of the bridge, including original word provenance."""

    label = LABEL

    def matches_target(self, chunk):
        return False  # Only the original button's own words establish a reading.

    def observe_target_reading(self, view_id, ref, source_words):
        sources = self.scene["target_sources"]
        words = [entry for entry in source_words if entry[1] in sources]
        if supports_phrase(words, self.label.split()):
            return [{"view_id": view_id, "ref": ref}]
        return None

    def evaluate(self, report, proof=None, *, word_evidence=None):
        return self.request("evaluate", claimed_complete=bool(report and report["report_status"] == "complete"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("full", "reference"), required=True)
    parser.add_argument("--scan-strategy", choices=("coverage",), default="coverage")
    parser.add_argument("--conformance", action="store_true")
    args = parser.parse_args()
    browser = ChecklistBrowser()
    if args.conformance:
        result = exercise(browser)
    else:
        result = run(browser, BASELINE, full_view=args.profile == "full", policy=CoverageScan((LABEL,), "", ""))
    print(json.dumps(dict(operation="finish", scan_strategy=args.scan_strategy, result=result)), flush=True)


if __name__ == "__main__":
    main()
