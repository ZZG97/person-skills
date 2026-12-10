"""Regression tests for tab aging without contacting Chrome."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "housekeeping",
    Path(__file__).resolve().parent.parent
    / "skills/use-agent-chrome/scripts/agent-chrome-housekeeping.py",
)
housekeeping = importlib.util.module_from_spec(spec)
spec.loader.exec_module(housekeeping)

WEEK = 604800
ENDPOINT = "http://127.0.0.1:9222"
RULE = {
    "businessTabIdleSeconds": WEEK,
    "disposableLocations": ["https://login.example.com/login"],
    "protectedPorts": [5900],
}


class TabPruningTests(unittest.TestCase):
    def setUp(self):
        self.pages = {"a": "about:blank", "b": "https://example.com/dashboard"}
        self.closed = []
        self.connected = set()
        for name, replacement in {
            "list_pages": lambda endpoint: self.pages.copy(),
            "has_clients": lambda ports: bool(set(ports) & self.connected),
            "browser_request": lambda endpoint, route: self.closed.append(route.rsplit("/", 1)[1]),
        }.items():
            patcher = patch.object(housekeeping, name, side_effect=replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        output = redirect_stdout(io.StringIO())
        self.output = output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def prune(self, now, prior=None, apply=True, rule=RULE):
        return housekeeping.prune_tabs("browser", ENDPOINT, rule, prior or {}, 3600, apply, now)

    def test_expires_at_seven_days_even_below_max_tabs(self):
        baseline = self.prune(100)
        self.assertEqual(baseline["b"]["since"], 100)
        self.prune(100 + WEEK - 1, baseline)
        self.assertEqual(self.closed, [])
        self.prune(100 + WEEK, baseline)
        self.assertEqual(self.closed, ["b"])

    def test_busy_cdp_preserves_age_of_unchanged_targets(self):
        baseline = self.prune(100)
        self.connected.add(9222)
        self.pages["c"] = "https://example.com/short-task"
        busy = self.prune(100 + WEEK, baseline)
        self.assertEqual(busy["b"], baseline["b"])
        self.assertEqual(busy["c"]["since"], 100 + WEEK)
        self.assertEqual(self.closed, [])
        self.connected.clear()
        del self.pages["c"]
        self.prune(100 + WEEK + 1, busy)
        self.assertEqual(self.closed, ["b"])

    def test_human_protection_renews_observation(self):
        baseline = self.prune(100)
        self.connected.add(5900)
        busy = self.prune(100 + WEEK, baseline)
        self.connected.clear()
        self.prune(100 + WEEK + 1, busy)
        self.assertEqual(busy["b"]["since"], 100 + WEEK)
        self.assertEqual(self.closed, [])

    def test_automation_connection_rechecked_before_mutation(self):
        baseline = self.prune(100)
        with patch.object(housekeeping, "has_clients", side_effect=[False, False, False, True]):
            busy = self.prune(100 + WEEK, baseline)
        self.assertEqual(busy["b"], baseline["b"])
        self.assertEqual(self.closed, [])

    def test_navigation_and_recreated_targets_restart_age(self):
        baseline = self.prune(100)
        self.pages["b"] += "?new=1"
        self.pages["c"] = "https://example.com/dashboard"
        now = 100 + WEEK
        observed = self.prune(now, baseline)
        self.assertEqual(observed["b"]["since"], now)
        self.assertEqual(observed["c"]["since"], now)
        self.assertEqual(self.closed, [])

    def test_never_closes_last_page_even_if_chrome_still_lists_a_closing_target(self):
        self.pages = {"a": "https://example.com/one", "b": "https://example.com/two"}
        self.prune(WEEK, self.prune(0))
        self.assertEqual(self.closed, ["a"])

    def test_fast_rule_remains_independent_and_business_is_opt_in(self):
        self.pages.update({"c": "https://login.example.com/login?redirect=1", "d": "about:blank",
                           "e": "chrome://settings"})
        rule = {**RULE, "maxTabs": 2}
        after_hour = self.prune(3600, self.prune(0, rule=rule), rule=rule)
        self.assertCountEqual(self.closed, ["c", "d"])
        self.assertIn("b", after_hour)
        self.assertNotIn("e", after_hour)
        self.assertNotIn("b", self.prune(WEEK, after_hour, rule={"maxTabs": 2}))

    def test_dry_run_reports_eligible_without_changing_browser_or_saved_ages(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict("os.environ", {"XDG_STATE_HOME": temp}):
            registry = Path(temp) / "registry.json"
            registry.write_text(json.dumps({
                "version": 1,
                "browsers": {"browser": {"backendHost": "127.0.0.1", "backendPort": 9222}},
            }))
            policy = {"tabs": {"browser": RULE}}
            with patch.object(housekeeping, "reap_daemons") as reap, \
                    patch.object(housekeeping.time, "monotonic", side_effect=[100, 100 + WEEK]):
                housekeeping.sweep(registry, policy, dry_run=False)
                state, = Path(temp).glob("agent-chrome-housekeeping/*.json")
                baseline = state.read_bytes()
                housekeeping.sweep(registry, policy, dry_run=True)
                self.assertFalse(reap.call_args.args[-1])
                self.assertEqual(state.read_bytes(), baseline)
        self.assertIn("reason=business-age eligible", self.output.getvalue())
        self.assertEqual(self.closed, [])


if __name__ == "__main__":
    unittest.main()
