"""What reaches a gate from outside: encodings, damaged input, Windows paths.

Encoding tests start a real process: the bug they guard against lives in how Python
opens stdin, which in-process tests with a StringIO cannot see.
"""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from keptword import cli
from tests.helpers import GateCase, rule

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP = {"hook_map": [{"tool": "Bash", "pattern": "send", "action": "send"}]}
NEVER = {"type": "file_exists", "path": "never.ok"}


class ProcessCase(GateCase):
    def process(self, *args, stdin=b""):
        # cp1251 is a real default on Windows machines; the tool must not depend on it.
        env = dict(os.environ, PYTHONIOENCODING="cp1251", PYTHONUTF8="0", PYTHONPATH=REPO)
        p = subprocess.run([sys.executable, "-m", "keptword", "--root", self.root] + list(args),
                           input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")

    def call(self, command):
        data = {"tool_name": "Bash", "tool_input": {"command": command}}
        return json.dumps(data, ensure_ascii=False).encode("utf-8")


class EncodingTest(ProcessCase):
    def test_non_latin_command_is_still_blocked(self):
        self.rules([rule(applies=["send"], check=NEVER)], MAP)
        code, _, err = self.process("hook", "pre-tool-use", stdin=self.call("send Иван Їжак"))
        self.assertEqual(code, 2, err)
        self.assertIn("BLOCKED", err)
        self.assertEqual(self.store.read_jsonl("journal.jsonl")[0]["params"]["command"], "send Иван Їжак")

    def test_prompt_is_recorded_word_for_word(self):
        self.rules([], {"stop_requires_logged_instruction": True})
        text = "Надішли звіт Ірині — і покажи мені."
        self.assertEqual(self.process("hook", "user-prompt",
                                      stdin=json.dumps({"prompt": text}, ensure_ascii=False).encode("utf-8"))[0], 0)
        self.assertEqual(self.store.read_jsonl("instructions.jsonl")[0]["text"], text)
        t = self.write("t.jsonl", json.dumps({"type": "user", "message": {"content": text}}, ensure_ascii=False))
        code, _, err = self.process("hook", "stop", stdin=json.dumps({"transcript_path": t}).encode("utf-8"))
        self.assertEqual(code, 0, err)

    def test_log_instruction_from_stdin(self):
        self.assertEqual(self.process("log-instruction", "-", stdin="Перевірка".encode("utf-8"))[0], 0)
        self.assertEqual(self.store.read_jsonl("instructions.jsonl")[0]["text"], "Перевірка")

    def test_stdin_that_is_not_utf8_blocks_the_tool_call(self):
        self.rules([rule(applies=["send"], check=NEVER)], MAP)
        code, _, _ = self.process("hook", "pre-tool-use",
                                  stdin=self.call("send Иван").decode("utf-8").encode("cp1251"))
        self.assertEqual(code, 2)

    def test_lone_surrogate_in_the_command(self):
        self.rules([rule(applies=["send"], check=NEVER)], MAP)
        raw = b'{"tool_name": "Bash", "tool_input": {"command": "send \\ud800"}}'
        code, _, err = self.process("hook", "pre-tool-use", stdin=raw)
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED", err)
        self.assertEqual(len(self.store.read_jsonl("journal.jsonl")), 1)


class HookNeverExitsOneTest(GateCase):
    """Claude Code goes on with the tool call when a PreToolUse hook exits with 1."""
    CALL = json.dumps({"tool_name": "Bash", "tool_input": {"command": "send"}})

    def test_every_kind_of_error_blocks(self):
        self.rules([rule(applies=["send"])], MAP)
        for err in (ValueError("x"), KeyError("x"), OSError("x"), cli.RulesError("x"), TypeError("x")):
            with mock.patch("keptword.hooks.gate.before", side_effect=err):
                self.assertEqual(self.run_cli("hook", "pre-tool-use", stdin=self.CALL)[0], 2, repr(err))

    def test_rules_file_in_a_legacy_encoding(self):
        text = json.dumps({"settings": MAP, "rules": [dict(rule(applies=["send"]), why="Причина")]},
                          ensure_ascii=False)
        with open(self.store.path("rules.json"), "wb") as fh:
            fh.write(text.encode("cp1251"))
        self.assertEqual(self.run_cli("hook", "pre-tool-use", stdin=self.CALL)[0], 2)
        code, _, err = self.run_cli("before", "send")
        self.assertEqual(code, 1)
        self.assertIn("UTF-8", err)

    def test_rules_file_with_bom_is_read(self):
        with open(self.store.path("rules.json"), "wb") as fh:
            fh.write(b"\xef\xbb\xbf" + json.dumps({"rules": [rule()]}).encode("utf-8"))
        self.assertEqual(self.run_cli("before", "act")[0], 0)


class HookMapTest(GateCase):
    def gated(self, tool, **tool_input):
        return self.run_cli("hook-test", "--tool", tool, "--input", json.dumps(tool_input))[0] == 2

    def test_windows_path_matches_a_pattern_with_forward_slashes(self):
        self.rules([rule(applies=["cfg"], check=NEVER)],
                   {"hook_map": [{"tool": "Edit|Write", "pattern": "config/production/", "action": "cfg"}]})
        self.assertTrue(self.gated("Write", file_path="C:\\p\\config\\production\\a.yaml"))
        self.assertTrue(self.gated("Write", file_path="/p/config/production/a.yaml"))
        self.assertFalse(self.gated("Write", file_path="C:\\p\\config\\test\\a.yaml"))

    def test_pattern_written_for_backslashes_still_matches(self):
        self.rules([rule(applies=["cfg"], check=NEVER)],
                   {"hook_map": [{"tool": "Write", "pattern": r"config\\production", "action": "cfg"}]})
        self.assertTrue(self.gated("Write", file_path="C:\\p\\config\\production\\a.yaml"))

    def test_powershell_tool_subject_is_the_command(self):
        self.rules([rule(applies=["send"], check=NEVER)],
                   {"hook_map": [{"tool": "Bash|PowerShell", "pattern": r"^python tools/send\.py", "action": "send"}]})
        self.assertTrue(self.gated("PowerShell", command="python tools\\send.py"))

    def test_shipped_claude_settings_cover_all_tools_that_act(self):
        with open(os.path.join(REPO, "integrations", "claude-code", "settings.example.json"), encoding="utf-8") as fh:
            matcher = json.load(fh)["hooks"]["PreToolUse"][0]["matcher"].split("|")
        for tool in ("Bash", "PowerShell", "Edit", "Write", "MultiEdit", "NotebookEdit"):
            self.assertIn(tool, matcher)


class DoctorTest(GateCase):
    def test_hooks_started_through_python_are_recognised(self):
        self.rules([rule(check=NEVER)], {"hook_map": [{"tool": "Bash", "action": "act"}]})
        for cmd in ("python -m keptword hook ", "kept-word hook ", '"C:/env/Scripts/kept-word.exe" hook '):
            hooks = {ev: [{"hooks": [{"type": "command", "command": cmd + name}]}]
                     for ev, name in (("PreToolUse", "pre-tool-use"), ("PreCompact", "pre-compact"),
                                      ("SessionStart", "session-start"), ("Stop", "stop"))}
            self.write(".claude/settings.json", json.dumps({"hooks": hooks}))
            out = self.run_cli("doctor")[1]
            self.assertIn("[OK] Claude Code hooks: PreCompact, PreToolUse, SessionStart, Stop", out, cmd)


if __name__ == "__main__":
    unittest.main()
