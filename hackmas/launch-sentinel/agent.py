"""Launch Sentinel: read-only Fly fleet checks through a Sprite connector."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("SENTINEL_DB", ROOT / "sentinel.sqlite3"))
ORG = os.environ.get("FLY_ORG", "amaan-ahmad-831")
CONNECTOR_ID = os.environ.get("FLY_CONNECTOR_ID", "BwkUAJwcBZmRa63h4I0Eqg")
GATEWAY = f"http://sprite.internal/v1/gateway/custom_api/{CONNECTOR_ID}"
INTERVAL = max(300, int(os.environ.get("SENTINEL_INTERVAL", "1800")))
LOCK = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def db() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB, timeout=15)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("""CREATE TABLE IF NOT EXISTS checks (
        id INTEGER PRIMARY KEY, at TEXT NOT NULL, source TEXT NOT NULL,
        apps INTEGER NOT NULL, machines INTEGER NOT NULL, findings TEXT NOT NULL,
        error TEXT
    )""")
    connection.commit()
    return connection


def gateway_get(path: str) -> object:
    if not path.startswith("/v1/"):
        raise ValueError("Only documented read endpoints are permitted")
    req = urllib.request.Request(GATEWAY + path, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=12) as response:
        return json.load(response)


def fixture() -> tuple[list[dict], dict[str, list[dict]]]:
    """A clearly marked demo account, never presented as live data."""
    apps = [
        {"name": "demo-api", "machine_count": 2},
        {"name": "demo-worker", "machine_count": 2},
    ]
    machines = {
        "demo-api": [
            {"id": "demo-a1", "name": "api-primary", "state": "started", "updated_at": "2026-12-26T07:00:00Z"},
            {"id": "demo-a2", "name": "api-standby", "state": "stopped", "updated_at": "2026-12-20T07:00:00Z"},
        ],
        "demo-worker": [
            {"id": "demo-w1", "name": "queue-worker", "state": "failed", "updated_at": "2026-12-26T06:00:00Z"},
            {"id": "demo-w2", "name": "old-worker", "state": "stopped", "updated_at": "2026-12-01T07:00:00Z"},
        ],
    }
    return apps, machines


def live_inventory() -> tuple[list[dict], dict[str, list[dict]]]:
    query = urllib.parse.urlencode({"org_slug": ORG})
    result = gateway_get(f"/v1/apps?{query}")
    if not isinstance(result, dict) or not isinstance(result.get("apps"), list):
        raise ValueError("Unexpected apps response")
    apps = result["apps"]
    machines = {}
    for app in apps[:50]:
        if not isinstance(app, dict):
            raise ValueError("Unexpected app record from connector")
        name = app.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("App record has no usable name")
        safe_name = urllib.parse.quote(name, safe="")
        data = gateway_get(f"/v1/apps/{safe_name}/machines")
        if not isinstance(data, list) or any(not isinstance(machine, dict) for machine in data):
            raise ValueError("Unexpected machines response from connector")
        machines[name] = data
    return apps, machines


def age_hours(value: object, reference: datetime) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return max(0, (reference - dt).total_seconds() / 3600)
    except ValueError:
        return None


def assess(apps: list[dict], machines: dict[str, list[dict]], source: str) -> dict:
    reference = datetime.now(timezone.utc)
    findings = []
    count = 0
    if source == "live" and len(apps) > 50:
        findings.append({
            "severity": "review", "kind": "inventory_incomplete", "app": "Fleet",
            "title": "Inventory scan is incomplete",
            "detail": f"Checked Machines for the first 50 of {len(apps)} apps.",
            "next": "Split the fleet into smaller checks before treating this report as clear.",
        })
    for index, app in enumerate(apps[:50], 1):
        name = app.get("name", "unknown")
        display_name = name if source == "demo" else f"App {index}"
        if source == "live" and name not in machines:
            findings.append({
                "severity": "review", "kind": "app_inventory_unavailable", "app": display_name,
                "title": "App inventory is unavailable",
                "detail": "The check could not read this app's Machines.",
                "next": "Check the app record and connector access, then retry.",
            })
            continue
        fleet = machines.get(name, [])
        count += len(fleet)
        advertised = app.get("machine_count")
        if source == "live" and isinstance(advertised, int) and advertised > len(fleet):
            findings.append({
                "severity": "review", "kind": "machine_inventory_incomplete", "app": display_name,
                "title": "Machine inventory is incomplete",
                "detail": f"The app reports {advertised} Machines, but the check received {len(fleet)}.",
                "next": "Check connector access and retry before treating this app as clear.",
            })
        if not fleet:
            if name in machines and not (isinstance(advertised, int) and advertised > 0):
                findings.append({
                    "severity": "urgent", "kind": "no_running_machine", "app": display_name,
                    "title": "No running machine", "detail": "This app has no Machines in the checked inventory.",
                    "next": "Check whether the app should be running before starting a Machine.",
                })
            continue
        active = sum(m.get("state") == "started" for m in fleet)
        if active == 0:
            findings.append({
                "severity": "urgent", "kind": "no_running_machine", "app": display_name,
                "title": "No running machine", "detail": "This app has machines, but none are running.",
                "next": "Check the app's intended schedule and recent deploys before starting a machine.",
            })
        for machine_index, machine in enumerate(fleet, 1):
            state = str(machine.get("state", "unknown"))
            label = (machine.get("name") or str(machine.get("id", "unknown"))[:8]) if source == "demo" else f"Machine {machine_index}"
            if state in {"failed", "destroyed"}:
                findings.append({
                    "severity": "urgent", "kind": "failed_machine", "app": display_name,
                    "title": f"{label} is {state}", "detail": "The Machine API reports a failed state.",
                    "next": "Inspect its logs and deployment before replacing it.",
                })
            elif state == "stopped":
                age = age_hours(machine.get("updated_at"), reference)
                if age is None and source == "live":
                    findings.append({
                        "severity": "review", "kind": "stop_age_unknown", "app": display_name,
                        "title": f"{label} stop age is unknown",
                        "detail": "The Machine has no usable update time, so its stop age cannot be checked.",
                        "next": "Inspect the Machine timeline before treating this report as clear.",
                    })
                elif age is not None and age >= 72:
                    findings.append({
                        "severity": "review", "kind": "long_stopped", "app": display_name,
                        "title": f"{label} has been stopped for {int(age / 24)} days",
                        "detail": "A stopped machine remains in inventory. This may be expected.",
                        "next": "Confirm whether this machine is a standby or can be retired.",
                    })
            elif state != "started" and source == "live":
                findings.append({
                    "severity": "review", "kind": "machine_state_unknown", "app": display_name,
                    "title": f"{label} state needs review",
                    "detail": "The Machine is not in a recognized running, stopped, or failed state.",
                    "next": "Inspect its current state before treating this report as clear.",
                })
    order = {"urgent": 0, "review": 1}
    findings.sort(key=lambda f: (order[f["severity"]], f["app"], f["kind"]))
    return {
        "at": now(), "source": source, "apps": len(apps), "machines": count,
        "findings": findings,
        "status": "attention" if findings else ("no_inventory" if source == "live" and not apps else "clear"),
    }


def record(result: dict, error: str | None = None) -> dict:
    with db() as connection:
        cursor = connection.execute(
            "INSERT INTO checks(at,source,apps,machines,findings,error) VALUES(?,?,?,?,?,?)",
            (result["at"], result["source"], result["apps"], result["machines"],
             json.dumps(result["findings"]), error),
        )
        result["check_id"] = cursor.lastrowid
    return result


def record_inventory_failure() -> dict:
    """Make a failed live read visible without exposing connector details."""
    return record({
        "at": now(), "source": "live", "apps": 0, "machines": 0,
        "findings": [{
            "severity": "review", "kind": "inventory_unavailable", "app": "Fleet",
            "title": "Inventory check failed",
            "detail": "The latest live check could not read the Fly inventory.",
            "next": "Check connector access, then run the live check again.",
        }],
        "status": "attention",
    }, error="inventory_unavailable")


def run_check(source: str) -> dict:
    if source not in {"live", "demo"}:
        raise ValueError("Unknown source")
    if not LOCK.acquire(blocking=False):
        raise RuntimeError("A check is already running")
    try:
        apps, machines = live_inventory() if source == "live" else fixture()
        return record(assess(apps, machines, source))
    finally:
        LOCK.release()


def recent(source: str, limit: int = 12) -> list[dict]:
    with db() as connection:
        rows = connection.execute(
            "SELECT id,at,apps,machines,findings,error FROM checks WHERE source=? ORDER BY id DESC LIMIT ?",
            (source, limit),
        ).fetchall()
    results = []
    for row in rows:
        findings = json.loads(row[4])
        results.append({
            "check_id": row[0], "at": row[1], "apps": row[2], "machines": row[3],
            "findings": findings, "error": row[5], "source": source,
            "status": "attention" if findings or row[5] else (
                "no_inventory" if source == "live" and row[2] == 0 else "clear"
            ),
        })
    return results


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status: int, data: object) -> None:
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if path in {"/api/live", "/api/demo"}:
            source = path.rsplit("/", 1)[-1]
            history = recent(source)
            self.send_json(200, {"latest": history[0] if history else None, "history": history})
            return
        if path == "/health":
            self.send_json(200, {"ok": True, "time": now()})
            return
        name = "index.html" if path == "/" else path.lstrip("/")
        if name not in {"index.html", "app.css", "app.js"}:
            self.send_error(404)
            return
        target = ROOT / "web" / name
        if not target.is_file():
            self.send_error(404)
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", {"index.html": "text/html; charset=utf-8", "app.css": "text/css", "app.js": "text/javascript"}[name])
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if path not in {"/api/live/check", "/api/demo/check"}:
            self.send_error(404)
            return
        source = "live" if path.startswith("/api/live") else "demo"
        try:
            result = run_check(source)
        except (urllib.error.URLError, ValueError):
            # URL errors can include the requested path, including a private app name.
            if source == "live":
                record_inventory_failure()
            self.send_json(503, {"error": "The check could not read the inventory. Try again shortly."})
            return
        except RuntimeError:
            self.send_json(503, {"error": "A check is already running. Try again shortly."})
            return
        self.send_json(200, result)

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stderr.write(f"{now()} {fmt % args}\n")


def background_checks() -> None:
    while True:
        try:
            if not recent("live") or (datetime.now(timezone.utc) - datetime.fromisoformat(recent("live", 1)[0]["at"])).total_seconds() >= INTERVAL:
                run_check("live")
        except (urllib.error.URLError, ValueError):
            record_inventory_failure()
            sys.stderr.write(f"{now()} live inventory check failed\n")
        except RuntimeError:
            pass
        time.sleep(INTERVAL)


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "check":
        print(json.dumps(run_check(sys.argv[2] if len(sys.argv) > 2 else "live")))
        return
    if len(sys.argv) > 1 and sys.argv[1] != "serve":
        raise SystemExit("Usage: python3 agent.py [serve|check [live|demo]]")
    db().close()
    threading.Thread(target=background_checks, daemon=True).start()
    port = int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
