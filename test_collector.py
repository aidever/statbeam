import json
import sqlite3
import unittest

from collector import KEEP, prune, record, setup


def sample(ts, cpu=10, available=75, used=80, rx=3, tx=7, rd=2, wr=8):
    return {
        "ts": ts, "cpu": cpu, "mem_total": 100, "mem_available": available,
        "disk_total": 200, "disk_used": used, "rx_bps": rx, "tx_bps": tx,
        "read_bps": rd, "write_bps": wr,
    }


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        setup(self.db)

    def test_minute_boundaries_and_sums(self):
        for row in (sample(120), sample(180), sample(175, cpu=15, available=50, used=100)):
            record(self.db, row)
        rows = self.db.execute("""
            SELECT ts,n,cpu,mem,disk,rx,tx,rd,wr,max_cpu,max_mem,max_disk
            FROM minutes ORDER BY ts
        """).fetchall()
        self.assertEqual(rows, [
            (120, 2, 25, 75, 90, 6, 14, 4, 16, 15, 50, 50),
            (180, 1, 10, 25, 40, 3, 7, 2, 8, 10, 25, 40),
        ])

    def test_peak_pairs_are_simultaneous(self):
        record(self.db, sample(125, rx=100, tx=1, rd=5, wr=90))
        record(self.db, sample(130, rx=2, tx=70, rd=150, wr=3))
        peaks = self.db.execute("SELECT max_net,max_io FROM minutes").fetchone()
        self.assertEqual(peaks, (101, 153))

    def test_retry_replaces_sample_and_recalculates_peak(self):
        record(self.db, sample(120))
        record(self.db, sample(125, cpu=90, rx=100))
        corrected = sample(125, cpu=5, rx=1)
        for _ in range(2):
            record(self.db, corrected)
        rows = self.db.execute("SELECT detail FROM samples ORDER BY ts").fetchall()
        self.assertEqual([json.loads(r[0]) for r in rows], [sample(120), corrected])
        summary = self.db.execute("SELECT n,cpu,rx,max_cpu,max_net FROM minutes").fetchone()
        self.assertEqual(summary, (2, 15, 4, 10, 10))

    def test_prune_preserves_complete_cutoff_minute(self):
        for ts in (115, 120, 125, 180):
            record(self.db, sample(ts))
        prune(self.db, KEEP + 127)
        rows = self.db.execute("SELECT ts FROM samples ORDER BY ts").fetchall()
        self.assertEqual(rows, [(120,), (125,), (180,)])
        minutes = self.db.execute("SELECT ts,n FROM minutes ORDER BY ts").fetchall()
        self.assertEqual(minutes, [(120, 2), (180, 1)])


if __name__ == "__main__":
    unittest.main()
