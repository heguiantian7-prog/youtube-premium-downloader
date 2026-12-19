import ast
import json
import unittest
from pathlib import Path
from string import Formatter

import engine

ROOT = Path(__file__).resolve().parent


class LanguageTests(unittest.TestCase):
    def tearDown(self):
        engine.set_language("en")

    def test_worker_language(self):
        for lang, expected in [
            ("ja", "再生リスト"),
            ("en", "playlist"),
            ("fr", "playlist"),
        ]:
            with self.subTest(language=lang):
                engine.set_language(lang)
                with self.assertRaisesRegex(engine.Problem, expected):
                    engine.normalize(
                        "https://www.youtube.com/watch?v=abcdefghijk", True
                    )

    def test_catalog_and_placeholders(self):
        tree = ast.parse((ROOT / "engine.py").read_text())
        keys = {
            node.args[0].value
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "tr"
        }
        catalog = json.loads((ROOT / "ja.lproj" / "engine.json").read_text())
        self.assertEqual(keys, set(catalog))

        def fields(text):
            return sorted(k for _, k, _, _ in Formatter().parse(text) if k)

        for key, text in catalog.items():
            self.assertEqual(fields(key), fields(text), key)
