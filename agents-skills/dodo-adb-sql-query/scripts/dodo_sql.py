#!/usr/bin/env python3
"""Query the dodoADB Dashboard SQL backend (default table: frontend_events_new).

The Dashboard at http://10.11.156.250:8901/sql is a thin client over the same
JSON API this script uses, so results match what the page shows:

    1. POST /v1/dashboard/session   -> sets the dodoadb_session cookie
    2. POST /v1/queries             -> {query_id, status}
    3. GET  /v1/queries/{id}        -> poll until a terminal status
    4. GET  /v1/queries/{id}/results-> {rows: [...]}

Credentials are never stored in this package. The Dashboard password is read
from DODOADB_DASHBOARD_PASSWORD, or from ~/.config/dodo-adb/credentials.json
({"password": "..."}) when the variable is unset.

Usage:
    python3 dodo_sql.py --range 24h --rows 100 --timeout 30s \
        --sql "SELECT event_name, count(*) AS n FROM frontend_events_new \
               GROUP BY event_name ORDER BY n DESC LIMIT 10"

Options (mirror the Dashboard controls):
    --range    1h | 6h | 24h | today | 7d | 14d | 30d   (default 24h)
    --rows     100 | 500 | 1000                        (default 100)
    --timeout  30s | 2m | 5m                           (default 30s)
    --table    primary table (default frontend_events_new)
    --describe print the table schema instead of running SQL
    --json     print the raw JSON results envelope instead of a table
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_BASE_URL = "http://10.11.156.250:8901"
DEFAULT_TABLE = "frontend_events_new"
PASSWORD_ENV = "DODOADB_DASHBOARD_PASSWORD"
CREDENTIALS_FILE = Path.home() / ".config" / "dodo-adb" / "credentials.json"
SHANGHAI = timezone(timedelta(hours=8))

# preset -> ("rolling", days) or ("midnight", days including today)
RANGES = {
    "1h": ("rolling", 1 / 24),
    "6h": ("rolling", 0.25),
    "24h": ("rolling", 1.0),
    "today": ("midnight", 1),
    "7d": ("midnight", 7),
    "14d": ("midnight", 14),
    "30d": ("midnight", 30),
}
ROW_OPTIONS = [100, 500, 1000]
TIMEOUT_OPTIONS = {"30s": 30_000, "2m": 120_000, "5m": 300_000}
TERMINAL = {"succeeded", "rejected", "failed", "canceled", "timed_out"}


class CredentialError(RuntimeError):
    pass


def load_password() -> str:
    """Resolve the Dashboard password; never ship a credential in this package."""
    from_env = os.environ.get(PASSWORD_ENV, "").strip()
    if from_env:
        return from_env
    try:
        stored = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stored = {}
    if isinstance(stored, dict):
        candidate = str(stored.get("password", "")).strip()
        if candidate:
            return candidate
    raise CredentialError(
        "no Dashboard password configured.\n"
        f"  Set {PASSWORD_ENV}, or write {{\"password\": \"...\"}} to {CREDENTIALS_FILE}"
    )


class ApiError(RuntimeError):
    def __init__(self, status, code, message, request_id, details=None):
        self.status = status
        self.code = code
        self.message = message
        self.request_id = request_id
        self.details = details or {}
        super().__init__(f"{code}: {message} (request_id={request_id or 'n/a'})")


def build_time_range(preset: str, now: datetime | None = None) -> tuple[int, int]:
    """Return (start_us, end_us), mirroring the Dashboard's own presets."""
    kind, value = RANGES[preset]
    now = now or datetime.now(timezone.utc)
    end_us = int(now.timestamp() * 1_000_000)
    if kind == "rolling":
        return end_us - int(value * 86_400 * 1_000_000), end_us
    local = now.astimezone(SHANGHAI)
    midnight = datetime(local.year, local.month, local.day, tzinfo=SHANGHAI) - timedelta(days=value - 1)
    return int(midnight.timestamp() * 1_000_000), end_us


class DashboardClient:
    def __init__(self, base_url: str, password: str, timeout: float = 60.0):
        self.base = base_url.rstrip("/")
        self.password = password
        self.timeout = timeout
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def _call(self, method: str, path: str, payload=None, mutation: bool = False) -> dict:
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(f"{self.base}{path}", data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        if mutation:
            # Cookie-authenticated mutations require the exact Origin and CSRF header.
            request.add_header("Origin", self.base)
            request.add_header("X-DodoADB-CSRF", "1")
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            raise self._error_from(error.code, error.read()) from None
        except urllib.error.URLError as error:
            raise ApiError(0, "unreachable", str(error.reason), "") from None
        return json.loads(body) if body else {}

    @staticmethod
    def _error_from(status: int, raw: bytes) -> ApiError:
        try:
            envelope = json.loads(raw)
        except ValueError:
            return ApiError(status, "http_error", raw[:200].decode("utf-8", "replace"), "")
        error = envelope.get("error") or {}
        return ApiError(
            status,
            error.get("code", "unknown"),
            error.get("message", f"request failed ({status})"),
            envelope.get("request_id", ""),
            error.get("details"),
        )

    def login(self) -> dict:
        return self._call("POST", "/v1/dashboard/session", {"password": self.password}, mutation=True)

    def describe_table(self, table: str) -> dict:
        return self._call("GET", f"/v1/tables/{urllib.parse.quote(table)}")

    def submit(self, table, start_us, end_us, sql, max_rows, timeout_ms) -> dict:
        return self._call(
            "POST",
            "/v1/queries",
            {
                "table": table,
                "time_range": {"start_us": start_us, "end_us": end_us},
                "sql": sql,
                "max_rows": max_rows,
                "timeout_ms": timeout_ms,
            },
            mutation=True,
        )

    def status(self, query_id: str) -> dict:
        return self._call("GET", f"/v1/queries/{urllib.parse.quote(query_id)}")

    def results(self, query_id: str) -> dict:
        return self._call("GET", f"/v1/queries/{urllib.parse.quote(query_id)}/results")

    def cancel(self, query_id: str) -> dict:
        return self._call("POST", f"/v1/queries/{urllib.parse.quote(query_id)}:cancel", {}, mutation=True)

    def run(self, table, start_us, end_us, sql, max_rows, timeout_ms, poll_ms=500) -> dict:
        """Submit, poll to a terminal status, and return the results envelope."""
        submission = self.submit(table, start_us, end_us, sql, max_rows, timeout_ms)
        query_id = submission["query_id"]
        deadline = time.monotonic() + timeout_ms / 1000 + 5
        status = submission.get("status", "queued")
        while status not in TERMINAL:
            if time.monotonic() >= deadline:
                try:
                    self.cancel(query_id)
                except ApiError:
                    pass
                raise ApiError(0, "timed_out", f"query {query_id} did not finish within {timeout_ms} ms", "")
            time.sleep(poll_ms / 1000)
            status = self.status(query_id).get("status", "")
        if status != "succeeded":
            runtime = self.status(query_id)
            raise ApiError(
                0,
                runtime.get("reason") or status,
                f"query {query_id} ended with status {status}",
                runtime.get("request_id", ""),
            )
        results = self.results(query_id)
        results["_snapshot_ids"] = submission.get("snapshot_ids", {})
        return results


def render_table(rows: list[dict]) -> str:
    if not rows:
        return "(no rows)"
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    cells = [["" if row.get(c) is None else _format(row.get(c)) for c in columns] for row in rows]
    widths = [max(len(c), *(len(r[i]) for r in cells)) for i, c in enumerate(columns)]
    lines = ["  ".join(c.ljust(widths[i]) for i, c in enumerate(columns))]
    lines.append("  ".join("-" * w for w in widths))
    lines.extend("  ".join(v.ljust(widths[i]) for i, v in enumerate(row)) for row in cells)
    return "\n".join(lines)


def _format(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def print_schema(described: dict) -> None:
    """Print the current schema of a described table."""
    print(f"table   : {described.get('table_name')}")
    print(f"location: {described.get('location')}")
    print(f"snapshot: {described.get('current_snapshot_id')}")
    schemas = described.get("schemas") or []
    current = described.get("current_schema_id")
    chosen = next((s for s in schemas if s.get("schema_id") == current), schemas[-1] if schemas else None)
    if not chosen:
        print("(no schema returned)")
        return
    print(f"schema  : {chosen.get('schema_id')} (current {current})\n")
    print(f"{'field':<16}{'type':<10}required")
    print(f"{'-' * 16}{'-' * 10}{'-' * 8}")
    for field in chosen.get("fields", []):
        print(f"{field.get('name', ''):<16}{field.get('type', ''):<10}{'yes' if field.get('required') else 'no'}")
    partition = (described.get("partition_specs") or [{}])[0]
    if partition.get("time_field"):
        print(f"\npartition time field: {partition['time_field']} ({partition.get('granularity')})")


def main() -> int:
    parser = argparse.ArgumentParser(description="Query the dodoADB Dashboard SQL backend.")
    parser.add_argument("--sql", help="SELECT statement to run")
    parser.add_argument("--describe", action="store_true", help="print the table schema instead of running SQL")
    parser.add_argument("--range", dest="preset", default="24h", choices=list(RANGES),
                        help="time range preset (default 24h)")
    parser.add_argument("--rows", type=int, default=100, choices=ROW_OPTIONS,
                        help="result row cap (default 100)")
    parser.add_argument("--timeout", dest="timeout_key", default="30s", choices=list(TIMEOUT_OPTIONS),
                        help="query timeout (default 30s)")
    parser.add_argument("--table", default=DEFAULT_TABLE, help=f"primary table (default {DEFAULT_TABLE})")
    parser.add_argument("--base-url", default=os.environ.get("DODOADB_DASHBOARD_URL", DEFAULT_BASE_URL))
    parser.add_argument("--json", action="store_true", help="print the raw results envelope")
    args = parser.parse_args()

    if not args.sql and not args.describe:
        parser.error("--sql is required unless --describe is given")

    try:
        password = load_password()
    except CredentialError as error:
        print(f"ERROR unauthorized: {error}", file=sys.stderr)
        return 1

    timeout_ms = TIMEOUT_OPTIONS[args.timeout_key]
    client = DashboardClient(args.base_url, password)

    try:
        client.login()
        if args.describe:
            print_schema(client.describe_table(args.table))
            return 0
        start_us, end_us = build_time_range(args.preset)
        started = time.monotonic()
        results = client.run(args.table, start_us, end_us, args.sql, args.rows, timeout_ms)
    except ApiError as error:
        print(f"ERROR {error.code}: {error.message}", file=sys.stderr)
        if error.details:
            print(f"  details: {json.dumps(error.details, ensure_ascii=False)}", file=sys.stderr)
        if error.request_id:
            print(f"  request_id: {error.request_id}", file=sys.stderr)
        return 1

    elapsed = time.monotonic() - started
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    print(f"query_id : {results.get('query_id')}")
    print(f"table    : {args.table}   range: {args.preset}   rows<=: {args.rows}   timeout: {args.timeout_key}")
    print(f"elapsed  : {elapsed:.2f}s")
    snapshots = results.get("_snapshot_ids") or {}
    if snapshots:
        print("snapshots: " + ", ".join(f"{k}={v}" for k, v in snapshots.items()))
    rows = results.get("rows")
    if rows is None:
        artifact = results.get("result") or {}
        print(f"\nResult is an external artifact (not inline rows): {artifact.get('key', 'n/a')}")
        print("Narrow the query so it returns inline rows.")
        return 0
    print(f"returned : {len(rows)} row(s)\n")
    print(render_table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
