import report from '../../spikes/SP-04/evidence/r07/report.json' with { type: 'json' }
import manifest from '../../spikes/SP-04/evidence/r07/scenarios_v1.json' with { type: 'json' }

export { report }
export const sourceCommit='97d1a64'
export const sourcePath='spikes/SP-04/evidence/r07/report.json'
export const sourceUrl=path=>`https://github.com/ICEXUAN-2707/AquaGuard-Edge/blob/${sourceCommit}/${path}`
export const methods={C0_threshold_flow:'C0 · 流量阈值',C1_instant_multisource:'C1 · 即时多源',C2_temporal_rules:'C2 · 时序规则',C3_lightweight_ml_shadow:'C3 · ML 影子'}
const titles={attended:'有人正常用水',left_10:'疑似无人流水',attended_wet:'独立水接触风险',presence_stop:'人员源停报'}
export const scenarios=Object.entries(titles).map(([id,title])=>{
  const trial=report.trials.find(t=>t.scenario_id===id&&t.split==='eval')
  const definition=manifest.scenarios.find(s=>s.scenario_id===id)
  if(!trial||!definition||!trial.online_offline_equal)throw new Error(`Invalid verified sample: ${id}`)
  return {id,title,trial,definition}
})
export function viewAt(scenario,index){
  const window=scenario.trial.windows[index]
  if(!window)throw new RangeError('Unknown replay window')
  const f=window.features
  return {window,flow:f.flow_mean_lpm,presence:f.presence_state,water:f.water_contact,
    situation:window.c2_assessment.situation,quality:window.c2_assessment.data_quality,
    // Presentation-only risk candidate; never a fabricated backend event.
    risk:f.water_contact===true?'水接触异常候选':window.c2_assessment.situation==='POSSIBLE_UNATTENDED_FLOW'?'可能无人流水候选':null}
}
export const outcome=value=>value===null||value===undefined?'UNKNOWN · 证据不足':value?'候选异常':'无情境候选'
export function acknowledge(state){return {...state,acknowledged:true}}
