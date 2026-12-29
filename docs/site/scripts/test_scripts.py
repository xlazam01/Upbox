# SPDX-License-Identifier: CC-BY-SA-4.0
"""python -m unittest discover -s docs/site/scripts"""
import ast
import re
import tempfile
import unittest
from pathlib import Path

import check_links
import gen_tables as gen


class Settings(unittest.TestCase):
    def setUp(self):
        self.table = gen.table_rows(gen.read("table"))
        self.texts = gen.descriptions(gen.read("profiles"))
        self.app = gen.app_texts(gen.read("app"))

    def test_every_firmware_key_is_on_the_page(self):
        page = gen.settings_page()
        for key in self.table:
            name, channel = gen.family(key)
            self.assertTrue(f"`{key}`" in page or (channel and f"`{name}`" in page), key)

    def test_a_setting_without_description_fails(self):
        del self.texts["po.2.name"]
        with self.assertRaisesRegex(gen.Problem, "po.2.name"):
            gen.settings_rows(self.table, self.texts, self.app)

    def test_a_description_without_setting_fails(self):
        del self.table["box.name"]
        with self.assertRaisesRegex(gen.Problem, "box.name"):
            gen.settings_rows(self.table, self.texts, self.app)

    def test_no_approval_notes_or_requirement_numbers_on_the_page(self):
        page = gen.settings_page()
        self.assertNotIn("MartinLaza", page)
        self.assertNotRegex(page, r"\b(FW|PB|ST|IP)-\d")

    def test_values_have_their_unit_and_the_stored_number(self):
        page = gen.settings_page()
        for text in ("0.1 to 150.0 mA, default 20.0 mA (stored as 200)", "1000 to 11500 mA, default 11500 mA",
                     "200 to 1500 mA, default 1500 mA", "0 to 330 mA, default 240 mA"):
            self.assertIn(text, page)


class Errors(unittest.TestCase):
    def setUp(self):
        self.codes = gen.error_codes(gen.read("codes"))
        self.documented = gen.protocol_codes(gen.read("protocol"))
        self.messages = gen.messages(gen.read("messages"))

    def test_every_code_is_listed(self):
        rows = gen.error_rows(self.codes, self.documented, self.messages)
        self.assertEqual([r[0] for r in rows], sorted(self.codes))

    def test_a_code_missing_in_any_source_fails(self):
        for source in (self.codes, self.documented, self.messages):
            kept = source.pop(21)
            with self.assertRaisesRegex(gen.Problem, "21"):
                gen.error_rows(self.codes, self.documented, self.messages)
            source[21] = kept


class Pages(unittest.TestCase):
    def test_generated_pages_are_current(self):
        self.assertEqual(gen.main(["--check"]), 0, f"run: {gen.COMMAND}, and commit")


class Connectors(unittest.TestCase):
    """The codes in the connectors page are the ones that the script of the panels prints."""

    def setUp(self):
        script = (gen.REPO / "cad/front_plate/build_front.py").read_text(encoding="utf-8")
        self.values = {node.targets[0].id: node.value for node in ast.parse(script).body
                       if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
        self.codes = ast.literal_eval(self.values["LABEL_CODE"])
        self.page = (gen.REPO / "docs/site/src/content/docs/overview/connectors.md").read_text(encoding="utf-8")

    def printed(self, *names):
        labels = [c.value for n in names for c in ast.walk(self.values[n])
                  if isinstance(c, ast.Constant) and isinstance(c.value, str)]
        return sorted({self.codes.get(label, label) for label in labels})

    def listed(self, heading):
        section = self.page.split(f"## {heading}")[1].split("\n## ")[0]
        return sorted(code for first in re.findall(r"^\| (\*\*[^|]+) \|", section, re.M)
                      for code in re.findall(r"\*\*(\w+)\*\*", first))

    def test_back(self):
        self.assertEqual(self.listed("Back"), self.printed("BACK_MF", "XT60", "JACK", "USB"))

    def test_front(self):
        self.assertEqual(self.listed("Front"), self.printed("MF_COMMON", "MF_DEW", "RCA", "PROBE"))


class Links(unittest.TestCase):
    def check(self, html):
        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder)
            (dist / "a").mkdir()
            (dist / "a/index.html").write_text('<h2 id="here">x</h2>', encoding="utf-8")
            (dist / "index.html").write_text(html, encoding="utf-8")
            return check_links.problems(dist)

    def test_good_links_pass(self):
        self.assertEqual(self.check('<a href="/Upbox/a/">a</a><a href="a/#here">b</a><a href="https://example.org/x">c</a>'
                                    '<a href="https://github.com/xlazam01/Upbox/blob/main/docs/PROTOCOL.md">d</a>'), [])

    def test_broken_links_fail(self):
        for link in ("/Upbox/b/", "/a/", "/Upbox/a/#there",
                     "https://github.com/xlazam01/Upbox/blob/main/docs/NONE.md"):
            self.assertEqual(len(self.check(f'<a href="{link}">x</a>')), 1, link)


if __name__ == "__main__":
    unittest.main()
