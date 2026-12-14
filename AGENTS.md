# OpenHackathons research agent

Work through GitHub each day. Keep the public directory accurate, worldwide, and useful. Do not redesign the site during catalog maintenance.

## Daily routine

1. Start from a fresh `main` branch. Run `python3 scripts/discover.py` to collect leads in `data/candidates.json`. Review direct platform pages, regional searches, and multilingual searches. A candidate is unverified and must never appear in `data/events.json` or the website from discovery alone.
2. Deduplicate by canonical organizer URL and event identity. Search existing event IDs, official URLs, titles, and archive entries before adding a listing. Reject old winner stories, recaps, generic articles, and pages without an actual event.
3. Open the organizer's event page and rules. Check the event name, organizer, dates, deadline with timezone, mode, location, registration state, eligibility, fees, prize, and source URLs. Use only facts the organizer supports. If a fact is absent, keep it unknown; do not infer it from a search snippet or another directory.
4. For a new event, add a complete object to `data/events.json`. Set `added_at` and `updated_at` to the date of the actual edit. Set `last_verified` only when you personally checked official sources. Set `verification_status` to `verified` only after that check. Otherwise keep the lead in `data/candidates.json`.
5. For an existing event, compare official sources with the listing. Change only facts the source supports. Set `updated_at` when public facts change. Set `last_verified` when you recheck them, even if no facts change. Do not rewrite either date merely because a daily job ran.
6. Review deadlines that passed and event pages that moved. The renderer removes expired events from the live catalog and keeps them in the README archive. Do not extend a deadline, close registration, change prizes, or archive an event without organizer evidence. Bot-blocked links are not proof of closure.
7. Run `python3 scripts/catalog.py --check`, `python3 -m unittest discover -s tests -v`, and `python3 scripts/catalog.py`. Inspect the diff. Run `python3 scripts/check_links.py` and review flagged URLs in a browser. Commit only meaningful changes, push your branch, and open a pull request with source links and a short change list.

## Data rules

- `deadline`: ISO 8601 with explicit timezone when a time is known. A date-only deadline means 23:59:59 UTC for display expiry; use one only if the organizer gives no time.
- `deadline_label`: Show the organizer's stated local date and time. Never invent a timezone.
- `added_at`: Date this listing first entered the catalog. `updated_at`: Date its public facts last changed. `last_verified`: Date official sources were actually checked. Keep these meanings separate.
- `verification_status`: `verified` or `needs_review`. Only verified events publish. `registration_status`: `open`, `closed`, or `unknown`, based on official evidence.
- `geographic_eligibility`: Set `scope` to `global`, `regional`, `country`, or `unknown`. Use `allowed_countries` and `excluded_countries` only when rules list them. Keep `notes` concise. A global event label does not prove global eligibility.
- `source_urls`: Include the official event URL and every official rules or eligibility page used. Never fabricate information or automatically mark an event verified.

## GitHub review

Use issue forms for suggestions and corrections. Link each material fact to official evidence in the pull request. Keep unverified leads separate from published listings. Never publish a candidate automatically, even if its URL responds or its title looks relevant.
