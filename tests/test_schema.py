import filecmp
import json
import os
import unittest

from agent_gates import rules as R
from agent_gates import schema as S
from tests.helpers import GateCase, rule

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC_SCHEMA = os.path.join(REPO, "schema", "rules.schema.json")


class SchemaFileTest(unittest.TestCase):
    def test_public_and_packaged_schema_are_identical(self):
        self.assertTrue(filecmp.cmp(PUBLIC_SCHEMA, S.SCHEMA_FILE, shallow=False),
                        "schema/rules.schema.json and agent_gates/rules.schema.json differ")

    def test_schema_uses_only_supported_keywords(self):
        self.assertEqual(S.unsupported_keywords(S.load_schema()), [])

    def test_validator_refuses_unknown_keywords(self):
        with self.assertRaises(S.SchemaError):
            S.Validator({"type": "object", "uniqueItems": True})

    def test_schema_check_types_match_code(self):
        enum = S.load_schema()["$defs"]["check"]["properties"]["type"]["enum"]
        self.assertEqual(sorted(enum), sorted(R.CHECK_TYPES))


class ValidatorTest(unittest.TestCase):
    def errs(self, data):
        return R.validate(data)

    def test_error_names_rule_and_field(self):
        p = self.errs({"rules": [rule(check={"type": "file_fresh", "path": "x", "max_age_hours": -1})]})
        self.assertEqual(p, ["rule R-01: check.max_age_hours: must be > 0"])

    def test_unknown_keys_are_reported(self):
        r = rule()
        r["severty"] = "stop"
        self.assertIn("rule R-01: unknown key 'severty'", self.errs({"rules": [r]}))
        self.assertTrue(any("unknown key 'colour'" in x for x in
                            self.errs({"rules": [], "settings": {"colour": 1}})))

    def test_extension_keys_are_allowed(self):
        r = rule(check={"type": "file_exists", "path": "a", "x-note": "ok"})
        r["x-owner"] = "team"
        self.assertEqual(self.errs({"rules": [r], "settings": {"x-anything": [1]}}), [])

    def test_regex_absent_needs_exactly_one_of_path_and_value(self):
        both = rule(check={"type": "regex_absent", "path": "a", "value": "b", "pattern": "x"})
        neither = rule(check={"type": "regex_absent", "pattern": "x"})
        self.assertTrue(any("exactly one of 'path' or 'value'" in x for x in self.errs({"rules": [both]})))
        self.assertTrue(any("exactly one of 'path' or 'value'" in x for x in self.errs({"rules": [neither]})))

    def test_bad_regex_is_reported(self):
        p = self.errs({"rules": [rule(check={"type": "regex_absent", "path": "a", "pattern": "(unclosed"})]})
        self.assertTrue(any("not a valid regular expression" in x for x in p))
        hm = {"hook_map": [{"tool": "Bash", "pattern": "[x", "action": "act"}]}
        self.assertTrue(any("hook_map[0].pattern" in x for x in self.errs({"rules": [], "settings": hm})))

    def test_placeholders_do_not_break_regex_validation(self):
        r = rule(check={"type": "regex_absent", "path": "a", "pattern": r"{name}\d{2,3}"})
        self.assertEqual(self.errs({"rules": [r]}), [])

    def test_command_and_pattern_lists(self):
        ok = rule(check={"type": "command_exit_zero", "command": ["python", "-V"]})
        bad = rule(check={"type": "command_exit_zero", "command": []})
        self.assertEqual(self.errs({"rules": [ok]}), [])
        self.assertTrue(self.errs({"rules": [bad]}))
        lst = rule(check={"type": "regex_absent", "path": "a", "pattern": ["x", "y"]})
        self.assertEqual(self.errs({"rules": [lst]}), [])

    def test_bad_id_and_empty_applies_to(self):
        r = rule(rid="has space", applies=[])
        p = self.errs({"rules": [r]})
        self.assertTrue(any("id" in x and "required form" in x for x in p))
        self.assertTrue(any("applies_to: needs at least 1" in x for x in p))

    def test_python_callable_form(self):
        p = self.errs({"rules": [rule(check={"type": "python", "callable": "checks.py"})]})
        self.assertTrue(any("callable" in x for x in p))

    def test_format_version(self):
        self.assertEqual(self.errs({"format": 1, "rules": []}), [])
        self.assertTrue(self.errs({"format": 2, "rules": []}))


class WarningsTest(unittest.TestCase):
    def test_placeholders_and_no_stop(self):
        w = R.warnings({"rules": [rule(severity="warn", check={"type": "file_exists", "path": "<YOUR_FILE>"})]})
        self.assertTrue(any("<YOUR_FILE>" in x for x in w))
        self.assertTrue(any("no rule is a 'stop'" in x for x in w))

    def test_hook_map_action_without_rule(self):
        w = R.warnings({"rules": [rule()],
                        "settings": {"hook_map": [{"tool": "Bash", "action": "deploy"}]}})
        self.assertTrue(any("'deploy'" in x for x in w))


class FormatVersionTest(GateCase):
    def test_newer_format_is_refused_with_clear_message(self):
        self.write(".gates/rules.json", json.dumps({"format": 9, "rules": []}))
        code, _, err = self.run_cli("before", "act")
        self.assertEqual(code, 1)
        self.assertIn("upgrade agent-gates", err)


if __name__ == "__main__":
    unittest.main()
