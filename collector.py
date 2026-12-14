"""One independent writer. Raw 5s history and precomputed per-minute sums."""
import json
import os
import sqlite3
import time
from contextlib import closing

from sampler import Sampler

DB = "/var/lib/statbeam/metrics.sqlite3"
INTERVAL = 5
DAY = 86400
KEEP = 30 * DAY
FIELDS = "cpu mem disk rx tx rd wr".split()
PEAKS = {"cpu": "cpu", "mem": "mem", "disk": "disk", "net": "(rx+tx)", "io": "(rd+wr)"}
PEAK_FIELDS = ["max_" + name for name in PEAKS]
MINUTE_COLS = ",".join(["n"] + FIELDS + PEAK_FIELDS)


def setup(db):
    db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=NORMAL;
        CREATE TABLE IF NOT EXISTS samples (
            ts INTEGER PRIMARY KEY,
            cpu REAL, mem REAL, disk REAL,
            rx REAL, tx REAL, rd REAL, wr REAL,
            detail TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS minutes (
            ts INTEGER PRIMARY KEY, n INTEGER,
            cpu REAL, mem REAL, disk REAL,
            rx REAL, tx REAL, rd REAL, wr REAL,
            max_cpu REAL, max_mem REAL, max_disk REAL, max_net REAL, max_io REAL
        );
        CREATE TABLE IF NOT EXISTS host (id INTEGER PRIMARY KEY, data TEXT NOT NULL);
    """)


def record(db, data):
    ts = data["ts"]
    minute = ts - ts % 60
    metrics = [
        data["cpu"], 100 * (1 - data["mem_available"] / data["mem_total"]),
        100 * data["disk_used"] / data["disk_total"],
        data["rx_bps"], data["tx_bps"], data["read_bps"], data["write_bps"]
    ]
    db.execute("INSERT OR REPLACE INTO samples VALUES(?,?,?,?,?,?,?,?,?)",
               (ts, *metrics, json.dumps(data, separators=(",", ":"))))
    # Recompute at most twelve rows, so retries never count a sample twice.
    aggregates = ",".join([f"SUM({col})" for col in FIELDS] +
                          [f"MAX({expr})" for expr in PEAKS.values()])
    db.execute(f"""INSERT OR REPLACE INTO minutes(ts,{MINUTE_COLS})
                   SELECT ?, COUNT(*),{aggregates} FROM samples
                   WHERE ts >= ? AND ts < ?""", (minute, minute, minute + 60))


def prune(db, now):
    cutoff = (now - KEEP) // 60 * 60
    for table in ("samples", "minutes"):
        db.execute(f"DELETE FROM {table} WHERE ts < ?", (cutoff,))


def collect():
    sampler = Sampler(drive=os.getenv("STATBEAM_DRIVE"), interface=os.getenv("STATBEAM_INTERFACE"))
    with closing(sqlite3.connect(DB)) as db:
        setup(db)
        with db:
            db.execute("INSERT OR REPLACE INTO host VALUES(1,?)", (json.dumps(sampler.info()),))
        sampler.sample()
        deadline = time.monotonic() + INTERVAL
        last_hour = None
        while True:
            time.sleep(max(0, deadline - time.monotonic()))
            data = sampler.sample()
            hour = data["ts"] // 3600
            with db:
                record(db, data)
                if last_hour != hour:
                    prune(db, data["ts"])
                    last_hour = hour
            deadline += INTERVAL
            if deadline <= time.monotonic():
                deadline = time.monotonic() + INTERVAL


if __name__ == "__main__":
    collect()
