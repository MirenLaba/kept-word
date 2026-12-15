"""Files in .keptword/: damaged state, parallel runs, which instruction is the latest."""
import os
import subprocess
import sys
import unittest

from tests.helpers import GateCase, rule

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class StateTest(GateCase):
    def test_damaged_state_keeps_gates_closed_until_reconcile(self):
        for damaged in ('{"pend', "", "[]", '"x"'):
            self.rules([rule()])
            self.write(".keptword/state.json", damaged)
            code, out, _ = self.run_cli("before", "act")
            self.assertEqual(code, 2, damaged)
            self.assertIn("GATES-RECONCILE", out)
            self.assertEqual(self.run_cli("hook", "stop", stdin="{}")[0], 2)
            self.assertEqual(self.run_cli("status")[0], 0)
            self.assertEqual(self.run_cli("reconcile", "--note", "read the last snapshot, all is there")[0], 0)
            self.assertEqual(self.run_cli("before", "act")[0], 0)

    def test_state_is_replaced_not_rewritten_in_place(self):
        self.rules([])
        self.run_cli("snapshot")
        real, seen = os.replace, []
        os.replace = lambda a, b: (seen.append(os.path.basename(b)), real(a, b))[1]
        try:
            self.run_cli("reconcile", "--note", "checked every line of it")
        finally:
            os.replace = real
        self.assertIn("state.json", seen)


class DamagedLogTest(GateCase):
    def test_bytes_that_are_not_utf8_do_not_stop_the_log(self):
        self.run_cli("log-instruction", "first")
        with open(self.store.path("instructions.jsonl"), "ab") as fh:
            fh.write(b"\xff\xfe broken\n")
        self.assertEqual(self.run_cli("log-instruction", "second")[0], 0)
        self.assertEqual([r["text"] for r in self.store.read_jsonl("instructions.jsonl")], ["first", "second"])


class LatestInstructionTest(GateCase):
    def test_repeated_text_becomes_the_latest(self):
        self.rules([])
        self.write("e.txt", "x")
        for t in ("yes", "now the second part", "yes"):
            self.run_cli("log-instruction", t)
        out = self.run_cli("check-finish", "--task", "t", "--evidence", "e.txt", "--instruction", "latest")[1]
        self.assertIn("I-0003", out)
        self.assertEqual(self.store.read_jsonl("instructions.jsonl")[2]["text"], "yes")

    def test_hook_and_agent_recording_the_same_message_give_one_entry(self):
        self.run_cli("hook", "user-prompt", stdin='{"prompt": "do it"}')
        self.run_cli("log-instruction", "do it")
        self.assertEqual(len(self.store.read_jsonl("instructions.jsonl")), 1)


class ParallelTest(GateCase):
    def parallel(self, make_args, n=12):
        env = dict(os.environ, PYTHONPATH=REPO)
        ps = [subprocess.Popen([sys.executable, "-m", "keptword", "--root", self.root] + make_args(i), env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for i in range(n)]
        return [(p.communicate()[1], p.returncode) for p in ps]

    def test_nothing_is_lost_and_ids_are_unique(self):
        self.rules([rule(check={"type": "file_exists", "path": "x"})])
        res = self.parallel(lambda i: ["before", "act"])
        self.assertEqual([c for _, c in res], [2] * 12, res)
        self.assertEqual(self.store.read_jsonl("blocks.jsonl")[0]["count"], 12)
        self.assertEqual(len(self.store.read_jsonl("journal.jsonl")), 12)
        self.parallel(lambda i: ["log-instruction", "text %d" % i])
        ids = [r["id"] for r in self.store.read_jsonl("instructions.jsonl")]
        self.assertEqual(len(ids), 12)
        self.assertEqual(len(set(ids)), 12)


if __name__ == "__main__":
    unittest.main()
