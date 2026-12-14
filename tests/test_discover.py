import unittest
from datetime import date
from unittest.mock import patch
from scripts.discover import canonical_url, fetch_news, fetch_platform, merge, queries, relevant


class DiscoveryTests(unittest.TestCase):
    def test_search_years_roll_forward(self):
        search = queries(date(2028, 1, 1))
        self.assertIn('Devpost hackathon 2028 registration', search)
        self.assertIn('Devpost hackathon 2029 registration', search)
        self.assertNotIn('Devpost hackathon 2027 registration', search)
        self.assertTrue(any('日本' in item for item in search))

    def test_canonical_url_removes_tracking(self):
        self.assertEqual(canonical_url('https://www.example.org/event/?utm_source=x&ref=home#top'), 'https://example.org/event?ref=home')

    def test_relevance_rejects_news_noise(self):
        self.assertFalse(relevant('Hackathon winners announced in annual digest', 'https://example.org'))
        self.assertFalse(relevant('Opinion on hackathon culture', 'https://example.org'))
        self.assertFalse(relevant('Hackathon registration guide for 2028', 'https://example.org'))
        self.assertFalse(relevant('Global Hackathon 2028 problem statements released', 'https://example.org'))
        self.assertTrue(relevant('2028 Global Hackathon registration opens', 'https://example.org'))

    def test_direct_platform_links_are_review_leads(self):
        html = b'<a href="/events/build-2028">Build 2028</a><a href="/about">About</a>'
        with patch('scripts.discover.request', return_value=html):
            leads = list(fetch_platform('ETHGlobal', 'https://ethglobal.com/events', r'^/events/[^/]+'))
        self.assertEqual(len(leads), 1)
        self.assertEqual(leads[0]['status'], 'unverified')

    def test_mlh_event_card_uses_event_name(self):
        html = b'<a href="https://example.org/hack">Austin, TexasExample Hackathon 2028JAN 08 - 10Austin, Texas, USIn-Person</a>'
        with patch('scripts.discover.request', return_value=html):
            leads = list(fetch_platform('MLH', 'https://www.mlh.com/seasons/{year}/events', r'.*', date(2028, 1, 1)))
        self.assertEqual(len(leads), 1)
        self.assertEqual(leads[0]['title'], 'Example Hackathon 2028')

    def test_old_news_is_rejected(self):
        rss = b'<rss><channel><item><title>Global Hackathon 2025 registration opens</title><link>https://example.org/old</link></item></channel></rss>'
        with patch('scripts.discover.request', return_value=rss):
            self.assertEqual(list(fetch_news('hackathon', date(2028, 1, 1))), [])

    def test_merge_deduplicates_url_and_title_without_retimestamping(self):
        old = {'title':'Global Hackathon 2028 registration opens', 'discovery_url':'https://example.org/event?utm_source=x', 'status':'unverified', 'discovered_on':'2027-12-01'}
        fresh = {'title':'Global Hackathon 2028 registration opens', 'discovery_url':'https://example.org/event', 'status':'unverified', 'source':'Devpost'}
        result = merge([old], [fresh], date(2028, 1, 1))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['discovered_on'], '2027-12-01')

    def test_failed_platform_refresh_keeps_existing_lead(self):
        old = {'title': 'Example Hackathon 2028', 'discovery_url': 'https://example.org/hack', 'source': 'MLH', 'status': 'unverified', 'discovered_on': '2027-12-01'}
        result = merge([old], [], date(2028, 1, 1), refreshed_sources={'Devfolio'})
        self.assertEqual(result, [old])

    def test_existing_cross_platform_duplicate_prefers_organizer_link(self):
        platform = {'title': 'Example Hackathon 2028', 'discovery_url': 'https://example.devfolio.co', 'source': 'Devfolio', 'status': 'unverified', 'discovered_on': '2027-12-01'}
        organizer = {'title': 'Example Hackathon 2028', 'discovery_url': 'https://example.org/hack', 'source': 'MLH', 'status': 'unverified', 'discovered_on': '2027-12-01'}
        result = merge([platform, organizer], [], date(2028, 1, 1), refreshed_sources=set())
        self.assertEqual(result, [organizer])


if __name__ == '__main__':
    unittest.main()
