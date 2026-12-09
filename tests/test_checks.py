import os
import time
import unittest

from keptword import checks
from tests.helpers import GateCase, PY


class ChecksTest(GateCase):
    def ctx(self, **params):
        return {"root": self.root, "rules_dir": os.path.join(self.root, ".keptword"),
                "action": "act", "params": params}

    def test_file_exists_and_negate(self):
        chk = {"type": "file_exists", "path": "a/{name}.txt"}
        self.assertFalse(checks.run(chk, self.ctx(name="x"))[0])
        self.write("a/x.txt", "1")
        self.assertTrue(checks.run(chk, self.ctx(name="x"))[0])
        self.assertFalse(checks.run(dict(chk, negate=True), self.ctx(name="x"))[0])

    def test_missing_param_fails(self):
        ok, detail = checks.run({"type": "file_exists", "path": "{name}"}, self.ctx())
        self.assertFalse(ok)
        self.assertIn("--param name=", detail)

    def test_glob(self):
        self.write("logs/2026/run.log", "x")
        self.assertTrue(checks.run({"type": "file_exists", "path": "logs/**/*.log"}, self.ctx())[0])

    def test_file_fresh(self):
        p = self.write("list.csv", "a")
        chk = {"type": "file_fresh", "path": "list.csv", "max_age_hours": 1}
        self.assertTrue(checks.run(chk, self.ctx())[0])
        old = time.time() - 3 * 3600
        os.utime(p, (old, old))
        self.assertFalse(checks.run(chk, self.ctx())[0])

    def test_command_exit_zero(self):
        ok = {"type": "command_exit_zero", "command": [PY, "-c", "print('fine')"]}
        bad = {"type": "command_exit_zero", "command": [PY, "-c", "import sys; sys.exit(3)"]}
        self.assertTrue(checks.run(ok, self.ctx())[0])
        res = checks.run(bad, self.ctx())
        self.assertFalse(res[0])
        self.assertIn("exit 3", res[1])

    def test_command_timeout(self):
        chk = {"type": "command_exit_zero", "command": [PY, "-c", "import time; time.sleep(5)"],
               "timeout_seconds": 0.5}
        self.assertFalse(checks.run(chk, self.ctx())[0])

    def test_regex_absent(self):
        self.write("t.html", "Hello {{ name }}\n")
        chk = {"type": "regex_absent", "path": "t.html", "pattern": r"\{\{"}
        ok, detail = checks.run(chk, self.ctx())
        self.assertFalse(ok)
        self.assertIn("t.html:1", detail)
        self.write("t.html", "Hello Anna\n")
        self.assertTrue(checks.run(chk, self.ctx())[0])

    def test_regex_absent_missing_file(self):
        chk = {"type": "regex_absent", "path": "none.txt", "pattern": "x"}
        self.assertFalse(checks.run(chk, self.ctx())[0])
        self.assertTrue(checks.run(dict(chk, missing_ok=True), self.ctx())[0])

    def test_python_check(self):
        self.write(".keptword/checks/c.py",
                   "def good(ctx):\n    return True, 'ok ' + ctx['action']\n"
                   "def bad(ctx):\n    return False\n"
                   "def boom(ctx):\n    raise RuntimeError('x')\n")
        self.assertEqual(checks.run({"type": "python", "callable": "checks/c.py:good"}, self.ctx()),
                         (True, "ok act"))
        self.assertFalse(checks.run({"type": "python", "callable": "checks/c.py:bad"}, self.ctx())[0])
        ok, detail = checks.run({"type": "python", "callable": "checks/c.py:boom"}, self.ctx())
        self.assertFalse(ok)
        self.assertIn("RuntimeError", detail)


if __name__ == "__main__":
    unittest.main()
