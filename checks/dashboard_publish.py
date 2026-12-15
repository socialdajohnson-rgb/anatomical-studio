"""Isolated dashboard publishing tests. Never use the workstation registry."""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dashboard import publish as app


class PublishingTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name).resolve()
        self.db = self.root / "test.sqlite3"
        self.job = self.root / "runs/AS-900"
        (self.job / "attempt-1").mkdir(parents=True)
        (self.root / "evidence").mkdir()
        (self.root / "dashboard").mkdir()
        self.label = "</script><script>bad()</script>"
        self.write("dashboard/labels.json", {"work": {"AS-900": [
            "opus", self.label, "Synthetic geometry"]}, "milestones": ["Test"]})
        (self.root / "dashboard/index.html").write_text("/*PAYLOAD*/null")
        (self.root / "START_HERE.md").write_text(
            "1/5 milestones accepted, 2/3 cases selected, 3/6 scored runs\n"
            "**Next action** · Review synthetic results.\nSECRET-OTHER")
        self.receipt = dict(task="AS-900", status="review", elapsed=1.2,
                            response_sha256="f" * 64, answer="SECRET-ANSWER")
        self.write("runs/AS-900/attempt-1/receipt.json", self.receipt)
        (self.job / "attempt-1/response.txt").write_text("SECRET-RESPONSE")
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE tasks (id TEXT, project TEXT, record TEXT)")
            for project, job in [("anatomical-studio", "AS-901"), ("other", "AS-999")]:
                row = dict(role="conductor", objective=job + " SECRET-PROMPT",
                           evidence="SECRET-PATH", status="running",
                           updated=time.time() - 1900, boot=app.BOOT)
                db.execute("INSERT INTO tasks VALUES (?,?,?)", (job, project, json.dumps(row)))
            db.commit()

    def write(self, name, value):
        (self.root / name).write_text(json.dumps(value))

    def test_only_catalog_gets_larger_limit(self):
        labels=self.root/'dashboard/labels.json'
        for path,limit in [(labels,262144),(self.job/'attempt-1/receipt.json',65536),
                           (self.root/'evidence/labels.json',65536)]:
            path.write_bytes(b'{}'+b' '*(limit-2))
            self.assertEqual(app.data(path,self.root),{})
            with path.open('ab') as stream:
                stream.write(b' ')
            with self.assertRaises(ValueError):
                app.data(path,self.root)

    def test_project_privacy_and_stale_assignment(self):
        report = app.snapshot(self.root, self.db)
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["counts"], [1, 2, 3])
        self.assertNotIn("SECRET", json.dumps(report))
        self.assertEqual({e["id"]: e["state"] for e in report["events"]},
                         {"AS-901": "stale", "AS-900": "review"})

    def test_claude_code_owner_shows_as_engineer(self):
        with closing(sqlite3.connect(self.db)) as db:
            row = dict(role="researcher", objective="AS-902", status="completed",
                       owner="claude-code-0000", evidence="SECRET-PATH",
                       updated=time.time() - 60, boot=app.BOOT)
            db.execute("INSERT INTO tasks VALUES (?,?,?)",
                       ("AS-902", "anatomical-studio", json.dumps(row)))
            db.commit()
        agents = {e["id"]: e["agent"] for e in app.snapshot(self.root, self.db)["events"]}
        self.assertEqual((agents["AS-902"], agents["AS-901"]), ("opus", "codex"))

    def test_bad_ledger_row_does_not_hide_following_records(self):
        with closing(sqlite3.connect(self.db)) as db:
            row = dict(role="builder", objective="AS-1200", status="completed",
                       owner="claude-code-0000", updated=time.time()-10)
            for key,record in [("bad", "SECRET-BROKEN"), ("date", json.dumps(dict(row, updated="NaN"))),
                               ("SECRET-TASK", json.dumps(row))]:
                db.execute("INSERT INTO tasks VALUES (?,?,?)", (key, "anatomical-studio", record))
            db.commit()
        report = app.snapshot(self.root, self.db)
        self.assertIn("2", report["warnings"][0])
        self.assertNotIn("SECRET", json.dumps(report, allow_nan=False))
        event = next(e for e in report["events"] if e["id"]=="AS-1200")
        self.assertEqual((event["source"],event["agent"],event["state"]), ("ledger","opus","done"))
        self.assertFalse(event["checked"])
        self.assertEqual(len({e["ref"] for e in report["events"]}), 3)

    def test_show_queue_then_retire_on_dispatch(self):
        (self.root/'tasks').mkdir()
        self.write("tasks/queue.json",{"AS-902":"a"*64})
        config=json.loads((self.root/'dashboard/labels.json').read_text())
        config["work"]["AS-902"]=["opus","Next assignment","Synthetic rehearsal"]
        self.write("dashboard/labels.json",config)
        def jobs():
            return [e for e in app.snapshot(self.root,self.db)["events"] if e["id"]=="AS-902"]
        self.assertEqual([e["state"] for e in jobs()], ["planned"])
        (self.root/'runs/AS-902').mkdir()
        self.assertNotIn("planned",[e["state"] for e in jobs()])

    def test_only_exact_review_receipt_counts(self):
        for change, approved in [({"elapsed": 5}, False),
                                 ({"response_sha256": "1" * 64}, False), ({}, True)]:
            with self.subTest(change=change):
                self.write("evidence/AS-900-opus.json", dict(self.receipt, **change))
                rows = app.snapshot(self.root, self.db)["events"]
                event = next(e for e in rows if e["id"] == "AS-900")
                self.assertIs(event["checked"], approved)
                self.assertEqual(event["state"], "done" if approved else "review")

    def test_missing_sources_warn_and_leave_counts_unknown(self):
        (self.root / "runs").rename(self.root / "inaccessible")
        (self.root / "START_HERE.md").unlink()
        missing = self.root / "missing.sqlite3"
        report = app.snapshot(self.root, missing)
        self.assertFalse(missing.exists())
        self.assertEqual(report["events"], [])
        self.assertEqual(report["counts"], [None, None, None])
        text = " ".join(report["warnings"]).lower()
        for problem in ("ledger", "worker", "progress"):
            self.assertIn(problem, text)

    def test_html_and_script_escape_markup(self):
        page = app.publish(self.root, self.db)
        html = page.read_text()
        script = page.with_name("studio-feed.js").read_text()
        for content in (html, script):
            self.assertNotIn("SECRET", content)
            self.assertNotIn("</script>", content.lower())
        report = json.loads(html)
        self.assertIn(self.label, [e["title"] for e in report["events"]])
        self.assertEqual(report, json.loads(
            script.strip().removeprefix("window.studioReport(").removesuffix(");")))


if __name__ == "__main__":
    unittest.main()
