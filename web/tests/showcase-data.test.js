import test from 'node:test'
import assert from 'node:assert/strict'
import {scenarios,viewAt,report,acknowledge,outcome} from '../src/showcase-data.js'

test('four verified eval scenarios preserve report window values and provenance',()=>{
  assert.equal(scenarios.length,4)
  for(const s of scenarios){assert.equal(s.trial.split,'eval');assert.equal(s.trial.online_offline_equal,true);assert.equal(s.trial.windows.length,4)
    let previous=-Infinity
    s.trial.windows.forEach((w,i)=>{assert.ok(w.window_end_sec>previous);previous=w.window_end_sec;const v=viewAt(s,i);assert.equal(v.flow,w.features.flow_mean_lpm);assert.equal(v.window,w)})}
  assert.equal(report.online_offline.windows_equal,136)
  assert.equal(report.online_offline.mismatches.length,0)
})
test('missing presence remains unknown; independent wet signal does not change attended context',()=>{
  const missing=viewAt(scenarios.find(s=>s.id==='presence_stop'),1)
  assert.equal(missing.presence,'unknown');assert.equal(missing.situation,'UNKNOWN');assert.equal(missing.window.methods.C2_temporal_rules.value,null)
  const wet=viewAt(scenarios.find(s=>s.id==='attended_wet'),1)
  assert.equal(wet.water,true);assert.equal(wet.situation,'ATTENDED_FLOW');assert.ok(wet.risk)
  assert.match(outcome(null),/UNKNOWN/)
})
test('simulation acknowledgment is immutable and idempotent, preserving physical and lifecycle fields',()=>{
  const original={acknowledged:false,physical:'ACTIVE',lifecycle:'OPEN'}
  const next=acknowledge(original)
  assert.equal(original.acknowledged,false);assert.deepEqual(acknowledge(next),next)
  assert.equal(next.physical,'ACTIVE');assert.equal(next.lifecycle,'OPEN')
})
