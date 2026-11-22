"""Conservative analysis view for ambiguous RECEIVED_FALLBACK flow intervals.

Raw Journal observations and their timestamps remain authoritative and intact.
Both endpoints of a witnessed overlap are durably excluded from B analysis;
gaps retain the existing UNKNOWN/coverage semantics. No interval is clipped.
"""
import hashlib
import json
from datetime import timedelta

from edge.contracts.models import validate_raw_observation
from store import canonical

POLICY='received-fallback-flow-overlap-v1'
REASON='AMBIGUOUS_RECEIVED_FLOW_INTERVAL'


def flow_conflicts(rows):
    if len({row['observation_id'] for row in rows})!=len(rows):
        raise ValueError('duplicate temporal history identity')
    groups={};identities=set();sequences=set()
    for raw in rows:
        if raw['sensor_type']!='flow':continue
        row=validate_raw_observation(raw)
        sequence=(row.device_id,row.boot_id,row.seq)
        if row.observation_id in identities or sequence in sequences:
            raise ValueError('duplicate/conflicting flow history identity')
        identities.add(row.observation_id);sequences.add(sequence)
        if row.time_basis!='RECEIVED_FALLBACK' or row.event_time is not None:continue
        start=row.received_at-timedelta(milliseconds=row.value.interval_ms)
        groups.setdefault((row.device_id,row.boot_id),[]).append((start,row.received_at,row.observation_id,raw))
    dispositions={}
    for intervals in groups.values():
        previous=None
        for current in sorted(intervals,key=lambda item:(item[0],item[1],item[2])):
            if previous is not None and current[0]<previous[1]:
                overlap=min(previous[1],current[1])-current[0]
                for own,peer in ((previous,current),(current,previous)):
                    dispositions.setdefault(own[2],dict(reason=REASON,policy_version=POLICY,
                        observation=own[3],peer_observation=peer[3],overlap_microseconds=overlap//timedelta(microseconds=1)))
            if previous is None or current[1]>previous[1]:previous=current
    return dispositions


class FlowTimeAudit:
    def __init__(self,water,journal):
        self.water=water;self.journal=str(journal);self.last_view=None
        with water.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS mqtt_flow_time_quarantine(
                    observation_id TEXT PRIMARY KEY, policy_version TEXT NOT NULL,
                    quarantined_at TEXT NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS mqtt_analysis_audit(
                    audit_id TEXT PRIMARY KEY, checkpoint_ref TEXT NOT NULL,
                    window_id TEXT NOT NULL, body TEXT NOT NULL);
            ''')
            if any(row[0]!=POLICY for row in db.execute('SELECT DISTINCT policy_version FROM mqtt_flow_time_quarantine')):
                raise ValueError('incompatible MQTT temporal policy')
            self.quarantine={row[0]:json.loads(row[1]) for row in db.execute('SELECT observation_id,body FROM mqtt_flow_time_quarantine')}

    def view(self,rows,now):
        conflicts=flow_conflicts(rows)
        new={key:value for key,value in conflicts.items() if key not in self.quarantine}
        if new:
            with self.water.connection() as db:
                for identity,value in new.items():
                    db.execute('INSERT OR IGNORE INTO mqtt_flow_time_quarantine VALUES(?,?,?,?)',
                               (identity,POLICY,now.isoformat(),canonical(value)))
                stored={key:json.loads(db.execute('SELECT body FROM mqtt_flow_time_quarantine WHERE observation_id=?',(key,)).fetchone()[0]) for key in new}
            self.quarantine.update(stored)
        selected=[row for row in rows if row['observation_id'] not in self.quarantine]
        ordered=sorted(rows,key=lambda row:row['observation_id'])
        self.last_view=dict(policy_version=POLICY,journal_ref=self.journal,
            raw_history_sha256=hashlib.sha256(canonical(ordered).encode()).hexdigest(),
            raw_observation_ids=[row['observation_id'] for row in ordered],
            analysis_observation_ids=sorted(row['observation_id'] for row in selected),
            excluded=[self.quarantine[row['observation_id']] for row in ordered if row['observation_id'] in self.quarantine])
        return selected

    def record(self,feature_window):
        if self.last_view is None:raise ValueError('analysis view audit required')
        payload=dict(self.last_view,window_id=feature_window['window_id'],checkpoint_ref=feature_window['state_checkpoint_ref'])
        body=canonical(payload);digest=hashlib.sha256(body.encode()).hexdigest()
        with self.water.connection() as db:
            db.execute('INSERT OR IGNORE INTO mqtt_analysis_audit VALUES(?,?,?,?)',
                       (digest,payload['checkpoint_ref'],payload['window_id'],body))
