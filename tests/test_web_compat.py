"""Static checks for Safari 9 CSS/HTML rules that ESLint cannot see."""
import glob
import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web')


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


class WebCompatTests(unittest.TestCase):
    def setUp(self):
        # Comments may name the banned features, so drop them first.
        self.css = {p: re.sub(r'/\*.*?\*/', '', read(p), flags=re.S) for p in glob.glob(os.path.join(WEB, '**', '*.css'), recursive=True)}
        self.html = read(os.path.join(WEB, 'index.html'))

    def test_css_has_no_unsupported_features(self):
        for path, css in self.css.items():
            for pattern, why in ((r'display:\s*grid', 'CSS grid'), (r'var\(--', 'CSS variables'),
                                 (r'--[\w-]+\s*:', 'CSS variables'), (r'backdrop-filter', 'backdrop-filter'),
                                 (r'@supports', '@supports')):
                self.assertIsNone(re.search(pattern, css), '%s uses %s' % (path, why))

    def test_every_flex_display_has_webkit_fallbacks(self):
        for path, css in self.css.items():
            for block in re.findall(r'\{[^}]*\}', css):
                if re.search(r'display:\s*flex', block):
                    self.assertIn('display: -webkit-box', block, path)
                    self.assertIn('display: -webkit-flex', block, path)

    def test_html_loads_nothing_external_or_modern(self):
        self.assertNotRegex(self.html, r'(src|href)="(https?:)?//')
        self.assertNotIn('type="module"', self.html)

    def test_every_script_and_asset_exists(self):
        for ref in re.findall(r'(?:src|href)="([^"]+)"', self.html):
            self.assertTrue(os.path.isfile(os.path.join(WEB, ref)), 'missing ' + ref)


if __name__ == '__main__':
    unittest.main()
