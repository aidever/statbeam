"""Read-only WSGI JSON API for Statbeam. A single gunicorn worker owns the sessions."""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs

from collector import DB, FIELDS, PEAK_FIELDS, PEAKS, INTERVAL

RANGES = {900: 5, 3600: 5, 21600: 60, 86400: 180, 604800: 1200, 2592000: 5400}
TTL = 7 * 86400
COOKIE = "__Host-statbeam"
SESSIONS = {}
ACCESS = bytes.fromhex((Path(os.environ["CREDENTIALS_DIRECTORY"]) / "access.sha256").read_text().strip())
if len(ACCESS) != 32:
    raise RuntimeError("Invalid credential hash")


def read_data(db, span):
    db.row_factory = sqlite3.Row
    db.execute("BEGIN")
    latest = db.execute("SELECT detail FROM samples ORDER BY ts DESC LIMIT 1").fetchone()
    if latest is None:
        return None
    now = json.loads(latest[0])
    end = now["ts"]
    start = end - span
    first = db.execute("SELECT min(ts) FROM samples").fetchone()[0]
    host = json.loads(db.execute("SELECT data FROM host WHERE id=1").fetchone()[0])
    available = min(span, end - first)
    step = RANGES[next(window for window in RANGES if window >= available)]
    if step == INTERVAL:
        cols = ",".join(FIELDS + list(PEAKS.values()))
        rows = db.execute(f"SELECT ts,1,{cols} FROM samples WHERE ts>=? ORDER BY ts", (start,))
    else:
        # Use a partial raw minute on the left boundary so peaks outside
        # the selected interval cannot leak into the displayed statistics.
        sums = ",".join([f"SUM({k})" for k in FIELDS] +
                        [f"MAX({expr})" for expr in PEAKS.values()])
        summary = ",".join([f"SUM({k})/SUM(n)" for k in FIELDS] +
                           [f"MAX({k})" for k in PEAK_FIELDS])
        boundary = (start + 59) // 60 * 60
        rows = db.execute(f"""
            WITH buckets AS (
                SELECT * FROM minutes WHERE ts>=?
                UNION ALL
                SELECT ? AS ts,COUNT(*),{sums} FROM samples
                WHERE ts>=? AND ts<? HAVING COUNT(*)>0
            )
            SELECT ts/?*? AS stamp, SUM(n), {summary}
            FROM buckets GROUP BY stamp ORDER BY stamp
        """, (boundary, start, start, boundary, step, step))
    series = []
    peaks = [0] * len(PEAK_FIELDS)
    for row in rows:
        split = len(FIELDS) + 2
        series.append([row[0], row[1], *(round(v, 3) for v in row[2:split])])
        peaks = list(map(max, peaks, row[split:]))
    return dict(host=host, latest=now, first=first, series=series, span=span, step=step,
                peaks={k: round(v, 3) for k, v in zip(PEAKS, peaks)},
                interval=INTERVAL, server_time=int(time.time()))


def session_id(env):
    cookies = SimpleCookie()
    try:
        cookies.load(env.get("HTTP_COOKIE", ""))
    except CookieError:
        return None
    return cookies[COOKIE].value if COOKIE in cookies else None


def application(env, start_response):
    def send(status, body, cookie=None):
        data = json.dumps(body, separators=(",", ":"), allow_nan=False).encode()
        headers = [("Content-Type", "application/json"), ("Content-Length", str(len(data))),
                   ("Cache-Control", "private, no-store")]
        if cookie is not None:
            headers.append(("Set-Cookie", f"{COOKIE}={cookie}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age={TTL if cookie else 0}"))
        start_response(status, headers)
        return [data]

    path = env["PATH_INFO"]
    method = env["REQUEST_METHOD"]
    sid = session_id(env)
    current = time.monotonic()
    if method == "POST":
        if (env.get("CONTENT_TYPE", "").split(";")[0] != "application/json" or
                env.get("HTTP_ORIGIN") != "https://" + env["HTTP_HOST"]):
            return send("403 Forbidden", {})
        if path == "/api/logout":
            SESSIONS.pop(sid, None)
            return send("200 OK", {}, "")
        if path == "/api/login":
            try:
                length = int(env.get("CONTENT_LENGTH") or 0)
                if not 0 < length <= 1024:
                    raise ValueError
                key = json.loads(env["wsgi.input"].read(length))["key"]
                digest = hashlib.sha256(key.encode("utf-8")).digest()
            except (KeyError, TypeError, AttributeError, ValueError, RecursionError):
                return send("400 Bad Request", {})
            if not hmac.compare_digest(ACCESS, digest):
                return send("401 Unauthorized", {})
            for old, expiry in tuple(SESSIONS.items()):
                if expiry <= current:
                    SESSIONS.pop(old, None)
            SESSIONS.pop(sid, None)
            if len(SESSIONS) >= 256:
                SESSIONS.pop(next(iter(SESSIONS)), None)
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = current + TTL
            return send("200 OK", {}, token)
    if method == "GET" and path == "/api/metrics":
        if SESSIONS.get(sid, 0) <= current:
            if env.get("HTTP_X_STATBEAM_SESSION") == "optional":
                start_response("204 No Content", [("Cache-Control", "private, no-store")])
                return []
            return send("401 Unauthorized", {})
        try:
            span = int(parse_qs(env.get("QUERY_STRING", "")).get("span", ["900"])[0])
            if span not in RANGES:
                raise ValueError
        except ValueError:
            return send("400 Bad Request", {})
        with closing(sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=2)) as db:
            result = read_data(db, span)
        if result is None:
            return send("503 Service Unavailable", {})
        return send("200 OK", result)
    return send("404 Not Found", {})
