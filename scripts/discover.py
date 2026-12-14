#!/usr/bin/env python3
"""Collect review leads from platforms and news; never publish them as events."""
import argparse
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/candidates.json'
SOURCES = ['X hackathon', 'LinkedIn hackathon', 'Reddit hackathon', 'Devpost hackathon', 'Devfolio hackathon', 'MLH hackathon', 'DoraHacks hackathon', 'Unstop hackathon', 'HackerEarth hackathon', 'lablab.ai hackathon', 'Kaggle competition', 'ETHGlobal hackathon', 'Hack2skill hackathon', 'Reskilll hackathon', 'HackIndia hackathon', 'HackerRank hackathon', 'TAIKAI hackathon', 'AngelHack hackathon', 'Superteam Earn hackathon', 'Luma hackathon', 'university hackathon']
REGIONS = ['Africa', 'Asia', 'Europe', 'North America', 'South America', 'Oceania', 'Middle East']
LOCAL = ['hackathon España', 'hackathon Brasil', 'hackathon India', 'hackathon France', 'hackathon Deutschland', 'hackathon 日本', 'hackathon مصر', 'hackathon Afrique', 'hackathon México', 'hackathon Indonesia', 'هاكاثون تسجيل', 'ハッカソン 募集', 'hackathon inscrição']
# A platform page is a discovery source, not proof that a listed event is current.
PLATFORMS = [
    ('Devpost', 'https://devpost.com/hackathons', r'^/[^/]+$'),
    ('MLH', 'https://www.mlh.com/seasons/{year}/events', r'.*'),
    ('Devfolio', 'https://devfolio.co/hackathons', r'.*'),
    ('DoraHacks', 'https://dorahacks.io/hackathon', r'^/hackathon/[^/]+'),
    ('TAIKAI', 'https://taikai.network/hackathons', r'^/(?:en/)?[^/]+/hackathons/[^/]+/?$'),
    ('ETHGlobal', 'https://ethglobal.com/events', r'^/events/[^/]+'),
]
BAD_TITLE = re.compile(r'\b(winners?|wins?|won|awarded|recap|highlights?|opinion|interview|roundup|digest|how to|guides?|past events?|price crash)\b', re.I)
EVENT_WORD = re.compile(r'hackathon|buildathon|coding challenge|developer competition|ハッカソン|هاكاثون', re.I)


def queries(today):
    years = (today.year, today.year + 1)
    return [f'{source} {year} registration' for source in SOURCES for year in years] + [f'hackathon {region} {year} registration' for region in REGIONS for year in years] + LOCAL


def canonical_url(url):
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    query = [(k, v) for k, v in query if not k.lower().startswith('utm_') and k.lower() not in {'fbclid', 'gclid', 'oc'}]
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc.lower().removeprefix('www.'), parts.path.rstrip('/') or '/', urllib.parse.urlencode(query), ''))


def title_key(title):
    title = re.split(r'\s+[|–-]\s+', title, maxsplit=1)[0]
    return re.sub(r'[^\w]+', '', title.casefold())


def mlh_title(label):
    match = re.search(r'(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\s+\d{1,2}\s*-\s*\d{1,2}', label)
    if not match:
        return label
    before, after = label[:match.start()], label[match.end():]
    place = re.match(r'(.+?)(?:In-Person|Online|Hybrid)', after)
    if place:
        location = re.sub(r',\s*[A-Z]{2}$', '', place.group(1))
        if before.startswith(location):
            before = before[len(location):]
    return before.strip()


def relevant(title, url, direct=False, today=None):
    if BAD_TITLE.search(title) or len(title) < 8 or len(title) > 160:
        return False
    if today:
        years = [int(year) for year in re.findall(r'\b20\d{2}\b', title)]
        if years and max(years) < today.year:
            return False
    if direct:
        return bool(title_key(title)) and not re.search(r'^(learn more|view details|register|apply now|home)$', title, re.I)
    return bool(EVENT_WORD.search(title) and re.search(r'\b(register|registration|apply|applications?|open|upcoming|deadline|launch|announc|host|scheduled|starts)\w*\b', title, re.I))


def request(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'OpenHackathons/1.0 (+https://github.com/iamaanahmad/OpenHackathons)'})
    with urllib.request.urlopen(req, timeout=15) as response:
        return response.read(1_000_000)


def fetch_news(query, today=None):
    url = 'https://news.google.com/rss/search?' + urllib.parse.urlencode({'q': query, 'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'})
    root = ET.fromstring(request(url))
    for item in root.findall('./channel/item')[:12]:
        title, link = item.findtext('title', '').strip(), item.findtext('link', '').strip()
        if link and relevant(title, link, today=today):
            yield {'title': title, 'discovery_url': link, 'source': 'Google News', 'query': query, 'status': 'unverified'}


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.href, self.label = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.href = dict(attrs).get('href')
            self.label = []

    def handle_data(self, data):
        if self.href is not None:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag == 'a' and self.href:
            self.links.append((self.href, ' '.join(''.join(self.label).split())))
            self.href = None


def fetch_platform(name, base, path_pattern, today=None):
    if today is None:
        today = date.today()
    base = base.format(year=today.year + (today.month == 12)) if '{year}' in base else base
    parser = Links()
    parser.feed(request(base).decode('utf-8', 'replace'))
    host = urllib.parse.urlsplit(base).hostname
    for href, title in parser.links:
        if name == 'Devfolio' and href.rstrip('/') == '/hackathons/past':
            break
        url = urllib.parse.urljoin(base, href)
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != 'https':
            continue
        if name == 'MLH':
            # MLH points event cards to organizer sites. Card text includes the event month.
            if not re.search(r'(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\s+\d{1,2}', title):
                continue
            title = mlh_title(title)
        elif name == 'Devfolio':
            if not parsed.hostname or not parsed.hostname.endswith('.devfolio.co') or parsed.hostname == 'guide.devfolio.co':
                continue
        elif parsed.hostname != host or not re.match(path_pattern, parsed.path):
            continue
        if name == 'TAIKAI' and re.match(r'^(?:Finished|Ended|Closed)', title, re.I):
            continue
        if relevant(title, url, direct=True, today=today):
            yield {'title': title, 'discovery_url': canonical_url(url), 'source': name, 'query': base, 'status': 'unverified'}


def merge(existing, incoming, today, refreshed_sources=None):
    result = {}
    if refreshed_sources is None:
        refreshed_sources = {'Devfolio', 'MLH'}
    live_direct = {canonical_url(item['discovery_url']): item for item in incoming if item.get('source') in {'Devfolio', 'MLH'}}
    # Prefer organizer links surfaced by MLH over a second platform listing.
    existing = sorted(existing, key=lambda item: {'MLH': 0, 'Devfolio': 1}.get(item.get('source'), 2))
    seen_titles = set()
    for item in existing:
        source = item.get('source')
        if source in refreshed_sources & {'Devfolio', 'MLH'} and canonical_url(item.get('discovery_url', '')) not in live_direct:
            continue
        if source in refreshed_sources & {'Devfolio', 'MLH'}:
            item['title'] = live_direct[canonical_url(item['discovery_url'])]['title']
        if source not in (None, 'Google News') and source not in {name for name, _, _ in PLATFORMS}:
            continue
        if source == 'TAIKAI' and re.match(r'^(?:Finished|Ended|Closed)', item.get('title', ''), re.I):
            continue
        if source == 'Devfolio' and urllib.parse.urlsplit(item.get('discovery_url', '')).hostname == 'guide.devfolio.co':
            continue
        title = title_key(item.get('title', ''))
        if title in seen_titles:
            continue
        if item.get('status') == 'unverified' and relevant(item.get('title', ''), item.get('discovery_url', ''), source not in (None, 'Google News'), today):
            if source is None:
                item['source'] = 'Google News'
            result[canonical_url(item['discovery_url'])] = item
            seen_titles.add(title)
    title_index = {title_key(item['title']) for item in result.values()}
    for item in incoming:
        source = item.get('source')
        if not relevant(item.get('title', ''), item.get('discovery_url', ''), source != 'Google News', today):
            continue
        url = canonical_url(item['discovery_url'])
        title = title_key(item['title'])
        if url in result or title in title_index:
            continue
        item['discovery_url'] = url
        item['discovered_on'] = today.isoformat()
        result[url] = item
        title_index.add(title)
    return sorted(result.values(), key=lambda item: (item.get('discovered_on', ''), item['title']), reverse=True)[:500]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit-queries', type=int, default=None)
    args = parser.parse_args()
    today = date.today()
    existing = json.loads(OUT.read_text()) if OUT.exists() else []
    incoming, failures, refreshed_sources = [], [], set()
    for name, base, pattern in PLATFORMS:
        try:
            found = list(fetch_platform(name, base, pattern, today))
            if not found:
                raise ValueError('no event cards found')
            incoming.extend(found)
            refreshed_sources.add(name)
        except Exception as error:
            failures.append(f'{name}: {type(error).__name__}')
    search_queries = queries(today)
    for query in search_queries[:args.limit_queries]:
        try:
            incoming.extend(fetch_news(query, today))
        except Exception as error:
            failures.append(f'{query}: {type(error).__name__}')
    result = merge(existing, incoming, today, refreshed_sources)
    output = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    if not OUT.exists() or OUT.read_text() != output:
        OUT.write_text(output)
    print(f'{len(result)} unverified leads; {len(failures)} source failures')
    if failures:
        print('\n'.join(failures))

if __name__ == '__main__':
    main()
