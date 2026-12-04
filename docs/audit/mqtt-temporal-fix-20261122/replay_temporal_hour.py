from pathlib import Path
from datetime import datetime,timedelta
import sys,json,hashlib,sqlite3,collections,subprocess,time
root=Path(__file__).resolve().parents[1];original=root.parent/'.mqtt-validation-20261121/.local/hour-run'
sys.path[:0]=[str(root),str(root/'spikes/C-business'),str(root/'spikes/C-business/tests')]
from mqtt_journal import JournalRuntime
from run import tick
from api import create_app
from test_api import http,TOKEN
out=root/'.local/temporal-hour-replay';out.mkdir(exist_ok=False)
source=original/'journal.sqlite';before=hashlib.sha256(source.read_bytes()).hexdigest()
phases=[json.loads(line) for line in (original/'phases.jsonl').read_text().splitlines()];base=datetime.fromisoformat(phases[0]['utc'])
samples=[json.loads(line) for line in (original/'samples.jsonl').read_text().splitlines() if json.loads(line)['phase']=='continuous']
runtime=JournalRuntime(out/'business.sqlite',out/'checkpoints',base,source);clock=[base.isoformat()]
app=create_app(runtime.water,token=TOKEN,cursor_key=b'r'*32,clock=lambda:clock[0])
counter=0;records=[];errors=[];started=time.monotonic()
with (out/'sample-comparison.jsonl').open('x',encoding='utf-8') as stream:
    for index,sample in enumerate(samples):
        target=base+timedelta(seconds=sample['elapsed_seconds'])
        while base+timedelta(seconds=counter/2)<=target:
            now=base+timedelta(seconds=counter/2)
            try:runtime.step(now)
            except Exception as exc:errors.append(dict(at=now.isoformat(),error_type=type(exc).__name__,message=str(exc)))
            tick(runtime.water,now.isoformat());counter+=1
        clock[0]=target.isoformat();status,body=http(app,'GET','/api/devices/demo01/live')
        row=dict(index=index,at=clock[0],original_status=sample['live']['status'],fixed_status=status,
                 flow_state=(body.get('sensor_summary') or {}).get('flow',{}).get('state'),
                 flow_coverage=(body.get('sensor_summary') or {}).get('flow',{}).get('coverage_ratio'),
                 data_quality=body.get('data_quality'),quarantined_total=len(runtime.flow_time_audit.quarantine))
        stream.write(json.dumps(row)+'\n');records.append(row)
        if (index+1)%120==0:print('REPLAY '+str(index+1)+'/720',flush=True)
with runtime.water.connection() as db:
    dispositions=[dict(row) for row in db.execute('SELECT * FROM mqtt_flow_time_quarantine ORDER BY observation_id')]
    audits=db.execute('SELECT count(*) FROM mqtt_analysis_audit').fetchone()[0]
    duplicate_open=db.execute("SELECT count(*) FROM (SELECT device_id,event_type FROM events WHERE lifecycle='OPEN' GROUP BY device_id,event_type HAVING count(*)>1)").fetchone()[0]
after=hashlib.sha256(source.read_bytes()).hexdigest()
result=dict(scope='accelerated read-only replay; 0.5-second virtual scheduler; not a real-time hour test',revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),original_normal_samples=len(samples),original_status_counts=dict(collections.Counter(str(r['original_status']) for r in records)),fixed_status_counts=dict(collections.Counter(str(r['fixed_status']) for r in records)),flow_state_counts=dict(collections.Counter(r['flow_state'] for r in records)),quarantined_observations=len(dispositions),audited_windows=audits,duplicate_open_groups=duplicate_open,errors=errors,journal_sha256_before=before,journal_sha256_after=after,raw_journal_unchanged=before==after,elapsed_wall_seconds=time.monotonic()-started,acceptance_passed=False,long_run_acceptance=False)
(out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');(out/'quarantine.json').write_text(json.dumps(dispositions,indent=2),encoding='utf-8');print(json.dumps(result),flush=True)
assert not errors and before==after and len(records)==720 and all(r['fixed_status']==200 for r in records) and len(dispositions)==10 and not duplicate_open
