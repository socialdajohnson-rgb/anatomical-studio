"""Read-only reconciliation of AS-364. Never execute a response."""
import collections
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
evidence = root/'evidence'
data = json.loads((evidence/'AS-364.json').read_text())
records = data['records']
def require(condition, label):
    if not condition:
        raise ValueError(label)

require(len(records)==187 and collections.Counter(r['decision'] for r in records.values())==data['counts'], 'counts')
for job,r in records.items():
    receipt = json.loads((evidence/(job+'-opus.json')).read_text())
    require(job == r['job'] == receipt['task'] and receipt['models']==['claude-opus-5-5']
            and receipt['tool_access'] is False and receipt['status']=='review', job)
    require(receipt['input_sha256']==r['packet']==hashlib.sha256((root/'tasks'/(job+'.txt')).read_bytes()).hexdigest(),job)
    require(receipt['response_sha256']==r['response'] and r['reason'],job)
    if 'reference' in r['decision']:
        require(not r['final_flags'] and (r['checks'] or r['manager_checks']), job)
        require((r['initial_hash']!=r['review_hash'])==(r['decision']=='corrected reference'),job)
    if 'advisory' in r:
        require(r['decision']=='advisory only',job)
require(records['AS-025']['decision']=='excluded','scoring')
print('AS-364 verified',len(records),'review decisions',data['counts'])
