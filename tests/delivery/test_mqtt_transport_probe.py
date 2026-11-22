from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from mqtt_transport_probe import Frames
from mqtt_transport_probe import summarize
import pytest

def packet(identity):
    payload=json.dumps({'observation_id':identity,'sensor_type':'flow','seq':1}).encode();body=b'\x00\x01t\x00\x01'+payload
    return bytes([0x32,len(body)])+body

def test_fragmented_and_coalesced_packets_preserve_boundary_times():
    a,b=packet('a'),packet('b');frames=Frames()
    assert frames.feed(a[:1],1,2)==[]
    assert frames.feed(a[1:4],3,4)==[]
    values=frames.feed(a[4:]+b,5,6)
    assert [(r['observation_id'],r['first_begin'],r['last_return']) for r in values]==[('a',1,6),('b',5,6)]
    assert frames.buffer==b''

def test_control_packets_do_not_create_observation_records():
    assert Frames().feed(b'\xd0\x00'+packet('x'),1,2)[0]['observation_id']=='x'

@pytest.mark.parametrize('missing_broker_out',[False,True])
def test_native_join_requires_both_events_and_preserves_clock_mapping(tmp_path,missing_broker_out):
    def write(name,rows):
        (tmp_path/name).write_text(''.join(json.dumps(row)+'\n' for row in rows),encoding='utf-8')
    identity=dict(observation_id='x')
    write('publisher-timings.jsonl',[dict(**identity,publish_start=10)])
    write('publish-trace.jsonl',[dict(**identity,kind='queue',begin=10.001,end=10.0015),dict(**identity,kind='socket_send',first_begin=10.002,first_return=10.003,last_return=10.003)])
    write('subscribe-trace.jsonl',[dict(**identity,kind='socket_recv',first_begin=10.0039,first_return=10.004,last_return=10.0045,sensor_type='flow',seq=1),dict(**identity,kind='dispatch',begin=10.005),dict(**identity,kind='callback',begin=10.0055,end=10.010)])
    events=[dict(**identity,kind='broker_in',qpc=10003300,frequency=1000000)]
    if not missing_broker_out:events.append(dict(**identity,kind='broker_out',qpc=10003600,frequency=1000000))
    write('broker-events.jsonl',events)
    (tmp_path/'clock-calibration.json').write_text(json.dumps({'offset_seconds':0}))
    result=summarize(tmp_path)
    assert result['status']==('INCOMPLETE' if missing_broker_out else 'COMPLETE')
    if not missing_broker_out:assert result['stats']['broker_in_to_out']['max_ms']==pytest.approx(.3)
