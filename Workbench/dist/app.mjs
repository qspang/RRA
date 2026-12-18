import {reportPages, navigation} from '../modules/registry.mjs';
import {knowledgePanel,loadKnowledgePanel} from './knowledge-ui.mjs';
import {createDatabaseSync,projectRecords} from '../shared/projects/database-sync.mjs';
import {createAgentSample,shouldShowAgentSample,runAgentSample,makeDemoTask,hasDraftNote} from './agent-sample-state.mjs';
import {readLettersDocument} from '../../ConsultationLetters/dist/letter-input-document.mjs';
import {projectKey,rememberProject,initialProjectCatalog,projectLabel,newProjectInput,editProjectFields} from '../shared/projects/project-catalog.mjs';
import {emptyWorkspace,initialWorkspace,currentProjectInput} from '../shared/projects/workspace-state.mjs';
import {openReportModelSettings} from './report-model-settings.mjs';
import {openModelSettings} from './model-settings.mjs';
import {attachDialogBackdropClose} from './dialog-interactions.mjs';
import {renderLetters,handleLetters,preserveLettersMenu,searchLetterAgreements} from '../modules/letters/page.mjs';
import {letterContext} from '../../ConsultationLetters/dist/letter-table.mjs';
import {replaceEngineeringLetters} from '../shared/projects/engineering-import.mjs';
import RUNTIME_CONFIG from './config.mjs';
import {currentAccount,workspaceStorage,changeAccountPassword,logOut,openUserAdministration,openTokenUsage} from './session-ui.mjs';
import {AGENTS,SAMPLE,clone,validateContext,calculate,rankRoutes,confirmTask} from '../../ConsultationLetters/dist/engine.mjs';
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths={tower:'M12 2 5 22m7-20 7 20M8 8h8M6 13h12M4 18h16M8 8l8 5m-8 0 8 5M4 22h16M5 8h14M3 13h18',grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',route:'M5 18V8a3 3 0 0 1 6 0v8a3 3 0 0 0 6 0V6M3 18h4M15 6h4M20 3v6',shield:'M12 2 20 5v7c0 5-8 10-8 10S4 17 4 12V5zM8 12l3 3 5-6',file:'M5 2h9l5 5v15H5zM14 2v6h5M8 12h8M8 16h8',mail:'M3 5h18v14H3zM3 6l9 7 9-7',book:'M3 4h6l3 2 3-2h6v16h-6l-3 2-3-2H3zM12 6v16',plug:'M9 3v5m6-5v5M6 8h12v4a6 6 0 0 1-12 0zM12 18v4',upload:'M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6',download:'M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5',play:'m8 5 11 7-11 7z',arrow:'M5 12h14m-5-5 5 5-5 5',chevron:'m9 5 7 7-7 7',down:'m6 9 6 6 6-6',check:'m5 12 4 4 10-10',clock:'M12 8v5l3 2M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',info:'M12 11v6M12 7v.1M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',pin:'M12 22s8-9 8-14a8 8 0 0 0-16 0c0 5 8 14 8 14M15 8a3 3 0 1 1-6 0 3 3 0 0 1 6 0',layers:'m12 2 10 5-10 5L2 7zM2 12l10 5 10-5M2 17l10 5 10-5',settings:'M4 6h16M4 12h16M4 18h16M8 3v6M16 9v6M10 15v6',cost:'M4 4h16v16H4zM8 8h8M8 12h2M14 12h2M8 16h2M14 16h2',spark:'m12 2 3 7 7 3-7 3-3 7-3-7-7-3 7-3z',warning:'m12 3 10 18H2zM12 9v5M12 17v.1',menu:'M3 6h18M3 12h18M3 18h18',close:'m6 6 12 12M6 18 18 6',folder:'M3 5h7l2 3h9v13H3z',refresh:'M20 6v5h-5M4 18v-5h5M20 11a8 8 0 0 0-14-5M4 13a8 8 0 0 0 14 5',external:'M14 3h7v7M21 3 10 14M10 3H3v18h18v-7',database:'M20 5c0 2-16 2-16 0s16-2 16 0v14c0 2-16 2-16 0V5M4 12c0 2 16 2 16 0'};
const icon=(n,cls='')=>`<svg class="icon ${cls}" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[n]||paths.file}"/></svg>`;
const localStorage=workspaceStorage(window.localStorage),sessionStorage=workspaceStorage(window.sessionStorage);
const authRequired=RUNTIME_CONFIG.authRequired===true;
const canManageSettings=!currentAccount||currentAccount.role==='admin';
let stored;try{stored=JSON.parse(localStorage.getItem('tx-studio-v3')||'null')}catch{}
let context=initialWorkspace(stored,localStorage),tasks=stored?.tasks||[],config=authRequired?RUNTIME_CONFIG:stored?.config||RUNTIME_CONFIG,projectImported=!!context.project.id;
const drafts=new Map();
let projects=initialProjectCatalog(stored,context);
// The catalog is shared by this account. Each open tab keeps its own selection.
const tabKey=authRequired?sessionStorage.getItem('active-project'):null;
let activeEntry=stored;
if(tabKey!==null){
 activeEntry=projects.find(entry=>entry.key===tabKey);
 context=activeEntry?initialWorkspace({...activeEntry,projectImported:true},localStorage):emptyWorkspace();
 projectImported=!!context.project.id;
}
const pageNames={overview:'项目总览',...navigation,rules:'知识与规则',api:'服务与接口'};
function currentPage(){const name=location.hash.slice(1);return Object.hasOwn(pageNames,name)?name:(authRequired?'overview':'comparison')}
let page=currentPage(),routeId=context.routes[0]?.id||'',selected=context.routes.map(r=>r.id),weights=stored?.weights||{economy:50,ecology:30,construction:20},issueId=context.issues[0]?.id,issueTab='all',chapter=1,letterIndex=0,busy=false,zoom=1;
if(context.routes.some(r=>r.id===activeEntry?.routeId)){routeId=activeEntry.routeId;selected=activeEntry.selected?.filter(id=>context.routes.some(r=>r.id===id))||selected;}
const agentSample=createAgentSample();
function usesAgentSample(type=page){return config.mode==='demo' && shouldShowAgentSample(context,type)}
function agentView(type=page){return usesAgentSample(type)?agentSample:{context,routeId,selected,weights,issueId,tasks}}
function findTask(id){return tasks.find(t=>t.id===id)||agentSample.tasks.find(t=>t.id===id)}
function rememberActiveProject(){
 if(!authRequired)return;
 const key=projectKey(context);
 sessionStorage.setItem('active-project',key);
 sessionStorage.setItem('active-project-generation',databaseSync?.generation(key)||'');
}
function persist(){try{projects=rememberProject(projects,context,routeId,selected);localStorage.setItem('tx-studio-v3',JSON.stringify({context,tasks:tasks.slice(0,80),config,weights,projectImported,projects,routeId,selected}));rememberActiveProject();queueWorkspace();return true}catch{toast('浏览器存储空间不足，当前结果请及时导出');return false}}
function toast(t){$('#toast').textContent=t;$('#toast').classList.add('show');clearTimeout(window.toastTimer);window.toastTimer=setTimeout(()=>$('#toast').classList.remove('show'),4200)}
function latest(type=page){const {context,routeId,selected,weights,tasks}=agentView(type);return tasks.find(t=>t.schemaVersion!=='rra-v1'&&t.agentType===type&&t.projectId===context.project.id&&t.projectVersion===context.project.version&&(type==='comparison'?JSON.stringify([...t.routeIds].sort())===JSON.stringify([...selected].sort())&&JSON.stringify(t.result?.weights)===JSON.stringify(weights):t.routeIds.includes(routeId)))}
function statusTag(t){return t?.status==='cancelled'?'<span class="tag gray">已取消</span>':t?.status==='simulation_completed'?'<span class="tag">模拟流程已完成</span>':t?.status==='confirmed'?'<span class="tag">已确认</span>':t?.status==='running'?'<span class="tag blue">生成中</span>':t?.status==='failed'?'<span class="tag amber">生成失败</span>':t?'<span class="tag amber">待确认</span>':'<span class="tag gray">尚未生成</span>'}
function metric(title,value,unit,foot,ic){return `<div class="metric"><span class="accent"></span><div class="metric-title">${title}${icon(ic)}</div><div class="metric-val">${value}<small>${unit}</small></div><div class="metric-foot">${foot}</div></div>`}
function projectIsRunning(project){return tasks.some(t=>t.projectId===project.id&&t.projectVersion===project.version&&t.status==='running')}
function projectBar(generationActions=''){
 if(usesAgentSample()){const p=agentSample.context.project;return `<section class="panel agent-sample-context"><div><span class="project-manager-label">样例工程</span><strong>${esc(p.name)}</strong><span class="tag">${esc(p.voltage)}</span></div></section>`;}
 const p=context.project;
 const projectActions=(generationActions?`<div class="actions letter-generation-actions">${generationActions}</div>`:'');
 return `<section class="panel project-manager" aria-label="当前工程"><div class="project-manager-info"><span class="project-manager-label">当前工程</span><div class="project-manager-name">${p.id?`<button class="project-name-button" data-action="project" title="查看工程信息">${icon('folder')}<strong>${esc(p.name)}</strong></button>`:'<strong class="muted">尚未选择工程</strong>'}</div></div>${projectActions?`<div class="project-manager-tools">${projectActions}</div>`:''}</section>`;
}
function pageHead(title,sub,buttons=''){return `<div class="pagehead"><div><h1>${title}</h1><div class="subtitle">${sub}</div></div><div class="actions">${buttons}</div></div>`}
function runButton(type){
 const label={comparison:'运行方案比选',compliance:'开始合规分析',description:'生成路径章节'}[type];
 return `<button class="primary" data-action="rra-start" data-type="${type}">${icon('spark')}${label}</button>`;
}
function mapPanel(overview=false){
 const {context,selected}=agentView();
 const aOn=selected.includes(context.routes[0]?.id),bOn=selected.includes(context.routes[1]?.id),cOn=selected.includes(context.routes[2]?.id);
 return `<section class="panel"><div class="panel-head"><div class="panel-title">${icon('layers')}路径空间视图 <span class="panel-sub">/ GIS 数据示意</span></div><span class="tag gray">${esc(context.project.version)}</span></div><div class="map"><svg class="terrain" style="transform:scale(${zoom})" viewBox="0 0 900 405" preserveAspectRatio="xMidYMid slice" role="img" aria-label="演示路径空间关系，非真实 GIS 地图"><defs><pattern id="grid" width="56" height="56" patternUnits="userSpaceOnUse"><path d="M56 0H0V56" fill="none" stroke="#b9c8ad" stroke-width=".5" opacity=".28"/></pattern><pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(35)"><path d="M0 0V8" stroke="#bc9f6f" stroke-width="1" opacity=".4"/></pattern><filter id="blur"><feGaussianBlur stdDeviation="18"/></filter></defs><rect width="900" height="405" fill="#ecf0e4"/><g fill="#c6d7b5" opacity=".75" filter="url(#blur)"><path d="M-40 150 80 10 220 50 280 135 170 190z"/><path d="m310-10 170 35 110 80-30 90-160-40-70-90z"/><path d="m570 270 110-60 160 20 110 120-20 90H570z"/><path d="m0 280 100-20 140 90-30 70H0z"/></g><g fill="none" stroke="#ccd7bf" stroke-width=".8" opacity=".8"><path d="M-30 127Q48 43 133 52T270 94 390 70 540 110 715 70 950 130"/><path d="M-20 138Q48 54 133 63T270 105 390 81 540 121 715 81 950 141"/><path d="M-10 149Q48 65 133 74T270 116 390 92 540 132 715 92 950 152"/><path d="M0 160Q48 76 133 85T270 127 390 103 540 143 715 103 950 163"/><path d="M-40 300Q100 260 200 300T370 340 530 300 710 365 940 320"/><path d="M-40 311Q100 271 200 311T370 351 530 311 710 376 940 331"/><path d="M-40 322Q100 282 200 322T370 362 530 322 710 387 940 342"/><path d="M-40 333Q100 293 200 333T370 373 530 333 710 398 940 353"/></g><rect width="900" height="405" fill="url(#grid)"/><path d="M510-30Q575 70 539 128T590 242 563 300 640 440" fill="none" stroke="#b6d9df" stroke-width="18"/><path d="M510-30Q575 70 539 128T590 242 563 300 640 440" fill="none" stroke="#d7e9e9" stroke-width="10"/><path d="M-20 345Q130 230 250 250T480 210 670 149 920 190" fill="none" stroke="#fffdfa" stroke-width="8"/><path d="M-20 345Q130 230 250 250T480 210 670 149 920 190" fill="none" stroke="#d7cbb1" stroke-width="2.2"/><path d="M270-30 300 100 340 220 410 430" fill="none" stroke="#fffdf8" stroke-width="5"/><path d="M270-30 300 100 340 220 410 430" fill="none" stroke="#d9d1bc" stroke-width="1"/><path d="m665 237 116-38 76 56-18 92-133-13-42-59z" fill="#e8debb" opacity=".55"/><path d="m665 237 116-38 76 56-18 92-133-13-42-59z" fill="url(#hatch)" stroke="#c0a275" stroke-width="1" stroke-dasharray="4 4"/><path d="m310 48 90-23 87 59-28 57-120-9-40-51z" fill="#acc49c" opacity=".3" stroke="#8fad7b" stroke-dasharray="4 4"/><g fill="#d6cfbc" stroke="#eeeade" stroke-width="1"><rect x="192" y="194" width="12" height="9"/><rect x="208" y="200" width="19" height="10"/><rect x="221" y="181" width="11" height="10"/><rect x="239" y="196" width="13" height="15"/><rect x="345" y="260" width="16" height="11"/><rect x="365" y="266" width="11" height="10"/><rect x="359" y="247" width="14" height="10"/><rect x="731" y="133" width="14" height="11"/><rect x="752" y="143" width="21" height="11"/><rect x="763" y="123" width="12" height="9"/></g><g fill="#889780" font-size="11" font-family="sans-serif"><text x="174" y="178">清溪镇</text><text x="364" y="70">青山林地</text><text x="333" y="294">石岭村</text><text x="541" y="335" transform="rotate(28 541 335)" fill="#84abb0">北江支流</text><text x="734" y="116">云峰镇</text><text x="688" y="292" fill="#ad976f">生态约束范围</text><text x="410" y="191" fill="#b1a58d" font-size="9" transform="rotate(-12 410 191)">X204 县道</text><text x="389" y="384">南山林场</text></g><g stroke-linecap="round" fill="none"><path d="M105 263 194 168 310 146 428 116 531 153 650 107 788 123" stroke="#fff" stroke-width="7" opacity="${aOn?.9:.1}"/><path d="M105 263 194 168 310 146 428 116 531 153 650 107 788 123" stroke="#25855d" stroke-width="3.5" opacity="${aOn?1:.15}"/><path d="M105 263 222 242 345 218 459 227 569 200 679 179 788 123" stroke="#689bbf" stroke-width="3" stroke-dasharray="9 5" opacity="${bOn?1:.15}"/><path d="M105 263 216 303 346 333 461 297 575 273 685 271 788 123" stroke="#c2a075" stroke-width="3" stroke-dasharray="9 5" opacity="${cOn?1:.15}"/></g><g fill="#fff" stroke="#34865b" stroke-width="2"><circle cx="194" cy="168" r="4"/><circle cx="310" cy="146" r="4"/><circle cx="428" cy="116" r="4"/><circle cx="531" cy="153" r="4"/><circle cx="650" cy="107" r="4"/><circle cx="105" cy="263" r="8"/><circle cx="788" cy="123" r="8"/></g><g font-size="10" font-family="sans-serif"><rect x="57" y="282" width="99" height="25" rx="4" fill="#ffffffed"/><text x="70" y="299" fill="#54705b">粤东变电站</text><rect x="735" y="78" width="105" height="25" rx="4" fill="#ffffffed"/><text x="748" y="95" fill="#54705b">云峰变电站</text><rect x="378" y="89" width="56" height="22" rx="4" fill="#ffffffed"/><text x="388" y="104" fill="#2d845c">方案 A</text><rect x="391" y="239" width="56" height="22" rx="4" fill="#ffffffed"/><text x="401" y="254" fill="#6593b6">方案 B</text><rect x="394" y="316" width="56" height="22" rx="4" fill="#ffffffed"/><text x="404" y="331" fill="#ba9b70">方案 C</text></g><g data-action="map-issue" role="button" tabindex="0" aria-label="查看道路跨越关注事项" style="cursor:pointer"><circle cx="531" cy="153" r="20" fill="#d9ac6033"/><circle cx="531" cy="153" r="11" fill="#fff5d9" stroke="#cba156" stroke-width="1.4"/><text x="528.5" y="157" fill="#b68e46" font-size="12">!</text><rect x="548" y="139" width="117" height="28" rx="4" fill="#fff" stroke="#eadfc9"/><text x="558" y="157" fill="#a68a58" font-size="10">跨越资料不完整</text></g></svg><div class="map-top"><span class="dot"></span>工程路径叠加 <span style="color:#a9b7aa">|</span> ${context.project.isDemo?'演示底图':'导入工程 · 示意底图'}</div><div class="maptools"><button data-action="zoom-in" aria-label="放大地图">+</button><button data-action="zoom-out" aria-label="缩小地图">−</button><button data-action="zoom-reset" aria-label="重置地图">${icon('pin')}</button></div><div class="map-legend"><span><i class="legend-line"></i>方案 A</span><span><i class="legend-line b"></i>方案 B</span><span><i class="legend-line c"></i>方案 C</span><span>▧ 生态约束</span></div><div class="north">N<svg viewBox="0 0 12 22"><path d="m6 1 5 18-5-4-5 4z" fill="#637e62"/><path d="m6 1 0 14 5 4z" fill="#afc0a6"/></svg></div></div><div class="map-bottom"><span class="route-info">${icon('info')}示意底图用于流程展示，不作为空间判定依据</span><button class="textbtn" data-action="nav" data-page="rules">查看数据来源 ${icon('arrow')}</button></div></section>`;
}
function flowPanel(type='comparison'){
 const t=latest(type),defaultSteps={comparison:[['读取统一工程快照','路径参数、地物与约束图层'],['调用路径描述智能体','先生成各路径的基础描述'],['执行确定性指标计算','经济、生态与施工指标'],['生成综合比选建议','说明优劣与推荐依据'],['方案确认与成果归档','设计人员审阅关键结论']],compliance:[['读取路径空间对象','地物与跨越对象'],['匹配规则与证据','条款可滚动维护'],['生成合规性论述','保留资料不足状态'],['审阅确认','审阅意见关联结果']],description:[['读取统一工程对象','路径与空间语义'],['生成基础文字描述','确定性数值直接引用'],['编辑与校核章节','保留来源与版本'],['确认','确认后导出成果']],letters:[['读取协议清单','单位、事项与区段'],['匹配征询模板','按协议类型选择'],['生成函件草稿','正文、要点与附件清单'],['人工定稿','核对单位、落款与附件']]};
 const steps=t?t.steps.map(s=>[s.name,s.detail]):defaultSteps[type];
 return `<section class="panel"><div class="execution-head"><div class="panel-title">智能体协作流程 ${t?statusTag(t):'<span class="tag gray">待执行</span>'}</div><p>${type==='comparison'?'先描述，后计算，再分析。每一步都有迹可循。':'从工程对象到文字成果，保留过程与确认记录。'}</p></div><div class="flow">${steps.map((s,i)=>`<div class="flowitem ${t?(i===steps.length-1&&t.status!=='confirmed'?'wait':'done'):i===steps.length-1?'wait':''}"><div class="flowicon">${t&&i<steps.length-1?icon('check'):String(i+1).padStart(2,'0')}</div><div class="flowtext"><b>${esc(s[0])}${type==='comparison'&&i===1?'<span class="tag purple">依赖调用</span>':''}</b><p>${esc(s[1])}</p></div></div>`).join('')}</div>${t?.status==='running'?`<div class="notice">${esc(t.progress||'正在生成…')}</div>`:''}${t?.status==='failed'?`<div class="notice">${esc(t.error||'生成失败，请重新执行')}</div>`:''}${t?.modelConfig?`<div class="shared-model-record">模型 ${esc(t.modelConfig.model)} · 配置版本 v${t.modelConfig.revision}</div>`:''}<div class="run-footer">${icon('shield')}<span>数值由代码计算，文字按工程数据生成。${usesAgentSample(type)?'当前展示本机样例结果。':config.mode==='demo'?'当前为模板演示，尚未连接大模型服务。':'实际结果由已配置的后端服务返回。'}</span></div>${t&&t.status==='awaiting_confirmation'?`<button class="small primary review-btn" data-action="confirm" data-id="${esc(t.id)}">${icon('check')}提交确认</button>`:''}${t?.status==='confirmed'?`<div class="confirm-record">✓ ${esc(t.confirmations.at(-1)?.reviewer)} 已确认<br><small>${esc(t.confirmations.at(-1)?.note)}</small></div>`:''}</section>`;
}

function comparison(){return reportPages.comparison.renderSample({agentView,rankRoutes,latest,pageHead,icon,runButton,projectBar,metric,mapPanel,flowPanel,esc});}
function compliance(){return reportPages.compliance.renderSample({agentView,latest,issueTab,pageHead,runButton,projectBar,metric,mapPanel,esc,icon});}
function description(){return reportPages.description.renderSample({agentView,latest,chapter,pageHead,runButton,projectBar,icon,esc,statusTag,drafts,flowPanel});}
function letters(){return renderLetters({context,routeId,tasks,config,modal,toast,render,download,importLetters:importLettersInput,clearProject:clearCurrentProject,updateProject:updateProjectInput,queueWorkspace,saveWorkspace,projectBar:projectBar(),renderProjectBar:projectBar,saveTask:t=>{tasks=tasks.filter(x=>x.id!==t.id);tasks.unshift(t);persist()}})}
function unselectProject(){
 context=emptyWorkspace();projectImported=false;routeId='';selected=[];issueId=undefined;letterIndex=0;drafts.clear();
}
async function clearCurrentProject(){
 const key=projectKey(context);
 await databaseSync?.reset(key);
 projects=projects.filter(entry=>entry.key!==key);
 unselectProject();
 persist();
}
async function requireProjectDatabase(){
 if(!authRequired)return;
 await workspaceReady;
 if(!databaseSync?.enabled)throw new Error('工程目录暂时无法读取，请刷新工作台后重试。');
}
async function importLettersInput(input,{selectedIds,createOnly=false}={}){
 await requireProjectDatabase();
 if(createOnly)assertNewProject(input);
 const next=letterContext(input);validateContext(next);
 if(createOnly&&databaseSync?.enabled){
  // A reused project key must not pick up earlier drafts, including tasks created in another session.
  const remote=await request('/api/v1/tasks?'+new URLSearchParams({projectId:input.project.id,version:input.project.version}));
  tasks=[...tasks.filter(t=>t.projectId!==input.project.id||t.projectVersion!==input.project.version),...remote.tasks];
 }
 if(!persist())throw new Error('当前工程保存失败，请释放浏览器存储空间后重试');
 const storageKey='tx-letters-v2-'+input.project.id+'-'+input.project.version+'-'+input.route.id;
 localStorage.setItem(storageKey,JSON.stringify({input,selected:selectedIds??input.agreements.filter(a=>a.status!=='已完成').slice(0,30).map(a=>a.id),historyTaskIds:tasks.filter(t=>t.schemaVersion==='letters-v2'&&t.projectId===input.project.id&&t.projectVersion===input.project.version&&t.routeIds.includes(input.route.id)).map(t=>t.id),importToken:crypto.randomUUID()}));
 localStorage.setItem('tx-engineering-import-backup-'+crypto.randomUUID(),JSON.stringify({context,routeId,at:new Date().toISOString()}));
 context=next;projectImported=true;routeId=input.route.id;selected=[routeId];issueId=undefined;persist();await saveWorkspace();rememberActiveProject();render();
}
function switchProject(key){
 if(!persist())return false;
 const entry=projects.find(item=>item.key===key);if(!entry)return false;
 context=clone(entry.context);routeId=entry.routeId;selected=[...entry.selected];projectImported=true;issueId=context.issues.find(i=>i.routeIds.includes(routeId))?.id;letterIndex=0;chapter=1;
 persist();render();toast('已切换工程：'+context.project.name);return true;
}
function assertNewProject(input){
 const key=projectKey(input);
 if(projects.some(entry=>entry.key===key))throw new Error('该工程已存在，可在工程管理列表中编辑');
}
function updateProjectInput(input){
 Object.assign(context.project,input.project);
 const route=context.routes.find(r=>r.id===input.route.id);if(route){route.summary=input.route.summary;route.version=input.route.version;}
 persist();
}
function readProjectCatalog(records){
 const visible=records.filter(r=>!r.hidden&&!r.deleted);
 projects=visible.map(r=>r.entry);
 for(const {entry,workingCopies} of visible){
  const {project,routes}=entry.context;
  for(const route of routes){
   const key='tx-letters-v2-'+project.id+'-'+project.version+'-'+route.id;
   const state=workingCopies?.[route.id];
   if(state)localStorage.setItem(key,JSON.stringify({...state,importToken:crypto.randomUUID()}));
   else localStorage.removeItem(key);
  }
 }
}
async function openProjectList(){
 if(!authRequired){projectListModal();return;}
 modal('工程管理','<p role="status" data-project-loading>正在读取工程目录…</p>');
 const marker=$('[data-project-loading]');
 const open=()=>marker.isConnected&&$('#dialog').open;
 try{
  await requireProjectDatabase();
  await databaseSync.flush();
  if(!open())return;
  const key=projectKey(context),generation=databaseSync.generation(key);
  const records=await databaseSync.load([],open);
  if(!open()||!records)return;
  readProjectCatalog(records);
  const active=projects.find(p=>p.key===key);
  if(active&&generation===databaseSync.generation(key)){
   context=clone(active.context);selected=[...active.selected];routeId=active.routeId;
  }else if(context.project.id)unselectProject();
  rememberActiveProject();render();projectListModal();
 }catch(error){if(open())marker.textContent=error.message;}
}
function projectListModal(){
 const entries=rememberProject(projects,context,routeId,selected),active=projectKey(context);
 const rows=entries.map(entry=>{
  const p=entry.context.project,label=esc(projectLabel(entry,entries)),key=esc(entry.key);
  const current=entry.key===active,running=projectIsRunning(p);
  return `<li class="project-list-row${current?' is-current':''}">
   <button type="button" class="project-list-select" data-action="select-project" data-key="${key}" ${current?'aria-current="true"':''}>
    <strong>${esc(p.name)}</strong><small>${esc(p.id)} · ${esc(p.version)}${current?' · 当前工程':''}${running?' · 任务运行中':''}</small>
   </button>
   <div class="project-list-actions">
    <button type="button" class="small" data-action="edit-listed-project" data-key="${key}" aria-label="编辑 ${label}" ${running?'disabled':''}>编辑</button>
    <button type="button" class="small project-delete-button" data-action="delete-listed-project" data-key="${key}" aria-label="删除 ${label}" ${running?'disabled':''}>删除</button>
   </div>
  </li>`;
 }).join('');
 const routes=context.routes.length>1?`<label class="project-route-field"><span>当前路径</span><select id="route-select" aria-label="当前路径">${context.routes.map(r=>`<option value="${esc(r.id)}" ${r.id===routeId?'selected':''}>${esc(r.name)}</option>`).join('')}</select></label>`:'';
 const recovery=sessionStorage.getItem('tx-project-conflicts')?'<button type="button" data-action="download-conflicts">下载未合并的工程修改</button>':'';
 const clearSelection=context.project.id?'<button type="button" data-action="unselect-project">取消选择</button>':'';
 modal('工程管理',`<div class="project-list-toolbar"><h3>工程列表</h3><div class="actions">${recovery}${clearSelection}<button type="button" class="primary" data-action="new-project">${icon('file')}新建工程</button></div></div>
  ${rows?`<ul class="project-list" aria-label="工程列表">${rows}</ul>`:'<p class="project-list-empty">暂无工程</p>'}${routes}`, '',true);
}
function deleteProjectModal(key){
 const entry=projects.find(item=>item.key===key);
 if(!entry||projectIsRunning(entry.context.project))return;
 const {name,id,version}=entry.context.project;
 modal('删除工程',`<p>确认从数据库删除以下工程及其工作资料？已有线路案例和成稿将转为未归档，可在报告页重新归入工程。</p><div class="project-delete-target"><strong>${esc(name)}</strong><small>${esc(id)} · ${esc(version)}</small></div><div id="modal-error" class="error-msg" role="alert"></div>`,
  '<button data-action="manage-projects">取消</button><button id="delete-project-submit" class="project-delete-button">确认删除</button>');
 const submit=$('#delete-project-submit'),error=$('#modal-error');
 submit.onclick=async()=>{try{
  if(projectIsRunning(entry.context.project))throw new Error('该工程仍有任务运行，请结束后再删除');
  submit.disabled=true;
  if(config.mode!=='demo'){
   if(!databaseSync?.enabled)throw new Error('工程数据库尚未加载，请刷新后重试');
   await databaseSync.remove(key);
  }
  projects=projects.filter(item=>item.key!==key);
  for(const route of entry.context.routes)localStorage.removeItem('tx-letters-v2-'+id+'-'+version+'-'+route.id);
  if(key===projectKey(context))unselectProject();
  persist();
  render();if($('#dialog').open&&$('#dialog').contains(submit))projectListModal();
  toast('工程已删除');
 }catch(e){error.textContent=e.message;submit.disabled=false}};
}
function projectForm(input,{editing=false}={}){
 const p=input.project,r=input.route;
 const field=(key,label,value='',type='text',readonly=false)=>{
  const attrs=`name="${key}" ${readonly?'readonly':''}`;
  return `<label class="field"><span>${label}</span>${type==='textarea'
   ?`<textarea class="formfield" ${attrs}>${esc(value)}</textarea>`
   :`<input type="${type}" ${attrs} value="${esc(value)}">`}</label>`;
 };
 return `<form id="project-form">
  <div class="field-row">${field('name','工程名称 *',p.name)}${field('id','工程编号 *',p.id,'text',editing)}</div>
  <div class="field-row">${field('version','工程版本 *',p.version,'text',editing)}${field('routeId','路径编号 *',r.id,'text',editing)}</div>
  <div class="field-row">${field('voltage','电压等级',p.voltage)}${field('stage','设计阶段',p.stage)}</div>
  ${field('overview','工程概况',p.overview,'textarea')}${field('routeSummary','当前路径描述',r.summary,'textarea')}
  <div class="field-row">${field('issuer','发函单位',p.issuer)}${field('issueDate','发函日期',p.issueDate,'date')}${field('documentNumber','发文字号',p.documentNumber)}</div>
  <div class="field-row">${field('contactName','联系人',p.contactName)}${field('contactPhone','联系电话',p.contactPhone)}</div>
  ${field('replyAddress','复函地址',p.replyAddress)}
  <div id="modal-error" class="error-msg" role="alert"></div>
 </form>`;
}
function handleProjectForm(save){
 const form=$('#project-form'),submit=$('#project-form-submit'),error=$('#modal-error');
 form.onsubmit=async event=>{event.preventDefault();if(submit.disabled)return;
  submit.disabled=true;error.textContent='';
  try{await save(Object.fromEntries(new FormData(form)),form)}
  catch(e){error.textContent=e.message;submit.disabled=false}
 };
}
function newProjectModal(returnToList=false){
 const input={project:{id:'PRJ-'+crypto.randomUUID().slice(0,8),version:'v1.0'},route:{id:'P01'}};
 modal('新建工程',`<div class="project-create-imports"><button data-action="new-project-json">${icon('upload')}导入 JSON</button><button data-action="new-project-excel">${icon('upload')}导入 Excel</button></div>${projectForm(input)}`,
  `<button data-action="${returnToList?'manage-projects':'close'}">取消</button><button type="submit" form="project-form" id="project-form-submit" class="primary">确认新建</button>`,true);
 handleProjectForm(async fields=>{
  const input=newProjectInput(fields);
  readLettersDocument(input);
  await importLettersInput(input,{selectedIds:[],createOnly:true});
  $('#dialog').close();go('letters');toast('工程已新建');
 });
}
function editListedProject(key){
 const entry=projects.find(item=>item.key===key);
 if(!entry||projectIsRunning(entry.context.project))return;
 const input=currentProjectInput(entry.context,entry.routeId,localStorage);
 modal('编辑工程',projectForm(input,{editing:true}),
  '<button data-action="manage-projects">取消</button><button type="submit" form="project-form" id="project-form-submit" class="primary">保存工程</button>',true);
 handleProjectForm(async (fields,form)=>{
  const current=projects.find(item=>item.key===key);
  if(!current)throw new Error('工程已移除，请返回列表');
  if(projectIsRunning(current.context.project))throw new Error('该工程仍有任务运行，请结束后再编辑');
  const {workingCopies}=projectRecords([current],localStorage)[0];
  workingCopies[current.routeId]??={input:currentProjectInput(current.context,current.routeId,localStorage),selected:null};
  const updated=editProjectFields(current,workingCopies,fields);
  const changes=Object.entries(updated.workingCopies).map(([route,copy])=>{
   const p=current.context.project,storageKey='tx-letters-v2-'+p.id+'-'+p.version+'-'+route;
   return {storageKey,previous:localStorage.getItem(storageKey),copy};
  });
  const prior={projects,context};
  try{
   for(const {storageKey,copy} of changes)localStorage.setItem(storageKey,JSON.stringify({...copy,importToken:crypto.randomUUID()}));
   projects=projects.map(item=>item.key===key?updated.entry:item);
   if(projectKey(context)===key)context=updated.entry.context;
   if(!persist())throw new Error('工程未保存，请释放浏览器存储空间后重试');
  }catch(e){
   ({projects,context}=prior);
   for(const {storageKey,previous} of changes){
    if(previous===null)localStorage.removeItem(storageKey);else localStorage.setItem(storageKey,previous);
   }
   throw e;
  }
  await saveWorkspace();
  render();if($('#dialog').open&&$('#dialog').contains(form))projectListModal();
  toast('工程已保存');
 });
}
function engineeringImportModal({newProject=false}={}){
 modal('导入工程 JSON',`<p>支持完整函件输入（letters-v2）及平台工程 JSON，文件最大 2MB。</p><label class="engineering-file-field"><span>选择工程 JSON 文件</span><input type="file" id="context-file" accept=".json,application/json" aria-label="选择工程 JSON 文件"></label><div id="modal-error" class="error-msg" role="alert"></div>`,`<button data-action="close">关闭</button>`);
 $('#context-file').onchange=e=>importFile(e.target.files[0],{newProject});
}

function lettersOnlyOverview(){return pageHead('项目总览','已导入工程信息与协议清单。',`<button data-action="import">导入工程数据</button><button class="primary" data-action="nav" data-page="letters">进入协议征询函</button>`)+projectBar()+`<section class="panel"><div class="panel-head"><b>工程与协议清单</b></div><div class="bodypad"><p>当前接入 ${context.agreements.length} 项协议。可进入征询函页面编辑表格、确认清单并起草函件。</p><p class="muted">其他智能体所需的路径指标与空间资料尚未接入。</p></div></section>`+taskHistory()}
function coordinatesLink(){
 const {id,version}=context.project;
 const query=new URLSearchParams();
 if(id){
  query.set('projectId',id);query.set('projectVersion',version);
  const generation=databaseSync?.generation(projectKey(context));
  if(generation)query.set('projectGeneration',generation);
 }
 return '/coordinates'+(id?'?'+esc(query.toString()):'');
}
function unifiedOverview(){
 const cards=Object.keys(navigation).map(type=>`<button type="button" class="panel workspace-agent" data-action="nav" data-page="${type}">
  <span class="workspace-agent-icon">${icon(AGENTS[type].icon)}</span><span class="workspace-agent-label"><strong>${esc(pageNames[type])}</strong><small>${esc(AGENTS[type].description)}</small></span>${icon('chevron')}
 </button>`).join('');
 return pageHead('项目总览','在同一工程下管理路径报告和协议征询函。',
  `<button class="primary" data-action="import">${icon('upload')}导入工程数据</button>`)+projectBar()+
  `<nav class="workspace-agents" aria-label="四个设计智能体">${cards}</nav>`+
  (context.project.id?'<section class="panel workspace-cases"><div class="panel-head"><h2 class="panel-title">本工程的线路案例</h2><div class="actions"><button type="button" class="small" data-list>刷新案例</button><a class="small" href="'+coordinatesLink()+'">按起终点规划</a><button type="button" class="small" data-case-import>导入多方案</button></div></div><div data-project-cases aria-live="polite"></div></section>':'')+
  (context.project.id?taskHistory():'');
}
function pageContent(){
 if(config.mode!=='demo'&&page==='overview')return unifiedOverview();
 if(config.mode!=='demo'&&Object.hasOwn(reportPages,page))return pageHead(pageNames[page],'在当前工程下导入线路文件，或选择已有案例继续审阅。')+projectBar();
 if(usesAgentSample())return ({comparison,compliance,description}[page])();
 if(!context.project.id&&!['letters','rules','api'].includes(page))return pageHead(pageNames[page],'请在顶部工程管理中选择、新建或导入工程。')+projectBar()+`<section class="panel"><div class="bodypad"><p>尚未导入工程，导入后开始使用。</p></div></section>`;
 if(context.contextType==='letters'&&page==='overview')return lettersOnlyOverview();
 return ({overview,comparison,compliance,description,letters,rules,api:apiPage}[page])();
}

function overview(){const pending=tasks.filter(t=>t.status==='awaiting_confirmation'&&t.projectId===context.project.id&&t.projectVersion===context.project.version);return pageHead('项目总览','一个工程上下文，四个智能体协同，连接路径研究与设计成果。',`<button class="primary" data-action="import">${icon('upload')}导入工程数据</button><button class="primary" data-action="nav" data-page="comparison">进入方案比选 ${icon('arrow')}</button>`)+projectBar()+`<div class="metrics">${metric('路径方案',String(context.routes.length).padStart(2,'0'),'条','所有智能体共享工程快照','route')}${metric('可用智能体','04','个','比选 · 合规 · 描述 · 征询','spark')}${metric('待确认',String(pending.length).padStart(2,'0'),'项','确认记录随成果保存','clock')}${metric('征询单位',String(context.agreements.length).padStart(2,'0'),'家','来源于协议清单','mail')}</div><div class="agentcards">${Object.entries(AGENTS).map(([k,a])=>`<button class="panel agentcard" data-action="nav" data-page="${k}">${icon(a.icon)}<strong>${a.name}</strong><p>${a.description}</p><small>打开工作区 ${icon('arrow')}</small></button>`).join('')}</div><div class="grid overview-grid"><div>${mapPanel(true)}</div><section class="panel"><div class="panel-head"><div class="panel-title">工程数据与协作</div><span class="tag">${config.mode==='demo'?'演示运行':'服务模式'}</span></div><div class="quick">${icon('database')}<div><b>统一工程对象</b><p>${context.routes.length} 条路径 · ${context.issues.length} 项地物审查事项<br>工程参数与来源版本统一管理</p></div></div><div class="quick">${icon('plug')}<div><b>三个接口，统一调用</b><p>上下文接入 → 智能体任务 → 结果与确认<br>四个智能体共享调用协议</p></div></div><div class="quick">${icon('shield')}<div><b>关键结论审阅</b><p>单列资料缺项，保留草稿修改记录<br>确认动作保留人员、时间与意见</p></div></div><div class="bodypad"><button class="small" data-action="nav" data-page="api">查看接口接入 ${icon('arrow')}</button></div></section></div><div class="heading-line">最近分析任务 <span>当前工程 · ${esc(context.project.version)}</span></div>${taskHistory()}`}
function taskHistory(){
 const archived = new Set();
 for(const route of context.routes){
  const key='tx-letters-v2-'+context.project.id+'-'+context.project.version+'-'+route.id;
  const copy=JSON.parse(localStorage.getItem(key)||'null');
  for(const id of copy?.historyTaskIds||[])archived.add(id);
 }
 const ts=tasks.filter(t=>t.projectId===context.project.id&&t.projectVersion===context.project.version&&!archived.has(t.id)).slice(0,8);
 return `<section class="panel"><div class="table-wrap"><table class="task-history"><thead><tr><th>智能体 / 任务</th><th>路径</th><th>创建时间</th><th>状态</th><th>操作</th></tr></thead><tbody>${ts.map(t=>`<tr><td><strong>${esc(t.schemaVersion==='rra-v1'?'RRA 双路径报告':AGENTS[t.agentType]?.name||t.agentType)}</strong><small>${esc(t.id)}</small></td><td>${t.routeIds.map(esc).join('、')}</td><td>${new Date(t.createdAt).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})}</td><td>${statusTag(t)}</td><td>${t.schemaVersion==='letters-v2'?'<button class="textbtn" data-action="export-letter-ledger" data-id="'+esc(t.id)+'">下载本任务台账</button>':t.schemaVersion==='rra-v1'?'<button class="textbtn" data-action="rra-open" data-id="'+esc(t.id)+'">查看报告</button>':'<button class="textbtn" data-action="export" data-id="'+esc(t.id)+'">导出结果</button>'}</td></tr>`).join('')||'<tr><td colspan="5"><div class="empty-inline">尚无分析任务。选择一个智能体开始本轮工作。</div></td></tr>'}</tbody></table></div></section>`}
function rules(){return legacyRules().replace('<div class="grid datagrid">',knowledgePanel()+'<div class="grid datagrid">')}
function legacyRules(){return pageHead('工程数据与规则管理','统一维护工程对象、规则与协议模板，支持持续接入新规范。',`<button data-action="download-context">${icon('download')}下载数据模板</button><button class="primary" data-action="import">${icon('upload')}导入工程数据</button>`)+projectBar()+`<div class="grid datagrid"><section class="panel"><div class="panel-head"><div class="panel-title">数据治理与输入对象</div><span class="tag gray">${esc(context.project.version)}</span></div><div class="table-wrap"><table><thead><tr><th>数据对象</th><th>已接入</th><th>状态</th></tr></thead><tbody><tr><td><strong>路径与地物参数</strong></td><td>${context.routes.length} 条路径</td><td><span class="tag">结构化快照</span></td></tr><tr><td><strong>空间约束与审查事项</strong></td><td>${context.issues.length} 项</td><td><span class="tag amber">待审阅</span></td></tr><tr><td><strong>协议清单与单位</strong></td><td>${context.agreements.length} 家单位</td><td><span class="tag">可生成草稿</span></td></tr><tr><td><strong>GIS / 图纸资料</strong></td><td>工程地图与补充图层</td><td><span class="tag gray">按报告任务核验</span></td></tr></tbody></table></div><div class="bodypad"><div class="callout">路径报告读取配置的 GIS 地物、行政区、地形和风冰区数据。协议征询函使用工程资料与协议清单，收函单位可结合已维护的单位目录和空间关系确认。</div><div class="heading-line">输入来源与版本</div><dl class="kv"><dt>工程编号</dt><dd>${esc(context.project.id)}</dd><dt>数据日期</dt><dd>${esc(context.project.dataDate)}</dd><dt>当前模式</dt><dd>${context.project.isDemo?'业务演示数据':'用户导入的工程数据'}</dd><dt>存储范围</dt><dd>${config.mode==='demo'?'此浏览器本机':'已配置的接口服务；浏览器保留工作副本'}</dd></dl></div></section><section class="panel"><div class="panel-head"><div class="panel-title">规则与模板包</div><button class="textbtn" data-action="add-rule">${icon('book')}新增规则</button></div>${context.rules.map(r=>`<div class="rule-item"><div class="statusline"><strong>${esc(r.name)}</strong><span class="tag gray">${esc(r.version)}</span></div><p>${esc(r.text)}</p><small>${esc(r.id)} · ${esc(r.source)}</small></div>`).join('')}<div class="bodypad"><div class="limittext">新增条款作为待接入的规则元数据保存。自动执行规则需要后端提供相应计算处理器；不会将自由文本直接当作可执行规则。</div></div></section></div>`}
function apiPage(){
 const endpoints=[
  ['/api/planner/status','路径规划器','计算服务连接、鉴权与预处理地图状态'],
  ['/api/health','报告服务','运行状态与模型并发配置'],
  ['/api/kml-jobs/recent','路径任务','最近导入的报告任务'],
  ['/api/v1/auth/session','当前账号','已登录账号及权限'],
  ['/api/v1/projects','工程目录','工程版本与已保存的工作资料'],
  ['/api/v1/usage','模型用量','当前账号有权查看的 Token 统计'],
 ];
 const rows=endpoints.map(([path,title,description])=>`<tr><th>${title}</th><td>${description}</td><td><a href="${path}" target="_blank" rel="noopener">${path}</a></td></tr>`).join('');
 return pageHead('服务与接口','使用当前登录会话读取本机服务。','<a class="small" href="'+coordinatesLink()+'">打开坐标规划表单</a>')+
  `<section class="panel table-panel"><div class="table-wrap"><table><thead><tr><th>服务</th><th>内容</th><th>查看响应</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
}
function render(){
 const {id,name,version}=context.project;
 const project={id,name,version,generation:databaseSync?.generation(projectKey(context))};
 const previous=JSON.parse(document.body.dataset.workspaceProject||'{}');
 document.body.dataset.workspaceProject=JSON.stringify(project);
 if(id!==previous.id||version!==previous.version||project.generation!==previous.generation){
  projectSelectionRevision++;
  document.dispatchEvent(new CustomEvent('workspace-project',{detail:project}));
 }
 if(page==='letters')preserveLettersMenu(renderPage);else renderPage();

}
function renderPage(){const current=pageNames[page],section=['rules','api'].includes(page)?'工作基础':'工作空间',shownProject=agentView().context.project;$('#app').innerHTML=`<div class="layout"><aside class="sidebar"><div class="brand"><div class="brandmark">${icon('tower')}</div><div><strong>输电设计工作台</strong><small>TRANSMISSION STUDIO</small></div></div><div class="nav-label">工作空间</div><nav>${['overview',...Object.keys(navigation)].map(k=>`<button data-action="nav" data-page="${k}" class="navitem ${page===k?'active':''}">${icon(k==='overview'?'grid':AGENTS[k].icon)}${pageNames[k]}</button>`).join('')}</nav><div class="navdivider"></div><div class="nav-label">工作基础</div><nav>${['rules','api'].map(k=>`<button data-action="nav" data-page="${k}" class="navitem ${page===k?'active':''}">${icon(k==='rules'?'book':'plug')}${pageNames[k]}</button>`).join('')}</nav><div class="sidebar-bottom"><div class="sys-status"><span class="dot"></span>${config.mode==='demo'?'演示工作空间':'业务服务模式'}<small>${config.mode==='demo'?'本机保存 · 未接入实际智能体':'统一接口 · 关键结论审阅'}</small></div><div class="user"><div class="avatar">设</div><div>设计人员<small>工程编辑与设计审阅</small></div></div></div></aside><div class="workspace"><header class="topbar"><button class="ghost mobile-menu" data-action="menu" aria-label="打开导航">${icon('menu')}</button><div class="breadcrumb"><span>${section}</span>${icon('chevron')}<b>${esc(current)}</b></div><div class="top-tools"><button class="workspace-project-trigger" data-action="manage-projects" aria-haspopup="dialog" title="${esc(context.project.name||'选择工程')}"><b>工程管理</b><span>${esc(context.project.name||'选择工程')}</span></button>${currentAccount?`<span class="account-role" title="${esc(currentAccount.username)}">${esc(currentAccount.displayName)} · ${currentAccount.role==='admin'?'管理员':'普通用户'}</span>${currentAccount.role==='admin'?'<button class="small" data-action="account-admin">用户管理</button>':''}<button class="small" data-action="account-logout">退出登录</button>`:''}<div class="settings-menu"><button class="ghost" data-action="settings" aria-label="设置" title="设置" aria-haspopup="menu" aria-expanded="false" aria-controls="settings-dropdown">${icon('settings')}</button><div id="settings-dropdown" class="settings-dropdown" role="menu" aria-label="设置选项" hidden>${canManageSettings?`<button role="menuitem" data-action="model-settings">${icon('spark')}征询函模型配置</button><button role="menuitem" data-action="report-model-settings">${icon('spark')}路径报告模型配置</button>`:''}${authRequired?'':`<button role="menuitem" data-action="service">${icon('plug')}大模型服务</button>`}${currentAccount?`<button role="menuitem" data-action="account-usage">${icon('database')}Token 使用量</button><button role="menuitem" data-action="account-password">${icon('shield')}修改密码</button>`:''}</div></div></div></header><main class="main" data-view="${esc(page)}">${pageContent()}<footer class="footnote"><span>${shownProject.id?`${icon('folder')}工程 ${esc(shownProject.version)}`:''}</span><span>统一工程对象 · 数值计算与文字生成分离 <span style="margin-left:8px">TRANSMISSION STUDIO / V3.0</span></span></footer></main></div></div>`;if(page==='rules')loadKnowledgePanel({config,context,modal,toast,readonly:!canManageSettings});}
function modal(title,body,footer='',wide=false){
 const d=$('#dialog');
 d.className='modal'+(wide?' wide':'');
 d.setAttribute('aria-labelledby','workspace-dialog-title');
 d.innerHTML=`<div class="modal-head"><h2 id="workspace-dialog-title">${title}</h2><button class="ghost" data-action="close" aria-label="关闭对话框">${icon('close')}</button></div><div class="modal-body">${body}</div><div class="modal-footer">${footer||'<button data-action="close">关闭</button>'}</div>`;
 if(!d.open)d.showModal();
 const focused=document.activeElement;
 if(d.contains(focused))focused.blur();
}
function closePageDialogs(){
 for(const dialog of document.querySelectorAll('dialog[open]'))dialog.close();
}
function go(p){
 if(page!==p){
  closePageDialogs();
  const url=new URL(location.href);
  for(const key of ['doc','at','chapter'])url.searchParams.delete(key);
  url.hash=p;history.pushState(null,'',url);
 }
 page=p;render();window.scrollTo({top:0,behavior:'smooth'});
}
async function request(path,body,{timeout=30000}={}){if(config.mode==='demo')return demoRequest(path,body);const url=(config.baseUrl||location.origin).replace(/\/$/,'')+path;const res=await fetch(url,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:undefined,body:body?JSON.stringify(body):undefined,credentials:'same-origin',signal:AbortSignal.timeout(timeout)});if(res.status===401&&authRequired)location.reload();let v;try{v=await res.json()}catch{throw new Error(`服务返回非 JSON 响应（HTTP ${res.status}）`)}if(!res.ok||v.error)throw new Error(v.error?.message||v.error||`HTTP ${res.status}`);return v;}
const contexts=new Map();
async function demoRequest(path,b){if(path==='/api/v1/context'){validateContext(b);const id='CTX-'+Date.now();contexts.set(id,clone(b));return {contextId:id,projectId:b.project.id,version:b.project.version,mode:'demo'}}if(path==='/api/v1/tasks'){const c=contexts.get(b.contextId);if(!c)throw new Error('工程上下文不存在');const t=makeDemoTask(c,b.agentType,b.routeIds,b.weights);tasks.unshift(t);persist();return t}const t=tasks.find(t=>path.endsWith('/'+t.id));if(!t)throw new Error('任务不存在');if(b.action==='status')return clone(t);if(b.action==='confirm'){confirmTask(t,b);persist();return clone(t)}throw new Error('未知操作')}
async function run(type,test=false){
 if(!test&&usesAgentSample(type)){try{runAgentSample(agentSample,type);chapter=1;render();toast('样例结果已更新')}catch(e){toast(e.message)}return;}
 if(!context.project.id){toast('请先在“当前工程”中导入工程资料');return;}
 if(context.contextType==='letters'&&type!=='letters'){toast('当前工程仅包含征询函资料，请先导入路径与空间参数');return;}
 if(busy)return;if(type==='comparison'&&selected.length<2){toast('请至少选择两条路径进行比选');return}
 busy=true;render();const source=config.mode==='demo'?'browser':(config.baseUrl||location.origin);
 const remember=t=>{t.source=source;tasks=tasks.filter(x=>x.id!==t.id);tasks.unshift(t);persist()};
 try{
  const c=await request('/api/v1/context',context),ids=type==='comparison'?selected:[routeId];
  let task=await request('/api/v1/tasks',{contextId:c.contextId,agentType:type,routeIds:ids,weights:type==='comparison'?weights:undefined});
  if(!task.id)throw new Error('服务未返回任务 id');remember(task);render();let attempts=0;
  while(task.status==='running'||task.status==='queued'){
   if(attempts++>900)throw new Error('等待任务完成超时，任务仍在后台执行');
   await new Promise(r=>setTimeout(r,1000));task=await request('/api/v1/tasks/'+encodeURIComponent(task.id),{action:'status'});remember(task);render();
  }
  if(task.status==='failed')throw new Error(task.error||'智能体任务失败');if(!task.result)throw new Error('服务未返回任务结果');
  toast(`${AGENTS[type].name}已生成，等待确认`);
  if(test){busy=false;render();$('#api-test-result').innerHTML=`<div class="tag">调用成功 · ${esc(task.id)}</div><pre class="codebox">${esc(JSON.stringify(task,null,2))}</pre>`;}
  else{page=type;location.hash=type;chapter=1;render()}
 }catch(e){toast('执行失败：'+e.message)}finally{busy=false;if(!test||!$('#api-test-result')?.textContent)render()}
}
function download(name,content,mime='text/plain;charset=utf-8'){const url=URL.createObjectURL(new Blob([content],{type:mime}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
function report(t){const {context}=agentView(t.agentType);let text=`# ${t.result.title}\n\n工程：${context.project.name}\n任务：${t.id}\n快照：${t.projectVersion}\n状态：${t.status}\n运行模式：${t.mode==='demo'?'模板演示':'业务服务'}\n\n`;if(t.result.text)text+=t.result.text+'\n\n';if(t.result.chapters)text+=t.result.chapters.map(c=>`## ${c.title}\n\n${c.text}`).join('\n\n');if(t.result.ranked)text+='## 指标表\n\n路径 | 估算万元 | 评分 | 推荐资格\n---|---:|---:|---\n'+t.result.ranked.map(r=>`${r.name} | ${r.calc.total} | ${r.score} | ${r.eligible?'参与推荐':'不参与推荐'}`).join('\n')+'\n\n';if(t.result.descriptions)text+='## 前置路径描述\n\n'+t.result.descriptions.map(d=>`### ${d.routeId}\n${d.text}`).join('\n\n');if(t.result.letters)text+=t.result.letters.map(l=>l.text).join('\n\n---\n\n');if(t.agentType!=='letters')return text; if(t.confirmations.length)text+='\n\n## 人工确认记录\n'+t.confirmations.map(c=>`${c.reviewer} / ${c.at}\n${c.note}`).join('\n\n');return text+'\n\n本成果为辅助设计草稿。实际附件、有效规范条款与工程事实须由设计人员核实。'}
function csv(rows){return '\ufeff'+rows.map(r=>r.map(v=>'"'+String(/^[=+@\-\t\r]/.test(String(v))?'\''+v:v).replace(/"/g,'""')+'"').join(',')).join('\r\n')}
function confirmModal(t){if(t?.schemaVersion==='letters-v2'){go('letters');toast('请在函件预览中逐函复核');return}if(!t)return toast('请先生成分析结果');if(t.source&&t.source!==(config.mode==='demo'?'browser':(config.baseUrl||location.origin)))return toast('此任务由其他连接生成，请切换回原服务后确认');if(t.status==='confirmed'){modal('确认记录',t.confirmations.map(c=>`<div class="checkcard"><b>${esc(c.reviewer)} · ${new Date(c.at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})}</b>${esc(c.note)}</div>`).join(''));return}const edit=$('#chapter-editor')?.value??drafts.get(t.id);modal('提交设计审阅',`<p>确认 ${esc(AGENTS[t.agentType].name)} 的当前草稿。资料缺项仍会保留；此操作记录审阅意见，不自动消除风险。</p><label class="field"><span>审阅人 *</span><input id="reviewer" type="text" maxlength="60" placeholder="请输入审阅人姓名"></label><label class="field"><span>审阅意见 *</span><textarea class="formfield" id="review-note" maxlength="3000" placeholder="填写确认范围、保留意见与后续处理要求"></textarea></label><label class="checklabel"><input type="checkbox" id="review-check">我已核对当前路径、工程快照与结果中的风险提示</label><div id="modal-error" class="error-msg" role="alert"></div>`,`<button data-action="close">取消</button><button class="primary" id="confirm-submit">${icon('check')}保存确认记录</button>`);$('#confirm-submit').onclick=async()=>{try{if(!$('#review-check').checked)throw new Error('请先核对并勾选确认项');const b={action:'confirm',note:$('#review-note').value,reviewer:$('#reviewer').value,expectedRevision:t.revision,...(edit!==undefined&&t.agentType==='description'?{editedText:edit}:{})};if(b.editedText&&hasDraftNote(b.editedText))throw new Error('请用工程事实和资料范围替代内部工作提示');if(!b.note.trim()||!b.reviewer.trim())throw new Error('请填写审阅人和审阅意见');$('#confirm-submit').disabled=true;const nt=t.isSample?confirmTask(clone(t),b):await request('/api/v1/tasks/'+encodeURIComponent(t.id),b);nt.source=t.source;if(t.isSample)agentSample.tasks=agentSample.tasks.map(x=>x.id===nt.id?nt:x);else{tasks=tasks.map(x=>x.id===nt.id?nt:x);persist();}$('#dialog').close();render();toast('确认记录已保存')}catch(e){$('#modal-error').textContent=e.message;$('#confirm-submit').disabled=false}}}
async function importFile(file,{newProject=false}={}){if(!file)return;const form=$('#context-file');try{await requireProjectDatabase();if(!form?.isConnected||!form.closest('dialog')?.open)return;if(file.size>2*1024*1024)throw new Error('JSON 文件不能超过 2MB');const c=JSON.parse(await file.text());if(c.schemaVersion==='letters-v2'||(c.contextType==='letters'&&c.routes?.length===1)){const input=readLettersDocument(c);await importLettersInput(input,{selectedIds:[],createOnly:newProject});$('#dialog').close();toast(`工程导入成功：${input.agreements.length} 条协议，请勾选本次需要起草的单位`);return}validateContext(c);if(newProject)assertNewProject(c);if(context.project.id===c.project.id&&context.project.version===c.project.version&&JSON.stringify(context)!==JSON.stringify(c))throw new Error('同一工程的数据已变化，请更新 project.version 后重新导入');if(!persist())throw new Error('当前工程保存失败，请释放浏览器存储空间后重试');replaceEngineeringLetters(c,tasks,localStorage);context=clone(c);projectImported=true;selected=c.routes.map(r=>r.id);routeId=selected[0];issueId=c.issues[0]?.id;persist();await saveWorkspace();rememberActiveProject();$('#dialog').close();render();toast(`工程导入成功：${c.routes.length} 条路径`)}catch(e){if(form?.isConnected)$('#modal-error').textContent='导入失败：'+e.message}}
function serviceModal(){modal('大模型服务',`<p>演示模式在此浏览器运行模板与确定性计算；服务模式调用三个统一接口。服务认证和模型密钥应由后端管理。</p><div class="mode-options"><label><input type="radio" name="mode" value="demo" ${config.mode==='demo'?'checked':''}>浏览器演示模式</label><label><input type="radio" name="mode" value="live" ${config.mode==='live'?'checked':''}>连接业务服务</label></div><label class="field"><span>业务服务基础地址</span><input type="url" id="base-url" value="${esc(config.baseUrl)}" placeholder="https://your-gateway.example.com"><small>前后端独立运行：本机后端地址 http://127.0.0.1:4318。跨域网关须允许本站来源。</small></label><div id="modal-error" class="error-msg" role="alert"></div>`,`<button data-action="close">取消</button><button class="primary" id="save-service">保存配置</button>`);$('#save-service').onclick=()=>{try{const mode=$('input[name=mode]:checked').value,baseUrl=$('#base-url').value.trim().replace(/\/$/,'');if(baseUrl){const u=new URL(baseUrl);if(!['https:','http:'].includes(u.protocol)||u.username||u.password||u.search||u.hash||u.pathname!=='/')throw new Error('请填写不含凭据、路径或参数的服务源地址');if(u.protocol==='http:'&&!['localhost','127.0.0.1'].includes(u.hostname))throw new Error('远程服务须使用 HTTPS')}config={mode,baseUrl};persist();$('#dialog').close();render();toast('服务配置已保存')}catch(e){$('#modal-error').textContent=e.message}}}
function closeSettingsMenu(){const menu=$('#settings-dropdown');if(menu)menu.hidden=true;$('[data-action="settings"]')?.setAttribute('aria-expanded','false')}
function toggleSettingsMenu(){const menu=$('#settings-dropdown');if(!menu)return;menu.hidden=!menu.hidden;$('[data-action="settings"]')?.setAttribute('aria-expanded',String(!menu.hidden))}
function projectModal(){
 const input=currentProjectInput(context,routeId,localStorage),p=input.project,r=input.route;
 const editDisabled=!context.project.id||tasks.some(t=>t.schemaVersion==='letters-v2'&&t.projectId===context.project.id&&t.projectVersion===context.project.version&&t.routeIds.includes(routeId)&&t.status==='running');
 const info=rows=>`<dl class="project-info-list">${rows.map(([label,value])=>`<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`).join('')}</dl>`;
 const engineering=info([['工程名称',p.name],['工程编号',p.id],['数据快照',p.version],['电压等级',p.voltage],['设计阶段',p.stage],['当前路径',r.id],['协议事项',p.id?input.agreements.length+' 项':'']]);
 const correspondence=info([['发函单位',p.issuer],['发函日期',p.issueDate],['发文字号',p.documentNumber],['联系人',p.contactName],['联系电话',p.contactPhone],['复函地址',p.replyAddress]]);
 modal('工程信息',`<div class="project-info-grid"><section><h3>工程信息</h3>${engineering}</section><section><h3>发函基础信息</h3>${correspondence}</section></div><section class="project-info-summary"><h3>工程概况</h3><div>${esc(p.overview)}</div><h3>本次路径描述</h3><div>${esc(r.summary)}</div></section>`,`<button data-action="edit-project-input" ${editDisabled?'disabled':''}>编辑工程</button><button data-action="close">关闭</button>`,true);
}

const actions={
 'account-admin':()=>openUserAdministration({modal,toast}).catch(error=>toast(error.message)),
 'account-usage':()=>openTokenUsage({modal,toast}).catch(error=>toast(error.message)),
 'account-password':()=>changeAccountPassword(modal),
 'account-logout':()=>logOut().catch(error=>toast(error.message)),
 'rra-start':()=>document.querySelector('.rd-import')?.click(),
 'export-letter-ledger':async b=>{
  b.disabled=true;
  try{
   const file=await request('/api/v1/tasks/'+encodeURIComponent(b.dataset.id),{action:'export',format:'xlsx'});
   const link=document.createElement('a');link.href=file.url;link.download=file.name;link.click();
  }catch(error){toast(error.message);}finally{b.disabled=false;}
 },
 'rra-open':b=>{const task=findTask(b.dataset.id);if(task)go(task.agentType);},
 'manage-projects':openProjectList,'new-project':()=>newProjectModal(true),
 'select-project':b=>{if(switchProject(b.dataset.key)){$('#dialog').close();$('[data-action="manage-projects"]')?.focus();}},
 'unselect-project':()=>{if(!persist())return;unselectProject();persist();$('#dialog').close();render();},
 'edit-listed-project':b=>editListedProject(b.dataset.key),'delete-listed-project':b=>deleteProjectModal(b.dataset.key),
 'new-project-json':()=>engineeringImportModal({newProject:true}),'new-project-excel':()=>{go('letters');handleLetters({dataset:{op:'import-table',createProject:'true'}})},'edit-project-input':async()=>{go('letters');await handleLetters({dataset:{op:'real-view'}});await handleLetters({dataset:{op:'input'}})},'import-letter-excel':()=>{go('letters');handleLetters({dataset:{op:'import-table'}})},settings:toggleSettingsMenu,'report-model-settings':()=>openReportModelSettings({modal,toast}),'model-settings':()=>openModelSettings({config,modal,toast}),nav:b=>go(b.dataset.page),close:()=>$('#dialog').close(),menu:()=>$('.sidebar').classList.toggle('open'),run:b=>run(b.dataset.type),service:serviceModal,project:projectModal,
 'zoom-in':()=>{zoom=Math.min(zoom+.2,2);render()},'zoom-out':()=>{zoom=Math.max(zoom-.2,1);render()},'zoom-reset':()=>{zoom=1;render()},'map-issue':()=>{if(usesAgentSample())agentSample.issueId=agentSample.context.issues[0]?.id;else issueId=context.issues[0]?.id;go('compliance')},'issue-tab':b=>{issueTab=b.dataset.tab;render()},issue:b=>{if(usesAgentSample())agentSample.issueId=b.dataset.id;else issueId=b.dataset.id;render()},chapter:b=>{chapter=+b.dataset.index;render()},letter:b=>{letterIndex=+b.dataset.index;render()},confirm:b=>confirmModal(findTask(b.dataset.id)),
 dependency:b=>{const t=findTask(b.dataset.id);modal('方案比选 · 前置路径描述',`<p>本次比选已先调用路径描述能力。以下描述与比选任务使用相同工程快照。</p>${t.result.descriptions.map(d=>`<div class="checkcard"><b>方案 ${esc(d.routeId)}</b>${esc(d.text)}</div>`).join('')}`,'',true)},
 formula:()=>modal('确定性计算口径',`<div class="checkcard"><b>费用估算（万元）</b>线路费用 = 路径长度（km）× 综合单价（万元/km）<br>拆迁费用 = 拆迁面积（m²）× 补偿单价（万元/m²）<br>跨越费用 = 跨越处数 × 单项费用（万元/处）<br>总费用 = 线路费用 + 拆迁费用 + 跨越费用</div><div class="checkcard"><b>演示评分（0–100 分）</b>经济分 = 100 × 当前最小总费用 / 本方案总费用<br>生态分 = max(0, 100 − 林地公里数 × 2 − 敏感点 × 8)<br>施工分 = max(0, 100 − 跨越处数 × 4 − 杆塔数 × 0.12)<br>综合分 = 三项评分按设定权重加权求和</div><p>与生态保护红线相交的路径保留展示，但不参与推荐。上述价格、扣分系数与权重仅为演示计算口径，不代表审定造价或规范标准。</p>`, '',true),
 weights:()=>{const currentWeights=agentView('comparison').weights;modal('比选权重设置',`<p>三个维度权重合计须为 100%。修改后需重新运行比选，新任务保留本轮权重。</p><div class="field-row">${[['economy','综合经济'],['ecology','生态影响'],['construction','施工条件']].map(([k,n])=>`<label class="field"><span>${n} / %</span><input type="number" id="w-${k}" min="0" max="100" value="${currentWeights[k]}"></label>`).join('')}</div><div id="modal-error" class="error-msg" role="alert"></div>`,`<button data-action="close">取消</button><button class="primary" id="save-weights">保存权重</button>`);$('#save-weights').onclick=()=>{const w=Object.fromEntries(Object.keys(currentWeights).map(k=>[k,Number($('#w-'+k).value)]));if(Object.values(w).some(x=>!Number.isFinite(x)||x<0||x>100)||Object.values(w).reduce((a,b)=>a+b,0)!==100){$('#modal-error').textContent='请确保权重为 0–100 之间的数值，且合计为 100%';return}if(usesAgentSample('comparison'))agentSample.weights=w;else{weights=w;persist();}$('#dialog').close();render();toast('权重已保存，请重新运行比选')}} ,
 import:()=>newProjectModal(),
 'download-conflicts':()=>download('未合并的工程修改.json',sessionStorage.getItem('tx-project-conflicts'),'application/json;charset=utf-8'),
 'download-context':()=>download('工程上下文示例.json',JSON.stringify(SAMPLE,null,2),'application/json;charset=utf-8'),
 'add-rule':()=>{modal('新增规则元数据',`<p>新增规则随新的工程快照保存。正式规范条款请补充有效来源；自动校验需要后端绑定对应处理器。</p><label class="field"><span>规则名称 *</span><input id="rule-name" type="text" maxlength="100"></label><label class="field"><span>规则内容 *</span><textarea id="rule-text" class="formfield" maxlength="2000"></textarea></label><label class="field"><span>来源 / 条款编号 *</span><input id="rule-source" type="text" maxlength="200"></label><div id="modal-error" class="error-msg" role="alert"></div>`,`<button data-action="close">取消</button><button class="primary" id="save-rule">保存至新快照</button>`);$('#save-rule').onclick=()=>{const name=$('#rule-name').value.trim(),text=$('#rule-text').value.trim(),source=$('#rule-source').value.trim();if(!name||!text||!source){$('#modal-error').textContent='请填写规则名称、内容与来源';return}context.rules.push({id:'R-'+Date.now(),name,text,source,version:'v1.0',kind:'待接入规则'});context.project.version=context.project.version.split('+')[0]+'+'+Date.now();persist();$('#dialog').close();render();toast('规则元数据已保存，工程快照已更新')}},
 export:b=>{const t=findTask(b.dataset.id);if(!t)return;const text=report(t);if(t.agentType!=='letters'&&hasDraftNote(text))return toast('正文含内部工作提示，请修改后导出');download(`${AGENTS[t.agentType].name}_${t.id}.md`,text,'text/markdown;charset=utf-8')},'export-table':()=>{const {context}=agentView('comparison');download('路径方案指标.csv',csv([['路径方案','长度km','杆塔基','林地km','拆迁m²','敏感点','红线','费用万元'],...context.routes.map(r=>[r.name,r.length,r.towers,r.forest,r.demolition,r.sensitive,r.redline,calculate(r).total])]),'text/csv;charset=utf-8')},
 'export-ledger':()=>download('协议征询台账.csv',csv([['单位','事项','区段','模板','状态'],...context.agreements.map(a=>[a.unit,a.type,a.segment,a.template,latest('letters')?'草稿待定稿':'待生成'])]),'text/csv;charset=utf-8'),
 'export-letter':b=>{const t=latest('letters'),l=t?.result?.letters[+b.dataset.index];if(l)download(`${l.unit}_征询函草稿.txt`,l.text)},'test-api':b=>run(b.dataset.type,true),'api-doc':async()=>{try{const r=await fetch('./API.md');if(!r.ok)throw new Error();download('输电智能体_三个统一接口.md',await r.text(),'text/markdown;charset=utf-8')}catch{toast('接口文档读取失败，请在交付目录查看 API.md')}}};
document.addEventListener('click',e=>{if(e.button!==0)return;if(!e.target.closest('.letter-more'))document.querySelectorAll('.letter-more[open]').forEach(menu=>menu.open=false);if(!e.target.closest('.settings-menu'))closeSettingsMenu();const b=e.target.closest('[data-action]');if(b?.closest('.settings-dropdown'))closeSettingsMenu();if(!b)return;if(b.dataset.action==='letter-ui'){handleLetters(b);return}const f=actions[b.dataset.action];if(f)f(b)});
document.addEventListener('compositionstart',e=>{if(e.target.id==='letter-agreement-search')e.target.dataset.composing='true'});
document.addEventListener('compositionend',e=>{if(e.target.id==='letter-agreement-search'){delete e.target.dataset.composing;searchLetterAgreements(e.target.value)}});
document.addEventListener('click',e=>{if(e.target.closest('#letter-agreement-search-clear')){const input=document.querySelector('#letter-agreement-search');input.value='';searchLetterAgreements('');input.focus()}});
document.addEventListener('input',e=>{if(e.target.id==='letter-agreement-search'&&!e.isComposing)searchLetterAgreements(e.target.value);if(e.target.id==='chapter-editor'){const t=latest('description');if(t)drafts.set(t.id,e.target.value)}});
document.addEventListener('change',e=>{if(e.target.matches('.route-checkbox')){const id=e.target.dataset.route;if(usesAgentSample())agentSample.selected=e.target.checked?[...new Set([...agentSample.selected,id])]:agentSample.selected.filter(x=>x!==id);else selected=e.target.checked?[...new Set([...selected,id])]:selected.filter(x=>x!==id);render()}if(e.target.id==='route-select'){routeId=e.target.value;issueId=context.issues.find(i=>i.routeIds.includes(routeId))?.id;letterIndex=0;persist();render()}});
document.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches('g[data-action]')){e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))}});
function restorePage(){const p=currentPage();if(p!==page){closePageDialogs();page=p;render();}}
window.addEventListener('hashchange',restorePage);
window.addEventListener('popstate',restorePage);
let databaseSync;
let projectSelectionRevision=0;
function queueWorkspace(){if(config.mode!=='demo')databaseSync?.enqueue(projectRecords(rememberProject(projects,context,routeId,selected),localStorage));}
async function saveWorkspace(){queueWorkspace();await databaseSync?.flush();}
async function loadDatabaseWorkspace(){
 if(config.mode==='demo')return;
 const bookmark=new URL(location.href),jobId=bookmark.searchParams.get('job');
 const selectionRevision=projectSelectionRevision;
 try{
  databaseSync=createDatabaseSync({request,storage:localStorage,drafts:sessionStorage,onError:error=>toast(error.message)});
  const records=await databaseSync.load(projectRecords(projects,localStorage));
  if(!records)return;
  const activeKey=projectKey(context);
  readProjectCatalog(records);
  let activeProject=projects.find(p=>p.key===activeKey);
  const lastGeneration=sessionStorage.getItem('active-project-generation');
  if(activeKey===tabKey&&lastGeneration&&databaseSync.generation(activeKey)!==lastGeneration)activeProject=null;
  // Resolve a shared report link against the accessible catalog, including after a fresh login.
  if(/^[a-f0-9]{32}$/.test(jobId||'')&&selectionRevision===projectSelectionRevision){
   const owner=await request('/api/kml-jobs/'+jobId+'/project').catch(()=>null);
   if(selectionRevision===projectSelectionRevision&&location.href===bookmark.href&&owner?.project_id){
    activeProject=projects.find(({context:{project}})=>project.id===owner.project_id&&project.version===owner.project_version)||activeProject;
   }else if(selectionRevision!==projectSelectionRevision){
    activeProject=projects.find(p=>p.key===projectKey(context));
   }
  }
  if(activeProject){context=clone(activeProject.context);routeId=activeProject.routeId;selected=activeProject.selected;projectImported=true;}
  else if(context.project.id)unselectProject();
  const remote=await request('/api/v1/tasks');tasks=remote.tasks;persist();render();
 }catch(error){toast('数据库资料未加载：'+error.message+'。当前输入仍保留在浏览器中');}
}
attachDialogBackdropClose($('#dialog'));
render();
export const workspaceReady=loadDatabaseWorkspace();

document.addEventListener('focusin',e=>{if(!e.target.closest('.settings-menu'))closeSettingsMenu()});
document.addEventListener('keydown',e=>{
 const menu=$('#settings-dropdown'),trigger=$('[data-action="settings"]');if(!menu||!trigger)return;
 const inMenu=menu.contains(e.target),onTrigger=e.target===trigger;
 if(e.key==='Escape'&&!menu.hidden){e.preventDefault();closeSettingsMenu();trigger.focus();return}
 if((e.key==='ArrowDown'||e.key==='ArrowUp')&&(inMenu||onTrigger)){
  e.preventDefault();if(menu.hidden)toggleSettingsMenu();const items=[...menu.querySelectorAll('[role="menuitem"]')],index=items.indexOf(e.target);const next=index<0?(e.key==='ArrowUp'?items.length-1:0):(index+(e.key==='ArrowUp'?-1:1)+items.length)%items.length;items[next]?.focus();
 }
 if(inMenu&&(e.key==='Home'||e.key==='End')){e.preventDefault();const items=[...menu.querySelectorAll('[role="menuitem"]')];items[e.key==='Home'?0:items.length-1]?.focus()}
});

document.addEventListener('keydown',e=>{if(e.key!=='Escape')return;const more=document.querySelector('.letter-more[open]');if(more){more.open=false;more.querySelector('summary')?.focus();}});
