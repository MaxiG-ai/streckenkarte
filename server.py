#!/usr/bin/env python3
"""Streckenkarte: static map plus a small SQLite-backed Logbuch API.

Zero third-party dependencies. Run with: python3 server.py
Environment: PORT (default 8000), HOST (default 0.0.0.0), DB_PATH (default ./streckenkarte.db).
"""
from __future__ import annotations

import json
import mimetypes
import os
import secrets
import sqlite3
import time
from datetime import date as calendar_date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DB_PATH", str(BASE_DIR / "streckenkarte.db")))
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8000"))
MAX_BODY = 2 * 1024 * 1024
STATIC_CACHE = {"data", "fonts"}
PUBLIC_FILES = {
    "index.html", "app.js", "fonts/LICENSE.txt",
    *(f"data/{name}.json" for name in ("base", "edges", "lines", "nodes", "old", "scenic", "structures")),
    *(f"fonts/barlow-semi-condensed-latin-{weight}-normal.woff2" for weight in (400, 500, 600, 700)),
}


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trips (
                id TEXT PRIMARY KEY,
                t TEXT NOT NULL,
                s TEXT NOT NULL DEFAULT '[]',
                km REAL NOT NULL DEFAULT 0,
                d TEXT NOT NULL DEFAULT '',
                n TEXT NOT NULL DEFAULT '',
                r TEXT NOT NULL DEFAULT '',
                c INTEGER NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS trips_order ON trips(d DESC, c DESC)")


def row_to_trip(row: sqlite3.Row) -> dict:
    trip = {
        "id": row["id"],
        "t": row["t"],
        "s": json.loads(row["s"]),
        "km": row["km"],
        "d": row["d"],
        "n": row["n"],
        "c": row["c"],
    }
    if row["r"]:
        trip["r"] = row["r"]
    return trip


def validate_trip(data: object) -> dict:
    if not isinstance(data, dict):
        raise ValueError("JSON object expected")
    trip_id = data.get("id")
    if trip_id is None or trip_id == "":
        trip_id = "t" + secrets.token_hex(8)
    if not isinstance(trip_id, str) or not 1 <= len(trip_id) <= 100:
        raise ValueError("invalid id")
    title = data.get("t")
    if not isinstance(title, str) or not title.strip() or len(title) > 500:
        raise ValueError("invalid t")
    stations = data.get("s", [])
    if not isinstance(stations, list) or len(stations) > 10000 or not all(isinstance(x, str) for x in stations):
        raise ValueError("invalid s")
    km = data.get("km", 0)
    if isinstance(km, bool) or not isinstance(km, (int, float)):
        raise ValueError("invalid km")
    km = float(km)
    if not (0 <= km < 1_000_000):
        raise ValueError("invalid km")
    date = data.get("d", "")
    if date is None:
        date = ""
    if not isinstance(date, str):
        raise ValueError("invalid d")
    if date:
        try:
            parsed = calendar_date.fromisoformat(date)
        except ValueError:
            raise ValueError("invalid d") from None
        if parsed.isoformat() != date:
            raise ValueError("invalid d")
    note = data.get("n", "")
    if note is None:
        note = ""
    if not isinstance(note, str) or len(note) > 500:
        raise ValueError("invalid n")
    ride = data.get("r", "")
    if ride is None:
        ride = ""
    if not isinstance(ride, str) or len(ride) > 200:
        raise ValueError("invalid r")
    created = data.get("c", int(time.time() * 1000))
    if isinstance(created, bool) or not isinstance(created, (int, float)):
        raise ValueError("invalid c")
    return {
        "id": trip_id,
        "t": title.strip(),
        "s": stations,
        "km": km,
        "d": date,
        "n": note.strip(),
        "r": ride,
        "c": int(created),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "Streckenkarte/1.0"

    def log_message(self, fmt: str, *args) -> None:
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)

    def send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def read_json(self) -> object:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            raise ValueError("empty body")
        if length > MAX_BODY:
            raise OverflowError("body too large")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    # ---------- API ----------
    def handle_api(self, path: str) -> bool:
        if path == "/api/trips" and self.command == "GET":
            with connect() as conn:
                rows = conn.execute("SELECT * FROM trips ORDER BY d DESC, c DESC").fetchall()
            self.send_json(200, [row_to_trip(r) for r in rows])
            return True
        if path == "/api/trips" and self.command == "POST":
            try:
                trip = validate_trip(self.read_json())
            except OverflowError:
                self.send_json(413, {"error": "body too large"})
                return True
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                self.send_json(400, {"error": str(exc) or "invalid JSON"})
                return True
            with connect() as conn:
                conn.execute(
                    """
                    INSERT INTO trips (id, t, s, km, d, n, r, c) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        t=excluded.t, s=excluded.s, km=excluded.km,
                        d=excluded.d, n=excluded.n, r=excluded.r, c=excluded.c
                    """,
                    (
                        trip["id"], trip["t"], json.dumps(trip["s"], ensure_ascii=False),
                        trip["km"], trip["d"], trip["n"], trip["r"], trip["c"],
                    ),
                )
            self.send_json(200, row_to_trip(trip | {"s": json.dumps(trip["s"], ensure_ascii=False)}))
            return True
        if path.startswith("/api/trips/") and self.command == "DELETE":
            trip_id = unquote(path[len("/api/trips/"):])
            if not trip_id:
                self.send_json(400, {"error": "missing id"})
                return True
            with connect() as conn:
                conn.execute("DELETE FROM trips WHERE id = ?", (trip_id,))
            self.send_response(204)
            self.end_headers()
            return True
        if path == "/api/health" and self.command == "GET":
            self.send_json(200, {"ok": True})
            return True
        self.send_json(404, {"error": "not found"})
        return True

    # ---------- Static files ----------
    def serve_static(self, path: str, head_only: bool = False) -> None:
        if path == "/":
            rel = "index.html"
        else:
            rel = unquote(path.lstrip("/"))
        if rel not in PUBLIC_FILES:
            self.send_error(404)
            return
        target = BASE_DIR / rel
        # An allowlisted name must not redirect to another file through a symlink.
        if not target.is_file() or target.resolve() != target:
            self.send_error(404)
            return
        ctype, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".woff2":
            ctype = "font/woff2"
        if target.suffix == ".js":
            ctype = "text/javascript; charset=utf-8"
        if target.suffix == ".json":
            ctype = "application/json; charset=utf-8"
        if target.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        top = Path(rel).parts[0] if Path(rel).parts else ""
        if top in STATIC_CACHE:
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            self.handle_api(path)
        else:
            self.serve_static(path)

    def do_HEAD(self) -> None:
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            self.handle_api(path)
        else:
            self.serve_static(path, head_only=True)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            self.handle_api(path)
        else:
            self.send_error(405)

    def do_DELETE(self) -> None:
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            self.handle_api(path)
        else:
            self.send_error(405)


def main() -> None:
    init_db()
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    httpd.daemon_threads = True
    print(f"Streckenkarte listening on http://{HOST}:{PORT} (DB: {DB_PATH})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
