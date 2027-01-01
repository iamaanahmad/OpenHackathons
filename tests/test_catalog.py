import copy
import json
import re
from html import unescape
from urllib.parse import parse_qs, urlsplit
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from scripts.catalog import ROOT, PAGES_URL, REPO_URL, deadline_value, render, tracked_url, validate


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

    def test_conflicting_prize_can_have_unknown_amount(self):
        event = copy.deepcopy(self.events[0])
        event['prize'] = {'amount': None, 'currency': 'USD', 'label': 'Prize terms conflict'}
        self.assertEqual(validate([event]), [])
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch('scripts.catalog.ROOT', root), patch('scripts.catalog.SITE', root / 'site'):
                render([event], datetime(2027, 1, 1, tzinfo=timezone.utc))
                self.assertIn('Prize terms conflict', (root / 'site/index.html').read_text())
        event['prize']['amount'] = -1
        self.assertTrue(any('invalid prize' in error for error in validate([event])))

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

    def test_utm_preserves_existing_query_and_fragment(self):
        old = "https://example.com/events?locale=es&value=a%20b&value=c&UTM_SOURCE=old#join"
        new = tracked_url(old)
        self.assertTrue(new.startswith("https://example.com/events?locale=es&value=a%20b&value=c&"))
        self.assertEqual(urlsplit(new).fragment, "join")
        query = parse_qs(urlsplit(new).query)
        self.assertEqual(query["value"], ["a b", "c"])
        self.assertEqual(query["utm_source"], ["openhackathons"])
        self.assertEqual(query["utm_medium"], ["referral"])
        self.assertEqual(query["utm_campaign"], ["event_directory"])
        self.assertEqual(query["utm_content"], [PAGES_URL])
        self.assertNotIn("UTM_SOURCE", query)
        self.assertEqual(tracked_url(new), new)
        self.assertEqual(tracked_url("https://example.com"), tracked_url(tracked_url("https://example.com")))

    def test_all_generated_event_links_are_tagged_without_polluting_canonicals(self):
        event = copy.deepcopy(self.events[0])
        official = "https://example.com/event?locale=es#join"
        evidence = "https://example.com/rules?v=123"
        event.update(official_url=official, source_urls=[official, evidence],
                     deadline="2027-01-02", registration_status="open")
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch("scripts.catalog.ROOT", root), patch("scripts.catalog.SITE", root / "site"):
                render([event], datetime(2026, 12, 29, tzinfo=timezone.utc))
                detail = (root / "site/events" / (event["id"] + ".html")).read_text()
                links = [unescape(x) for x in re.findall(r'href="([^"]+)"', detail)]
                self.assertEqual(links.count(tracked_url(official)), 2)
                self.assertIn(tracked_url(evidence), links)
                self.assertIn('"url": "' + official + '"', detail)
                self.assertIn(f'rel="canonical" href="{PAGES_URL}events/{event["id"]}.html"', detail)
                self.assertNotIn("utm_", (root / "site/sitemap.xml").read_text())
                self.assertNotIn("utm_", (root / "site/index.html").read_text())
                readme = (root / "README.md").read_text()
                self.assertIn(tracked_url(official, REPO_URL), readme)
                self.assertNotIn(f"]({official})", readme)
                render([event], datetime(2027, 1, 3, tzinfo=timezone.utc))
                self.assertIn(tracked_url(official, REPO_URL), (root / "README.md").read_text())
                self.assertFalse((root / "site/events" / (event["id"] + ".html")).exists())

    def test_metadata_validation(self):
        for field, value in [('verification_status', 'verified-by-bot'), ('registration_status', 'maybe'), ('geographic_eligibility', {})]:
            events = copy.deepcopy(self.events[:1])
            events[0][field] = value
            self.assertTrue(validate(events), field)


if __name__ == '__main__':
    unittest.main()
