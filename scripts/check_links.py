#!/usr/bin/env python3
"""Check organizer links without changing verified event facts."""
import json
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
events = json.loads((ROOT / 'data/events.json').read_text())
results = []
for event in events:
    req = urllib.request.Request(event['official_url'], method='HEAD', headers={'User-Agent': 'Mozilla/5.0 OpenHackathons link check'})
    try:
        with urllib.request.urlopen(req, timeout=12) as response:
            status = response.status
    except urllib.error.HTTPError as error:
        status = error.code
    except Exception:
        status = 'unreachable'
    results.append({'id': event['id'], 'url': event['official_url'], 'status': status})
print(json.dumps(results, indent=2))
# A blocked bot request is not proof that an event is closed.
