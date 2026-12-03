import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import xml.etree.ElementTree as ET
from scripts.generate_languages import aggregate, rows, render, generate, repositories

class LanguagesTests(unittest.TestCase):
    def test_aggregation(self):
        self.assertEqual(aggregate([{'Java': 2}, {}, {'Java': 3, 'Python': 5}]), {'Java': 5, 'Python': 5})
    def test_percentages_sort_and_other(self):
        result = rows({str(i): i + 1 for i in range(12)})
        self.assertEqual(len(result), 9)
        self.assertEqual(result[0][0], '11')
        self.assertEqual(result[-1][0], 'Other')
        self.assertAlmostEqual(sum(v for _, v in result), 100)
        self.assertEqual(rows({'B': 1, 'A': 1}), [('A', 50), ('B', 50)])
    def test_invalid_and_empty(self):
        for value in [[], {}, {'X': -1}, {'X': True}, {'X': 1.5}, {'X': 0}, {'\x00': 2}]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                aggregate([value])
    def test_selection(self):
        for value in ['', '[]', '["a/b", "A/B"]', '["https://example.com"]']:
            with self.assertRaises(ValueError):
                repositories(value)
    def test_svg_escaping(self):
        svg = render({'A<&': 3, 'Python': 1})
        ET.fromstring(svg)
        self.assertIn('A&lt;&amp;', svg)
        self.assertIn('75.0%', svg)
    def test_failure_preserves_and_success_is_stable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'languages.svg'
            path.write_text('previous', encoding='utf-8')
            for error in [HTTPError('redacted', 403, 'rate limit', {}, None), ValueError('invalid')]:
                def fail(*args):
                    raise error
                with self.assertRaises(Exception):
                    generate(path, '["owner/repo"]', 'synthetic', fail)
                self.assertEqual(path.read_text(), 'previous')
            generate(path, '["owner/repo"]', 'synthetic', lambda *args: {'Python': 12})
            ET.parse(path)
            before = path.stat().st_mtime_ns
            generate(path, '["owner/repo"]', 'synthetic', lambda *args: {'Python': 12})
            self.assertEqual(before, path.stat().st_mtime_ns)

if __name__ == '__main__':
    unittest.main()
