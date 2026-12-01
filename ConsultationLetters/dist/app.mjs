import {knowledgePanel,loadKnowledgePanel} from './knowledge-ui.mjs';
import {createDatabaseSync,projectRecords} from './database-sync.mjs';
import {readLettersDocument} from './letter-input-document.mjs';
import {projectKey,rememberProject,initialProjectCatalog,projectLabel,newProjectInput,archiveProject,restoreProject} from './project-catalog.mjs';
import {emptyWorkspace,initialWorkspace,currentProjectInput} from './workspace-state.mjs';
import {openModelSettings} from './model-settings.mjs';
import {attachDialogBackdropClose} from './dialog-interactions.mjs';
import {renderLetters,handleLetters,preserveLettersMenu,searchLetterAgreements} from './letters-ui.mjs';
import {letterContext} from './letter-table.mjs';
import {replaceEngineeringLetters} from './engineering-import.mjs';
import RUNTIME_CONFIG from './config.mjs';
import {clone,validateContext} from './engine.mjs';
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths={tower:'M12 2 5 22m7-20 7 20M8 8h8M6 13h12M4 18h16M8 8l8 5m-8 0 8 5M4 22h16M5 8h14M3 13h18',grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',route:'M5 18V8a3 3 0 0 1 6 0v8a3 3 0 0 0 6 0V6M3 18h4M15 6h4M20 3v6',shield:'M12 2 20 5v7c0 5-8 10-8 10S4 17 4 12V5zM8 12l3 3 5-6',file:'M5 2h9l5 5v15H5zM14 2v6h5M8 12h8M8 16h8',mail:'M3 5h18v14H3zM3 6l9 7 9-7',book:'M3 4h6l3 2 3-2h6v16h-6l-3 2-3-2H3zM12 6v16',plug:'M9 3v5m6-5v5M6 8h12v4a6 6 0 0 1-12 0zM12 18v4',upload:'M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6',download:'M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5',play:'m8 5 11 7-11 7z',arrow:'M5 12h14m-5-5 5 5-5 5',chevron:'m9 5 7 7-7 7',down:'m6 9 6 6 6-6',check:'m5 12 4 4 10-10',clock:'M12 8v5l3 2M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',info:'M12 11v6M12 7v.1M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',pin:'M12 22s8-9 8-14a8 8 0 0 0-16 0c0 5 8 14 8 14M15 8a3 3 0 1 1-6 0 3 3 0 0 1 6 0',layers:'m12 2 10 5-10 5L2 7zM2 12l10 5 10-5M2 17l10 5 10-5',settings:'M4 6h16M4 12h16M4 18h16M8 3v6M16 9v6M10 15v6',cost:'M4 4h16v16H4zM8 8h8M8 12h2M14 12h2M8 16h2M14 16h2',spark:'m12 2 3 7 7 3-7 3-3 7-3-7-7-3 7-3z',warning:'m12 3 10 18H2zM12 9v5M12 17v.1',menu:'M3 6h18M3 12h18M3 18h18',close:'m6 6 12 12M6 18 18 6',folder:'M3 5h7l2 3h9v13H3z',refresh:'M20 6v5h-5M4 18v-5h5M20 11a8 8 0 0 0-14-5M4 13a8 8 0 0 0 14 5',external:'M14 3h7v7M21 3 10 14M10 3H3v18h18v-7',database:'M20 5c0 2-16 2-16 0s16-2 16 0v14c0 2-16 2-16 0V5M4 12c0 2 16 2 16 0'};
const icon=(n,cls='')=>`<svg class="icon ${cls}" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[n]||paths.file}"/></svg>`;
let stored;
try { stored = JSON.parse(localStorage.getItem('tx-studio-v3') || 'null'); } catch {}
let context = initialWorkspace(stored, localStorage);
let tasks = (stored?.tasks || []).filter(task => task.schemaVersion === 'letters-v2');
let config = {...RUNTIME_CONFIG, baseUrl: stored?.config?.baseUrl || RUNTIME_CONFIG.baseUrl};
let projectImported = !!context.project.id;
let projects = initialProjectCatalog(stored, context);
let deletedProjects = Array.isArray(stored?.deletedProjects) ? stored.deletedProjects : [];
let routeId = context.routes.some(route => route.id === stored?.routeId)
  ? stored.routeId : context.routes[0]?.id || '';
let selected = Array.isArray(stored?.selected)
  ? stored.selected.filter(id => context.routes.some(route => route.id === id))
  : context.routes.map(route => route.id);
const pageNames = {letters:'协议征询函', rules:'知识与规则'};
let page = Object.hasOwn(pageNames, location.hash.slice(1)) ? location.hash.slice(1) : 'letters';

function getReturnUrl() {
  try {
    const url = new URL(new URLSearchParams(location.search).get('return'));
    if (url.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(url.hostname)
      && !url.username && !url.password && !url.search && url.pathname === '/workbench/'
      && ['#overview','#comparison','#compliance','#description'].includes(url.hash)) return url.href;
  } catch {}
  return '';
}
const returnUrl = getReturnUrl();

function persist(){try{projects=rememberProject(projects,context,routeId,selected);localStorage.setItem('tx-studio-v3',JSON.stringify({context,tasks:tasks.slice(0,80),config,projectImported,projects,deletedProjects,routeId,selected}));queueWorkspace();return true}catch{toast('浏览器存储空间不足，当前结果请及时导出');return false}}
function toast(t){$('#toast').textContent=t;$('#toast').classList.add('show');clearTimeout(window.toastTimer);window.toastTimer=setTimeout(()=>$('#toast').classList.remove('show'),4200)}
function projectIsRunning(){return tasks.some(t=>t.projectId===context.project.id&&t.projectVersion===context.project.version&&t.status==='running')}
function projectBar(generationActions=''){
 const p=context.project,disabled=!p.id||projectIsRunning()?'disabled':'';
 return `<section class="panel project-manager" aria-label="工程管理"><div class="project-manager-info"><span class="project-manager-label">当前工程</span><div class="project-manager-name">${p.id?`<button class="project-name-button" data-action="project" title="查看工程信息">${icon('folder')}<strong>${esc(p.name)}</strong></button>`:'<strong class="muted">尚未选择工程</strong>'}</div></div><div class="project-manager-tools"><details class="project-menu"><summary>工程管理${icon('down')}</summary><div class="project-menu-items"><button data-action="new-project">新建工程</button><button data-action="switch-project" ${projects.length||deletedProjects.length?'':'disabled'}>切换工程</button><button data-action="edit-project-input" ${disabled}>编辑工程</button><button class="project-delete-button" data-action="delete-project" ${disabled}>删除工程</button></div></details>${p.id?'<small id="database-save-state" class="muted"></small>':''}${generationActions?`<div class="actions letter-generation-actions">${generationActions}</div>`:''}</div></section>`;
}
function projectSelectors(){const entries=rememberProject(projects,context,routeId,selected);return `<select class="project-select" id="project-select" aria-label="切换工程" title="${esc(context.project.name||'选择工程')}" ${entries.length?'':'disabled'}>${!context.project.id?'<option value="">请选择工程</option>':''}${entries.map(entry=>`<option value="${esc(entry.key)}" ${projectKey(context)===entry.key?'selected':''}>${esc(projectLabel(entry,entries))}</option>`).join('')}</select>`+(context.routes.length>1?`<label class="project-route-field"><span>当前路径</span><select class="route-select" id="route-select" aria-label="当前路径">${context.routes.map(r=>`<option value="${esc(r.id)}" ${routeId===r.id?'selected':''}>${esc(r.name)}</option>`).join('')}</select></label>`:'')}
function pageHead(title,sub,buttons=''){return `<div class="pagehead"><div><div class="eyebrow">TRANSMISSION DESIGN WORKSPACE</div><h1>${title}</h1><div class="subtitle">${sub}</div></div><div class="actions">${buttons}</div></div>`}
function letters(){return renderLetters({context,routeId,tasks,config,modal,toast,render,download,importLetters:importLettersInput,clearProject:clearCurrentProject,updateProject:updateProjectInput,queueWorkspace,saveWorkspace,projectBar:projectBar(),renderProjectBar:projectBar,saveTask:t=>{tasks=tasks.filter(x=>x.id!==t.id);tasks.unshift(t);persist()}})}
async function clearCurrentProject(){
 await databaseSync?.reset(projectKey(context));
 projects=projects.filter(entry=>entry.key!==projectKey(context));
 const next=emptyWorkspace();
 localStorage.setItem('tx-studio-v3',JSON.stringify({context:next,tasks:tasks.slice(0,80),config,projects,deletedProjects,projectImported:false,routeId:'',selected:[]}));
 context=next;projectImported=false;routeId='';selected=[];
}
async function importLettersInput(input,{selectedIds,createOnly=false}={}){
 if(createOnly)assertNewProject(input);
 const next=letterContext(input);validateContext(next);
 if(!persist())throw new Error('当前工程保存失败，请释放浏览器存储空间后重试');
 const storageKey='tx-letters-v2-'+input.project.id+'-'+input.project.version+'-'+input.route.id;
 localStorage.setItem(storageKey,JSON.stringify({input,selected:selectedIds??input.agreements.filter(a=>a.status!=='已完成').slice(0,30).map(a=>a.id),historyTaskIds:tasks.filter(t=>t.schemaVersion==='letters-v2'&&t.projectId===input.project.id&&t.projectVersion===input.project.version&&t.routeIds.includes(input.route.id)).map(t=>t.id),importToken:crypto.randomUUID()}));
 localStorage.setItem('tx-engineering-import-backup-'+crypto.randomUUID(),JSON.stringify({context,routeId,at:new Date().toISOString()}));
 context=next;projectImported=true;routeId=input.route.id;selected=[routeId];persist();await saveWorkspace();render();
}
function switchProject(key){
 if(!persist())return;
 const entry=projects.find(item=>item.key===key);if(!entry)return;
 context=clone(entry.context);routeId=entry.routeId;selected=[...entry.selected];projectImported=true;
 persist();render();toast('已切换工程：'+context.project.name);
}
function assertNewProject(input){
 const key=projectKey(input);
 if(projects.some(entry=>entry.key===key))throw new Error('该工程编号和数据快照已存在，请通过“切换工程”选择后编辑');
 if(deletedProjects.some(entry=>entry.key===key))throw new Error('该工程已删除，请在“切换工程”中恢复，或使用新的工程编号');
}
function updateProjectInput(input){
 Object.assign(context.project,input.project);
 const route=context.routes.find(r=>r.id===input.route.id);if(route){route.summary=input.route.summary;route.version=input.route.version;}
 persist();
}
function deleteProjectModal(){
 if(!context.project.id||projectIsRunning())return;
 const key=projectKey(context),name=context.project.name;
 modal('删除工程',`<p>确认删除工程“${esc(name)}”？</p><p>删除后移出工程列表，输入资料与函件保留，可在“切换工程”的“已删除工程”中恢复。</p><div id="modal-error" class="error-msg" role="alert"></div>`,`<button data-action="close">取消</button><button id="delete-project-submit" class="project-delete-button">确认删除</button>`);
 $('#delete-project-submit').onclick=()=>{try{
  if(projectIsRunning())throw new Error('当前工程正在生成正文，请结束后再删除');
  if(!persist())return;
  const prior={projects,deletedProjects,context,routeId,selected,projectImported};
  ({projects,deletedProjects}=archiveProject(projects,deletedProjects,key));
  context=emptyWorkspace();routeId='';selected=[];projectImported=false;
  if(!persist()){({projects,deletedProjects,context,routeId,selected,projectImported}=prior);throw new Error('删除未保存，请释放浏览器存储空间后重试');}
  $('#dialog').close();render();toast('工程已删除，可在“切换工程”中恢复');
 }catch(e){$('#modal-error').textContent=e.message}};
}
function switchProjectModal(){
 modal('切换工程',`<div class="field"><label for="project-select">选择工程</label>${projectSelectors()}</div>${!projects.length?'<p class="muted">暂无工程，请先新建工程。</p>':''}${deletedProjects.length?`<details class="deleted-projects"><summary>已删除工程 · ${deletedProjects.length}</summary>${deletedProjects.map(entry=>`<div class="deleted-project-row"><span>${esc(projectLabel(entry,deletedProjects))}</span><button class="small" data-action="restore-project" data-key="${esc(entry.key)}">恢复工程</button></div>`).join('')}</details>`:''}`,`<button data-action="new-project">新建工程</button><button data-action="close">关闭</button>`,true);
}
function restoreDeletedProject(key){
 try{const prior={projects,deletedProjects};({projects,deletedProjects}=restoreProject(projects,deletedProjects,key));if(!persist()){({projects,deletedProjects}=prior);return;}render();switchProjectModal();toast('工程已恢复，请选择需要使用的工程')}catch(e){toast(e.message)}
}
function newProjectModal(){
 const field=(key,label,value='',area=false)=>`<label class="field"><span>${label}</span><${area?'textarea':'input'} ${area?'class="formfield"':'type="text"'} id="new-project-${key}" ${area?'':'value="'+esc(value)+'"'}>${area?esc(value):''}${area?'</textarea>':''}</label>`;
 modal('新建工程',`<div class="project-create-imports"><button data-action="new-project-json">${icon('upload')}导入 JSON</button><button data-action="new-project-excel">${icon('upload')}导入 Excel</button></div><div class="field-row">${field('name','工程名称 *')}${field('id','工程编号 *','PRJ-'+crypto.randomUUID().slice(0,8))}</div><div class="field-row">${field('version','数据快照 *','v1.0')}${field('routeId','路径编号 *','P01')}</div><div class="field-row">${field('voltage','电压等级')}${field('stage','设计阶段')}</div>${field('overview','工程概况','',true)}${field('routeSummary','本次路径描述','',true)}<div class="field-row">${field('issuer','发函单位')}${field('issueDate','发函日期（YYYY-MM-DD）')}</div><div class="field-row">${field('contactName','联系人')}${field('contactPhone','联系电话')}</div>${field('replyAddress','复函地址')}<div id="modal-error" class="error-msg" role="alert"></div>`,`<button data-action="close">取消</button><button id="create-project-submit" class="primary">确认新建</button>`,true);
 $('#create-project-submit').onclick=async()=>{try{
  const fields=Object.fromEntries([...$('#dialog').querySelectorAll('[id^="new-project-"]')].map(node=>[node.id.slice(12),node.value]));const input=newProjectInput(fields);
  assertNewProject(input);
  readLettersDocument(input);await importLettersInput(input,{selectedIds:[]});$('#dialog').close();go('letters');toast('工程已新建，可导入或新增协议事项');
 }catch(e){$('#modal-error').textContent=e.message}};
}
function engineeringImportModal({newProject=false}={}){
 modal('导入工程 JSON',`<p>支持完整函件输入（letters-v2）及平台工程 JSON，文件最大 2MB。</p><label class="engineering-file-field"><span>选择工程 JSON 文件</span><input type="file" id="context-file" accept=".json,application/json" aria-label="选择工程 JSON 文件"></label><div id="modal-error" class="error-msg" role="alert"></div>`,`<button data-action="close">关闭</button>`);
 $('#context-file').onchange=e=>importFile(e.target.files[0],{newProject});
}

function render(){
 const previous=$('.project-menu'),open=previous?.open,focused=document.activeElement;
 const focusSummary=!!previous&&focused===previous.querySelector('summary'),focusAction=previous?.contains(focused)?focused?.dataset?.action:null;
 const redraw=()=>{renderPage();const menu=$('.project-menu');if(!previous||!menu)return;menu.open=open;if(focusSummary)menu.querySelector('summary')?.focus({preventScroll:true});else if(open&&focusAction){const item=[...menu.querySelectorAll('[data-action]')].find(b=>b.dataset.action===focusAction);if(item&&!item.disabled)item.focus({preventScroll:true});}};
 if(page==='letters')preserveLettersMenu(redraw);else redraw();
}
function renderPage() {
 const links = Object.entries(pageNames).map(([key, label]) =>
    `<button type="button" class="navitem ${page === key ? 'active' : ''}" data-action="nav" data-page="${key}">${icon(key === 'letters' ? 'mail' : 'book')}${label}</button>`).join('');
 const content = page === 'rules'
   ? pageHead('知识与规则', '管理征询函参考资料、适用范围与向量索引。') + knowledgePanel()
   : letters();
 $('#app').innerHTML = `<div class="layout">
   <aside class="sidebar">
    <div class="brand"><div class="brandmark">${icon('tower')}</div><strong>协议征询函智能体</strong></div>
    <nav aria-label="征询函工作台">${links}</nav>
   </aside>
   <div class="workspace">
    <header class="topbar">
     <button class="ghost mobile-menu" data-action="menu" aria-label="打开导航">${icon('menu')}</button>
     <div class="breadcrumb"><b>${pageNames[page]}</b></div>
     <div class="top-tools">
      ${returnUrl ? `<a class="letter-download-button" href="${esc(returnUrl)}">返回 RRA 工作台</a>` : ''}
      <div class="settings-menu">
       <button class="ghost" data-action="settings" aria-label="设置" title="设置" aria-haspopup="menu" aria-expanded="false" aria-controls="settings-dropdown">${icon('settings')}</button>
       <div id="settings-dropdown" class="settings-dropdown" role="menu" aria-label="设置选项" hidden>
        <button role="menuitem" data-action="model-settings">${icon('spark')}大模型配置</button>
        <button role="menuitem" data-action="service">${icon('plug')}后端连接</button>
       </div>
      </div>
     </div>
    </header>
    <main class="main">${content}</main>
   </div>
  </div>`;
 if (page === 'rules') loadKnowledgePanel({config,context,modal,toast});
}
function modal(title,body,footer='',wide=false){const d=$('#dialog');d.className='modal'+(wide?' wide':'');d.innerHTML=`<div class="modal-head"><h2>${title}</h2><button class="ghost" data-action="close" aria-label="关闭对话框">${icon('close')}</button></div><div class="modal-body">${body}</div><div class="modal-footer">${footer||'<button data-action="close">关闭</button>'}</div>`;if(!d.open)d.showModal()}
function go(p){if(!Object.hasOwn(pageNames,p))return;page=p;location.hash=p;render();window.scrollTo({top:0,behavior:'smooth'})}
async function request(path,body,{timeout=30000}={}){const url=(config.baseUrl||location.origin).replace(/\/$/,'')+path;const res=await fetch(url,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:undefined,body:body?JSON.stringify(body):undefined,credentials:'same-origin',signal:AbortSignal.timeout(timeout)});let v;try{v=await res.json()}catch{throw new Error(`服务返回非 JSON 响应（HTTP ${res.status}）`)}if(!res.ok||v.error)throw new Error(v.error?.message||v.error||`HTTP ${res.status}`);return v;}
function download(name,content,mime='text/plain;charset=utf-8'){const url=URL.createObjectURL(new Blob([content],{type:mime}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
async function importFile(file,{newProject=false}={}){if(!file)return;try{if(file.size>2*1024*1024)throw new Error('JSON 文件不能超过 2MB');const c=JSON.parse(await file.text());if(c.schemaVersion==='letters-v2'||(c.contextType==='letters'&&c.routes?.length===1)){const input=readLettersDocument(c);await importLettersInput(input,{selectedIds:[],createOnly:newProject});$('#dialog').close();toast(`工程导入成功：${input.agreements.length} 条协议，请勾选本次需要起草的单位`);return}validateContext(c);if(newProject)assertNewProject(c);if(context.project.id===c.project.id&&context.project.version===c.project.version&&JSON.stringify(context)!==JSON.stringify(c))throw new Error('同一工程的数据已变化，请更新 project.version 后重新导入');if(!persist())throw new Error('当前工程保存失败，请释放浏览器存储空间后重试');replaceEngineeringLetters(c,tasks,localStorage);context=clone(c);projectImported=true;selected=c.routes.map(r=>r.id);routeId=selected[0];persist();await saveWorkspace();$('#dialog').close();render();toast(`工程导入成功：${c.routes.length} 条路径`)}catch(e){$('#modal-error').textContent='导入失败：'+e.message}}
function closeSettingsMenu(){const menu=$('#settings-dropdown');if(menu)menu.hidden=true;$('[data-action="settings"]')?.setAttribute('aria-expanded','false')}
function toggleSettingsMenu(){const menu=$('#settings-dropdown');if(!menu)return;menu.hidden=!menu.hidden;$('[data-action="settings"]')?.setAttribute('aria-expanded',String(!menu.hidden))}
function projectModal(){
 const input=currentProjectInput(context,routeId,localStorage),p=input.project,r=input.route;
 const editDisabled=!context.project.id||tasks.some(t=>t.schemaVersion==='letters-v2'&&t.projectId===context.project.id&&t.projectVersion===context.project.version&&t.routeIds.includes(routeId)&&t.status==='running');
 const info=rows=>`<dl class="project-info-list">${rows.map(([label,value])=>`<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`).join('')}</dl>`;
 const engineering=info([['工程名称',p.name],['工程编号',p.id],['数据快照',p.version],['电压等级',p.voltage],['设计阶段',p.stage],['当前路径',r.id],['协议事项',p.id?input.agreements.length+' 项':'']]);
 const correspondence=info([['发函单位',p.issuer],['发函日期',p.issueDate],['发文字号',p.documentNumber],['联系人',p.contactName],['联系电话',p.contactPhone],['复函地址',p.replyAddress]]);
 modal('工程信息',`<div class="project-info-grid"><section><h3>工程信息</h3>${engineering}</section><section><h3>发函基础信息</h3>${correspondence}</section></div><section class="project-info-summary"><h3>工程概况</h3><div>${esc(p.overview)}</div><h3>本次路径描述</h3><div>${esc(r.summary)}</div></section><div class="project-info-bottom"><span>运行模式：接口服务</span></div>`,`<button data-action="edit-project-input" ${editDisabled?'disabled':''}>编辑工程</button><button data-action="close">关闭</button>`,true);
}

function serviceModal() {
 modal('后端连接', `<label class="field"><span>后端基础地址</span>
   <input type="url" id="base-url" value="${esc(config.baseUrl)}">
   <small>本机默认地址 ${RUNTIME_CONFIG.baseUrl}</small>
  </label><div id="modal-error" class="error-msg" role="alert"></div>`,
  '<button data-action="close">取消</button><button class="primary" id="save-service">保存配置</button>');
 $('#save-service').onclick = async () => {
  try {
   const url = new URL($('#base-url').value.trim());
   if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password || url.search || url.hash || url.pathname !== '/')
    throw new Error('请填写有效的服务地址，省略路径、参数和凭据');
   if (url.protocol === 'http:' && !['localhost','127.0.0.1'].includes(url.hostname))
    throw new Error('远程服务须使用 HTTPS');
   await databaseSync?.flush();
   config = {...config, baseUrl: url.origin};
   persist();
   $('#dialog').close();
   render();
   await loadDatabaseWorkspace();
  } catch (error) { const message = $('#modal-error'); if (message) message.textContent = error.message; }
 };
}

const actions={
 'new-project':newProjectModal,'switch-project':switchProjectModal,'delete-project':deleteProjectModal,'restore-project':b=>restoreDeletedProject(b.dataset.key),'new-project-json':()=>engineeringImportModal({newProject:true}),'new-project-excel':()=>{go('letters');handleLetters({dataset:{op:'import-table',createProject:'true'}})},'edit-project-input':async()=>{go('letters');await handleLetters({dataset:{op:'real-view'}});await handleLetters({dataset:{op:'input'}})},'import-letter-excel':()=>{go('letters');handleLetters({dataset:{op:'import-table'}})},settings:toggleSettingsMenu,'model-settings':()=>openModelSettings({config,modal,toast}),nav:b=>go(b.dataset.page),close:()=>$('#dialog').close(),menu:()=>$('.sidebar').classList.toggle('open'),service:serviceModal,project:projectModal
};
document.addEventListener('click',e=>{if(e.button!==0)return;if(!e.target.closest('.letter-more'))document.querySelectorAll('.letter-more[open]').forEach(menu=>menu.open=false);if(!e.target.closest('.project-menu'))document.querySelectorAll('.project-menu[open]').forEach(menu=>menu.open=false);if(!e.target.closest('.settings-menu'))closeSettingsMenu();const b=e.target.closest('[data-action]');if(b?.closest('.settings-dropdown'))closeSettingsMenu();if(!b)return;const projectMenu=b.closest('.project-menu');if(projectMenu)projectMenu.open=false;if(b.dataset.action==='letter-ui'){handleLetters(b);return}const f=actions[b.dataset.action];if(f)f(b)});
document.addEventListener('compositionstart',e=>{if(e.target.id==='letter-agreement-search')e.target.dataset.composing='true'});
document.addEventListener('compositionend',e=>{if(e.target.id==='letter-agreement-search'){delete e.target.dataset.composing;searchLetterAgreements(e.target.value)}});
document.addEventListener('click',e=>{if(e.target.closest('#letter-agreement-search-clear')){const input=document.querySelector('#letter-agreement-search');input.value='';searchLetterAgreements('');input.focus()}});
document.addEventListener('input',e=>{if(e.target.id==='letter-agreement-search'&&!e.isComposing)searchLetterAgreements(e.target.value)});
document.addEventListener('change', event => {
 const input = event.target;
 if (input.id === 'project-select' && input.value) {
   $('#dialog').close();
   switchProject(input.value);
 }
 if (input.id === 'route-select') {
   routeId = input.value;
   persist();
   render();
   switchProjectModal();
 }
});
window.addEventListener('hashchange',()=>{const p=location.hash.slice(1);if(Object.hasOwn(pageNames,p)&&p!==page){page=p;render()}});
let databaseSync;
function queueWorkspace(){databaseSync?.enqueue(projectRecords(rememberProject(projects,context,routeId,selected),deletedProjects,localStorage));}
async function saveWorkspace(){queueWorkspace();await databaseSync?.flush();}
async function loadDatabaseWorkspace(){
 try{
  databaseSync=createDatabaseSync({request,storage:localStorage,onStatus:status=>{const label=document.querySelector('#database-save-state');if(label)label.textContent=({saving:'正在保存',saved:'已保存到数据库',error:'数据库保存失败',local:'本机文件模式'})[status]||''},onError:error=>toast(error.message)});
  const activeKey=projectKey(context),records=await databaseSync.load(projectRecords(projects,deletedProjects,localStorage));
  if(!records)return;
  projects=records.filter(r=>!r.hidden&&!r.deleted).map(r=>r.entry);deletedProjects=records.filter(r=>!r.hidden&&r.deleted).map(r=>r.entry);
  for(const record of records.filter(r=>!r.hidden))for(const [id,state] of Object.entries(record.workingCopies||{}))localStorage.setItem('tx-letters-v2-'+record.entry.context.project.id+'-'+record.entry.context.project.version+'-'+id,JSON.stringify({...state,importToken:crypto.randomUUID()}));
  const activeProject=projects.find(p=>p.key===activeKey);
  if(activeProject){context=clone(activeProject.context);routeId=activeProject.routeId;selected=activeProject.selected;projectImported=true;}
  else if(context.project.id){context=emptyWorkspace();routeId='';selected=[];projectImported=false;}
  const remote=await request('/api/v1/tasks');tasks=remote.tasks;persist();render();
 }catch(error){toast('数据库资料未加载：'+error.message+'。当前输入仍保留在浏览器中');}
}
attachDialogBackdropClose($('#dialog'));
render();
loadDatabaseWorkspace();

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
