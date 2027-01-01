#!/usr/bin/env python3
"""Validate the source catalog and render README and static Pages files."""
import argparse
import hashlib
import html
import json
import re
from datetime import date, datetime, time, timezone, timedelta
from pathlib import Path
from urllib.parse import unquote_plus, urlencode, urlparse, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/events.json"
SITE = ROOT / "site"
REQUIRED = {"id", "name", "organizer", "description", "start_date", "end_date", "deadline", "deadline_label", "region", "country", "city", "mode", "technologies", "eligibility", "team_size", "prize", "travel_sponsorship", "fee", "tracks", "official_url", "source_urls", "last_verified", "featured", "added_at", "updated_at", "verification_status", "registration_status", "geographic_eligibility"}


def deadline_value(value):
    if len(value) == 10:
        return datetime.combine(date.fromisoformat(value), time.max, timezone.utc)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timed deadline must include a timezone")
    return parsed.astimezone(timezone.utc)


def validate(events):
    errors, ids, urls = [], set(), set()
    for n, event in enumerate(events, 1):
        missing = REQUIRED - event.keys()
        if missing:
            errors.append(f"row {n}: missing {', '.join(sorted(missing))}")
            continue
        ident = event["id"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", ident) or ident in ids:
            errors.append(f"row {n}: invalid or repeated id")
        ids.add(ident)
        url = event["official_url"].rstrip("/").lower()
        if url in urls:
            errors.append(f"row {n}: duplicate official URL")
        urls.add(url)
        if event["mode"] not in ("online", "offline", "hybrid"):
            errors.append(f"row {n}: invalid mode")
        try:
            start = date.fromisoformat(event["start_date"])
            end = date.fromisoformat(event["end_date"])
            cutoff = deadline_value(event["deadline"])
            for field in ("last_verified", "added_at", "updated_at"):
                date.fromisoformat(event[field])
            if event["updated_at"] < event["added_at"]:
                errors.append(f"row {n}: updated_at before added_at")
            # Local closing times can fall on the next UTC day.
            if end < start or cutoff.date() > end + timedelta(days=1):
                errors.append(f"row {n}: inconsistent dates")
        except (ValueError, TypeError):
            errors.append(f"row {n}: invalid date")
        if event["verification_status"] not in ("verified", "needs_review"):
            errors.append(f"row {n}: invalid verification status")
        if event["registration_status"] not in ("open", "closed", "unknown"):
            errors.append(f"row {n}: invalid registration status")
        geo = event["geographic_eligibility"]
        if not isinstance(geo, dict) or geo.get("scope") not in ("global", "regional", "country", "unknown") or not isinstance(geo.get("allowed_countries"), list) or not isinstance(geo.get("excluded_countries"), list):
            errors.append(f"row {n}: invalid geographic eligibility")
        for key in ("official_url",):
            if urlparse(event[key]).scheme != "https":
                errors.append(f"row {n}: {key} must use HTTPS")
        if not event["source_urls"] or event["official_url"] not in event["source_urls"]:
            errors.append(f"row {n}: official URL must be a source")
        if not isinstance(event["technologies"], list) or not isinstance(event["tracks"], list):
            errors.append(f"row {n}: tags must be lists")
        if event.get("adult_minimum") not in (None, "18-plus", "majority"):
            errors.append(f"row {n}: invalid adult minimum")
        prize = event["prize"]
        if prize is not None and (prize.get("amount") is not None and (not isinstance(prize["amount"], (int, float)) or prize["amount"] < 0) or not prize.get("currency") or not prize.get("label")):
            errors.append(f"row {n}: invalid prize")
    return errors


PAGES_URL = "https://iamaanahmad.github.io/OpenHackathons/"
REPO_URL = "https://github.com/iamaanahmad/OpenHackathons"


def tracked_url(url, origin=PAGES_URL):
    """Append consistent referral attribution without modifying catalog URLs."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.netloc:
        return url
    tags = {
        "utm_source": "openhackathons",
        "utm_medium": "referral",
        "utm_campaign": "event_directory",
        "utm_content": origin,
    }
    # Preserve original query encoding, repeated parameters and anchors.
    query = [
        pair for pair in parts.query.split("&") if pair
        and unquote_plus(pair.split("=", 1)[0]).lower() not in tags
    ]
    query.append(urlencode(tags))
    return urlunsplit(parts._replace(query="&".join(query)))


def esc(value):
    return html.escape(str(value), quote=True)


def render(events, as_of):
    if isinstance(as_of, date) and not isinstance(as_of, datetime):
        as_of = datetime.combine(as_of, time.min, timezone.utc)
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must include a timezone")
    as_of = as_of.astimezone(timezone.utc)
    today = as_of.date()
    published = [e for e in events if e["verification_status"] == "verified"]
    active = sorted((e for e in published if deadline_value(e["deadline"]) >= as_of and e["registration_status"] != "closed"), key=lambda e: deadline_value(e["deadline"]))
    expired = sorted((e for e in published if deadline_value(e["deadline"]) < as_of or e["registration_status"] == "closed"), key=lambda e: deadline_value(e["deadline"]), reverse=True)
    catalog_updated = max((e["updated_at"] for e in published), default="unknown")
    intro = "Find verified hackathons worldwide. Filter by region, mode, technology, prize, and deadline. Every listing links to its organizer."
    readme = ["# OpenHackathons", "", intro, "", f"**{len(active)} current listings** · Catalog updated {catalog_updated} · [Search the website](https://iamaanahmad.github.io/OpenHackathons/)", "", "Missing details stay unknown. Dates and eligibility can change; check the official page before entering.", "", "## Current hackathons", "", "| Deadline | Hackathon | Region / mode | Prize | Official source |", "|---|---|---|---|---|"]
    for e in active:
        prize = e["prize"]["label"] if e["prize"] else "Not announced"
        readme.append(f'| {e["deadline_label"]} | [{e["name"]}]({tracked_url(e["official_url"], REPO_URL)}) | {e["region"]} / {e["mode"]} | {prize} | [Organizer]({tracked_url(e["official_url"], REPO_URL)}) |')
    readme += ["", "## Browse by category", ""]
    categories = [("Online", lambda e: e["mode"] == "online"), ("In person", lambda e: e["mode"] == "offline"), ("Hybrid", lambda e: e["mode"] == "hybrid")]
    categories += [(region, lambda e, region=region: e["region"] == region) for region in sorted({e["region"] for e in active})]
    categories += [(country, lambda e, country=country: e["country"] == country) for country in sorted({e["country"] for e in active if e["country"]})]
    for title, predicate in categories:
        subset = [e for e in active if predicate(e)]
        if subset:
            readme += [f"### {title}", "", ", ".join(f'[{e["name"]}]({tracked_url(e["official_url"], REPO_URL)})' for e in subset), ""]
    readme += ["## Recently added", "", ", ".join(f'[{e["name"]}]({tracked_url(e["official_url"], REPO_URL)})' for e in active if e["added_at"] >= (today - timedelta(days=7)).isoformat()) or "No entries this week.", "", "## Closing soon", "", ", ".join(f'[{e["name"]}]({tracked_url(e["official_url"], REPO_URL)})' for e in active if deadline_value(e["deadline"]) <= as_of + timedelta(days=7)) or "No deadlines within seven days.", "", "## High prize", "", ", ".join(f'[{e["name"]}]({tracked_url(e["official_url"], REPO_URL)})' for e in active if e["prize"] and e["prize"]["currency"] == "USD" and (e["prize"]["amount"] or 0) >= 25000) or "No verified high-prize entries.", "", "## Travel sponsored", "", ", ".join(f'[{e["name"]}]({tracked_url(e["official_url"], REPO_URL)})' for e in active if e["travel_sponsorship"] is True) or "No verified travel offers yet.", "", "## Contribute", "", "Add or correct an event in [`data/events.json`](data/events.json). Include an official source. See [CONTRIBUTING.md](CONTRIBUTING.md).", "", "## Data and license", "", "Event links include OpenHackathons referral UTM tags; catalog data and canonical links stay untagged. The repository code and original text use the MIT License. See [LICENSE](LICENSE).", ""]
    readme += ["## Build evidence", "", "[Five finished builds and dated link checks](https://with.md/s/ooxjrl5a). Four of eight original proof links worked on 19 December 2026; check the index's status notes for older links.", ""]
    if expired:
        readme += ["## Past events", "", "These listings have passed their recorded entry deadlines or closed registration.", ""]
        readme += ["| Recorded deadline | Hackathon | Official source |", "|---|---|---|"]
        for e in expired:
            readme.append(f'| {e["deadline"][:10]} | {e["name"]} | [Organizer]({tracked_url(e["official_url"], REPO_URL)}) |')
        readme.append("")
    (ROOT / "README.md").write_text("\n".join(readme), encoding="utf-8")
    SITE.mkdir(exist_ok=True)
    app_version = hashlib.sha256((Path(__file__).resolve().parents[1] / "site" / "app.js").read_bytes()).hexdigest()[:12]
    style_version = hashlib.sha256((Path(__file__).resolve().parents[1] / "site" / "style.css").read_bytes()).hexdigest()[:12]
    payload = json.dumps(active, ensure_ascii=False).replace("</", "<\\/")
    next_event = active[0] if active else None
    next_deadline = (f'''<aside class="hero-feature" aria-label="Next deadline"><div class="feature-top"><span>Next deadline</span></div><div><p class="feature-date">{esc(next_event['deadline_label'])}</p><h2><a href="events/{esc(next_event['id'])}.html">{esc(next_event['name'])}</a></h2><p class="feature-meta">{esc(next_event['region'])} / {esc(next_event['mode'].title())}</p></div><a class="feature-link" href="events/{esc(next_event['id'])}.html">See event details <span aria-hidden="true">↗</span></a></aside>''' if next_event else '')
    cards = "\n".join(f'''<article class="event" data-id="{esc(e['id'])}"><div class="event-main"><p class="eyebrow">{esc(e['organizer'])} · {esc(e['region'])} · {esc(e['mode'].title() if e['mode'] != 'offline' else 'In person')}</p><h3><a href="events/{esc(e['id'])}.html">{esc(e['name'])}</a></h3><p>{esc(e['description'])}</p></div><div class="event-bottom"><time class="time" datetime="{esc(e['deadline'])}">{esc(e['deadline_label'])}</time><span>{esc(e['prize']['label'] if e['prize'] else 'Prize not announced')}</span><a href="events/{esc(e['id'])}.html">View details →</a></div></article>''' for e in active)
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="{esc(intro)}"><meta name="theme-color" content="#f5f5f0"><title>Upcoming Hackathons | OpenHackathons</title><link rel="canonical" href="https://iamaanahmad.github.io/OpenHackathons/"><link rel="stylesheet" href="style.css?v={style_version}"><script type="application/ld+json">{json.dumps({'@context':'https://schema.org','@type':'CollectionPage','name':'OpenHackathons','url':'https://iamaanahmad.github.io/OpenHackathons/'})}</script></head><body><a class="skip-link" href="#explore">Skip to events</a><header class="site-header"><div class="wrap nav"><a class="brand" href="./"><span class="brand-mark" aria-hidden="true">OH</span>OpenHackathons</a><a class="nav-link" href="https://github.com/iamaanahmad/OpenHackathons">Contribute on GitHub ↗</a></div></header><main><section class="hero"><div class="wrap hero-grid"><div><p class="eyebrow light">OPEN SOURCE DIRECTORY</p><h1>Find a hackathon.</h1><p class="hero-copy">Search verified hackathons by deadline, format, and where you can apply from.</p><a class="primary" href="#explore">Browse {len(active)} current {'event' if len(active) == 1 else 'events'} <span>↘</span></a></div>{next_deadline}</div></section><aside class="sponsor-card wrap" aria-labelledby="sponsor-title"><span class="sponsor-icon" aria-hidden="true"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M20.8 8.6c0 4.1-8.8 9.4-8.8 9.4S3.2 12.7 3.2 8.6c0-2.4 1.9-4.2 4.2-4.2 2 0 3.5 1.1 4.6 2.7 1.1-1.6 2.6-2.7 4.6-2.7 2.3 0 4.2 1.8 4.2 4.2Z"/></svg></span><div class="sponsor-copy"><h2 id="sponsor-title">Support OpenHackathons</h2><p>Help Amaan Ahmad keep this free, open-source directory up to date.</p></div><a class="sponsor-link" href="https://github.com/sponsors/iamaanahmad" rel="noopener noreferrer">Sponsor on GitHub <span aria-hidden="true">↗</span></a></aside><section id="explore" class="explore wrap"><div class="section-head"><h2>Current events</h2><div class="count" role="status"><strong id="result-count">{len(active)}</strong><span>shown</span></div></div><div class="filter-panel"><div class="filters"><label class="search"><span>Search</span><input id="search" type="search" placeholder="Name, organizer, technology…" autocomplete="off"></label><label>Apply from<select id="apply-from" aria-describedby="geography-help"><option value="">Any country</option></select></label><label>Mode<select id="mode"><option value="">Any mode</option><option value="online">Online</option><option value="offline">In person</option><option value="hybrid">Hybrid</option></select></label><label>Sort<select id="sort"><option value="deadline">Soonest deadline</option><option value="prize">Highest USD prize</option><option value="new">Recently added</option></select></label></div><p id="geography-help">“Apply from” uses published country rules and hides unknowns. Check the event for other restrictions.</p><details class="advanced"><summary>More filters</summary><div class="filters"><label>Event region<select id="region"><option value="">All regions</option></select></label><label>Event location<select id="country"><option value="">Any location</option></select></label><label>Technology<select id="tech"><option value="">All technologies</option></select></label><label>Eligibility<select id="eligibility"><option value="">All eligibility</option><option value="students">Students</option><option value="adults">Adult minimum required</option></select></label></div></details><div class="quick"><button data-quick="soon">Closing soon</button><button data-quick="prize">High prize</button><button data-quick="travel">Travel sponsored</button><button data-quick="new">Newly added</button><button id="reset">Clear filters</button></div></div><div class="event-grid" id="events">{cards}</div><p id="empty" class="empty" hidden>No events match these filters. Try a wider search.</p></section><section class="method"><div class="wrap method-grid"><div><h2>Suggest an event</h2></div><div><p>Listings need an official organizer source. Missing facts stay blank until verified. Add an event or fix a detail through a pull request.</p><a href="https://github.com/iamaanahmad/OpenHackathons/blob/main/CONTRIBUTING.md">Read the contribution guide ↗</a><p class="evidence-note"><a href="https://with.md/s/ooxjrl5a" rel="noopener noreferrer">See five finished builds ↗</a><span>Link check: 19 Dec 2026. Four of eight original proof links worked.</span></p></div></div></section></main><footer><div class="wrap foot"><span>OpenHackathons · Open-source event directory</span></div></footer><script id="catalog-data" type="application/json">{payload}</script><script src="app.js?v={app_version}" defer></script></body></html>'''
    (SITE / "index.html").write_text(page, encoding="utf-8")
    event_dir = SITE / "events"
    event_dir.mkdir(exist_ok=True)
    for stale in event_dir.glob("*.html"):
        if stale.stem not in {e["id"] for e in active}:
            stale.unlink()
    for e in active:
        path = event_dir / f"{e['id']}.html"
        prize = e["prize"]["label"] if e["prize"] else "Not announced"
        rows = [("Organizer",e["organizer"]),( "Dates",f"{e['start_date']} to {e['end_date']}"),("Deadline",e["deadline_label"]),("Location",", ".join(v for v in (e["city"],e["country"]) if v) or e["region"]),("Mode",e["mode"].title()),("Prize",prize),("Eligibility",e["eligibility"]),("Team size",e["team_size"] or "Not stated"),("Travel sponsorship","Yes" if e["travel_sponsorship"] is True else "Not stated"),("Fees",e["fee"] or "Not stated"),("Technologies",", ".join(e["technologies"]) or "Not stated"),("Tracks",", ".join(e["tracks"]) or "Not stated"),("Source checked",e["last_verified"]), ("Added",e["added_at"]), ("Updated",e["updated_at"]), ("Registration",e["registration_status"].title()), ("Geographic eligibility", e["geographic_eligibility"].get("notes") or e["geographic_eligibility"]["scope"].title())]
        facts = "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k,v in rows)
        sources = "".join(f'<li><a href="{esc(tracked_url(u))}" rel="noopener noreferrer">{esc(u)}</a></li>' for u in e["source_urls"])
        structured = {"@context":"https://schema.org","@type":"Event","name":e["name"],"description":e["description"],"startDate":e["start_date"],"endDate":e["end_date"],"eventAttendanceMode":{"online":"https://schema.org/OnlineEventAttendanceMode","offline":"https://schema.org/OfflineEventAttendanceMode","hybrid":"https://schema.org/MixedEventAttendanceMode"}[e["mode"]],"url":e["official_url"],"organizer":{"@type":"Organization","name":e["organizer"]}}
        detail = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="{esc(e['description'])}"><title>{esc(e['name'])} · OpenHackathons</title><link rel="canonical" href="https://iamaanahmad.github.io/OpenHackathons/events/{esc(e['id'])}.html"><link rel="stylesheet" href="../style.css?v={style_version}"><script type="application/ld+json">{json.dumps(structured)}</script></head><body><header class="site-header"><div class="wrap nav"><a class="brand" href="../"><span class="brand-mark" aria-hidden="true">OH</span>OpenHackathons</a><a class="nav-link" href="../#explore">All events ↗</a></div></header><main class="detail wrap"><a class="back" href="../#explore">← All hackathons</a><p class="eyebrow">{esc(e['region'])} · {esc(e['mode'].title())}</p><h1>{esc(e['name'])}</h1><p class="detail-lead">{esc(e['description'])}</p><a class="primary" href="{esc(tracked_url(e['official_url']))}" rel="noopener noreferrer">Open official event ↗</a><div class="detail-grid"><section><h2>Event details</h2><dl>{facts}</dl></section><aside><h2>Source check</h2><p>Sources last checked on {esc(e['last_verified'])}. Organizers may update dates and rules. Confirm before applying.</p><ul>{sources}</ul></aside></div></main><footer><div class="wrap foot"><span>OpenHackathons · Open-source event directory</span></div></footer></body></html>'''
        path.write_text(detail, encoding="utf-8")
    (SITE / "robots.txt").write_text("User-agent: *\nAllow: /\nSitemap: https://iamaanahmad.github.io/OpenHackathons/sitemap.xml\n", encoding="utf-8")
    urls = ["https://iamaanahmad.github.io/OpenHackathons/"] + [f"https://iamaanahmad.github.io/OpenHackathons/events/{e['id']}.html" for e in active]
    (SITE / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join(f'<url><loc>{esc(u)}</loc><lastmod>{catalog_updated if i == 0 else active[i-1]["updated_at"]}</lastmod></url>' for i, u in enumerate(urls))+'</urlset>', encoding="utf-8")
    return len(active), len(expired)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--as-of", default=None, help="ISO 8601 instant with timezone; defaults to now in UTC")
    args = parser.parse_args()
    events = json.loads(DATA.read_text(encoding="utf-8"))
    errors = validate(events)
    if errors:
        raise SystemExit("\n".join(errors))
    if args.check:
        print(f"Validated {len(events)} unique events")
    else:
        count, expired = render(events, datetime.fromisoformat(args.as_of.replace("Z", "+00:00")) if args.as_of else datetime.now(timezone.utc))
        print(f"Rendered {count} current events and {expired} archived events")


if __name__ == "__main__":
    main()
