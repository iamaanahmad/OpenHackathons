# Launch Sentinel

Launch Sentinel is a read-only Fly fleet agent built for [Fly Hack-mas 2026](https://fly.io/hackmas/) on December 26, 2026. It runs on a Fly Sprite and queries the Fly Machines API through a scoped Sprites custom API connector. It checks for failed Machines, apps with no running Machine, and Machines stopped for more than 72 hours. It ranks findings and suggests a next inspection step. It never starts, stops, or deletes a Machine.

## Try it

- Public demo: https://http--helm-hackmas-2026--default--amaan-ahmad-831.sprites.app/
- Select **Demo**, then **Run check** to assess a synthetic two-app fleet.
- Select **Live**, then **Run check** to check this account through its connector. The account currently has zero apps. Live app and Machine names are not exposed on the public page.
- When the live account has no apps, the report says **No apps**. It does not call an empty inventory all clear.

## Judge walkthrough

1. Open the public demo and run **Demo**. Its four findings use labeled sample data.
2. Run **Live**. The read-only connector checks the linked Fly account; its empty fleet returns **No apps**.
3. Check the result history. Both modes keep their latest result after a reload.

The live account currently has no apps, so its result cannot prove detection against a real failing Machine. The synthetic fleet demonstrates that rule behavior. Incomplete app or Machine inventories now produce a review finding instead of an all-clear result.
Malformed app or Machine records fail the live check. The latest saved result then shows an inventory failure, not a false all-clear.
Unknown Machine states and stopped Machines without a usable update time produce review findings. Neither can create a false all-clear.
If a later live read fails, the latest saved result shows an inventory failure instead of leaving an older result as the current check. The public result does not include connector paths or app names.

## Run locally

Requires Python 3.10 or later. No Python packages are needed.

```sh
python3 agent.py check demo
python3 agent.py serve
```

Open `http://localhost:8080`. The demo works locally. Live checks require running inside a Sprite with the connector authorized. Set `FLY_ORG` and `FLY_CONNECTOR_ID` for another account. A local SQLite database records check history. Set `SENTINEL_DB` to move it.

## Agent flow

1. A scheduled check or the public Run check button starts a read-only pass.
2. The Sprite calls `GET /v1/apps?org_slug=...` through `sprite.internal/v1/gateway/custom_api/<connector-id>`.
3. It calls `GET /v1/apps/<name>/machines` for each app, up to 50 apps.
4. If the organization has more than 50 apps, or an app reports more Machines than the connector returns, the report flags the incomplete scan. It cannot show an all-clear result for unchecked inventory.
5. Rules classify failed states as urgent, checked apps with no Machines as urgent, and long stops as review. Apps outside the first 50 are not assessed as if their Machines were checked.
6. The result is stored in SQLite and shown with a recommended manual investigation. Live identifiers are replaced by neutral labels before storage.

The demo inventory is synthetic and explicitly labeled. The live account has zero Fly apps at build time, so the demo shows the agent's finding logic while the live tab proves the connector path. Connector access is scoped to the `helm-hackmas-2026` Sprite prefix. The Sprite has a $1 hard usage limit, with a $1 account welcome credit and no card attached.

## Checks

```sh
python3 -m unittest discover -s tests -v
```

The code uses only Python's standard library. The UI uses plain HTML, CSS, and JavaScript.
