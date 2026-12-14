"""Exercise the API with ephemeral, in-memory credentials and SQLite fixtures."""
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import sqlite3
import unittest
from unittest.mock import Mock, patch

from collector import record, setup
from test_collector import sample


KEY = secrets.token_urlsafe(24)
with patch.dict(os.environ, CREDENTIALS_DIRECTORY="/unused"), \
     patch.object(Path, "read_text", return_value=hashlib.sha256(KEY.encode()).hexdigest()):
    import server


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        setup(self.db)
        self.db.execute("INSERT INTO host VALUES(1, '{}')")
        self.addCleanup(server.SESSIONS.clear)

    def read(self, span):
        self.db.commit()
        return server.read_data(self.db, span)

    def test_partial_minute_weighted_rollup_and_peaks(self):
        # The 24-hour window starts at second 50, partway through a minute.
        # 2 + 1 + 1 samples in the first 180s bucket must have equal weight.
        for point in (
            sample(45, cpu=99, available=0, used=200, rx=500, rd=900),
            sample(50, cpu=10, rx=100, tx=1),
            sample(55, cpu=20, rx=2, tx=90),
            sample(60, cpu=30, available=50, rd=120, wr=1),
            sample(120, cpu=80, used=120, rd=1, wr=90),
            sample(86450),
        ):
            record(self.db, point)
        data = self.read(86400)
        self.assertEqual(data["step"], 180)
        self.assertEqual(data["series"][0], [0, 4, 35, 31.25, 45, 27, 26.25, 31.25, 26.75])
        self.assertEqual(data["series"][1][:2], [86400, 1])
        self.assertEqual(data["peaks"], dict(cpu=80, mem=50, disk=60, net=101, io=121))

    def test_resolution_tracks_available_history_and_requested_range(self):
        record(self.db, sample(120))
        for elapsed, expected in [(3600, 5), (3605, 60), (21605, 180),
                                  (86405, 1200), (604805, 5400)]:
            with self.subTest(elapsed=elapsed):
                record(self.db, sample(120 + elapsed))
                self.assertEqual(self.read(2592000)["step"], expected)
        short = self.read(900)
        self.assertEqual(short["step"], 5)
        self.assertEqual(short["series"], [[604925, 1, 10, 25, 40, 3, 7, 2, 8]])

    def request(self, path, status, payload=None, cookie="", origin="https://local.test"):
        raw = json.dumps(payload).encode()
        env = dict(PATH_INFO="/api/" + path, HTTP_HOST="local.test", HTTP_ORIGIN=origin,
                   REQUEST_METHOD="GET" if payload is None else "POST", HTTP_COOKIE=cookie,
                   CONTENT_TYPE="application/json", CONTENT_LENGTH=str(len(raw)))
        env["wsgi.input"] = io.BytesIO(raw)
        start = Mock()
        body = json.loads(b"".join(server.application(env, start)))
        code, headers = start.call_args.args
        self.assertEqual(int(code.split()[0]), status)
        self.assertIn("no-store", dict(headers)["Cache-Control"])
        return dict(headers).get("Set-Cookie", ""), body

    def test_login_authenticated_read_logout_and_replay(self):
        record(self.db, sample(123))
        self.db.commit()
        with patch.object(server.sqlite3, "connect", return_value=self.db) as connect:
            self.request("metrics", 401)
            self.request("login", 403, {"key": KEY}, origin="https://other.test")
            self.request("login", 401, {"key": "invalid"})
            header, _ = self.request("login", 200, {"key": KEY})
            for flag in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/"):
                self.assertIn(flag, header)
            token = header.split(";")[0]
            _, body = self.request("metrics", 200, cookie=token)
            self.assertEqual(body["latest"], sample(123))
            expired, _ = self.request("logout", 200, {}, cookie=token)
            self.assertIn("Max-Age=0", expired)
            self.request("metrics", 401, cookie=token)
            connect.assert_called_once()
            self.assertIn("mode=ro", connect.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
