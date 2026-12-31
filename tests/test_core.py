import datetime as dt
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agent import config, generator, indexer, validator
from agent import history as hist
from agent.schedule_gate import should_run, target_hour

REPO = Path(__file__).resolve().parent.parent

GOOD_PY = '''===TITLE===
Two Sum With A Hash Map
===SUMMARY===
Find two indices that add up to a target.
===CODE===
```python
"""Problem: two sum. Approach: hash map. Time O(n). Space O(n)."""
def two_sum(nums, target):
    seen = {}
    for i, n in enumerate(nums):
        if target - n in seen:
            return [seen[target - n], i]
        seen[n] = i
    return []

if __name__ == "__main__":
    assert two_sum([2, 7, 11, 15], 9) == [0, 1]
    assert two_sum([1], 5) == []
    print("All tests passed")
```
'''

BAD_PY = GOOD_PY.replace("[0, 1]", "[9, 9]")


class ScheduleGateTests(unittest.TestCase):
    def test_target_hour_is_deterministic_and_in_window(self):
        d = dt.date(2026, 12, 7)
        h = target_hour(d, "me/repo", 6, 22)
        self.assertEqual(h, target_hour(d, "me/repo", 6, 22))
        self.assertTrue(6 <= h < 22)

    def test_hours_vary_across_days(self):
        hours = {target_hour(dt.date(2026, 12, 1) + dt.timedelta(days=i), "x", 6, 22) for i in range(30)}
        self.assertGreater(len(hours), 3)

    def test_should_run_logic(self):
        d = dt.date(2026, 12, 7)
        h = target_hour(d, "s", 6, 22)
        before = dt.datetime(2026, 12, 7, h - 1, 30, tzinfo=dt.timezone.utc) if h > 0 else None
        after = dt.datetime(2026, 12, 7, 23, 0, tzinfo=dt.timezone.utc)
        if before:
            self.assertFalse(should_run({"last_run_date": None}, "s", 6, 22, before))
        self.assertTrue(should_run({"last_run_date": None}, "s", 6, 22, after))       # catch-up
        self.assertFalse(should_run({"last_run_date": "2026-12-07"}, "s", 6, 22, after))  # done today


class ParserTests(unittest.TestCase):
    def test_parse_strips_fences(self):
        s = generator.parse_response(GOOD_PY)
        self.assertEqual(s.title, "Two Sum With A Hash Map")
        self.assertNotIn("```", s.code)

    def test_parse_rejects_garbage(self):
        with self.assertRaises(generator.ParseError):
            generator.parse_response("here is some code lol")

    def test_slugify(self):
        self.assertEqual(generator.slugify("Two Sum: Hash Map!"), "two-sum-hash-map")
        self.assertEqual(generator.slugify("???"), "snippet")


class ValidatorTests(unittest.TestCase):
    def test_python_pass_fail_and_hygiene(self):
        ok, _ = validator.validate("python", generator.parse_response(GOOD_PY).code)
        self.assertTrue(ok)
        ok, msg = validator.validate("python", generator.parse_response(BAD_PY).code)
        self.assertFalse(ok)
        self.assertIn("AssertionError", msg)
        self.assertFalse(validator.validate("python", "def f(:\n  pass")[0])
        self.assertFalse(validator.validate("python", "print('no tests')")[0])

    def test_python_timeout(self):
        with mock.patch.object(validator, "TIMEOUT_SECONDS", 1):
            ok, msg = validator.validate("python", "assert True\nwhile True:\n    pass\n")
        self.assertFalse(ok)
        self.assertIn("Timed out", msg)

    def test_secrets_not_visible_to_generated_code(self):
        code = "import os\nassert 'LLM_API_KEY' not in os.environ\nassert 'GITHUB_TOKEN' not in os.environ\n"
        with mock.patch.dict(os.environ, {"LLM_API_KEY": "secret", "GITHUB_TOKEN": "secret"}):
            self.assertTrue(validator.validate("python", code)[0])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_javascript(self):
        good = 'const assert = require("node:assert");\nassert.strictEqual(1 + 1, 2);\n'
        self.assertTrue(validator.validate("javascript", good)[0])
        self.assertFalse(validator.validate("javascript", good.replace("2)", "3)"))[0])
        self.assertFalse(validator.validate("javascript", "const x = ;")[0])


class ConfigTests(unittest.TestCase):
    def _load(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.yaml"
            p.write_text(text)
            return config.load_config(p)

    def test_shipped_curriculum_is_valid(self):
        cfg = config.load_config(REPO / "curriculum.yaml")
        self.assertEqual(len(cfg.tracks), 2)

    def test_reports_all_errors(self):
        bad = """
tracks:
  - {name: Bad Name, language: cobol, folder: ../x, start: nope, end: 2027-01-01, topics: []}
"""
        with self.assertRaises(config.ConfigError) as cm:
            self._load(bad)
        msg = str(cm.exception)
        for fragment in ("name must", "language must", "folder must", "start and end", "topics must"):
            self.assertIn(fragment, msg)

    def test_rejects_bad_target_repo(self):
        text = """
tracks:
  - {name: a, language: python, folder: a, start: 2026-01-01, end: 2026-02-01,
     topics: [t], target_repo: not-a-repo}
"""
        with self.assertRaises(config.ConfigError):
            self._load(text)


class IndexerTests(unittest.TestCase):
    def test_updates_between_markers_only(self):
        history = {"tracks": {"t": {"done": [{"date": "2026-12-07", "topic": "x", "title": "A|B", "url": "p.py"}]}}}
        with tempfile.TemporaryDirectory() as d:
            readme = Path(d) / "README.md"
            readme.write_text("top\n<!-- SNIPPET-INDEX:START -->\nold\n<!-- SNIPPET-INDEX:END -->\nbottom\n")
            self.assertTrue(indexer.update_readme(readme, history))
            text = readme.read_text()
            self.assertIn("top", text); self.assertIn("bottom", text)
            self.assertIn("A\\|B", text); self.assertNotIn("old", text)
            self.assertFalse(indexer.update_readme(readme, history))   # idempotent


class EndToEndTests(unittest.TestCase):
    """Whole run with the LLM mocked: no network, no API key."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        for name in ("curriculum.yaml", "README.md"):
            shutil.copy(REPO / name, self.tmp)
        (Path(self.tmp) / "data").mkdir()
        shutil.copy(REPO / "data" / "history.json", Path(self.tmp) / "data")
        self.env = mock.patch.dict(os.environ, {
            "AGENT_ROOT": self.tmp, "FORCE": "1", "AGENT_TODAY": "2026-12-07"}, clear=False)
        self.env.start()
        os.environ.pop("GITHUB_TOKEN", None); os.environ.pop("GITHUB_REPOSITORY", None)

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp)

    def _run(self, replies):
        from agent import main
        with mock.patch.object(generator, "generate", side_effect=replies) as m:
            code = main.run()
        return code, m.call_count

    def _history(self):
        return json.loads((Path(self.tmp) / "data" / "history.json").read_text())

    def test_success_path(self):
        code, calls = self._run([GOOD_PY])
        self.assertEqual((code, calls), (0, 1))
        files = list((Path(self.tmp) / "snippets" / "dsa-python").glob("*.py"))
        self.assertEqual(len(files), 1)
        self.assertIn("2026-12-07-two-sum-with-a-hash-map.py", files[0].name)
        self.assertIn("AI-generated", files[0].read_text())
        h = self._history()
        self.assertEqual(h["last_run_date"], "2026-12-07")
        self.assertEqual(h["tracks"]["dsa-python"]["done"][0]["topic"], "two-sum-with-hash-map")
        self.assertIn("two-sum-with-a-hash-map", (Path(self.tmp) / "README.md").read_text().lower().replace(" ", "-"))
        self.assertIn("(AI-generated)", (Path(self.tmp) / "commit_message.txt").read_text())

    def test_retry_then_success(self):
        code, calls = self._run([BAD_PY, GOOD_PY])
        self.assertEqual((code, calls), (0, 2))
        self.assertEqual(len(self._history()["tracks"]["dsa-python"]["done"]), 1)

    def test_all_attempts_fail_commits_nothing(self):
        code, calls = self._run([BAD_PY, "garbage", BAD_PY])
        self.assertEqual((code, calls), (0, 3))
        self.assertFalse((Path(self.tmp) / "snippets" / "dsa-python").exists())
        h = self._history()
        self.assertIsNone(h["last_run_date"])
        self.assertEqual(h["tracks"]["dsa-python"]["failures"], {"two-sum-with-hash-map": 1})

    def test_topic_skipped_after_repeated_failures_and_order_advances(self):
        self._run([BAD_PY] * 3)
        self._run([BAD_PY] * 3)
        code, _ = self._run([GOOD_PY])
        done = self._history()["tracks"]["dsa-python"]["done"]
        self.assertEqual(done[0]["topic"], "valid-parentheses-with-stack")

    def test_no_active_track_stops_without_llm_call(self):
        os.environ["AGENT_TODAY"] = "2030-01-01"
        code, calls = self._run([])
        self.assertEqual((code, calls), (0, 0))


if __name__ == "__main__":
    unittest.main()
