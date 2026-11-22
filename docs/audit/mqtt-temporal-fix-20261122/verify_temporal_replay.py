from pathlib import Path
import sqlite3,json,sys,hashlib,subprocess,collections
root=Path.cwd();sys.path[:0]=[str(root),str(root/'scripts'),str(root/'spikes/C-business')]
from b_frozen_sources import source_digests
from store import canonical
folder=root/'.local/temporal-hour-replay'
source=root.parent/'.mqtt-validation-20261121/.local/hour-run/journal.sqlite'
with sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True) as db:
    raw={row['observation_id']:row for (body,) in db.execute("SELECT body FROM attempts WHERE classification IN ('new','out_of_order')") for row in [json.loads(body)]}
with sqlite3.connect((folder/'business.sqlite').resolve().as_uri()+'?mode=ro',uri=True) as db:
    audit_rows=db.execute('SELECT audit_id,checkpoint_ref,window_id,body FROM mqtt_analysis_audit').fetchall()
    quarantines=db.execute('SELECT observation_id,body FROM mqtt_flow_time_quarantine').fetchall()
for identity,body in quarantines:
    row=json.loads(body);assert row['observation']==raw[identity]
    assert row['peer_observation']==raw[row['peer_observation']['observation_id']]
for digest,checkpoint,window_id,body in audit_rows:
    row=json.loads(body);assert hashlib.sha256(body.encode()).hexdigest()==digest
    ids=row['raw_observation_ids'];selected=row['analysis_observation_ids'];excluded=[r['observation']['observation_id'] for r in row['excluded']]
    assert set(ids)==set(selected)|set(excluded) and not set(selected)&set(excluded)
    assert hashlib.sha256(canonical([raw[i] for i in sorted(ids)]).encode()).hexdigest()==row['raw_history_sha256']
    path=Path(checkpoint);assert path.resolve().parent==(folder/'checkpoints').resolve()
    contents=path.read_bytes();assert hashlib.sha256(contents).hexdigest()==path.stem
    cp=json.loads(contents)
    assert sorted(r['observation_id'] for r in cp['history'])==selected
actual=source_digests(root)
expected={name:hashlib.sha256(subprocess.check_output(['git','show','0f943b5:'+name]).replace(b'\r\n',b'\n')).hexdigest() for name in actual}
assert actual==expected
result=dict(audited_windows=len(audit_rows),quarantined_observations=len(quarantines),raw_and_witness_unchanged=True,audit_hashes_valid=True,analysis_partition_valid=True,checkpoint_hashes_valid=True,frozen_B_contract_files_unchanged=len(actual),source_digests=actual)
(folder/'audit-integrity.json').write_text(json.dumps(result,indent=2))
print(json.dumps({k:v for k,v in result.items() if k!='source_digests'}))
print('CHECKPOINT_KEYS',list(cp));print('CHECKPOINT_HISTORY_TYPE',type(cp.get('history')).__name__)
