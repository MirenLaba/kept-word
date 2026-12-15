import json
import unittest

from tests.helpers import GateCase, PY, rule


class BeforeTest(GateCase):
    def test_no_rules_file_is_config_error(self):
        self.assertEqual(self.run_cli("before", "act")[0], 1)

    def test_init_then_validate(self):
        self.assertEqual(self.run_cli("init")[0], 0)
        self.assertEqual(self.run_cli("validate")[0], 0)

    def test_pass_block_and_queue(self):
        self.rules([rule(check={"type": "file_exists", "path": "ok.flag"}),
                    rule("R-02", "warn", check={"type": "file_exists", "path": "nope"}),
                    rule("R-03", "info", applies=["other"])])
        code, out, _ = self.run_cli("before", "act")
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED", out)
        self.assertIn("because it went wrong once", out)
        self.run_cli("before", "act")
        open_blocks = self.store.read_jsonl("blocks.jsonl")
        self.assertEqual(len(open_blocks), 1)            # repeated stop is counted, not duplicated
        self.assertEqual(open_blocks[0]["count"], 2)
        self.write("ok.flag", "1")
        code, out, _ = self.run_cli("before", "act")
        self.assertEqual(code, 0)                         # a warning does not block
        self.assertIn("WARN", out)
        events = [j["result"] for j in self.store.read_jsonl("journal.jsonl") if j["event"] == "before"]
        self.assertEqual(events, ["BLOCKED", "BLOCKED", "PASS"])

    def test_reminder_rule_never_fails(self):
        self.rules([rule()])
        code, out, _ = self.run_cli("before", "act")
        self.assertEqual(code, 0)
        self.assertIn("[note]", out)

    def test_json_output(self):
        self.rules([rule(check={"type": "file_exists", "path": "x"})])
        code, out, _ = self.run_cli("before", "act", "--json")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["stops"], ["R-01"])

    def test_override_is_queued(self):
        self.rules([rule(check={"type": "file_exists", "path": "x"})], {"allow_override": True})
        code, out, _ = self.run_cli("before", "act", "--override", "owner asked for a one-off test")
        self.assertEqual(code, 0)
        self.assertIn("OVERRIDDEN", out)
        b = self.store.read_jsonl("blocks.jsonl")[0]
        self.assertEqual(b["override"], "owner asked for a one-off test")

    def test_override_can_be_disabled(self):
        self.rules([rule(check={"type": "file_exists", "path": "x"})], {"allow_override": False})
        self.assertEqual(self.run_cli("before", "act", "--override", "please")[0], 2)

    def test_params(self):
        self.rules([rule(check={"type": "file_exists", "path": "c/{campaign}.ok"})])
        self.write("c/spring.ok", "1")
        self.assertEqual(self.run_cli("before", "act", "--param", "campaign=spring")[0], 0)
        self.assertEqual(self.run_cli("before", "act", "--param", "campaign=autumn")[0], 2)


class BlocksTest(GateCase):
    def test_close_requires_description(self):
        self.rules([rule(check={"type": "file_exists", "path": "x"})])
        self.run_cli("before", "act")
        self.assertEqual(self.run_cli("blocks", "close", "B-0001", "--how", "fixed")[0], 1)
        code, _, _ = self.run_cli("blocks", "close", "B-0001", "--how",
                                  "rule now distinguishes test runs from real sends")
        self.assertEqual(code, 0)
        self.assertIn("no open stops", self.run_cli("blocks", "list")[1])
        self.assertIn("distinguishes", self.run_cli("blocks", "list", "--all")[1])
        self.assertEqual(self.run_cli("blocks", "close", "B-0001", "--how", "x" * 20)[0], 1)

    def test_manual_add(self):
        code, out, _ = self.run_cli("blocks", "add", "--source", "nightly-job", "--detail", "quota hit")
        self.assertEqual(code, 0)
        self.assertIn("B-0001", out)


class FinishTest(GateCase):
    def setUp(self):
        super().setUp()
        self.rules([])

    def test_requires_evidence_and_instruction(self):
        code, out, _ = self.run_cli("check-finish", "--task", "report")
        self.assertEqual(code, 2)
        self.assertIn("no evidence", out)
        self.assertIn("no owner instruction", out)

    def test_pass_with_evidence_and_instruction(self):
        self.run_cli("log-instruction", "Prepare the monthly report and show it to me.")
        self.write("out/report.md", "# Report\n")
        code, out, _ = self.run_cli("check-finish", "--task", "report", "--evidence", "out/report.md",
                                    "--evidence-cmd", '"%s" -c "print(1)"' % PY,
                                    "--instruction", "latest")
        self.assertEqual(code, 0, out)
        self.assertIn("I-0001", out)

    def test_empty_evidence_file_fails(self):
        self.run_cli("log-instruction", "Do it.")
        self.write("out/empty.txt", "")
        code, out, _ = self.run_cli("check-finish", "--task", "t", "--evidence", "out/empty.txt",
                                    "--instruction", "I-0001")
        self.assertEqual(code, 2)
        self.assertIn("missing or empty", out)

    def test_finish_rules_apply(self):
        self.rules([rule(applies=["finish"], check={"type": "file_exists", "path": "health.txt"})])
        self.run_cli("log-instruction", "Deploy.")
        self.write("e.txt", "x")
        args = ("check-finish", "--task", "t", "--evidence", "e.txt", "--instruction", "latest")
        self.assertEqual(self.run_cli(*args)[0], 2)
        self.write("health.txt", "ok")
        self.assertEqual(self.run_cli(*args)[0], 0)


class InstructionsTest(GateCase):
    def test_verbatim_and_dedup(self):
        text = "Send the newsletter only after I approve it.\nNot before."
        self.run_cli("log-instruction", "-", stdin=text)
        self.run_cli("log-instruction", text)
        rows = self.store.read_jsonl("instructions.jsonl")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["text"], text)

    def test_empty_rejected(self):
        self.assertEqual(self.run_cli("log-instruction", "  ")[0], 1)


class SnapshotTest(GateCase):
    def test_snapshot_closes_gates_until_reconcile(self):
        self.rules([rule()], {"snapshot_include": ["notes.md"], "reconcile_checklist": ["Check the queue."]})
        self.write("notes.md", "current status: draft\n")
        self.run_cli("log-instruction", "Keep the draft private.")
        self.assertEqual(self.run_cli("snapshot", "--reason", "test")[0], 0)
        with open(self.store.path("snapshots", "latest.md"), encoding="utf-8") as fh:
            text = fh.read()
        for expected in ("Keep the draft private.", "current status: draft", "Check the queue."):
            self.assertIn(expected, text)
        code, out, _ = self.run_cli("before", "act")
        self.assertEqual(code, 2)
        self.assertIn("GATES-RECONCILE", out)
        self.assertEqual(self.run_cli("before", "act", "--override", "hurry")[0], 2)
        self.assertEqual(self.run_cli("reconcile", "--note", "ok")[0], 1)   # too short
        self.assertEqual(self.run_cli("reconcile", "--note", "read snapshot, queue matches")[0], 0)
        self.assertEqual(self.run_cli("before", "act")[0], 0)

    def test_status(self):
        self.rules([])
        code, out, _ = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertIn("open stops: 0", out)



class NewCommandsTest(GateCase):
    def test_validate_json_and_strict(self):
        self.rules([rule(check={"type": "file_exists", "path": "<YOUR_FLAG>"})])
        code, out, _ = self.run_cli("validate", "--json")
        self.assertEqual(code, 0)
        rep = json.loads(out)
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["warnings"])
        self.assertEqual(self.run_cli("validate", "--strict")[0], 1)

    def test_validate_reports_schema_problem(self):
        self.rules([rule(check={"type": "file_fresh", "path": "x"})])
        code, out, _ = self.run_cli("validate")
        self.assertEqual(code, 1)
        self.assertIn("rule R-01: check: missing required 'max_age_hours'", out)

    def test_schema_command_prints_json(self):
        code, out, _ = self.run_cli("schema")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["title"], "KeptWord rules file")

    def test_dry_run_writes_nothing(self):
        self.rules([rule(check={"type": "file_exists", "path": "x"})])
        code, out, _ = self.run_cli("before", "act", "--dry-run")
        self.assertEqual(code, 2)
        self.assertEqual(self.store.read_jsonl("blocks.jsonl"), [])
        self.assertEqual(self.store.read_jsonl("journal.jsonl"), [])

    def test_hook_test(self):
        self.rules([rule(applies=["send"], check={"type": "file_exists", "path": "ok"})],
                   {"hook_map": [{"tool": "Bash", "pattern": r"send\.py", "action": "send"}]})
        code, out, _ = self.run_cli("hook-test", "--tool", "Bash", "--input", '{"command": "python send.py"}')
        self.assertEqual(code, 2)
        self.assertIn("-> action 'send'", out)
        code, out, _ = self.run_cli("hook-test", "--tool", "Bash", "--input", '{"command": "ls"}')
        self.assertEqual(code, 0)
        self.assertIn("would NOT be gated", out)
        self.assertEqual(self.store.read_jsonl("blocks.jsonl"), [])

    def test_doctor(self):
        code, out, _ = self.run_cli("doctor")
        self.assertEqual(code, 1)
        self.assertIn("kept-word init", out)
        self.rules([rule(check={"type": "file_exists", "path": "x"})])
        self.write(".claude/settings.json", json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": "kept-word hook pre-tool-use"}]}]}}))
        code, out, _ = self.run_cli("doctor")
        self.assertEqual(code, 0)
        self.assertIn("hook_map is empty", out)


if __name__ == "__main__":
    unittest.main()
