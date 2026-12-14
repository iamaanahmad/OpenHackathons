# Contribute to OpenHackathons

We welcome new events and corrections from every region. Open an issue or edit `data/events.json` in a pull request.

1. Use the organizer's official event page. Social posts and directories are discovery leads, not final proof.
2. Add the required fields shown in an existing entry. Use `null` for unknown amounts, fees, travel support, and team size. Use `unknown` for registration and geographic scope when official rules do not say. Do not guess.
3. Record timed deadlines in ISO 8601 with a timezone. Include the organizer's stated local time in `deadline_label`. Use a date alone when no time is stated; the site treats it as 23:59:59 UTC.
4. Add every official evidence URL to `source_urls`. Set `last_verified` only after checking those pages. Set `added_at` when a listing first enters the catalog and `updated_at` when its facts change. Set `verification_status` to `verified` only after an official-source review.
5. Run `python3 scripts/catalog.py --check`, `python3 -m unittest discover -s tests -v`, and `python3 scripts/catalog.py`.
6. Include a short source note in the pull request. Maintainers review facts before merging.

The daily discovery script saves unverified leads in `data/candidates.json`. It does not publish them as events. Expired events move to the README archive and leave the live website after the cutoff. Link checks are advisory because organizer sites may block bots.

See [AGENTS.md](AGENTS.md) for the daily research, review, and archive process.
