"""Offline tests for tools/transfer_guard.py with synthetic byte streams only."""
import hashlib, json, os, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import transfer_guard as tg

KIB = 1024


def stream(total, size=KIB, fail_after=None):
    sent = 0
    while sent < total:
        if fail_after is not None and sent >= fail_after:
            raise ConnectionError("synthetic drop")
        n = min(size, total - sent)
        sent += n
        yield b"\x5a" * n


class GuardTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.meter = os.path.join(d.name, "meter.json")
        self.kw = dict(cap=100 * KIB, limits={"AB": 30 * KIB, "C": 50 * KIB})

    def dest(self, name):
        return os.path.join(self.dir, name)

    def test_success_is_counted_hashed_and_private(self):
        with tg.Meter(self.meter, **self.kw) as m:
            rec = m.receive("AB", 1, "s1", 20 * KIB, stream(20 * KIB), self.dest("s1.zip"))
            self.assertEqual(m.spent, 20 * KIB)
        self.assertEqual(rec["status"], "received")
        data = Path(self.dest("s1.zip")).read_bytes()
        self.assertEqual(rec["sha256"], hashlib.sha256(data).hexdigest())
        for p in (self.meter, self.dest("s1.zip")):
            self.assertEqual(os.stat(p).st_mode & 0o777, 0o600)

    def test_overflow_stops_and_counts_received_bytes(self):
        with tg.Meter(self.meter, **self.kw) as m:
            with self.assertRaises(tg.Refused):
                m.receive("AB", 1, "s1", 10 * KIB, stream(40 * KIB), self.dest("s1.zip"))
            rec = m.state["attempts"][-1]
            self.assertEqual(rec["status"], "failed")
            self.assertEqual(rec["received"], 11 * KIB)  # stopped on the chunk past 10.5 KiB
        self.assertEqual(sorted(os.listdir(self.dir)), ["meter.json", "meter.json.lock"])
        self.assertFalse(os.path.exists(self.dest("s1.zip")))
        self.assertFalse(os.path.exists(self.dest("s1.zip.part")))

    def test_failed_bytes_use_up_the_cap(self):
        with tg.Meter(self.meter, **self.kw) as m:
            for i in range(3):
                with self.assertRaises(ConnectionError):
                    m.receive("C", 1, "c1", 40 * KIB, stream(40 * KIB, fail_after=25 * KIB),
                              self.dest(f"c1-{i}.zip"))
            self.assertEqual(m.spent, 75 * KIB)
            with self.assertRaisesRegex(tg.Refused, "remaining allowance"):
                m.admit("AB", 1, "s1", 25 * KIB)
            self.assertEqual(m.summary()["attempts"], {"failed": 3})

    def test_admission_rules(self):
        with tg.Meter(self.meter, **self.kw) as m:
            for pool, rank, expected, msg in [("X", 1, KIB, "unknown pool"),
                                              ("AB", 1, True, "known positive"),
                                              ("AB", 1, 0, "known positive"),
                                              ("AB", 0, KIB, "rank"),
                                              ("AB", 1, 31 * KIB, "per-series")]:
                with self.subTest(msg=msg), self.assertRaisesRegex(tg.Refused, msg):
                    m.admit(pool, rank, "s", expected)

    def test_no_replay_and_rejection_stop(self):
        with tg.Meter(self.meter, **self.kw) as m:
            m.receive("AB", 1, "s1", 5 * KIB, stream(5 * KIB), self.dest("s1"))
            with self.assertRaisesRegex(tg.Refused, "no replay"):
                m.admit("AB", 1, "s1", 5 * KIB)
            m.reject("AB", 1, "coverage incomplete")
            m.receive("AB", 2, "s2", 5 * KIB, stream(5 * KIB), self.dest("s2"))
            m.reject("AB", 2, "spacing gap")
            with self.assertRaisesRegex(tg.Refused, "rejection limit"):
                m.admit("AB", 3, "s3", 5 * KIB)
            with self.assertRaises(tg.Refused):
                m.reject("AB", 9, "nothing there")

    def test_crash_reservation_persists_until_resolved(self):
        with tg.Meter(self.meter, **self.kw) as m:
            allowance = m.admit("C", 1, "c1", 40 * KIB)
            m.state["attempts"].append(dict(pool="C", rank=1, series="c1", expected=40 * KIB,
                                            received=allowance, status="started", started=0))
            m._save()  # same state receive() leaves if the process is killed mid-stream
        with tg.Meter(self.meter, **self.kw) as m:
            self.assertEqual(m.spent, allowance)
            with self.assertRaisesRegex(tg.Refused, "did not finish"):
                m.admit("AB", 1, "s1", KIB)
            self.assertEqual(m.resolve(), 1)
            self.assertEqual(m.spent, allowance)
            m.admit("AB", 1, "s1", KIB)

    def test_single_writer_and_fixed_cap(self):
        with tg.Meter(self.meter, **self.kw):
            with self.assertRaisesRegex(tg.Refused, "another process"):
                tg.Meter(self.meter, **self.kw).__enter__()
        with tg.Meter(self.meter, **self.kw) as m:
            m._save()
        with self.assertRaisesRegex(tg.Refused, "cap differs"):
            tg.Meter(self.meter, cap=200 * KIB, limits=self.kw["limits"]).__enter__()
        with tg.Meter(self.meter, **self.kw) as m:  # a refused open must not keep the lock
            self.assertEqual(m.spent, 0)
        with self.assertRaisesRegex(tg.Refused, "with block"):
            tg.Meter(self.meter, **self.kw).admit("AB", 1, "s", KIB)

    def test_existing_destination_is_never_overwritten(self):
        Path(self.dest("keep")).write_bytes(b"original")
        with tg.Meter(self.meter, **self.kw) as m:
            with self.assertRaisesRegex(tg.Refused, "destination"):
                m.receive("AB", 1, "s1", KIB, stream(KIB), self.dest("keep"))
            self.assertEqual(m.spent, 0)
        self.assertEqual(Path(self.dest("keep")).read_bytes(), b"original")

    def test_preflight_reports_counts_only(self):
        order = {"pools": {"AB": [dict(rank=i, series=f"9.9.{i}", subject=f"SYN_{i}", bytes=10 * KIB)
                                  for i in (1, 2, 3)],
                           "C": [dict(rank=1, series="9.8.1", subject="SYN_C", bytes=40 * KIB)]}}
        with tg.Meter(self.meter, **self.kw) as m:
            m.receive("AB", 1, "9.9.1", 10 * KIB, stream(10 * KIB), self.dest("a"))
            out = tg.preflight(order, m)
        self.assertEqual(out["ranks"], [2, 3, 1])
        self.assertTrue(out["fits"])
        self.assertEqual(out["remaining"], 90 * KIB)
        self.assertNotIn("9.9", json.dumps(out))
        self.assertNotIn("SYN", json.dumps(out))


if __name__ == "__main__":
    unittest.main()
