import json, sys, tempfile, unittest, subprocess, os
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import return_to_studio as mod

class Queue(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)
        for attr,path in [('STATE',self.home/'runs/return'),('ROOT',self.home)]:
            patcher=patch.object(mod,attr,path)
            patcher.start()
            self.addCleanup(patcher.stop)
        mod.STATE.mkdir(parents=True)
        self.jobs={'AS-101':'abc','AS-102':'def'}
        self.calls=[]

    def respond(self,job):
        self.calls.append(job)
        root=self.home/'runs'/job
        attempt=root/'attempt-1'
        attempt.mkdir(parents=True)
        (root/'dispatch.json').write_text(json.dumps(dict(task=job,role='opus',status='pending-review',packet=self.jobs[job])))
        body=attempt/'response.txt'
        body.write_text('synthetic draft')
        (attempt/'receipt.json').write_text(json.dumps(dict(task=job,input_sha256=self.jobs[job],tool_access=False,models=[mod.MODEL],status='review',response_sha256=mod.digest(body))))
        return 0

    def test_hold_enforced_before_launch(self):
        (self.home/'tasks').mkdir()
        path=self.home/'tasks/opus-hold.json'
        self.assertIsNone(mod.hold_until())
        path.write_text(json.dumps({'earliest_recheck':'2026-12-14T13:10:00-08:00'}))
        self.assertIsNotNone(mod.hold_until(mod.datetime.fromisoformat('2026-12-14T21:09:59+00:00')))
        self.assertIsNone(mod.hold_until(mod.datetime.fromisoformat('2026-12-14T21:10:00+00:00')))
        with patch.object(mod,'manifest',return_value={}),patch.object(mod,'hold_until',return_value='future'),patch.object(mod.subprocess,'run') as launch:
            for action in ('start-batch','batch'):
                with patch.object(mod.sys,'argv',['script',action]):
                    with self.assertRaisesRegex(SystemExit,'subscription on hold'):
                        mod.main()
            launch.assert_not_called()

    def test_no_replay_after_usage_pause(self):
        self.respond('AS-101')
        for _ in range(2):
            self.assertEqual(mod.batch(self.jobs,self.respond,lambda:True),'drained')
        self.assertEqual(self.calls,list(self.jobs))
        self.assertEqual(set(mod.report(self.jobs).values()),{'review'})

    def test_interrupted_or_changed_response(self):
        self.respond('AS-101')
        body=self.home/'runs/AS-101/attempt-1/response.txt'
        body.write_text("changed")
        self.assertEqual(mod.batch(self.jobs,self.respond,lambda:True),'inspect')
        body.unlink()
        self.assertEqual(mod.batch(self.jobs,self.respond,lambda:True),'inspect')
        self.assertEqual(self.calls,['AS-101'])

    def test_stop_between_jobs(self):
        def launch(job):
            (mod.STATE/'STOP').touch()
            return self.respond(job)
        self.assertEqual(mod.batch(self.jobs,launch,lambda:not mod.stopped()),'stopped')
        self.assertEqual(self.calls,['AS-101'])

    def test_fail_closes_batch(self):
        def fail(job):
            self.calls.append(job)
            return 1
        self.assertEqual(mod.batch(self.jobs,fail,lambda:True),'inspect')
        self.assertEqual(self.calls,['AS-101'])

    def test_refills_between_waves_once_and_in_order(self):
        jobs={f'AS-{n}':str(n) for n in range(101,126)}
        self.jobs=jobs
        first=dict(list(jobs.items())[:12])
        self.assertEqual(mod.reserve(first,self.respond,lambda:True,lambda:jobs),'drained')
        self.assertEqual(self.calls,list(jobs))
        self.assertEqual(mod.reserve(jobs,self.respond,lambda:True,lambda:jobs),'drained')
        self.assertEqual(self.calls,list(jobs))

    def test_no_replaced_or_reordered_batch(self):
        swapped=dict(reversed(list(self.jobs.items())))
        self.assertEqual(mod.reserve(self.jobs,self.respond,lambda:True,lambda:swapped),'inspect')
        self.assertEqual(len(self.calls),2)

    def test_empty_backlog_has_no_refill_target(self):
        with patch.object(mod,'schedule_status',return_value='ACTIVE'):
            for states in ({'AS-101':'reviewed'}, {'AS-101':'queued'}):
                report=mod.handoff(states)
                self.assertNotIn('refill_due',report)
                self.assertEqual(report['waiting'],list(states.values()).count('queued'))
        self.assertIn('Read relevant Opus replies',mod.PROMPT)

    def test_reject_packet_drift(self):
        path=self.home/'tasks'
        path.mkdir()
        packet=path/'AS-101.txt'
        packet.write_text("Worker: opus\nSynthetic")
        (path/'queue.json').write_text(json.dumps({'AS-101':mod.digest(packet)}))
        for args in [['init','-q'],['add','tasks'],['-c','user.name=QA','-c','user.email=test@example.invalid','commit','-qm','test']]:
            subprocess.run(['git',*args],cwd=self.home,check=True)
        self.assertEqual(list(mod.manifest()),['AS-101'])
        packet.write_text('Changed')
        with self.assertRaises(ValueError):
            mod.manifest()

if __name__=='__main__':
    unittest.main()
