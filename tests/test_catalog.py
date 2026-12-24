import copy
import json
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from scripts.catalog import ROOT, deadline_value, render, validate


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

    def test_invalid_date_and_naive_time_are_rejected(self):
        for value in ('tomorrow', '2027-01-01T15:00:00'):
            events = copy.deepcopy(self.events[:1])
            events[0]['deadline'] = value
            self.assertTrue(any('invalid date' in error for error in validate(events)))

    def test_timezone_deadline(self):
        self.assertEqual(deadline_value('2027-01-01T00:30:00+05:30'), datetime(2026, 12, 31, 19, tzinfo=timezone.utc))
        self.assertEqual(deadline_value('2027-01-01'), datetime(2027, 1, 1, 23, 59, 59, 999999, timezone.utc))

    def test_expiry_changes_at_actual_instant(self):
        event = copy.deepcopy(self.events[0])
        event['deadline'] = '2027-01-01T00:30:00+05:30'
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch('scripts.catalog.ROOT', root), patch('scripts.catalog.SITE', root / 'site'):
                self.assertEqual(render([event], datetime(2026, 12, 31, 18, tzinfo=timezone.utc)), (1, 0))
                self.assertEqual(render([event], datetime(2026, 12, 31, 19, 0, 1, tzinfo=timezone.utc)), (0, 1))

    def test_unverified_never_publishes_and_hybrid_schema_is_correct(self):
        events = copy.deepcopy(self.events)
        hybrid = next(e for e in events if e['mode'] == 'hybrid')
        # The live event can close or expire independently of this test.
        hybrid.update(deadline='2026-12-18', registration_status='open',
                      verification_status='verified')
        for event in events:
            if event is not hybrid:
                event['verification_status'] = 'needs_review'
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch('scripts.catalog.ROOT', root), patch('scripts.catalog.SITE', root / 'site'):
                self.assertEqual(render(events, datetime(2026, 12, 14, tzinfo=timezone.utc)), (1, 0))
                page = (root / 'site/events' / (hybrid['id'] + '.html')).read_text()
                self.assertIn('MixedEventAttendanceMode', page)
                self.assertNotIn('Checked against organizer pages on', (root / 'site/index.html').read_text())
                hybrid['registration_status'] = 'closed'
                self.assertEqual(render(events, datetime(2026, 12, 14, tzinfo=timezone.utc)), (0, 1))

    def test_sponsor_card_survives_catalog_generation(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch('scripts.catalog.ROOT', root), patch('scripts.catalog.SITE', root / 'site'):
                render([], datetime(2026, 12, 24, tzinfo=timezone.utc))
                page = (root / 'site/index.html').read_text()
                self.assertEqual(page.count('https://github.com/sponsors/iamaanahmad'), 1)
                self.assertIn('aria-labelledby="sponsor-title"', page)
                self.assertIn('Support OpenHackathons', page)
                self.assertLess(page.index('class="sponsor-card'), page.index('id="explore"'))

    def test_metadata_validation(self):
        for field, value in [('verification_status', 'verified-by-bot'), ('registration_status', 'maybe'), ('geographic_eligibility', {})]:
            events = copy.deepcopy(self.events[:1])
            events[0][field] = value
            self.assertTrue(validate(events), field)


if __name__ == '__main__':
    unittest.main()
