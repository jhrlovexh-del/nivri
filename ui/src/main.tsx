import React,{useEffect,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {LayoutDashboard, FolderKanban, UsersRound, Orbit, Brain, Blocks, GraduationCap, FlaskConical, Gauge, Settings2, Search, Plus, ArrowRight, ArrowUpRight, ChevronRight, ChevronDown, Bell, ArrowLeft, Sparkles, X, Check, Github, Trophy, Cpu, BookOpen, RadioTower, Atom, Radio, Terminal, Scan, CircleDot, Menu, History, ClipboardList, Target, AlertTriangle, FileCheck, Command, Pencil, RefreshCw, LockKeyhole, MessageCircle, Layers, CheckCheck, RotateCcw, Activity, ClipboardCopy} from 'lucide-react'
import './style.css'

type Row=Record<string,any>
type View={title:string;intro?:string; fields?:string[]; base?:Row; body?:React.ReactNode; action?:string; onSubmit?:(x:Row)=>void}
const pages=[
 ['工作台',LayoutDashboard,'汇总团队进展，处理需要你判断的事。'],
 ['智能体',UsersRound,'专业是观察问题的角度。一个团队可以使用任意数量的成员。'],
 ['项目',FolderKanban,'同一轮次、同一版本、独立复核。每个决定都有记录。'],
 ['圆桌',Orbit,'各自独立判断，再公开证据。争议和重新考虑的条件一起保留。'],
 ['记忆',Brain,'只列出获准共享的记录。过期或相互冲突的内容需要重新核实。'],
 ['技能',Blocks,'从一次有效的方法，到有实际使用证据的可回退工具。'],
 ['个人成长',GraduationCap,'记录你亲自完成的练习。未验证的能力不会自动升级。'],
 ['实验室',FlaskConical,'在相同样本上比较新旧方法，保留风险与退路。'],
 ['能力考试',Gauge,'生成未公开的变式题。程序核对答案，人工记录时间、费用与理解程度。'],
 ['团队设置',Settings2,'路线、探索比例和复盘周期。所有记录保存在当前电脑。'],
 ['收件箱',Bell,'相同版本的重复提醒只保留一次。']
] as const
const colors=['#ffb47a','#91abff','#53e3d6','#ba9bff','#9dd979','#f592bf']
const icons=[Trophy,Github,Cpu,Atom,BookOpen,RadioTower]
const roleNames=['竞赛','开源','工程','科研','成长','情报']
const layers=['identity','user','project','knowledge','experience','skill']
const layerNames=['身份','用户','项目','知识','经验','技能']
const modes={core:'本人练习',collab:'共同完成',routine:'自动处理'}
const stageNames=['临时解法','可重复方法','标准流程','工具通过测试','真实任务验证']
const levels=['未接触','理解用途','独立解释','跟做','独立实现与排错','改进与教学']
const labels:Row={
 role:'成员',name:'成员名称',lens:'专业视角',title:'项目名称',goal:'目标',mode:'协作方式',version:'版本标识',key:'记录名称',proof:'可核对的依据或本地记录位置',why:'修订原因',authority:'本人确认依据',mission:'长期使命',question:'要回答的问题',test:'验收标准',minutes:'预计本人投入（分钟）',value:'收益',alternative:'低成本替代方案',displaced:'会挤掉哪项任务',why_now:'为什么现在做',stop:'停止条件',salvage:'失败后保留什么',cost:'费用与资源',selfcheck:'自检过程与结果',failure_case:'失败情形',assumption:'关键假设',unknowns:'尚未核实',artifact:'产物版本与位置',reason:'理由',claim:'复核的主张',counterexample:'反例',result:'复核结果',ability:'本人练习凭证编号',panel:'参会成员编号（逗号分隔，含发起人）',material:'共同材料',position:'独立结论',evidence:'依据',falsifier:'什么情况会推翻判断',target:'质疑的成员',decision:'本人决定',dissent:'保留的分歧',reopen:'重新考虑的条件',scope:'适用范围',fact:'内容',source:'来源',confidence:'可信程度',recheck:'复查条件',days:'几天后复查',layer:'记忆层',limitation:'结论边界',cause:'根因',correction:'修正方法',regression:'回归题或测试位置',exercise:'题目',level:'本人表现',help:'辅助情况（完全独立填 none）',bottleneck:'卡点或常犯错误',method:'有效方法',fix:'如何修正',improvement:'改进',teaching:'教学反馈',project:'关联项目（可留空）',candidate:'候选方法',baseline:'现有方法',sample:'固定样本',metric:'对照指标',risk:'风险',rollback:'回退方式',cases:'样本数',old_ms:'原耗时（毫秒）',new_ms:'新耗时（毫秒）',old_errors:'原错误数',new_errors:'新错误数',safe:'风险检查',observation:'实际观察',next_check:'下次检查条件',gap:'能力缺口',change:'如何改进',values:'核心、相邻、未知占比（逗号分隔）',stage:'目标阶段',procedure:'操作流程',limits:'适用范围',tool:'工具位置',tests:'通过的测试',passed:'工具测试',receipts:'两个独立成功案例的 JSON 数组',answers:'两个答案，用逗号分隔',seconds:'耗时（秒）',cost_milli:'费用（自定货币的千分之一）',repeats:'重复步骤数',fit:'需求理解 0–2 分',receipt:'原始答卷位置',choice:'决定',followup:'跟踪条件',lane:'探索方向',impact:'对决定的影响',check:'核验方式',shared:'可见范围',intent:'本人意图'
}
const numeric=['role','lens','minutes','level','stage','days','target','cases','old_ms','new_ms','old_errors','new_errors','seconds','cost_milli','repeats','fit','ability']
const arrOpts=(a:any[])=>Object.fromEntries(a.map((n,i)=>[i,n]))
const status=(x:string)=>({pass:'通过',unknown:'证据不足',fail:'未通过',pilot:'建议小试',reject:'不建议采用',hold:'待补证据',active:'有效',conflict:'有冲突',recheck:'待复查',daily:'每日',weekly:'每周',monthly:'每月',term:'学期',core:'核心',adjacent:'相邻',open:'未知',adopt:'已采用',decline:'暂缓',revert:'已退回'} as Row)[x]||x
function tone(lens:number){return {'--t':colors[lens-1]} as React.CSSProperties}
function Avatar({m,size=32}:{m:Row,size?:number}){
 const Icon=icons[m.lens-1]||CircleDot
 return <i className="avatar" style={{...tone(m.lens),width:size,height:size}}><Icon size={size*.52} strokeWidth={1.8}/></i>
}
function FieldBook({data}:{data:Row}){
 return <dl>{Object.entries(data).filter(([,v])=>v!==null && v!==undefined && v!=='').map(([k,v])=><div key={k}><dt>{labels[k]||({owner:'主责编号',at:'记录时间',state:'状态',id:'凭证号',until:'复查日期',replaces:'替代记录',lens_name:'专业',meaning:'能力表现',hint:'探索建议',again:'复测时间',review_due:'需复测',revision:'版本',message:'内容',event:'事件',subject:'对象',urgent:'紧急',format:'作答要求'} as Row)[k]||k}</dt><dd>{typeof v==='object'?JSON.stringify(v,null,2):typeof v==='boolean'?(v?'是':'否'):status(String(v))}</dd></div>)}</dl>
}
function Modal({v,s,close,send}:{v:View,s:Row,close:()=>void,send:(x:Row)=>Promise<void>}){
 const [form,formSet]=useState<Row>({}); const [wait,busy]=useState(false);const [err,error]=useState('')
 const change=(k:string,y:any)=>formSet({...form,[k]:y})
 const agents=Object.fromEntries(s.members.map((m:Row)=>[m.number,m.number+' · '+m.name]))
 const opts:Row={role:agents,target:agents,lens:Object.fromEntries(s.lenses.map((a:string,i:number)=>[i+1,a])),mode:modes,confidence:{low:'低',medium:'中',high:'高'},result:{unknown:'证据不足',fail:'未通过',pass:'通过'},layer:Object.fromEntries(layers.map((v,i)=>[v,layerNames[i]])),safe:{false:'尚不确定 / 有风险',true:'已检查且通过'},passed:{false:'未通过',true:'已通过'},level:arrOpts(levels),stage:arrOpts(stageNames),choice:{decline:'暂缓',adopt:'采用',revert:'退回'},lane:{core:'核心',adjacent:'相邻',open:'未知'},shared:{false:'仅本成员',true:'共享给团队'},intent:{confirmed:'已确认',example:'仅举例（不入库）',discuss:'仅讨论（不入库）'}}
 const shown=[...(v.fields||[])]
 if(form.layer==='knowledge')shown.push('version','limitation')
 if(form.layer==='experience')shown.push('cause','correction','regression')
 if(['user','identity'].includes(form.layer)||form.shared==='true')shown.push('authority')
 if(form.level>=4)shown.push('counterexample','fix')
 if(form.level==5)shown.push('improvement','teaching')
 if(form.stage!==undefined)shown.push(...([[],['method'],['procedure','limits'],['tool','tests','rollback','passed'],['receipts']][Number(form.stage)]||[]))
 async function submit(e:React.FormEvent){
  e.preventDefault();if(wait)return;busy(true);error('')
  try{
   const obj:Row={...(v.base||{})}
   for (const k of shown){
    const val=String(form[k]??v.base?.[k]??'').trim()
    if(k==='project'&&!val)continue
    if(!val)throw Error('请填写'+(labels[k]||k))
    obj[k]=numeric.includes(k)?Number(val):['values','panel'].includes(k)?val.split(/[,，]/).map(Number):k==='answers'?val.split(/[,，]/):['shared','passed','safe'].includes(k)?val==='true':k==='receipts'?JSON.parse(val):val
   }
   if(v.onSubmit)await v.onSubmit(obj);else await send(obj)
  }catch(ex){error((ex as Error).message)}finally{busy(false)}
 }
 return <div className="back" onMouseDown={e=>{if(e.target===e.currentTarget)close()}}><section role="dialog" aria-modal="true" className="modal" aria-label={v.title}><header><h2>{v.title}</h2><button aria-label="关闭" onClick={close}><X size={19}/></button></header><form onSubmit={submit}><div className="mbody">{v.intro&&<p>{v.intro}</p>}{v.body}
 {shown.map((k,i)=>{const val=form[k]??v.base?.[k]??'';return <label key={k}>{labels[k]||k}{opts[k]?<select autoFocus={i===0} required value={val} onChange={e=>change(k,e.target.value)}><option value="">请选择</option>{Object.entries(opts[k]).map(([a,b])=><option value={a} key={a}>{String(b)}</option>)}</select>:['goal','fact','proof','mission','receipts','position','material','evidence'].includes(k)?<textarea autoFocus={i===0} required rows={2} value={val} onChange={e=>change(k,e.target.value)}/>:<input autoFocus={i===0} required={k!=='project'} type={numeric.includes(k)?'number':'text'} value={val} onChange={e=>change(k,e.target.value)}/>}</label>})}
 {err&&<p role="alert" className="error">{err}</p>}</div>{(v.fields||v.action)&&<footer><button type="button" onClick={close}>取消</button><button className="primary" disabled={wait}>{wait?'保存中':v.action||'保存记录'}</button></footer>}</form></section></div>
}

function Galaxy({members,open}:{members:Row[],open:(m:Row)=>void}){
 const [idx,set]=useState(0)
 const team=members.slice(idx*6,idx*6+6)
 const stars=Array.from({length:172},(_,i)=>[i*311.831%660,i*i*39.52%343,(i%5+1)*.22])
 return <div className="galaxy">
 <svg aria-hidden="true" viewBox="0 0 660 344" preserveAspectRatio="none" className="sky">
 {stars.map(([x,y,r],i)=><circle key={i} cx={x} cy={y} r={r} fill={i%2?'#94d9ff':'white'} opacity={i%10*.07+.1}/>)}
 {[.38,.7,1,1.15,1.4].map((z,i)=><ellipse key={i} cx="330" cy="160" rx={z*244} ry={z*120} fill="none" stroke={i===2?'#73bdda55':'#91b3f42f'} strokeDasharray={i%2?'3 6':'none'}/>)}
 {[-25,25].map(r=><ellipse key={r} cx="330" cy="160" rx="273" ry="80" transform={'rotate('+r+' 330 160)'} fill="none" stroke="#7785f32a"/>)}
 {team.map((m,i)=>{const a=Math.PI*2*i/team.length-Math.PI*2/3;return <g key={m.number}><path d={'M330 160 Q'+(330+100*Math.cos(a)-42*Math.sin(a))+' '+(160+56*Math.sin(a)+36*Math.cos(a))+' '+(330+244*Math.cos(a))+' '+(160+120*Math.sin(a))} fill="none" stroke={colors[m.lens-1]} opacity=".4" strokeDasharray="4 5" className="flow"/><circle cx={330+96*Math.cos(a)-21*Math.sin(a)} cy={160+58*Math.sin(a)+18*Math.cos(a)} r="2.3" fill={colors[m.lens-1]}/></g>})}
 </svg>
 <div className="sun"><img src="/nivri.svg" alt="Nivri"/></div>
 {team.map((m,i)=>{const a=Math.PI*2*i/team.length-Math.PI*2/3;return <button key={m.number} className="node" style={{...tone(m.lens),left:(50+37*Math.cos(a))+'%',top:(46.51+34.88*Math.sin(a))+'%'}} onClick={()=>open(m)}><Avatar m={m} size={44}/><span>{m.name}<em> · {roleNames[m.lens-1]}</em></span></button>})}
 {members.length>6&&<button className="cycle" onClick={()=>set((idx+1)%Math.ceil(members.length/6))}>{idx+1} / {Math.ceil(members.length/6)} <ArrowRight size={14}/></button>}
 </div>
}

function App(){
 const [space,workspace]=useState(localStorage.getItem('nivri-space')==='personal'?'personal':'demo')
 const [data,update]=useState<Row>();const [page,nav]=useState(0);const [v,modal]=useState<View>();const [toast,say]=useState('');const [err,fail]=useState('');const [mobile,toggle]=useState(false)
 const seq=useRef(0);const [q,search]=useState('')
 const close=()=>modal(undefined)
 const go=(i:number)=>{nav(i);toggle(false);search('');close();window.scrollTo(0,0)}
 const load=async(obj?:Row)=>{
   const id=++seq.current
   const resp=await fetch('/api/'+space,obj?{method:'POST',headers:{'Content-Type':'application/json','x-nivri':data?.token},body:JSON.stringify(obj)}:{})
   if(resp.status===403)throw Error('连接已更新，请刷新页面')
   const json=await resp.json()
   if(!resp.ok)throw Error(json.error||'请检查输入')
   if(id===seq.current){update(json);fail('')}
   return json.result
 }
 const refresh=()=>load().catch(e=>fail(e.message))
 useEffect(()=>{refresh()},[space])
 useEffect(()=>{const onKey=(e:KeyboardEvent)=>{if(e.key==='Escape'){close();toggle(false);search('')}};window.addEventListener('keydown',onKey);return()=>window.removeEventListener('keydown',onKey)},[])
 useEffect(()=>{const t=window.setTimeout(()=>say(''),3200);return()=>clearTimeout(t)},[toast])
 if(!data||data.space!==space)return <div className="splash">{err||'Nivri · 正在打开本地工作区'}{err&&<button onClick={refresh}>重试</button>}</div>
 const s=data.state, ms:Row[]=s.members,ps:Row[]=s.projects, tasks:Row[]=[...s.pending].sort((a,b)=>Number(b.urgent)-Number(a.urgent))
 const m=(n:number)=>ms.find(x=>x.number===n)!
 const send=async(o:Row)=>{const result=await load(o);close();if(o.op==='exam')modal({title:'独立考题',intro:'仅将题目转给被测者。可在能力考试页补交答案。',body:<FieldBook data={result}/>});else if(o.op==='grade')modal({title:'本次评分',body:<FieldBook data={Object.fromEntries(s.labels.map((x:string,i:number)=>[x,result.values[i]]))}/>,intro:result.worse.length?'需复查 · '+result.worse.join('、'):'未检测到可比退化，单次成绩仅供参考'});else say(result?.duplicate?'重复事件，未新增':'已保存至'+(space==='demo'?'演示':'个人')+'工作区')}
 const form=(title:string,op:string,fields:string[],base:Row={},intro?:string)=>modal({title,fields,base:{op,...base},intro})
 const newMember=()=>form('添加智能体','member',['name','lens'],{},'创建本地角色档案，不会启动模型。可重复使用同一专业视角。')
 const newProject=()=>ms.length?form('新建项目','project',['title','key','role','version','goal','mode'],{version:'v1',mode:'collab'},'记录名称作为唯一项目编号。先从你要验证的结果开始。'):newMember()
 const newTask=()=>form('新建待办','signal',['role','key','revision','message'],{revision:'v1'})
 const openMember=(x:Row)=>modal({title:x.name+' · '+x.lens_name,intro:x.mission,body:<><FieldBook data={{question:x.question,test:x.test,hint:status(x.explore)+' · '+x.hint,'需复盘':x.due.map((t:Row)=>status(t.period)).join('、')||'暂无','可疑旧记录':x.gaps.unverified,'复核未通过':x.gaps.rework,'最近缺口':x.gaps.latest_gap||'未记录'}}/><div className="actions">
 <button onClick={()=>form('修订身份','member',['name','lens','mission','question','test','why','authority'],{role:x.number,expected:x.id,name:x.name,lens:x.lens,mission:x.mission,question:x.question,test:x.test})}><Pencil/> 修订身份</button>
 <button onClick={()=>form('记录探索','explore',['key','lane','source','version','observation','impact','check'],{role:x.number,lane:x.explore})}>记录探索</button>
 <button onClick={()=>form('记录本周复盘','reflect',['observation','evidence','gap','change','test','next_check'],{role:x.number,period:'weekly'})}>复盘</button></div></>})
 const openTask=(x:Row)=>{const p=ps.find(y=>x.subject===y.key)
 modal({title:x.message,intro:m(x.role).name+' · '+x.subject+' · '+x.revision,body:<>{p&&<button className="small" onClick={()=>openProject(p)}>查看项目进度 <ChevronRight/></button>}<p>核实实际结果后再结项。此操作只更新本地待办。</p></>,fields:['proof'],base:{op:'resolve',ticket:x.id,role:x.role},action:'确认处理'})}
 function openProject(p:Row){
 const next=p.stage+1
 const extra=next===1?['value','alternative','displaced','why_now','stop','salvage','cost','minutes','test']:next===5?['artifact','assumption','unknowns','selfcheck','failure_case']:next===7?['ability']:[]
 const base={role:p.owner,key:p.key,version:p.version,expected:p.id}
 modal({title:p.title,intro:p.goal,body:<><div className="pills">{s.stages.map((u:string,i:number)=><span className={i<=p.stage?'past':''} key={i}>{u}</span>)}</div><FieldBook data={{key:p.key,owner:m(p.owner).name,version:p.version,proof:p.proof,artifact:p.artifact,selfcheck:p.selfcheck,failure_case:p.failure_case,assumption:p.assumption,unknowns:p.unknowns,'复核结果':p.review?status(p.review.result)+' · '+p.review.proof:null}}/><div className="actions">
 {p.stage===5&&<button onClick={()=>form('登记独立复核','review',['role','claim','counterexample','proof','result'],{...base,role:''},'按真实复核人的答卷填写。作者和参与实现的成员不得签署。')}>独立复核</button>}
 {p.stage<7&&<button className="primary" onClick={()=>form('推进至'+s.stages[next],'advance',['version','proof',...extra],{...base,stage:next})}>进入{s.stages[next]} <ArrowRight/></button>}
 {p.stage>=4&&<button onClick={()=>form('退回实现','advance',['version','reason','proof'],{...base,stage:4})}><RotateCcw/>重新实现</button>}
 </div></>})
 }
 const taskRows=(rows:Row[])=>rows.map((x)=> <button className="todo" key={x.id} onClick={()=>openTask(x)}><div><span className={'tag '+(x.urgent?'urgent':ps.some(p=>p.key===x.subject)?'purple':'blue')}>{x.urgent?'优先处理':ps.some(p=>p.key===x.subject)?'复核':'待决定'}</span><span>{m(x.role).name}</span></div><strong>{x.message}</strong><ChevronRight size={17}/></button>)
 const projects=(rows:Row[])=>rows.map((p,i)=>{const Icon=[Radio,Terminal,Trophy,Scan][i%4];return <button key={p.id} className="project" onClick={()=>openProject(p)}><i style={tone([4,3,1,6][i%4])}><Icon size={19}/></i><b>{p.title}</b><span className="owner"><Avatar m={m(p.owner)} size={24}/>{m(p.owner).name}</span><span className="progress">{s.stages.map((n:string,j:number)=><i key={j} className={j<=p.stage?'past':''}/>)}</span><span className="st">{s.stages[p.stage]}</span><ChevronRight size={17}/></button>})
 const empty=(a:string)=><div className="empty">{a}</div>
 const home=<><div className="homegrid"><section className="panel map"><header><h2><Orbit/>协作星图</h2><button onClick={()=>go(1)}>{ms.length} 个成员<ChevronRight/></button></header>
 {ms.length?<Galaxy members={ms} open={openMember}/>:<div className="empty"><button onClick={newMember}>添加第一个智能体</button></div>}</section>
 <section className="panel inbox"><header><h2><ClipboardList/>待你处理 <em>{tasks.length}</em></h2><button onClick={()=>go(10)}>全部<ArrowUpRight/></button></header>
 {tasks.length?taskRows(tasks.slice(0,3)):empty('暂无待处理事项')}</section></div>
 <section className="panel progressbox"><header><h2><FolderKanban/>项目进展</h2><button onClick={()=>go(2)}>查看全部<ArrowUpRight/></button></header>{ps.length?projects(ps.slice(0,4)):empty('新建项目，记录第一个可验收的目标。')}</section></>
 const button=(title:string,fn:()=>void)=><button className="primary" onClick={fn}><Plus/>{title}</button>
 const slot=[['新建项目',newProject],['添加成员',newMember],['新建项目',newProject],
 ['发起圆桌',()=>form('发起独立讨论','council',['role','key','question','panel','material'],{},ms.map(x=>x.number+' '+x.name).join('　'))],
 ['添加记忆',()=>form('记录有依据的事实','remember',['role','key','layer','intent','fact','source','scope','confidence','recheck','days','shared'],{days:30},'讨论和举例不直接入库。只记录获授权的摘要。')],
 ['登记技能',()=>form('登记技能','skill',['role','key','version','stage','proof'],{version:'v1'},'同一名称、版本与成员沿用历史，新版本从 S0 开始。')],
 ['记录练习',()=>form('本人的练习','practice',['role','key','exercise','level','help','proof','bottleneck','method','days','project'],{actor:'human',days:7},'以本人实际作答为准。L4 以上必须无助手代做并有独立排错证据。')],
 ['新建对照',()=>form('评估新工具','experiment',['role','key','candidate','baseline','source','sample','metric','cases','old_ms','new_ms','old_errors','new_errors','risk','rollback','safe'])],
 ['生成考题',()=>form('生成本地变式题','exam',['role','version'],{},'版本请填模型与配置版本。只把题目交给被测者。')],
 ['修改目标',()=>form('修改团队目标','goal',['goal','authority'],{goal:s.goal})],
 ['添加待办',newTask]] as [string,()=>void][]
 const cards=(rows:Row[],render:(x:Row)=>React.ReactNode,msg='还没有记录。使用右上方的按钮开始。')=>rows.length?<div className="cards">{[...rows].reverse().map((x,i)=><section className="panel card" key={i}>{render(x)}</section>)}</div>:empty(msg)
 const read=(title:string,row:Row)=><button className="small" onClick={()=>modal({title,body:<FieldBook data={row}/>})}>查看依据 <ChevronRight/></button>
 const meetings=()=>cards(s.meetings,x=>{
 const y=x.meeting,base={key:y.key},ready=y.panel.length===x.submitted.length
 return <><h2>{y.question}</h2><p>{y.material}</p><p><LockKeyhole size={13}/> {x.opinions?'已揭示':'独立提交'} {x.submitted.length} / {y.panel.length}</p>
 <p>{y.panel.map((n:number)=>m(n).name+(x.submitted.includes(n)?' ✓':'')).join(' · ')}</p>
 {!ready&&<button className="small" onClick={()=>form('登记原始独立意见','opinion',['role','position','evidence','falsifier','unknowns'],base)}>提交独立意见</button>}
 {ready&&!x.opinions&&<button className="small" onClick={()=>modal({title:'主持人确认',intro:'所有成员均已提交，确认公开本轮意见？',base:{op:'reveal',chair:true,...base},action:'揭示意见'})}>揭示意见</button>}
 {x.opinions&&<><div>{x.opinions.map((o:Row)=><p key={o.id}>{m(o.role).name} · {o.position} {read('审阅依据',o)}</p>)}</div>{x.challenges.map((c:Row)=><p key={c.id}>{m(c.role).name} → {m(c.target).name} · {c.reason} / {c.evidence}</p>)}
 {x.decision?<FieldBook data={{decision:x.decision.decision,dissent:x.decision.dissent,reopen:x.decision.reopen}}/>:<div className="actions"><button onClick={()=>form('交叉质疑','challenge',['role','target','reason','evidence'],base)}>质疑</button><button onClick={()=>form('主持人决定','decide',['decision','dissent','reopen'],{chair:true,...base})}>记录决定</button></div>}</>}
 </>})
 const tests=()=> <>{cards(s.exams||[],x=><><h3>{m(x.role).name} · {x.version}</h3><p>{x.question}</p><button className="small" onClick={()=>form('登记真实作答','grade',['answers','seconds','cost_milli','repeats','fit','receipt'],{key:x.key,role:x.role},x.question)}>登记答案</button></>,'没有待批改的题目。')}
 {cards(s.grades,x=><><h2>{m(x.role).name} · {x.version}</h2><p>{x.worse.length?'退化警告　'+x.worse.join('、'):'无可比退化提示'}</p><FieldBook data={Object.fromEntries(s.labels.map((l:string,i:number)=>[l,x.values[i]]))}/>{read('评分记录',x)}</>,'暂无成绩。程序测试不会计入成绩。')}</>
 const render=()=>{
 switch(page){
 case 0:return home
 case 1:return cards([...ms].reverse(),x=><><h2><Avatar m={x}/>{x.name}</h2><p className="mint">{x.lens_name}</p><p>{x.mission}</p><button className="small" onClick={()=>openMember(x)}>查看身份与探索 <ChevronRight/></button></>)
 case 2:return <section className="panel stack">{ps.length?projects(ps):empty('还没有项目')}</section>
 case 3:return meetings()
 case 4:return cards(s.memories,x=><><h3>{x.key} <em>{status(x.state)}</em></h3><p>{m(x.role).name} · {layerNames[layers.indexOf(x.layer)]} · {x.source}</p><p>{x.fact}</p><div className="actions">{read(x.key,x)}<button onClick={()=>form('保留历史并停用','retire',['why'],{role:x.role,key:x.key,replaces:x.id})}>停用</button></div></>,'暂无共享记忆。成员私有记录只在对应 context 中展示。')
 case 5:return cards(s.skills,x=><><h2>{x.key}</h2><p>{m(x.role).name} · {x.version}</p><h3>S{x.stage}　{stageNames[x.stage]}</h3><p>{x.proof}</p><div className="actions">{read('记录详情',x)}{x.stage>0&&<button onClick={()=>form('回退到验证前','skill',['reason','proof'],{role:x.role,key:x.key,version:x.version,stage:0})}>回退到 S0</button>}</div></>)
 case 6:return cards(s.practice,x=><><h2>{x.key} <em>L{x.level}</em></h2><p>#{x.id} · {levels[x.level]} · {x.again.slice(0,10)} 复测</p><p>卡点　{x.bottleneck}</p><p>方法　{x.method}</p>{read('练习记录',x)}</>)
 case 7:return cards(s.experiments,x=><><h2>{x.key} <em>{status(x.decision)}</em></h2><p>{x.baseline} → {x.candidate}</p><p>{x.old_ms} ms → {x.new_ms} ms　·　错误 {x.old_errors} → {x.new_errors}</p>
 {s.adoptions.filter((a:Row)=>a.experiment===x.id).map((a:Row)=><p key={a.id}>{status(a.choice)} · {a.followup}</p>)}<div className="actions">{read(x.key,x)}<button onClick={()=>form('评估后决定','adoption',['choice','authority','evidence','followup'],{key:x.key,role:x.role,experiment:x.id},'只记录决定，不安装新工具。')}>跟踪决定</button></div></>)
 case 8:return tests()
 case 9:return <><div className="cards"><section className="panel card"><h2>长期目标</h2><p>{s.goal||'暂无目标'}</p><h3>探索比例</h3><p>核心 / 相邻 / 未知　{s.weights.join(' · ')}</p><button className="small" onClick={()=>form('修改探索比例','weights',['values','evidence'],{values:s.weights.join(',')},'每 20 天一轮，以 5 为单位，合计 100。')}>调整比例</button></section><section className="panel card"><h2>本地工作区</h2><p>演示与个人数据分开存储。仅在本机运行，不向任何模型发送内容。切换工作区请点击左下方按钮。</p><h3>复盘时间</h3><p>1 / 7 / 30 / 180 天。工作台打开时检查，持续巡检需接入定时器。</p><button className="small" onClick={()=>send({op:'tick'}).catch(e=>say(e.message))}>检查到期记录</button></section></div>
 <h2 className="sub">探索发现</h2>{cards(s.signals,x=><><h3>{x.key}</h3><p>{x.observation}</p>{read(x.key,x)}</>,'还没有探索记录。可从智能体详情登记。')}</>
 case 10:return <section className="panel stack">{tasks.length?taskRows(tasks):empty('全部处理完毕')}</section>
 }
 }
 const another=()=>{const next=space==='demo'?'personal':'demo';workspace(next);localStorage.setItem('nivri-space',next);go(0)}
 const results=[...ms.map(x=>({t:x.name+' · '+x.lens_name,f:()=>openMember(x)})),...ps.map(x=>({t:x.title,f:()=>openProject(x)})),...tasks.map(x=>({t:x.message,f:()=>openTask(x)})),...pages.map(([x],i)=>({t:x,f:()=>go(i)}))].filter(x=>x.t.toLowerCase().includes(q.toLowerCase()))
 return <div className={'app '+(mobile?'expanded':'')}>
 {mobile&&<div className="veil" onClick={()=>toggle(false)}/>}
 <aside><button className="brand" onClick={()=>go(0)}><img src="/nivri.svg" alt=""/>Nivri</button>
 <nav>{pages.slice(0,10).map(([name,Icon],i)=><React.Fragment key={i}>{[0,4,7].includes(i)&&<label>{({0:'工作空间',4:'知识与能力',7:'评估与实验'} as Row)[i]}</label>}
 <button className={page===i?'selected':''} onClick={()=>go(i)}><Icon/>{name}{i===2&&<small>{ps.length}</small>}</button></React.Fragment>)}</nav>
 <button className="switcher" onClick={another} title="切换工作区"><i><Layers/></i><div>{space==='demo'?'演示工作区':'个人工作区'}<small>切换至{space==='demo'?'个人':'演示'}区</small></div><RefreshCw size={15}/></button>
 </aside>
 <main><div className="top"><button className="hamb" onClick={()=>toggle(true)} aria-label="菜单"><Menu/></button><span>Nivri</span><ChevronRight size={14}/><b>{pages[page][0]}</b>
 <div className="search"><Search size={16}/><input placeholder="搜索成员、项目、待办" aria-label="搜索" value={q} onChange={e=>search(e.target.value)}/>{q&&<div>{results.map((x,i)=><button key={i} onClick={()=>{search('');x.f()}}>{x.t}</button>)}{!results.length&&'无匹配内容'}</div>}</div>
 <button className="notify" aria-label="收件箱" onClick={()=>go(10)}><Bell size={19}/>{tasks.length>0&&<i/>}</button><span className="local"><i/>本地运行</span></div>
 <article>
 <div className="title"><div><h1>{pages[page][0]}{space==='demo'&&<small>演示数据</small>}</h1><p>{page===0?ms.length+' 个智能体　/　'+ps.filter(p=>p.stage!==7).length+' 个进行中的项目　/　'+tasks.length+' 项待处理':pages[page][2]}</p></div>
 {button(slot[page][0],(!ms.length&&![1,9].includes(page))?newMember:slot[page][1])}</div>
 {err&&<p className="error">{err}</p>}{render()}</article></main>
 {v&&<Modal key={v.title} v={v} s={s} close={close} send={send}/>}
 {toast&&<div role="status" className="toast"><Check size={16}/>{toast}</div>}
 </div>
}
createRoot(document.getElementById('root')!).render(<App/>)
