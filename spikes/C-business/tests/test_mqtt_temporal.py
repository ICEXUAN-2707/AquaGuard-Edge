import copy
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import sys
import pytest

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'spikes/C-business'))
from mqtt_temporal import FlowTimeAudit,flow_conflicts,POLICY
from water import WaterService
from online import align
from engine import compute
from test_mqtt_journal import journal,append
from mqtt_journal import JournalRuntime

PAIR_FILE=ROOT/'docs/audit/mqtt-overlap-20261122/overlap-pairs.json'

@pytest.mark.parametrize('index',range(5))
def test_original_pairs_both_quarantined_without_changing_raw(index):
    rows=json.loads(PAIR_FILE.read_text())[index]['rows'];before=copy.deepcopy(rows)
    result=flow_conflicts(rows)
    assert set(result)=={row['observation_id'] for row in rows}
    assert all(value['overlap_microseconds']>0 for value in result.values())
    assert rows==before

def test_touching_intervals_are_not_conflicts_and_mapped_time_not_reinterpreted():
    rows=json.loads(PAIR_FILE.read_text())[0]['rows'];start=datetime.fromisoformat(rows[0]['received_at'].replace('Z','+00:00'))
    rows[1]['received_at']=(start+timedelta(seconds=1)).isoformat()
    assert not flow_conflicts(rows)
    rows=json.loads(PAIR_FILE.read_text())[0]['rows']
    for row in rows:row.update(time_basis='EDGE_MAPPED',event_time=row['received_at'])
    assert not flow_conflicts(rows)  # Trusted-clock defects still face strict B validation.

def test_long_interval_witness_sweep_marks_entire_ambiguous_group():
    base=json.loads(PAIR_FILE.read_text())[0]['rows'][0];start=datetime(2026,11,22,tzinfo=timezone.utc);rows=[]
    for index,(end,width) in enumerate([(2,2000),(1,500),(3,1500)]):
        row=copy.deepcopy(base);row.update(observation_id=str(index),seq=index,received_at=(start+timedelta(seconds=end)).isoformat());row['value']['interval_ms']=width;rows.append(row)
    assert set(flow_conflicts(rows))=={'0','1','2'}
    assert set(flow_conflicts(list(reversed(rows))))=={'0','1','2'}

def test_identity_corruption_is_not_hidden_by_quarantine():
    row=json.loads(PAIR_FILE.read_text())[0]['rows'][0]
    with pytest.raises(ValueError,match='identity'):flow_conflicts([row,row])

def test_audit_persists_and_aged_peer_does_not_resurrect_observation(tmp_path):
    rows=json.loads(PAIR_FILE.read_text())[0]['rows'];water=WaterService(tmp_path/'business')
    policy=FlowTimeAudit(water,tmp_path/'source-journal');now=datetime(2026,11,22,tzinfo=timezone.utc)
    assert policy.view(rows,now)==[]
    restored=FlowTimeAudit(water,tmp_path/'source-journal')
    assert restored.view([rows[-1]],now)==[]
    with water.connection() as db:
        bodies=[json.loads(r[0]) for r in db.execute('SELECT body FROM mqtt_flow_time_quarantine')]
    assert len(bodies)==2 and all(row['policy_version']==POLICY for row in bodies)

def test_original_full_failure_computes_with_audited_gaps(tmp_path):
    fixture=json.loads((PAIR_FILE.parent/'first-error-input.json').read_text());rows=fixture['history'];before=copy.deepcopy(rows)
    end=datetime.fromisoformat(fixture['end']);window=align(rows,[end],**fixture['config'])['windows'][0]
    with pytest.raises(ValueError,match='overlapping'):compute(window,rows,alignment_config=fixture['config'])
    policy=FlowTimeAudit(WaterService(tmp_path/'business'),tmp_path/'source-journal')
    selected=policy.view(rows,end+timedelta(seconds=2));new_window=align(selected,[end],**fixture['config'])['windows'][0]
    result=compute(new_window,selected,alignment_config=fixture['config'])
    assert len(selected)==len(rows)-2 and new_window['sensor_summary']['flow']['coverage_ratio']<1
    assert not result['missing_mask']['flow']
    assert rows==before

def test_continuous_ambiguous_flow_is_unknown_while_water_fast_path_survives(tmp_path):
    start=datetime(2026,11,22,tzinfo=timezone.utc);source=tmp_path/'journal';journal(source)
    runtime=JournalRuntime(tmp_path/'business',tmp_path/'cp',start,source)
    for second in range(46):
        append(source,start,second)
        # Every flow interval overlaps its neighbour; all original payloads retained.
        import sqlite3
        with sqlite3.connect(source) as db:
            number,body=db.execute("SELECT number,body FROM attempts WHERE body LIKE '%flow%' ORDER BY number DESC LIMIT 1").fetchone();row=json.loads(body);row['received_at']=(start+timedelta(seconds=second*.99)).isoformat();db.execute('UPDATE attempts SET body=? WHERE number=?',(json.dumps(row),number))
        runtime.step(start+timedelta(seconds=second))
    before=hashlib.sha256(source.read_bytes()).hexdigest()
    now=(start+timedelta(seconds=45)).isoformat();live=runtime.queries.read('live','demo01',now=now)
    assert live['sensor_summary']['flow']['state']=='unknown' and live['sensor_summary']['flow']['coverage_ratio']==0
    assessment=runtime.queries.read('assessment','demo01',now=now)
    assert assessment['assessment']['situation']=='UNKNOWN'
    from api import create_app
    from test_api import http,TOKEN
    app=create_app(runtime.water,token=TOKEN,cursor_key=b'x'*32,clock=lambda:now)
    status,body=http(app,'GET','/api/devices/demo01/live')
    assert status==200 and body['sensor_summary']['flow']['state']=='unknown'
    with runtime.water.connection() as db:
        event=json.loads(db.execute("SELECT body FROM events WHERE event_type='WATER_CONTACT'").fetchone()[0]);audits=[json.loads(r[0]) for r in db.execute('SELECT body FROM mqtt_analysis_audit')]
    assert event['physical_status']=='ACTIVE' and audits and audits[-1]['excluded']
    assert hashlib.sha256(source.read_bytes()).hexdigest()==before
    restored=JournalRuntime(tmp_path/'business',tmp_path/'cp',start+timedelta(seconds=45),source)
    restored.step(start+timedelta(seconds=45))
    assert restored.queries.read('live','demo01',now=now)['sensor_summary']['flow']['state']=='unknown'


def test_distinct_boots_are_not_quarantined_as_one_interval_chain():
    rows=json.loads(PAIR_FILE.read_text())[0]['rows'];rows[1]['boot_id']='different-boot'
    assert not flow_conflicts(rows)


def test_incompatible_persisted_policy_is_rejected(tmp_path):
    water=WaterService(tmp_path/'business');FlowTimeAudit(water,tmp_path/'source')
    with water.connection() as db:
        db.execute('INSERT INTO mqtt_flow_time_quarantine VALUES(?,?,?,?)',('x','unreviewed-policy','2026-11-22T00:00:00Z','{}'))
    with pytest.raises(ValueError,match='incompatible'):FlowTimeAudit(water,tmp_path/'source')
