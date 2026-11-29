import React,{useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Evaluation} from './c-evaluation.jsx'
import {label} from './c-display.js'
import {scenarios,report,viewAt,methods,outcome,acknowledge,sourceUrl,sourcePath,sourceCommit} from './showcase-data.js'
import './c.css'
import './c-evidence.css'
import './showcase.css'

function download(value){const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='aquaguard-simulation-evidence.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
function SignalChart({scenario}){
  const rows=scenario.trial.windows
  return <div className="signal-charts">{[['flow','水流窗口均值','L/min','#27704f',6],['presence','人员窗尾状态','检出 / 未检出 / 未知','#6082ad',1],['water','窗口内水接触','检出 / 未检出','#b47733',1]].map(([key,name,unit,color,max])=>{
    const values=rows.map((_,i)=>{const v=viewAt(scenario,i);return key==='flow'?v.flow:key==='water'?(v.water===null?null:Number(v.water)):v.presence==='unknown'?null:Number(v.presence==='present')})
    let d='',previous=false
    values.forEach((v,i)=>{if(v===null){previous=false;return}const x=60+i*220,y=105-v/max*70;d+=previous?` H${x} V${y}`:` M${x},${y}`;previous=true})
    return <div className="signal-chart" key={key}><h3>{name}<small>{unit}</small></h3><svg viewBox="0 0 780 145" role="img" aria-label={`${name}，30 至 45 秒的已验证窗口结果`}><title>{name}；未知断线，数据为窗口聚合值</title><line x1="60" x2="720" y1="105" y2="105" stroke="#cbdad5"/><path d={d} stroke={color} strokeWidth="3" fill="none"/>{values.map((v,i)=><g key={i}>{v===null?<text x={60+i*220} y="65" textAnchor="middle">未知</text>:<><circle cx={60+i*220} cy={105-v/max*70} r="5" fill={color}/><text x={60+i*220} y={93-v/max*70} textAnchor="middle">{key==='flow'?v.toFixed(1):v?'检出':'未检出'}</text></>}<text x={60+i*220} y="132" textAnchor="middle">{rows[i].window_end_sec}s</text></g>)}</svg></div>
  })}</div>
}
function Replay({scenario}){
  const [index,setIndex]=useState(1),[state,setState]=useState({acknowledged:false})
  const v=viewAt(scenario,index)
  return <>
    <section id="replay" aria-label="场景回放"><p className="eyebrow">VERIFIED SIMULATION / REPLAY</p><h2 data-testid="scenario-title">{scenario.title}</h2><p>{scenario.definition.notes}</p><p className="source-line">样本：{scenario.trial.trial_id} · eval · seed {scenario.trial.seed} · 来源：仿真回放</p>
      <label className="replay-control">查看窗口：{v.window.window_end_sec} 秒<select aria-label="回放窗口" value={index} onChange={e=>{setIndex(Number(e.target.value));setState({acknowledged:false})}}>{scenario.trial.windows.map((w,i)=><option key={w.window_end_sec} value={i}>{w.window_end_sec} 秒窗尾</option>)}</select></label>
      <div className="grid facts"><div><span>情境判断 · C2</span><strong data-testid="situation">{label(v.situation)}</strong><small>质量：{v.quality}</small></div><div><span>三源数据</span><strong>{v.flow===null?'未知':`${v.flow.toFixed(1)} L/min`}</strong><small>窗口流量均值 · 人员：{label(v.presence)} · 水接触：{v.water===null?'未知':v.water?'检出':'未检出'}</small></div><div><span>独立安全信号</span><strong>{v.water?'水接触异常候选':'未检出水接触'}</strong><small>水接触不进入情境模型，C3 不覆盖此路径。</small></div></div>
      <SignalChart scenario={scenario}/><p className="muted">横轴为仿真相对时间，窗口宽度 30 秒、步长 5 秒。曲线展示窗口聚合与窗尾状态，不是实时原始采样；阶梯连接仅辅助阅读，未知断线。人员未检出不证明无人。</p>
      <div className="method-cards">{Object.entries(methods).map(([id,name])=><div key={id}><b>{name}</b><span>{outcome(v.window.methods[id].value)}</span><small>{v.window.methods[id].reason}</small></div>)}</div>
      <details><summary>当前窗口原始证据</summary><p>窗口摘要：{v.window.window_digest}</p><pre>{JSON.stringify(v.window,null,2)}</pre></details>
    </section>
    <section id="events"><p className="eyebrow">LOCAL INTERACTION ONLY</p><h2>风险与模拟确认</h2><p>这里根据选中窗口呈现风险候选，非后端事件记录。不会生成业务回执、发送通知或改变物理状态。</p><div className={`risk-box ${v.risk?'has-risk':''}`}><h3>{v.risk||'当前窗口无可确认风险候选'}</h3><p data-testid="physical">物理信号：{v.water?'水接触仍被检出':v.situation==='UNKNOWN'?'情境证据未知':'见当前窗口证据'} · 生命周期：未接入业务系统</p><button disabled={!v.risk||state.acknowledged} onClick={()=>setState(acknowledge(state))}>{state.acknowledged?'已模拟确认':'模拟确认知晓'}</button><p role="status">{state.acknowledged?'仅本页模拟确认，未发送业务请求或通知。物理信号未改变。':'切换场景、窗口或刷新后，模拟确认恢复初始状态。'}</p></div></section>
  </>
}
function App(){
  const [selected,setSelected]=useState(scenarios[0].id)
  const scenario=scenarios.find(s=>s.id===selected)
  const evaluation={report_schema_version:2,evaluation_id:'B-R07-public-reference',trial_count:report.trials.length,report,provenance:{artifact_sha256:__REPORT_SHA256__}}
  return <main className="showcase">
    <header><a className="brand-link" href="#top">≈ 水知安 <small>AQUAGUARD EDGE</small></a><a href={sourceUrl('README.md')}>项目源码 ↗</a></header>
    <section className="hero" id="top"><p className="eyebrow">EDGE INTELLIGENCE · WATER SAFETY</p><span className="badge">已验证仿真样本 · 非实时设备监控</span><h1>看见用水情境，<br/>让风险有据可循。</h1><p className="hero-copy">三源感知、时序规则与轻量模型影子对照。通过可追溯的窗口回放，了解水知安如何区分正常用水、情境风险与证据不足。</p><a className="cta" href="#scenarios">开始交互演示 ↓</a><div className="hero-stats"><div><b>3</b><span>感知来源</span></div><div><b>4</b><span>交互场景</span></div><div><b>136 / 136</b><span>历史窗口在线/离线一致</span></div></div></section>
    <nav aria-label="页面章节"><a href="#scenarios">场景回放</a><a href="#events">模拟确认</a><a href="#comparison">算法对照</a><a href="#evidence">证据与边界</a></nav>
    <section className="architecture"><p className="eyebrow">DEVICE → EDGE → CLOUD</p><h2>端边云架构，分层验证</h2><div className="architecture-grid"><div><b>端 · 感知</b><p>水流 / 水接触 / 人员检测</p><small>本页输入为已验证仿真样本</small></div><span aria-hidden="true">→</span><div><b>边 · 分析</b><p>窗口对齐 → C2 时序规则</p><small>C3 仅影子推断，水接触独立安全路径</small></div><span aria-hidden="true">→</span><div><b>云 · 独立接入</b><p>业务事件 / 同步 / 回执</p><small>本页不连接云端，不代表联系人已收到</small></div></div></section>
    <div id="scenarios" className="scenario-heading"><p className="eyebrow">EXPLORE FOUR SCENARIOS</p><h2>选择一个场景，核对每一步依据</h2><div className="scenario-buttons" role="group" aria-label="演示场景">{scenarios.map((s,i)=><button key={s.id} aria-pressed={selected===s.id} onClick={()=>setSelected(s.id)}><small>0{i+1}</small>{s.title}</button>)}</div></div>
    <Replay key={selected} scenario={scenario}/>
    <div id="comparison"><div className="scenario-heading"><p className="eyebrow">BASELINES & SHADOW MODEL</p><h2>同一口径，看见收益，也保留反例</h2><p>以下为完整 R07 参考评估，与上方四个精选回放分别标注。评估集仅 17 个 trial；不能据此宣称真实环境准确率或 C3 优于 C2。</p><p className="muted">小屏可在指标表内左右滑动，查看全部指标。</p></div><Evaluation value={evaluation} onDownload={download}/></div>
    <section id="evidence"><p className="eyebrow">TRACEABLE EVIDENCE</p><h2>证据、状态与已知限制</h2><ul className="evidence-links"><li><a href={sourceUrl(sourcePath)}>R07 完整仿真报告 ↗</a><span>34 trials / 136 windows · 固定提交 {sourceCommit}</span></li><li><a href={sourceUrl('spikes/SP-04/evidence/r07/scenarios_v1.json')}>冻结场景与人工操作标签 ↗</a><span>回放使用 eval 样本；不混入真实硬件结果</span></li><li><a href={sourceUrl('spikes/SP-04/evidence/r07/model_card.md')}>C3 模型卡与适用范围 ↗</a><span>影子推断，不进入业务事件控制</span></li><li><a href={sourceUrl('docs/integration/C22_PROTOCOL_EVIDENCE.md')}>独立云接入协议核对记录 ↗</a><span>该记录明确未使用 IoTDA 连接或凭据；不是在线云验收</span></li></ul><p>本页不连接 Python、MQTT 或 IoTDA，不要求账号或密钥；所有确认仅存在于页面内存。未验证实时设备、实际网络时延、联系人通知及生产可靠性。训练/评估属于相同场景族的不同随机种子，存在不可区分反例。</p><button onClick={()=>download({sourceCommit,sourcePath,trial:scenario.trial,definition:scenario.definition})}>导出当前场景证据</button></section>
    <footer>水知安 AquaGuard Edge · 公开交互演示 · 仿真 / 回放 / ML 影子 / 云协议证据分别展示</footer>
  </main>
}
createRoot(document.getElementById('root')).render(<App/> )
