"""Isolated AS-160 checks. No Claude requests, scheduler changes or live queue writes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timezone, timedelta

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import opus_recovery as rec

r=rec.relay
START=datetime(2025,12,14,9,24,tzinfo=rec.PACIFIC)
DUE=START.replace(hour=13,minute=11)
MESSAGE="You've hit your 5-hour limit · resets 1:10pm (America/Los_Angeles)"


class Quota(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.state=self.home/'runs'/'return'
        self.state.mkdir(parents=True)
        for name,val in [('ROOT',self.home),('STATE',self.state)]:
            p=patch.object(r,name,val)
            p.start()
            self.addCleanup(p.stop)
        self.orders={'AS-401':'hash-a','AS-402':'hash-b','AS-403':'hash-c'}
        self.receipt=self.write('AS-401',True)

    def write(self,job,limited=False):
        packet=self.orders[job]
        base=self.home/'runs'/job
        out=base/'attempt-1'
        out.mkdir(parents=True)
        dispatch=dict(task=job,role='opus',packet=packet,start_epoch=START.timestamp()-1,
                      status='interrupted-or-blocked' if limited else 'pending-review')
        (base/'dispatch.json').write_text(json.dumps(dispatch))
        body=out/'response.txt'
        body.write_text(MESSAGE if limited else 'synthetic response')
        receipt=out/'receipt.json'
        receipt.write_text(json.dumps(dict(task=job,input_sha256=packet,attempt=1,
            requested_model=r.MODEL,tool_access=False,status='blocked' if limited else 'review',
            start=START.timestamp(),billing='subscription reported by /usage',models=[] if limited else [r.MODEL],
            estimate_usd_not_a_bill=0,usage=dict(input_tokens=0,output_tokens=0),response_sha256=r.digest(body))))
        return receipt

    def test_wait_then_resume(self):
        self.assertEqual(rec.decide(self.orders,DUE-timedelta(seconds=1))['state'],'waiting')
        decision=rec.decide(self.orders,DUE)
        self.assertEqual((decision['state'],decision['next'],decision['count']),('ready','AS-402',2))

    def test_midnight_and_new_year(self):
        t=START.replace(hour=23)
        self.assertEqual(rec.reset_at(MESSAGE.replace('1:10pm','1:10am'),t.timestamp()),
                         DUE.replace(hour=1,day=15))
        weekly=MESSAGE.replace('5-hour','weekly').replace('1:10pm','Jan 2 at 1:10pm')
        self.assertEqual(rec.reset_at(weekly,t.replace(day=30).timestamp()),DUE.replace(year=2026,month=1,day=2))

    def test_unrecognized_notices(self):
        for msg in ['retry immediately',MESSAGE+' extra',MESSAGE.replace('5-hour','weekly'),
                    MESSAGE.replace('1:10pm','11:30pm'),MESSAGE.replace('America/Los_Angeles','UTC')]:
            with self.assertRaises(ValueError):
                rec.reset_at(msg,START.timestamp())

    def test_no_unverified_resume(self):
        original=json.loads(self.receipt.read_text())
        for key,value in [('task','other'),('input_sha256','new'),('response_sha256','bad'),
                          ('usage',dict(input_tokens=1,output_tokens=0)),('models',[r.MODEL]),
                          ('billing','other'),('estimate_usd_not_a_bill',1),('tool_access',True),
                          ('requested_model','other'),('status','review')]:
            self.receipt.write_text(json.dumps({**original,key:value}))
            with self.subTest(field=key), self.assertRaises(ValueError):
                rec.decide(self.orders,DUE)

    def test_empty_and_unrelated_history(self):
        self.assertEqual(rec.decide({'AS-401':'hash-a'},DUE)['state'],'empty')
        self.assertEqual(rec.decide({'AS-402':'hash-b'},DUE)['state'],'no-quota-hold')
        self.write('AS-402')
        self.assertEqual(rec.decide(self.orders,DUE)['state'],'no-quota-hold')

    def test_gap_is_not_automatic(self):
        self.write('AS-403')
        with self.assertRaises(ValueError):
            rec.decide(self.orders,DUE)

    def test_stop_pause_and_manual_hold(self):
        with patch.object(rec.subprocess,'run') as run:
            for name in ('STOP','RECOVERY-OFF'):
                marker=self.state/name
                marker.touch()
                self.assertEqual(rec.check(True)['state'],'paused')
                marker.unlink()
            with patch.object(r,'schedule_status',return_value='PAUSED'):
                self.assertEqual(rec.check(True)['state'],'paused')
            with patch.object(r,'hold_until',return_value='later'):
                self.assertEqual(rec.check(True)['state'],'paused')
            run.assert_not_called()

    def test_busy_worker(self):
        with patch.object(rec,'active',return_value=True),patch.object(rec,'unit_state',return_value='active'), \
                patch.object(rec.subprocess,'run') as run:
            self.assertEqual(rec.check(True)['state'],'busy')
            run.assert_not_called()

    def test_tick_starts_only_the_locked_recovery_unit(self):
        def state(unit):
            return 'active' if unit==rec.TIMER else 'inactive'
        with patch.object(rec,'active',return_value=True),patch.object(rec,'unit_state',side_effect=state), \
                patch.object(rec,'approved',return_value={}),patch.object(r,'manifest',return_value=self.orders), \
                patch.object(rec.subprocess,'run') as run:
            self.assertEqual(rec.check()['state'],'ready')
            run.assert_not_called()
            self.assertEqual(rec.check(True)['state'],'requested')
            run.assert_called_once()
            args=run.call_args.args[0]
            self.assertIn('--unit='+r.UNIT,args)
            self.assertEqual(args[-2:],['resume','AS-401'])

    def test_resume_preserves_receipts_and_cannot_replay(self):
        seen=[]
        original=self.receipt.read_bytes()
        def respond(args,**kwargs):
            self.assertEqual(Path(args[1]),self.home/'agents/opus.py')
            seen.append(args[-1])
            self.write(args[-1])
            return rec.subprocess.CompletedProcess(args,0)
        with patch.object(rec,'active',return_value=True),patch.object(rec,'unit_state',return_value='active'), \
                patch.object(rec,'approved',return_value={}),patch.object(r,'manifest',return_value=self.orders), \
                patch.object(rec.subprocess,'run',side_effect=respond):
            with self.assertRaises(ValueError):
                rec.resume('AS-402')
            self.assertEqual(rec.resume('AS-401')['state'],'drained')
            with self.assertRaises(ValueError):
                rec.resume('AS-401')
        self.assertEqual(seen,['AS-402','AS-403'])
        self.assertEqual(original,self.receipt.read_bytes())

    def test_stop_between_orders(self):
        def respond(args,**kwargs):
            self.write(args[-1])
            (self.state/'STOP').touch()
            return rec.subprocess.CompletedProcess(args,0)
        with patch.object(rec,'active',side_effect=lambda:not r.stopped()),patch.object(rec,'unit_state',return_value='active'), \
                patch.object(rec,'approved',return_value={}),patch.object(r,'manifest',return_value=self.orders), \
                patch.object(rec.subprocess,'run',side_effect=respond) as run:
            self.assertEqual(rec.resume('AS-401')['state'],'stopped')
            run.assert_called_once()
        self.assertFalse((self.home/'runs/AS-403').exists())

    def test_live_lock(self):
        with (self.state/'queue.lock').open('a') as handle:
            rec.fcntl.flock(handle,rec.fcntl.LOCK_EX|rec.fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                rec.resume('AS-401')


if __name__=='__main__':
    unittest.main()
