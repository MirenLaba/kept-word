import datetime
import os
import unittest
import zipfile

from keptword import checks
from tests.helpers import GateCase


def make_docx(path, paragraphs):
    body = "".join('<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % p for p in paragraphs)
    xml = ('<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
           'wordprocessingml/2006/main"><w:body>%s</w:body></w:document>' % body)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", xml)


class TextChecksTest(GateCase):
    def ctx(self, **params):
        return {"root": self.root, "rules_dir": os.path.join(self.root, ".keptword"),
                "action": "act", "params": params}

    def rx(self, **kw):
        chk = {"type": "regex_absent"}
        chk.update(kw)
        return checks.run(chk, self.ctx())

    def test_date_placeholders(self):
        today = datetime.date.today()
        self.assertEqual(checks.fill("{today}", self.ctx()), today.isoformat())
        self.assertEqual(checks.fill("{today:%d.%m.%Y}", self.ctx()), today.strftime("%d.%m.%Y"))
        self.assertEqual(checks.fill("{yesterday}", self.ctx()),
                         (today - datetime.timedelta(days=1)).isoformat())
        self.assertEqual(checks.fill(r"\d{2,3}", self.ctx()), r"\d{2,3}")   # regex braces untouched
        self.assertEqual(checks.fill("{today}", self.ctx(today="fixed")), "fixed")  # a param wins

    def test_log_must_have_entry_for_today(self):
        self.write("worklog.md", "## 2000-01-01\nold entry\n")
        chk = {"type": "regex_absent", "path": "worklog.md", "pattern": "^## {today}$", "negate": True}
        self.assertFalse(checks.run(chk, self.ctx())[0])
        self.write("worklog.md", "## %s\nnew entry\n" % datetime.date.today().isoformat())
        self.assertTrue(checks.run(chk, self.ctx())[0])

    def test_html_extract_ignores_markup(self):
        self.write("m.html", '<html><head><style>.TODO{}</style></head><body>'
                             '<p class="TODO">Hello&nbsp;Anna</p><script>var TODO=1</script></body></html>')
        self.assertFalse(self.rx(path="m.html", pattern="TODO")[0])               # raw sees markup
        self.assertTrue(self.rx(path="m.html", pattern="TODO", extract="html")[0])
        self.assertFalse(self.rx(path="m.html", pattern="Hello Anna", extract="auto")[0])

    def test_docx_extract(self):
        make_docx(os.path.join(self.root, "contract.docx"), ["Signed by [NAME: ___ ]", "Date &amp; place"])
        ok, detail = self.rx(path="contract.docx", pattern=r"\[NAME:", extract="docx")
        self.assertFalse(ok)
        self.assertIn("contract.docx:1", detail)
        self.assertFalse(self.rx(path="contract.docx", pattern="Date & place", extract="auto")[0])
        self.assertTrue(self.rx(path="contract.docx", pattern="missing", extract="auto")[0])

    def test_broken_docx_fails_closed(self):
        self.write("bad.docx", "not a zip")
        ok, detail = self.rx(path="bad.docx", pattern="x", extract="docx")
        self.assertFalse(ok)
        self.assertIn("could not read", detail)

    def test_scope_text_crosses_lines(self):
        self.write("a.txt", "discount\n20 %\n")
        self.assertTrue(self.rx(path="a.txt", pattern=r"discount\s+20")[0])
        ok, detail = self.rx(path="a.txt", pattern=r"discount\s+20", scope="text")
        self.assertFalse(ok)
        self.assertIn("a.txt:1", detail)

    def test_only_if_context(self):
        self.write("a.txt", "price 20 %\n")
        chk = dict(path="a.txt", pattern="20 %", only_if="(?i)pilot")
        self.assertTrue(self.rx(**chk)[0])
        self.write("a.txt", "Pilot price 20 %\n")
        self.assertFalse(self.rx(**chk)[0])

    def test_pattern_list(self):
        self.write("a.txt", "fine\nTBD here\n")
        ok, detail = self.rx(path="a.txt", pattern=["TODO", "TBD"])
        self.assertFalse(ok)
        self.assertIn("/TBD/", detail)

    def test_value_check(self):
        chk = {"type": "regex_absent", "value": "{file}", "pattern": r"(^|[\\/])archive[\\/]|\.bak"}
        self.assertFalse(checks.run(chk, self.ctx(file="docs/archive/offer.pdf"))[0])
        self.assertFalse(checks.run(chk, self.ctx(file="offer.pdf.bak_1"))[0])
        self.assertTrue(checks.run(chk, self.ctx(file="docs/offer.pdf"))[0])
        self.assertFalse(checks.run(chk, self.ctx())[0])          # missing param fails closed


if __name__ == "__main__":
    unittest.main()
