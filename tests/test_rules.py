import json
import os
import unittest

from agent_gates import rules as R
from tests.helpers import GateCase, rule

EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")


class ValidateTest(unittest.TestCase):
    def test_valid_rule(self):
        self.assertEqual(R.validate({"rules": [rule()]}), [])

    def test_missing_why_and_bad_severity(self):
        r = rule(severity="fatal")
        del r["why"]
        problems = R.validate({"rules": [r]})
        self.assertTrue(any("why" in p for p in problems))
        self.assertTrue(any("severity" in p for p in problems))

    def test_duplicate_ids(self):
        self.assertTrue(any("duplicate" in p for p in R.validate({"rules": [rule(), rule()]})))

    def test_unknown_check_type(self):
        p = R.validate({"rules": [rule(check={"type": "magic"})]})
        self.assertTrue(any("check.type" in x for x in p))

    def test_check_required_fields(self):
        p = R.validate({"rules": [rule(check={"type": "file_fresh", "path": "x"})]})
        self.assertTrue(any("max_age_hours" in x for x in p))

    def test_applies_patterns(self):
        r = rule(applies=["delete-*"])
        self.assertTrue(R.applies(r, "delete-files"))
        self.assertFalse(R.applies(r, "send-mailing"))
        self.assertTrue(R.applies(rule(applies=["*"]), "anything"))

    def test_shipped_examples_are_valid(self):
        for name in os.listdir(EXAMPLES):
            path = os.path.join(EXAMPLES, name, ".gates", "rules.json")
            if os.path.exists(path):
                with open(path, encoding="utf-8") as fh:
                    self.assertEqual(R.validate(json.load(fh)), [], name)


class YamlTest(GateCase):
    def test_yaml_rules_if_available(self):
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("PyYAML not installed")
        self.write(".gates/rules.yaml",
                   "rules:\n  - id: Y-01\n    severity: stop\n    applies_to: [act]\n"
                   "    check: {type: file_exists, path: ok.flag}\n"
                   "    why: test\n    text: need flag\n")
        self.assertEqual(self.run_cli("before", "act")[0], 2)
        self.write("ok.flag", "1")
        self.assertEqual(self.run_cli("before", "act")[0], 0)


if __name__ == "__main__":
    unittest.main()
