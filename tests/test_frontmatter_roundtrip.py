"""Skill context frontmatter retains rendered literal quotes and slashes."""
import unittest

from support import load_script_module


class FrontmatterRoundTripTest(unittest.TestCase):
    def test_rendered_quotes_and_backslashes_are_lossless(self):
        migration = load_script_module()
        expected = {
            'description': r'Use "qa" fixture from tests\mock',
            'paths': ['path with "quote".md', r'foo\bar/**'],
            'alwaysApply': False,
        }
        data = expected
        for _ in range(3):
            data, body = migration.parse_frontmatter(
                migration.render_frontmatter(data, 'Fixture instruction.\n')
            )
            self.assertEqual(data, expected)
            self.assertEqual(body, 'Fixture instruction.\n')
