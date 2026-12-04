"""Offline, read-only replay of original overlap fixtures and in-memory controls."""
from pathlib import Path
from datetime import datetime,timedelta
import argparse,copy,hashlib,json,sys

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'spikes/SP-03/src'),str(ROOT/'spikes/SP-03-features/src')]
from continuous import continuous_features
from alignment import align
from engine import compute

def outcome(function):
    try:function();return 'PASS'
    except ValueError as exc:return str(exc)

def full(history,fixture):
    end=datetime.fromisoformat(fixture['end'].replace('Z','+00:00'))
    window=align(history,[end],**fixture['config'])['windows'][0]
    return compute(window,history,alignment_config=fixture['config'])

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--repetitions',type=int,default=5);args=parser.parse_args()
    if not 1<=args.repetitions<=100:parser.error('repetitions must be 1..100')
    load=lambda name:json.loads((HERE/name).read_text(encoding='utf-8'))
    manifest=load('source-manifest.json')
    for name,expected in manifest['files'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=expected:raise ValueError('fixed source differs: '+name)
    pairs=load('overlap-pairs.json');checks=[]
    for pair in pairs:
        rows=pair['rows'];end=datetime.fromisoformat(rows[-1]['received_at'].replace('Z','+00:00'))
        results=[outcome(lambda:continuous_features(rows,end)) for _ in range(args.repetitions)]
        if results!=['overlapping history']*args.repetitions:raise ValueError('original pair did not reproduce')
        checks.append({'case':'original pair','seq':[r['seq'] for r in rows],'outcomes':results})
    fixture=load('first-error-input.json')
    results=[outcome(lambda:full(fixture['history'],fixture)) for _ in range(args.repetitions)]
    if results!=['overlapping flow intervals require explicit resolution']*args.repetitions:raise ValueError('first full chain did not reproduce')
    checks.append({'case':'first full chain','outcomes':results})
    for row in pairs[0]['rows']:
        history=[r for r in fixture['history'] if r['observation_id']!=row['observation_id']]
        result=outcome(lambda:full(history,fixture))
        if result!='PASS':raise ValueError('single-row removal control failed')
        checks.append({'case':'in-memory removal control only','removed_seq':row['seq'],'outcome':result})
    for gap in (.999999,1,1.000001):
        rows=copy.deepcopy(pairs[0]['rows']);end=datetime.fromisoformat(rows[0]['received_at'].replace('Z','+00:00'))+timedelta(seconds=gap)
        rows[1]['received_at']=end.isoformat()
        results=[outcome(lambda:continuous_features(rows,end)) for _ in range(args.repetitions)]
        expected='overlapping history' if gap<1 else 'PASS'
        if results!=[expected]*args.repetitions:raise ValueError('counterfactual boundary control failed')
        checks.append({'case':'counterfactual timestamp control only','gap_seconds':gap,'outcomes':results})
    for fixture in load('retention-inputs.json'):
        result=outcome(lambda:full(fixture['history'],fixture));expected='overlapping history' if fixture['offset_seconds']==60 else 'PASS'
        if result!=expected:raise ValueError('retention replay failed')
        checks.append({'case':'retention replay','offset_seconds':fixture['offset_seconds'],'outcome':result})
    print(json.dumps({'status':'REPRODUCED_WITH_CONTROLS','revision':manifest['revision'],'repetitions':args.repetitions,'checks':checks,'scope':'offline fixtures only; no DB writes, timestamps altered only in counterfactual memory controls; no algorithm changes'},indent=2))

if __name__=='__main__':main()
