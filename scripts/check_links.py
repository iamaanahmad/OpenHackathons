#!/usr/bin/env python3
"""Produce an advisory report for manual review of organizer links."""
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(event, opener=urllib.request.urlopen):
    url = event['official_url']
    result = {'id': event['id'], 'name': event['name'], 'url': url, 'source_urls': event['source_urls'], 'checked_at': datetime.now(timezone.utc).isoformat(), 'status': None, 'final_url': None, 'method': None, 'outcome': None, 'next_action': None}
    for method in ('HEAD', 'GET'):
        request = urllib.request.Request(url, method=method, headers={'User-Agent': 'Mozilla/5.0 OpenHackathons link check', 'Range': 'bytes=0-1023'} if method == 'GET' else {'User-Agent': 'Mozilla/5.0 OpenHackathons link check'})
        try:
            with opener(request, timeout=12) as response:
                result.update(status=response.status, final_url=response.url, method=method)
                break
        except urllib.error.HTTPError as error:
            result.update(status=error.code, final_url=error.url, method=method)
            if method == 'HEAD' and error.code in (403, 405, 429, 501):
                continue
            break
        except Exception as error:
            result.update(status=type(error).__name__, method=method)
            if method == 'HEAD':
                continue
    status = result['status']
    if isinstance(status, int) and 200 <= status < 400:
        result['outcome'] = 'ok'
    elif status in (403, 429):
        result.update(outcome='blocked_or_rate_limited', next_action='Open the official URL in a browser; bot blocking does not prove closure.')
    elif status in (404, 410):
        result.update(outcome='possibly_broken', next_action='Check the organizer source and find a replacement URL or archive the event after manual review.')
    else:
        result.update(outcome='needs_review', next_action='Retry in a browser and check source URLs before changing the listing.')
    return result


def main():
    events = json.loads((ROOT / 'data/events.json').read_text())
    print(json.dumps([check(event) for event in events], indent=2))

if __name__ == '__main__':
    main()
