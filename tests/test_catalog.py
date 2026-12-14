import copy
import json
import unittest
from tempfile import TemporaryDirectory
from datetime import date
from pathlib import Path
from unittest.mock import patch
from scripts.catalog import ROOT, render, validate

class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events = json.loads((ROOT / 'data/events.json').read_text())

    def test_verified_seed_is_valid(self):
        self.assertEqual(validate(self.events), [])

    def test_duplicate_url_is_rejected(self):
        events = copy.deepcopy(self.events[:2])
        events[1]['official_url'] = events[0]['official_url']
        self.assertTrue(any('duplicate official URL' in error for error in validate(events)))

    def test_invalid_date_is_rejected(self):
        events = copy.deepcopy(self.events[:1])
        events[0]['deadline'] = 'tomorrow'
        self.assertTrue(any('invalid date' in error for error in validate(events)))

    def test_expiry_changes_open_count(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch('scripts.catalog.ROOT', root), patch('scripts.catalog.SITE', root / 'site'):
                open_count, expired = render(self.events, date(2027, 2, 1))
                self.assertEqual((open_count, expired), (0, len(self.events)))

if __name__ == '__main__':
    unittest.main()
