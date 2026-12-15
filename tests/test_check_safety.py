"""Checks that cannot decide, values that reach a shell, commands that hang, Word text boxes."""
import time
import unittest
import zipfile

from keptword import checks
from tests.helpers import GateCase, PY


class CheckCase(GateCase):
    def run_check(self, _type, _params=None, **fields):
        ctx = {"root": self.root, "rules_dir": self.store.dir, "action": "act", "params": _params or {}}
        return checks.run(dict(fields, type=_type), ctx)


class NegateTest(CheckCase):
    """`negate` inverts an answer; it must not turn "could not check" into "fine"."""

    def test_missing_log_file(self):
        ok, detail = self.run_check("regex_absent", path="log.md", pattern="{today}", negate=True)
        self.assertFalse(ok)
        self.assertIn("no file to inspect", detail)

    def test_unreadable_document(self):
        self.write("a.docx", "not a zip")
        self.assertFalse(self.run_check("regex_absent", path="a.docx", extract="docx", pattern="x", negate=True)[0])

    def test_file_fresh_without_a_file(self):
        self.assertFalse(self.run_check("file_fresh", path="none", max_age_hours=1, negate=True)[0])

    def test_command_that_cannot_start_or_hangs(self):
        self.assertFalse(self.run_check("command_exit_zero", command=["no-such-program-kw"], negate=True)[0])
        self.assertFalse(self.run_check("command_exit_zero", command=[PY, "-c", "import time; time.sleep(9)"],
                                        timeout_seconds=0.5, negate=True)[0])

    def test_python_check_missing_broken_or_without_an_answer(self):
        self.write(".keptword/c.py", "def boom(ctx):\n    raise RuntimeError('x')\n"
                                     "def nothing(ctx):\n    pass\n")
        for c in ("gone.py:f", "c.py:gone", "c.py:boom", "c.py:nothing"):
            self.assertFalse(self.run_check("python", callable=c, negate=True)[0], c)

    def test_real_answers_are_still_inverted(self):
        self.write("log.md", "entry 1\n")
        self.assertTrue(self.run_check("regex_absent", path="log.md", pattern="entry", negate=True)[0])
        self.assertFalse(self.run_check("regex_absent", path="log.md", pattern="other", negate=True)[0])
        self.assertTrue(self.run_check("file_exists", path="none", negate=True)[0])
        self.assertTrue(self.run_check("command_exit_zero", command=[PY, "-c", "raise SystemExit(1)"], negate=True)[0])


class PythonCheckExitTest(CheckCase):
    def test_sys_exit_inside_a_check_is_not_a_pass(self):
        self.write(".keptword/c.py", "import sys\ndef f(ctx):\n    sys.exit(0)\n")
        self.assertFalse(self.run_check("python", callable="c.py:f")[0])


class ShellValueTest(CheckCase):
    def test_value_cannot_add_a_command(self):
        for bad in ("a & echo x> pwned.txt", "a; echo x > pwned.txt", "$(echo x > pwned.txt)", "`id`", "a|b",
                    "a\necho x > pwned.txt", "%PATH%", 'a" b', "a' b"):
            ok, detail = self.run_check("command_exit_zero", {"campaign": bad}, command="echo {campaign}")
            self.assertFalse(ok, bad)
            self.assertIn("list", detail)
            self.assertFalse(self.run_check("command_exit_zero", {"campaign": bad}, command="echo {campaign}",
                                            negate=True)[0], bad)
        import os
        self.assertFalse(os.path.exists(os.path.join(self.root, "pwned.txt")))

    def test_plain_values_and_list_form_work(self):
        for good in ("spring-2026", "mailing/letter.html", "весна_1", "a@example.org"):
            self.assertTrue(self.run_check("command_exit_zero", {"c": good}, command="echo {c}")[0], good)
        self.assertTrue(self.run_check("command_exit_zero", {"c": "a & b"},
                                       command=[PY, "-c", "import sys; sys.exit(sys.argv[1] != 'a & b')", "{c}"])[0])


class PathValueTest(CheckCase):
    """Only the rule may use a path pattern; a value from the caller is always taken literally."""

    def test_value_is_not_a_path_pattern(self):
        self.write("ok/spring.ok", "fine")
        for bad in ("*", "s*", "sprin?", "[s]pring", "**"):
            for path in ("ok/{c}.ok", "o*/{c}.ok"):
                for fields in ({"_type": "file_exists"}, {"_type": "file_fresh", "max_age_hours": 1},
                               {"_type": "regex_absent", "pattern": "draft"}):
                    self.assertFalse(self.run_check(_params={"c": bad}, path=path, **fields)[0], (bad, path, fields))

    def test_pattern_in_the_rule_still_works_with_a_literal_value(self):
        self.write("ok/2026/a[1].ok", "1")
        for path in ("ok/**/{c}.ok", "{root}/ok/*/{c}.ok", "ok/2026/{c}.ok"):
            self.assertTrue(self.run_check("file_exists", {"c": "a[1]"}, path=path)[0], path)


class HtmlTest(CheckCase):
    def test_unclosed_blocks_are_read_in_reasonable_time(self):
        t = time.time()
        text = checks.html_text("<script>" * 20000 + "DRAFT")
        self.assertLess(time.time() - t, 5)
        self.assertIn("DRAFT", text)

    def test_closed_blocks_are_removed(self):
        self.assertEqual(checks.html_text("a<SCRIPT x>no</script ><style>no</style>b<script>c<head>no</head>d"),
                         "a b c d")


class TimeoutTest(CheckCase):
    def test_shell_command_is_stopped_with_its_children(self):
        t = time.time()
        ok, detail = self.run_check("command_exit_zero", command='"%s" -c "import time; time.sleep(20)"' % PY,
                                    timeout_seconds=1)
        self.assertFalse(ok)
        self.assertIn("timed out", detail)
        self.assertLess(time.time() - t, 8)


class DocxTextBoxTest(CheckCase):
    def test_text_after_a_text_box_is_inspected(self):
        xml = ('<w:document><w:body><w:p w:rsidR="1"/><w:p><w:r><w:t>Before</w:t></w:r><w:r><w:txbxContent>'
               '<w:p><w:r><w:t>in the box</w:t></w:r></w:p></w:txbxContent></w:r>'
               '<w:r><w:t/><w:t xml:space="preserve"> DRAFT</w:t></w:r></w:p></w:body></w:document>')
        path = self.write("a.docx")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("word/document.xml", xml)
        self.assertEqual(checks.docx_text(path), "Before DRAFT\nin the box")


if __name__ == "__main__":
    unittest.main()
