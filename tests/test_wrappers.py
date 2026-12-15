"""integrations/codex/gated.sh and gated.ps1: the command runs only after a real PASS."""
import os
import shlex
import shutil
import subprocess
import sys
import unittest

from tests.helpers import GateCase, rule

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODEX = os.path.join(REPO, "integrations", "codex")


def find_sh():
    if os.name != "nt":
        return shutil.which("sh")
    git = shutil.which("git")          # System32\bash.exe is WSL, so look next to Git
    d = os.path.dirname(git) if git else ""
    while d and d != os.path.dirname(d):
        for rel in ("bin/sh.exe", "usr/bin/sh.exe"):
            if os.path.exists(os.path.join(d, rel)):
                return os.path.join(d, rel)
        d = os.path.dirname(d)
    return None


SH = find_sh()
POWERSHELL = shutil.which("pwsh") or shutil.which("powershell")


class WrapperCase(GateCase):
    def setUp(self):
        super().setUp()
        self.rules([rule(applies=["send"], check={"type": "file_exists", "path": "ok/{c}.ok"})])
        self.write("ok/spring.ok", "1")
        self.write("run.py", "import sys\nopen('ran.txt', 'w', encoding='utf-8').write('|'.join(sys.argv[1:]))\n"
                             "sys.exit(7)\n")
        # `python` on PATH must be the interpreter that runs the tests
        self.env = dict(os.environ, PYTHONPATH=REPO, KEPTWORD="python -m keptword", KEPTWORD_ROOT=self.root,
                        PATH=os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""))

    def ran(self):
        p = os.path.join(self.root, "ran.txt")
        if not os.path.exists(p):
            return None
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        os.remove(p)
        return text


@unittest.skipUnless(SH and shutil.which("python"), "needs sh and python")
class ShTest(WrapperCase):
    def gated(self, *args, **env):
        # Called from a script, as an agent would: Git's sh mangles quotes in arguments it gets from Windows.
        words = ["sh", os.path.join(CODEX, "gated.sh").replace("\\", "/")] + list(args)
        self.write("call.sh", " ".join(shlex.quote(w) for w in words) + "\n")
        p = subprocess.run([SH, "call.sh"], cwd=self.root,
                           env=dict(self.env, **env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return p.returncode, p.stdout.decode("utf-8", "replace")

    def test_pass_runs_the_command_with_its_arguments(self):
        code, out = self.gated("send", "--param", "c=spring", "--", "python", "run.py", "a b", "--", "$x;'q'", "")
        self.assertEqual(self.ran(), "a b|--|$x;'q'|", out)
        self.assertEqual(code, 7)

    def test_block_does_not_run(self):
        self.assertEqual(self.gated("send", "--param", "c=autumn", "--", "python", "run.py")[0], 2)
        self.assertIsNone(self.ran())

    def test_line_break_or_shell_syntax_in_a_parameter_is_not_a_way_around(self):
        for v in ("c=x\ntrue", "c=x'; true; '", "c=$(true)", "c=x;true", "c=`true`"):
            self.assertNotEqual(self.gated("send", "--param", v, "--", "python", "run.py")[0], 0)
            self.assertIsNone(self.ran(), v)

    def test_options_that_do_not_run_the_gate_are_refused(self):
        for opt in (["--help"], ["-h"], ["--dry-run"], ["--he"], ["--param"], ["--param", "--help"], ["x"]):
            code, out = self.gated("send", *opt, "--", "python", "run.py")
            self.assertNotEqual(code, 0, opt)
            self.assertIsNone(self.ran(), opt)
        self.assertNotEqual(self.gated("--help", "--param", "c=spring", "--", "python", "run.py")[0], 0)
        self.assertIsNone(self.ran())

    def test_missing_gate_or_separator(self):
        self.assertNotEqual(self.gated("send", "--param", "c=spring", "--", "python", "run.py",
                                       KEPTWORD="no-such-gate")[0], 0)
        self.assertNotEqual(self.gated("send", "--param", "c=spring", "python", "run.py")[0], 0)
        self.assertIsNone(self.ran())

    def test_no_eval(self):
        with open(os.path.join(CODEX, "gated.sh"), encoding="utf-8") as fh:
            code = [ln for ln in fh if not ln.lstrip().startswith("#")]
        self.assertFalse([ln for ln in code if "eval" in ln])


@unittest.skipUnless(os.name == "nt" and POWERSHELL, "needs Windows PowerShell")
class PowerShellTest(WrapperCase):
    def gated(self, line, keptword="python -m keptword"):
        # A successful native command first: its exit code must not be taken for the gate's answer.
        script = "cmd /c exit 0; & '%s' %s; exit $LASTEXITCODE" % (os.path.join(CODEX, "gated.ps1"), line)
        p = subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                           cwd=self.root, env=dict(self.env, KEPTWORD=keptword),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return p.returncode, p.stdout.decode("utf-8", "replace")

    def test_documented_keptword_value_works(self):
        code, out = self.gated("send --param c=spring --run python run.py 'a b'")
        self.assertEqual(self.ran(), "a b", out)
        self.assertEqual(code, 7)

    def test_block_and_missing_gate_do_not_run(self):
        self.assertEqual(self.gated("send --param c=autumn --run python run.py")[0], 2)
        self.assertIsNone(self.ran())
        self.assertNotEqual(self.gated("send --param c=spring --run python run.py", "no-such-gate")[0], 0)
        self.assertIsNone(self.ran())

    def test_options_that_do_not_run_the_gate_are_refused(self):
        for opt in ("--help", "-h", "--dry-run", "--param", "x", "--param 'c=spring\" --help \"'"):
            self.assertNotEqual(self.gated("send %s --run python run.py" % opt)[0], 0, opt)
            self.assertIsNone(self.ran(), opt)


if __name__ == "__main__":
    unittest.main()
