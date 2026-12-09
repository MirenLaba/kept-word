import json
import unittest

from tests.helpers import GateCase, rule

MAP = {"hook_map": [{"tool": "Bash", "pattern": r"send_mailing\.py", "action": "send-mailing"},
                    {"tool": "Edit|Write", "pattern": "config/prod/", "action": "change-config"}]}


class HooksTest(GateCase):
    def hook(self, event, data):
        return self.run_cli("hook", event, stdin=json.dumps(data))

    def test_pre_tool_use_blocks_mapped_command(self):
        self.rules([rule(applies=["send-mailing"], check={"type": "file_exists", "path": "approved.ok"})], MAP)
        call = {"tool_name": "Bash", "tool_input": {"command": "python send_mailing.py spring"}}
        code, _, err = self.hook("pre-tool-use", call)
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED", err)
        self.assertIn("Do not work around", err)
        self.write("approved.ok", "1")
        self.assertEqual(self.hook("pre-tool-use", call)[0], 0)

    def test_pre_tool_use_ignores_unmapped(self):
        self.rules([rule(applies=["send-mailing"], check={"type": "file_exists", "path": "x"})], MAP)
        self.assertEqual(self.hook("pre-tool-use", {"tool_name": "Bash",
                                                    "tool_input": {"command": "ls"}})[0], 0)
        self.assertEqual(self.hook("pre-tool-use", {"tool_name": "Read",
                                                    "tool_input": {"file_path": "config/prod/a"}})[0], 0)

    def test_pre_tool_use_file_path_param(self):
        self.rules([rule(applies=["change-config"],
                         check={"type": "regex_absent", "path": "{file_path}", "pattern": "secret"})], MAP)
        self.write("config/prod/app.ini", "secret=1\n")
        call = {"tool_name": "Edit", "tool_input": {"file_path": "config/prod/app.ini"}}
        self.assertEqual(self.hook("pre-tool-use", call)[0], 2)

    def test_pre_tool_use_without_rules_passes_but_broken_rules_block(self):
        call = {"tool_name": "Bash", "tool_input": {"command": "anything"}}
        self.assertEqual(self.hook("pre-tool-use", call)[0], 0)
        self.write(".keptword/rules.json", "{ not json")
        self.assertEqual(self.hook("pre-tool-use", call)[0], 2)

    def test_precompact_then_session_start_then_stop(self):
        self.rules([])
        self.run_cli("log-instruction", "Finish the summary today.")
        self.assertEqual(self.hook("pre-compact", {"trigger": "auto"})[0], 0)
        code, out, _ = self.hook("session-start", {"source": "compact"})
        self.assertEqual(code, 0)
        self.assertIn("CONTEXT WAS COMPACTED", out)
        self.assertIn("Finish the summary today.", out)
        self.assertEqual(self.hook("stop", {})[0], 2)
        self.run_cli("reconcile", "--note", "snapshot read, nothing missing")
        self.assertEqual(self.hook("stop", {})[0], 0)

    def test_user_prompt_logging_and_stop_check(self):
        self.rules([], {"stop_requires_logged_instruction": True})
        transcript = self.write("t.jsonl", "\n".join(json.dumps(x) for x in [
            {"type": "user", "message": {"role": "user", "content": "Archive old drafts, do not delete."}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "ok"}]}},
            {"type": "user", "message": {"role": "user",
                                         "content": [{"type": "tool_result", "content": "done"}]}},
        ]) + "\n")
        self.assertEqual(self.hook("stop", {"transcript_path": transcript})[0], 2)
        self.hook("user-prompt", {"prompt": "Archive old drafts, do not delete."})
        self.assertEqual(self.hook("stop", {"transcript_path": transcript})[0], 0)


if __name__ == "__main__":
    unittest.main()
