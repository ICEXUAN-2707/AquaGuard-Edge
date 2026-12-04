from pathlib import Path
from datetime import datetime,timezone,timedelta
import subprocess,sys,os,json,hashlib
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'scripts'))
from prepare_mqtt_protocol import prepare
from mqtt_protocol_runner import validate_plan
from mqtt_local_backend import LocalBackend
pilot=root/'.local/pilot-fixed';result=json.loads((pilot/'result.json').read_text())
assert result['execution_status']=='COMPLETED' and result['cleanup']['all_exited'] and result['exit_checks']['ok']
assert len(result['completed_phases'])==7 and all(value['status']=='SATISFIED' for value in result['phase_assertions'].values())
assert json.loads((pilot/'power-request.json').read_text())['restored']
for name,value in result['observation_checks'].items():
    if name not in ('startup','shutdown'):
        assert value['os_clock_complete'] and value['os_excluded_seconds']<=1.05
revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
assert revision=='5afa413430a6c53015d50a49de96ae6560931b9e'
budget={'max_sample_gap_seconds':7.5,'min_coverage_ratio':.99,'max_os_excluded_seconds':1,'max_collection_seconds':1,'max_process_rss_bytes':268435456}
lock=json.loads((pilot/'runtime-lock.json').read_text())
plan=prepare(root/'.local/hour-plan',revision=revision,ttl=10,stop_seconds=18,continuous_seconds=3600,interval=5,thresholds=budget,runtime_lock=lock)
validate_plan(plan);LocalBackend('C:/Program Files/mosquitto/mosquitto.exe',18893,8055).preflight(plan)
out=root/'.local/hour-run';now=datetime.now(timezone.utc)
scope={'kind':'temporary engineering budget; same-host MQTT simulation only','frozen_at_utc':now.isoformat(),'pilot':'pilot-fixed','revision':revision,'thresholds':budget,'scope_excludes':['physical sensor acceptance','real cloud acceptance','overall product acceptance'],'normal_seconds':3600,'total_planned_seconds':plan['total_planned_seconds'],'additional_review':['all seven phase assertions','cleanup and port closure','SQLite and OPEN uniqueness','ACK, consumption and checkpoint evidence','no unplanned OS exclusion above 1.05 seconds in non-startup/non-shutdown phases','power request restored','temporal quarantine raw/witness unchanged; analysis/checkpoint audit consistent; UNKNOWN stays UNKNOWN; no temporal analysis errors; review quarantine and coverage cost explicitly'],'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(root/'.local/hour-budget-scope.json').write_text(json.dumps(scope,indent=2),encoding='utf-8')
env=os.environ.copy();env.update(PYTHONUTF8='1',TEMP=str(root/'.local'),TMP=str(root/'.local'))
command=[sys.executable,str(root/'scripts/mqtt_awake_runner.py'),'--plan',str(root/'.local/hour-plan/plan.json'),'--output',str(out),'--broker','C:/Program Files/mosquitto/mosquitto.exe','--mqtt-port','18893','--http-port','8055','--execute','--allow-long-run']
with (root/'.local/hour-console.log').open('w',encoding='utf-8') as log:
    child=subprocess.Popen(command,cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
receipt={'pid':child.pid,'started_utc':now.isoformat(),'estimated_end_utc':(now+timedelta(seconds=plan['total_planned_seconds'])).isoformat(),'revision':revision,'result':str(out/'result.json'),'budget_scope':str(root/'.local/hour-budget-scope.json'),'status':'STARTED_NOT_ACCEPTED'}
(root/'.local/hour-launch.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps(receipt))
