#!/usr/bin/env python3
"""Collect search leads. Leads never become verified listings automatically."""
import argparse
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/candidates.json'
SOURCES = ['X hackathon', 'LinkedIn hackathon', 'Reddit hackathon', 'Devpost hackathon', 'Devfolio hackathon', 'MLH hackathon', 'DoraHacks hackathon', 'Unstop hackathon', 'HackerEarth hackathon', 'lablab.ai hackathon', 'Kaggle competition', 'ETHGlobal hackathon', 'Hack2skill hackathon', 'Reskilll hackathon', 'HackIndia hackathon', 'HackerRank hackathon', 'TAIKAI hackathon', 'AngelHack hackathon', 'Superteam Earn hackathon', 'Luma hackathon', 'university hackathon']
REGIONS = ['Africa', 'Asia', 'Europe', 'North America', 'South America', 'Oceania', 'Middle East']
LOCAL = ['hackathon España', 'hackathon Brasil', 'hackathon India', 'hackathon France', 'hackathon Deutschland', 'hackathon 日本', 'hackathon مصر']
QUERIES = [f'{s} 2027 registration' for s in SOURCES] + [f'hackathon {r} 2027 registration' for r in REGIONS] + LOCAL

def fetch(query):
    url = 'https://news.google.com/rss/search?' + urllib.parse.urlencode({'q': query, 'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'})
    req = urllib.request.Request(url, headers={'User-Agent': 'OpenHackathons/1.0 (+https://github.com/iamaanahmad/OpenHackathons)'})
    with urllib.request.urlopen(req, timeout=15) as response:
        root = ET.fromstring(response.read(1_000_000))
    for item in root.findall('./channel/item')[:12]:
        title = item.findtext('title', '').strip()
        link = item.findtext('link', '').strip()
        if title and link and re.search(r'hackathon|buildathon|coding challenge|competition', title, re.I):
            yield {'title': title, 'discovery_url': link, 'query': query, 'status': 'unverified'}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit-queries', type=int, default=len(QUERIES))
    args = parser.parse_args()
    existing = json.loads(OUT.read_text()) if OUT.exists() else []
    by_url = {item['discovery_url']: item for item in existing}
    failures = []
    for query in QUERIES[:args.limit_queries]:
        try:
            for item in fetch(query):
                if item['discovery_url'] not in by_url:
                    item['discovered_on'] = date.today().isoformat()
                    by_url[item['discovery_url']] = item
        except Exception as error:
            failures.append(f'{query}: {type(error).__name__}')
    result = sorted(by_url.values(), key=lambda item: (item.get('discovered_on', ''), item['title']), reverse=True)[:500]
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(f'{len(result)} unverified leads; {len(failures)} query failures')
    if failures:
        print('\n'.join(failures))

if __name__ == '__main__':
    main()
