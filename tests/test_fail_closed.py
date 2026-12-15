"""KeptWord fails closed: when a gate cannot decide, the action does not happen.

Every test here breaks something on purpose and asserts that the result is a stop
(exit 2 for `before` and the PreToolUse hook, or a non-zero exit for configuration
errors), never a silent pass.
"""
import json
import os
import unittest
from unittest import mock

from tests.helpers import GateCase, rule

MAP = {"hook_map": [{"tool": "Bash", "pattern": "send", "action": "send"}]}
CALL = {"tool_name": "Bash", "tool_input": {"command": "python send.py"}}


class FailClosedTest(GateCase):
    def before(self, *extra):
        return self.run_cli("before", "send", *extra)[0]

    def hook(self, data):
        raw = data if isinstance(data, str) else json.dumps(data)
        return self.run_cli("hook", "pre-tool-use", stdin=raw)

    def test_rules_file_not_json(self):
        self.write(".keptword/rules.json", "{ not json")
        self.assertEqual(self.before(), 1)            # non-zero: wrappers must not proceed
        self.assertEqual(self.hook(CALL)[0], 2)       # the hook blocks the tool call

    def test_rules_file_breaks_schema(self):
        self.rules([rule(applies=["send"], check={"type": "file_fresh", "path": "x"})], MAP)
        self.assertEqual(self.before(), 1)
        code, _, err = self.hook(CALL)
        self.assertEqual(code, 2)
        self.assertIn("max_age_hours", err)

    def test_missing_parameter(self):
        self.rules([rule(applies=["send"], check={"type": "file_exists", "path": "{campaign}.ok"})])
        self.assertEqual(self.before(), 2)

    def test_python_check_raises_or_is_missing(self):
        self.write(".keptword/checks/c.py", "def boom(ctx):\n    raise RuntimeError('bug')\n")
        self.rules([rule(applies=["send"], check={"type": "python", "callable": "checks/c.py:boom"}),
                    rule("R-02", applies=["send"], check={"type": "python", "callable": "checks/none.py:f"})])
        code, out, _ = self.run_cli("before", "send")
        self.assertEqual(code, 2)
        self.assertIn("RuntimeError", out)
        self.assertIn("not found", out)

    def test_command_cannot_start(self):
        self.rules([rule(applies=["send"], check={"type": "command_exit_zero",
                                                   "command": ["no-such-program-keptword-test"]})])
        self.assertEqual(self.before(), 2)

    def test_regex_broken_after_filling_a_parameter(self):
        self.write("a.txt", "x")
        self.rules([rule(applies=["send"], check={"type": "regex_absent", "path": "a.txt", "pattern": "{p}"})])
        code, out, _ = self.run_cli("before", "send", "--param", "p=(")
        self.assertEqual(code, 2)
        self.assertIn("could not run", out)

    def test_unreadable_document(self):
        self.write("doc.docx", "not a zip file")
        self.rules([rule(applies=["send"], check={"type": "regex_absent", "path": "doc.docx",
                                                   "pattern": "x", "extract": "docx"})])
        self.assertEqual(self.before(), 2)

    def test_nothing_to_inspect(self):
        self.rules([rule(applies=["send"], check={"type": "regex_absent", "path": "gone.html", "pattern": "x"})])
        self.assertEqual(self.before(), 2)

    def test_hook_input_not_json(self):
        self.rules([rule(applies=["send"])], MAP)
        self.assertEqual(self.hook("this is not json")[0], 2)

    def test_internal_error_in_hook_blocks(self):
        self.rules([rule(applies=["send"])], MAP)
        with mock.patch("keptword.hooks.gate.before", side_effect=ZeroDivisionError("bug")):
            code, _, err = self.hook(CALL)
        self.assertEqual(code, 2)
        self.assertIn("internal error", err)

    def test_snapshot_not_reconciled_cannot_be_overridden(self):
        self.rules([rule(applies=["send"])])
        self.run_cli("snapshot")
        self.assertEqual(self.before("--override", "please let me through"), 2)

    def test_no_rules_file_means_not_set_up(self):
        # The only open case, by design: a project without .keptword/ has not opted in.
        self.assertEqual(self.hook(CALL)[0], 0)
        self.assertEqual(self.before(), 1)

    def test_unknown_action_is_a_stop(self):
        self.rules([rule(applies=["send-*"])])
        code, out, _ = self.run_cli("before", "sned-mailing")
        self.assertEqual(code, 2)
        self.assertIn("GATES-UNKNOWN-ACTION", out)
        self.assertEqual(self.run_cli("before", "send-mailing")[0], 0)
        self.assertEqual(len(self.store.read_jsonl("blocks.jsonl")), 1)

    def test_rule_for_everything_does_not_make_an_action_known(self):
        self.rules([rule(applies=["*"])])
        self.assertEqual(self.run_cli("before", "anything")[0], 2)

    def test_unknown_action_cannot_be_overridden(self):
        self.rules([rule(applies=["send"])], {"allow_override": True})
        self.assertEqual(self.run_cli("before", "other", "--override", "please")[0], 2)

    def test_hook_map_action_without_rules_blocks(self):
        self.rules([rule(applies=["other"])], MAP)
        self.assertEqual(self.hook(CALL)[0], 2)

    def test_override_is_off_unless_the_owner_turned_it_on(self):
        self.rules([rule(applies=["send"], check={"type": "file_exists", "path": "x"})])
        code, out, _ = self.run_cli("before", "send", "--override", "just this once")
        self.assertEqual(code, 2)
        self.assertIn("allow_override", out)


class JournalProofTest(GateCase):
    def test_journal_records_hash_of_checked_file(self):
        self.write("letter.html", "<p>Hello</p>")
        self.rules([rule(applies=["send"], check={"type": "regex_absent", "path": "{file}", "pattern": "TODO"})])
        self.assertEqual(self.run_cli("before", "send", "--param", "file=letter.html")[0], 0)
        j = [x for x in self.store.read_jsonl("journal.jsonl") if x["event"] == "before"][-1]
        self.assertEqual(len(j["files"]["file"]), 64)


if __name__ == "__main__":
    unittest.main()
