import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

from keptword import cli
from keptword.store import Store


class GateCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="keptword-test-")
        self.store = Store(self.root)
        self.store.ensure()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, rel, text=""):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return p

    def rules(self, rules, settings=None):
        self.write(".keptword/rules.json", json.dumps({"settings": settings or {}, "rules": rules}))

    def run_cli(self, *args, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--root", self.root] + list(args), stdin=io.StringIO(stdin))
        return code, out.getvalue(), err.getvalue()


def rule(rid="R-01", severity="stop", applies=("act",), check=None):
    r = {"id": rid, "severity": severity, "applies_to": list(applies),
         "why": "because it went wrong once", "text": "do the right thing"}
    if check:
        r["check"] = check
    return r


PY = sys.executable
