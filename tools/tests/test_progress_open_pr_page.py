import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import progress


class OpenPrProgressPageTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(hasattr(progress, "open_pr_progress_section"),
                        "open-PR progress rendering must be available")

    def test_estimate_is_shown_in_html_and_json_data(self):
        estimate = {"available": True, "generated_at": "2026-11-10T00:00:00Z",
                    "baseline": {"done": 2, "total": 10, "percent": 20.0},
                    "potential": {"done": 4, "total": 10, "percent": 40.0},
                    "pull_requests": {"open": 8, "included": 6, "excluded": 2},
                    "excluded_reasons": {"conflict": 2}}
        html = progress.summary({"done": 0, "total": 0, "percent": 0, "groups": []},
                                {"done": 0, "total": 0, "percent": 0, "groups": [], "extra": []},
                                open_pr_progress=estimate)
        self.assertIn("Baseline: 20.0% (2/10)", html)
        self.assertIn("combined open PR estimate: <strong>40.0% (4/10)</strong>", html)
        self.assertIn("6 of 8 open PRs included; 2 excluded (2 conflict)", html)
        data = progress.site_data({"percent": 0, "groups": []}, {"percent": 0, "groups": []}, None, estimate)
        self.assertEqual(data["open_pr_progress"], estimate)

    def test_estimate_identifies_whole_tree_baseline_for_filtered_report(self):
        libraries = progress.summarize([{"name": "A", "done": 0, "todo": 1},
                                        {"name": "B", "done": 1, "todo": 0}])
        selected = progress.select_libraries(libraries, ["A"])
        estimate = {"available": True, "generated_at": "now", "base_sha": "a" * 40,
                    "baseline": {"done": 1, "total": 2, "percent": 50.0},
                    "potential": {"done": 2, "total": 2, "percent": 100.0},
                    "pull_requests": {"open": 1, "included": 1, "excluded": 0}}
        progress.validate_open_pr_progress(estimate)
        html = progress.summary(selected, dict(progress.summarize([]), extra=[]), open_pr_progress=estimate)
        self.assertIn("<th>Total</th><th>0</th><th>1</th><th>0.0%</th>", html)
        self.assertIn("Open PR estimate for all libraries", html)
        self.assertIn(f'Baseline at <code>{estimate["base_sha"]}</code>: 50.0% (1/2)', html)
        self.assertIn("100.0% (2/2)", html)
        self.assertNotIn("Current: 50.0%", html)
        estimate["base_sha"] = "<base&>"
        self.assertIn("&lt;base&amp;&gt;", progress.open_pr_progress_section(estimate)[1])

    def test_unavailable_estimate_does_not_change_current_progress(self):
        estimate = {"available": False, "generated_at": "2026-11-10T00:00:00Z", "reason": "API unavailable"}
        html = progress.open_pr_progress_section(estimate)[1]
        self.assertIn("Estimate unavailable", html)
        self.assertIn("current progress above is unchanged", html)

    def test_estimate_validation_rejects_inconsistent_counts(self):
        estimate = {"available": True, "generated_at": "now",
                    "baseline": {"done": 2, "total": 1, "percent": 50},
                    "potential": {"done": 0, "total": 0, "percent": 0},
                    "pull_requests": {"open": 1, "included": 2, "excluded": 0}}
        with self.assertRaisesRegex(ValueError, "done must not exceed total"):
            progress.validate_open_pr_progress(estimate)


if __name__ == "__main__":
    unittest.main()
