# SPDX-License-Identifier: CC-BY-SA-4.0
"""python -m unittest discover -s docs/site/scripts"""
import tempfile
import unittest
from pathlib import Path

import check_links
import gen_tables as gen


class Settings(unittest.TestCase):
    def setUp(self):
        self.table = gen.table_rows(gen.read("table"))
        self.texts = gen.descriptions(gen.read("profiles"))

    def test_every_firmware_key_is_on_the_page(self):
        page = gen.settings_page()
        for key in self.table:
            name, channel = gen.family(key)
            self.assertTrue(f"`{key}`" in page or (channel and f"`{name}`" in page), key)

    def test_a_setting_without_description_fails(self):
        del self.texts["po.2.name"]
        with self.assertRaisesRegex(gen.Problem, "po.2.name"):
            gen.settings_rows(self.table, self.texts)

    def test_a_description_without_setting_fails(self):
        del self.table["box.name"]
        with self.assertRaisesRegex(gen.Problem, "box.name"):
            gen.settings_rows(self.table, self.texts)

    def test_no_approval_notes_on_the_page(self):
        self.assertNotIn("MartinLaza", gen.settings_page())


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
        self.assertEqual(gen.main(["--check"]), 0)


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
