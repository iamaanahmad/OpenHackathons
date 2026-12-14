# Contribute to OpenHackathons

We welcome new events and corrections from every region. Open an issue or edit `data/events.json` in a pull request.

1. Use the organizer's official event page. Social posts and directories are discovery leads, not final proof.
2. Add the required fields shown in an existing entry. Use `null` for unknown amounts, fees, travel support, and team size. Do not guess.
3. Record deadlines in ISO 8601. Include the organizer's local time in `deadline_label`. Use a date alone when no time is stated.
4. Add every official evidence URL to `source_urls` and set `last_verified` to the day you checked it.
5. Run `python3 scripts/catalog.py --check`, `python3 -m unittest discover -s tests -v`, and `python3 scripts/catalog.py`.
6. Include a short source note in the pull request. Maintainers review facts before merging.

The daily discovery script saves unverified leads in `data/candidates.json`. It does not publish them as events. Expired events move to the README archive and leave the live website after the cutoff. Link checks are advisory because organizer sites may block bots.
