import {caseGroups,versionLabel,reportKey,workspaceProject} from './selection.mjs';
import {reader} from './reader.mjs';
import {reportPages} from '../../modules/registry.mjs';
const groups = {...Object.fromEntries(Object.entries(reportPages).map(([id,page])=>[id,page.title])), assembly:'综合报告'};
const chapters = {...Object.fromEntries(Object.entries(reportPages).map(([id,page])=>[id,page.chapters])), assembly:'三个智能体合册'};
const stages = {queued:'排队中',planning_routes:'规划器正在求解候选线路',running:'生成中',loading:'读取地图',extracting_facts:'核查地物与区划',generating_figures:'绘制路径图',writing:'撰写路径描述',rendering:'排版',running_agents:'生成章节',quality_review:'审阅成稿',reviewing_reports:'审阅成稿',completed:'生成完成',review_required:'审阅未通过',failed:'生成失败',interrupted:'服务中断',cancelled:'已取消',cancelling:'取消中'};
const shared = !!document.body.dataset.workspaceAccount;
let project = workspaceProject();
let generation = 0;
function scoped(storage) {
  return {getItem:k=>storage.getItem(reportKey(project,k)),setItem:(k,v)=>storage.setItem(reportKey(project,k),v),removeItem:k=>storage.removeItem(reportKey(project,k))};
}
const localStorage=scoped(window.localStorage), sessionStorage=scoped(window.sessionStorage);
const slot = 'road-description.kml.jobs.v1';
let ids;
let jobs = new Map(), listLoaded=false, listError='';
const validJob=id=>typeof id==='string'&&/^[a-f0-9]{32}$/.test(id);
try {const cache=JSON.parse(localStorage.getItem(slot));ids=Array.isArray(cache)?cache.filter(validJob):[];}catch{ids=[];}
const params=new URL(location.href).searchParams;
let requested=validJob(params.get('job'))?params.get('job'):null;
const lastTask=sessionStorage.getItem('rd-active');
let selected=requested||(validJob(lastTask)?lastTask:ids[0]), job, error='', timer, seq=0;
const escape = t => String(t??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const section = () => location.hash.slice(1)||(shared?'overview':'comparison');
const escUrl = name => name.split('/').map(encodeURIComponent).join('/');
async function request(url,options) {
  const response=await fetch(url,options);
  if(shared && response.status===401){location.reload();throw new Error('登录已过期，请重新登录工作台');}
  const body=await response.json().catch(()=>({}));
  if(!response.ok) throw new Error(body.error || '服务请求失败（HTTP '+response.status+'）');
  return body;
}
let importView=0;
function form() {
  if(shared && !project.id){document.querySelector('[data-action=manage-projects]')?.click();return;}
  const form=dialog.querySelector('form');
  ++importView;
  form.reset();
  dialog.querySelector('[role=alert]').textContent='';
  dialog.querySelector('[data-owner]').textContent=JSON.parse(document.body.dataset.workspaceProject||'{}').name||'';
  dialog.showModal();
}
function taskUrl(id,page){
  const url=new URL(location.href);
  for(const key of ['doc','at','chapter'])url.searchParams.delete(key);
  if(id)url.searchParams.set('job',id);else url.searchParams.delete('job');
  url.hash=page;
  return url;
}
function enterTask(id,page=section()){
  if(!validJob(id))return;
  sessionStorage.setItem('rd-active',id);
  sessionStorage.removeItem('rd-demo');
  location.assign(taskUrl(id,page).href);
}
function card(key) {
  const files=job?.groups[key]||[];
  const links=files.map(name=>{
    const ext=name.split('.').pop().toUpperCase();
    const label=key==='compliance'?escape(name.split('/').at(-1).replace(/_路径合规性分析\.(pdf|docx)$/,'')+' '):'';
    const url='/api/reports/'+selected+'/files/'+escUrl(name.replace(/^路径方案描述_联调样章\./,'路径描述.'));
    const preview=ext==='PDF'?'<a class="rd-file rd-preview" href="'+url+'?view=1#zoom=page-width" target="_blank" rel="noopener">'+label+'预览 PDF</a>':'';
    return preview+'<a class="rd-file" href="'+url+'" download>'+label+ext+' ↓</a>';
  }).join('');
  return '<article class="rd-card"><h3>'+groups[key]+'</h3><small>'+chapters[key]+'</small><div>'+ ((key!==section()&&files.length?'<a class="rd-file" href="'+escape(taskUrl(selected,key).href)+'">阅读'+groups[key]+' →</a>':'')+(links||'<span>暂无成稿</span>'))+'</div></article>';
}
function historyLabel(id) {
  const item = jobs.get(id);
  if (!item) return '任务 ' + id.slice(0,8);
  return [item.title, versionLabel(item), stages[item.status] || item.status].filter(Boolean).join(' · ');
}
function deliveryPanel() {
  const files = job?.groups?.assembly || [];
  const pdf = files.find(f=>f.endsWith('.pdf')), word = files.find(f=>f.endsWith('.docx'));
  if (!pdf || !word) return '';
  const base = '/api/reports/'+selected+'/files/';
  const review = job.review;
  let note = '分册与合册已生成';
  if (review?.status==='passed') note = '成稿审阅已通过';
  else if (review) note = '审阅未通过 · '+review.failed+' 项审阅调用失败，'+review.blocking+' 项审阅有阻断意见';
  else if (job.status==='running') note = '合册可读，任务仍在运行';
  else if (job.status==='review_required') note = '审阅未通过';
  const notes=review?.notes||[];
  const reviewNotes=notes.length?'<details class="rd-review-notes"><summary>审阅意见（'+notes.length+'）</summary><ul>'+
    notes.map(n=>'<li><strong>'+escape(n.source)+' · '+escape(({blocking:'阻断项',failed:'调用失败',minor:'一般建议'})[n.level]||'审阅意见')+'</strong><p>'+escape(n.text)+'</p></li>').join('')+'</ul></details>':'';
  let reviewed='';
  if(job.reviewed_book){
    const edition=encodeURIComponent(job.reviewed_book.edition),path='/api/kml-jobs/'+selected+'/document/description/book-';
    reviewed='<div class="rd-reviewed"><strong>审校合册</strong><small>已汇入 '+job.reviewed_book.applied+' 段修订正文</small>'+
      '<a href="'+path+'pdf?edition='+edition+'&amp;view=1" target="_blank" rel="noopener">打开审校 PDF ↗</a>'+
      '<a href="'+path+'docx?edition='+edition+'">下载审校合册 Word</a></div>';
  }
  return '<section class="rd-delivery" aria-label="完整报告"><div><h2>完整报告</h2><p>'+escape(note)+'</p></div><div class="rd-delivery-links"><a href="'+base+escUrl(pdf)+'?view=1" target="_blank" rel="noopener">打开原稿 PDF ↗</a><a href="'+base+escUrl(word)+'" download>下载原稿 Word</a></div></section>'+reviewNotes+reviewed+
    '<details class="rd-book"><summary>在线阅读合册</summary><div class="rd-book-body"></div></details>';
}
function drawProjectCases(main){
  const panel=main.querySelector('[data-project-cases]');
  if(!panel)return;
  const rows=[...caseGroups(jobs.values())].map(([caseId,versions])=>{
    const item=versions[0],id=item.id;
    const link=v=>'<a href="'+escape(taskUrl(v.id,'comparison').href)+'">'+escape(versionLabel(v))+' · '+escape(stages[v.status]||v.status)+'</a>';
    const history=versions.length>1?'<details><summary>生成记录（'+versions.length+'）</summary>'+versions.map(v=>'<p>'+link(v)+'</p>').join('')+'</details>':'';
    const names=(item.routes||[]).map(r=>r.name||({upper:'北方案',lower:'南方案'})[r.id]).filter(Boolean);
    return '<tr><th scope="row"><a href="'+escape(taskUrl(id,'comparison').href)+'">'+escape(item.title||'线路案例')+'</a><small class="rd-case-id">案例 '+escape(caseId.slice(0,8))+'</small>'+history+'</th><td>'+escape(names.join('、')||'—')+'</td><td>'+escape(stages[item.status]||item.status)+'</td></tr>';
  }).join('');
  const html=rows?(listError?'<p role="alert">'+escape(listError)+'</p>':'')+'<table><thead><tr><th>案例名称</th><th>线路方案</th><th>报告状态</th></tr></thead><tbody>'+rows+'</tbody></table>':'<p>'+escape(listError||(listLoaded?'当前工程暂无线路案例。':'正在读取案例…'))+'</p>';
  if(panel.dataset.content!==html){panel.innerHTML=html;panel.dataset.content=html;}
  main.querySelector('[data-case-import]').onclick=form;
  main.querySelector('[data-list]').onclick=restore;
}
function draw(){
  const main=document.querySelector('#app main');
  const top=document.querySelector('.top-tools');
  if(shared && main && section()==='overview'){drawProjectCases(main);return;}
  if(!main || !top || !(Object.hasOwn(groups,section()) || (section()==='overview' && !shared)))return;
  if(!top.querySelector('.rd-import')){
    const b=document.createElement('button');b.className='primary rd-import';b.textContent='导入多方案';b.onclick=form;top.prepend(b);
  }
  if(!selected){
    if(listLoaded&&!sessionStorage.getItem('rd-demo')){
      const message=listError||(shared&&!project.id?'请先选择工程，再查看或导入路径案例。':'当前工程暂无路径案例，可导入多条线路或归入已有案例。');
      if(main.dataset.rdEmpty!==message||!main.querySelector('.rd-empty')){
        main.dataset.rdEmpty=message;
        const emptyState='<p>'+escape(message)+'</p><div class="rd-actions">'+(shared&&!project.id?
          '<button data-action="manage-projects">选择工程</button>':
          '<button data-new>导入多方案</button>'+(shared?'<button data-attach-case>归入已有案例</button>':'')+'<button data-list>刷新案例</button>'+(shared?'<button data-action="nav" data-page="overview">查看工程总览</button>':''))+'</div>';
        const page=reportPages[section()];
        main.innerHTML=page ? page.render({
          stateClass:'rd-empty', projectTitle:'', history:'', emptyState, status:'', delivery:'', error:'',
          reader:'', filesAttributes:'hidden', cards:'', preview:'', evidence:'', map:'', actions:''
        }) : '<section class="rd-report rd-empty"><h1>路径报告工作台</h1>'+emptyState+'</section>';
        main.querySelector('[data-attach-case]')?.addEventListener('click',attachCase);
        main.querySelector('[data-new]')?.addEventListener('click',form);
        main.querySelector('[data-list]')?.addEventListener('click',restore);
        main.querySelector('[data-original]')?.addEventListener('click',()=>{if(shared){location.hash='overview';return;}sessionStorage.setItem('rd-demo','1');location.reload();});
      }
    }
    return;
  }
  const key=section();
  const visible=key==='overview'?['description','comparison','compliance']:[key];
  const status=job?.status==='running'?(stages[job.stage]||'生成中'):(stages[job?.status]||'读取任务');
  const title=job?.title||'多方案路径报告';
  const history=ids.map(id=>'<option value="'+escape(id)+'" '+(id===selected?'selected':'')+'>'+escape(historyLabel(id))+'</option>').join('');
  const current=job?.active?.replace('route_','');
  const canCancel=['running','queued'].includes(job?.status);
  const canRegenerate=['failed','interrupted','cancelled','review_required'].includes(job?.status);
  const selectedRoute = job?.routes?.find(r=>r.id===job.recommended_scheme_id);
  const onlyWinner = selectedRoute && ['description','compliance'].includes(key);
  const visibleRoutes = onlyWinner ? [selectedRoute] : job?.routes||[];
  const winnerName = selectedRoute?.name || ({upper:'北方案',lower:'南方案'})[selectedRoute?.id];
  const summaries=(job?.summary||[]).filter(r=>!onlyWinner || r.name===winnerName).map(r=>'<tr><th>'+escape(r.name)+'</th><td>'+r.km.toFixed(3)+' km</td><td>'+r.tortuosity.toFixed(3)+'</td><td>'+escape(r.counties.join('、'))+'</td></tr>').join('');
  const evidence=summaries?'<section class="rd-evidence"><h3>沿线路径</h3><table><thead><tr><th>方案</th><th>长度</th><th>曲折系数</th><th>行经县区</th></tr></thead><tbody>'+summaries+'</tbody></table></section>':'';
  const mapTypes=Object.entries(job?.basemaps||{}).filter(([,n])=>n>0).map(([k,n])=>(k==='satellite_map'?'卫星底图':'GIS 矢量底图')+' '+n+' 幅').join('，');
  const map=!onlyWinner&&job?.has_map?'<details class="rd-map"><summary>查看各方案与敏感区叠加图</summary>'+(mapTypes?'<p>'+mapTypes+'</p>':'')+'<a href="/api/kml-jobs/'+selected+'/map" target="_blank" rel="noopener"><img loading="lazy" src="/api/kml-jobs/'+selected+'/map" alt="各方案与沿线敏感区叠加图"></a></details>':'';
  const page=reportPages[key];
  const previewRows=job?.previews?.[key]||[];
  const preview=previewRows.length?'<section class="rd-evidence"><h3>'+groups[key]+'摘要</h3><table><thead><tr>'+(key==='comparison'?['指标',...(job.routes||[]).map(r=>r.name||(r.id==='upper'?'北方案':'南方案'))]:page.summaryColumns).map(h=>'<th>'+escape(h)+'</th>').join('')+'</tr></thead><tbody>'+previewRows.map(row=>'<tr>'+row.map(cell=>'<td>'+escape(cell)+'</td>').join('')+'</tr>').join('')+'</tbody></table></section>':'';
  const hasReader=key!=='overview'&&key!=='assembly'&&job?.groups[key]?.length;
  const metrics=visibleRoutes.map(r=>'<div class="route-metric"><small>'+(selectedRoute===r?'推荐 · ':'')+escape(r.name||(r.id==='upper'?'北方案':'南方案'))+'长度</small><div><b>'+r.km.toFixed(3)+'</b> <span>km</span></div></div>').join('');
  const slots={
    stateClass:'', projectTitle:escape(title), emptyState:'',
    history:'<select aria-label="切换工程内案例" id="rd-history">'+history+'</select>',
    status:'<div class="rd-status" role="status"><div class="route-status"><small>报告状态</small><strong>'+escape(status)+'</strong>'+escape(groups[current]||'')+'</div>'+metrics+'</div>',
    delivery:deliveryPanel(),
    error:(error||listError||job?.error?'<p role="alert">'+escape(error||listError||job.error)+'</p>':'')+
      (error?'<button id="rd-retry">重新读取任务</button>':''),
    reader:hasReader?'<div id="rd-reading"></div>':'', filesAttributes:hasReader?'':'open',
    cards:visible.map(card).join(''), preview, evidence, map,
    actions:'<div class="rd-actions"><a href="/api/reports/'+selected+'/log" target="_blank" rel="noopener">查看任务日志</a>'+(canCancel?'<button id="rd-cancel">取消生成</button>':'')+
      (canRegenerate?'<button id="rd-regenerate">'+(job.retry_requires_planner?'重新规划并生成报告':'使用原线路重新生成')+'</button>':'')+(shared&&project.id?'<button data-attach-case>归入已有案例</button>':'')+'<button data-list>刷新案例</button><button id="rd-demo">返回项目总览</button></div>'
  };
  const html=page ? page.render(slots,job) :
    '<section class="rd-report"><header><div><p>'+slots.projectTitle+'</p><h1>'+escape(groups[key]||'报告总览')+'</h1></div>'+slots.history+'</header>'+
    slots.status+slots.delivery+slots.error+'<div class="rd-grid">'+slots.cards+'</div>'+evidence+map+slots.actions+'</section>';
  if(main.dataset.rdContent===html && main.querySelector('.rd-report'))return;
  const sameReport = main.dataset.rdView === selected+'/'+key;
  const previousReader = sameReport && main.querySelector('#rd-reading');
  const previousBook = sameReport && main.querySelector('.rd-book');
  main.dataset.rdContent=html;
  main.dataset.rdView=selected+'/'+key;
  main.innerHTML=html;
  const host=main.querySelector('#rd-reading');
  if(hasReader && host){
    if(previousReader) host.replaceWith(previousReader);
    else reader(host,selected,key,visibleRoutes);
  }
  const book=main.querySelector('.rd-book');
  if(book && previousBook) book.replaceWith(previousBook);
  else if(book) book.ontoggle=()=>{
    if(book.open && !book.dataset.loaded){
      book.dataset.loaded='1';
      reader(book.querySelector('.rd-book-body'),selected,'assembly');
    }
  };
  if(book && new URL(location.href).searchParams.get('doc')==='assembly')book.open=true;
  const indicator=document.querySelector('.sys-status');if(indicator)indicator.innerHTML='<span class="dot"></span>报告工作空间<small>已连接当前报告任务</small>';
  main.querySelector('#rd-history')?.addEventListener('change',e=>enterTask(e.target.value));
  main.querySelector('#rd-demo')?.addEventListener('click',()=>{
    if(shared){document.querySelector('.sidebar [data-page=overview]')?.click();return;}
    sessionStorage.setItem('rd-active',selected);
    sessionStorage.setItem('rd-demo','1');
    location.assign(taskUrl(null,section()).href);
  });
  main.querySelector('[data-attach-case]')?.addEventListener('click',attachCase);
  main.querySelector('[data-list]')?.addEventListener('click',restore);
  page?.mount?.(main,job);
  const retry=main.querySelector('#rd-retry');if(retry)retry.onclick=refresh;
  const regenerate=main.querySelector('#rd-regenerate');
  if(regenerate)regenerate.onclick=async()=>{
    const message=job.retry_requires_planner?'将按本案例的起终点和走廊参数重新调用规划器，取得方案后生成报告。继续？':'将使用原案例线路和地图，以当前服务的模型配置创建新任务，重新生成报告并消耗 Token。继续？';
    if(!window.confirm(message))return;
    const sourceId=selected,sourceProject=project;
    regenerate.disabled=true;
    try{
      const result=await request('/api/kml-jobs/'+sourceId+'/retry',{method:'POST'});
      if(sourceProject===project&&sourceId===selected)enterTask(result.id);
    }catch(e){error=e.message;draw();}finally{regenerate.disabled=false;}
  };
  const cancel=document.querySelector('#rd-cancel');if(cancel)cancel.onclick=async()=>{try{await request('/api/reports/'+selected+'/cancel',{method:'POST'});refresh();}catch(e){error=e.message;draw();}};
}
async function refresh(){
  clearTimeout(timer);
  const version=++seq;
  if(!selected){draw();return;}
  try {
    const result=await request('/api/kml-jobs/'+selected);
    if(version!==seq)return;
    if(shared && ((result.project_id||'')!==(project.id||'') || (result.project_version||'')!==(project.version||''))){
      ids=ids.filter(id=>id!==selected);
      localStorage.setItem(slot,JSON.stringify(ids));sessionStorage.removeItem('rd-active');
      requested=null;selected=null;job=null;error='';listLoaded=true;
      listError='此报告属于其他工程或版本，请在工程管理中切换，或刷新当前工程的任务列表。';
      history.replaceState(history.state,'',taskUrl(null,section()));
      draw();return;
    }
    job=result;error='';sessionStorage.setItem('rd-active',selected);
    const entry=jobs.get(selected);
    jobs.set(selected,{...entry,id:selected,title:job.title,status:job.status,created_at:job.created_at||entry?.created_at||''});
  } catch(e){if(version!==seq)return;error=e.message;}
  draw();
  if(['queued','running','cancelling'].includes(job?.status)) timer=setTimeout(refresh,2500);
}
const dialog=document.createElement('dialog');
dialog.id='route-import';dialog.className='modal';
dialog.innerHTML='<form><div class="modal-head"><h2>导入多方案</h2></div><div class="modal-body"><p data-owner></p><label class="field"><span>案例名称</span><input name="caseName" maxlength="100" required placeholder="例如：大埔三方案比选"></label><label class="field"><span>方案线路文件</span><input type="file" multiple required name="routes" accept=".kml,.json,.geojson"></label><p>选择同一起终点的 2 至 6 个文件，文件名作为方案名。支持 KML 或 WGS84 经纬度的 GeoJSON LineString，每个文件一条线，最大 2 MB。相同线位可以分别导入，比较报告会标明重合。</p><p role="alert"></p></div><div class="modal-footer"><button type="button" id="rd-close">关闭</button><button type="submit" class="primary">导入并生成报告</button></div></form>';
const attachDialog=document.createElement('dialog');
attachDialog.className='modal';
document.body.append(attachDialog);
async function attachCase(){
  if(!project.id)return;
  const scope=project;
  attachDialog.innerHTML='<form><div class="modal-head"><h2>归入已有案例</h2></div><div class="modal-body"><p></p><label class="field"><span>未归档案例</span><select required id="rd-legacy-case"></select></label><p role="status">读取中…</p></div><div class="modal-footer"><button type="button">取消</button><button id="rd-attach-confirm" class="primary" disabled>归入当前工程</button></div></form>';
  attachDialog.querySelector('p').textContent=scope.name+' · '+scope.version;
  attachDialog.querySelector('[type=button]').onclick=()=>attachDialog.close();
  const select=attachDialog.querySelector('select'),status=attachDialog.querySelector('[role=status]'),confirm=attachDialog.querySelector('#rd-attach-confirm');
  attachDialog.showModal();
  try{
    const list=await request('/api/kml-jobs/recent?projectId=&projectVersion=');
    if(scope!==project||!select.isConnected)return;
    select.replaceChildren(...[...caseGroups(list.jobs)].map(([id,versions])=>new Option([versions[0].title,id.slice(0,8),versions.length+' 次生成'].join(' · '),versions[0].id)));
    status.textContent=list.jobs.length?'选中后将整组方案及报告归入本工程版本。':'没有未归档案例。';
    confirm.disabled=!list.jobs.length;
  }catch(e){status.textContent=e.message;}
  attachDialog.querySelector('form').onsubmit=async e=>{
    e.preventDefault();confirm.disabled=true;
    try{
      await request('/api/kml-jobs/'+select.value+'/project',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({projectId:scope.id,projectVersion:scope.version,projectGeneration:scope.generation})});
      if(scope===project){attachDialog.close();enterTask(select.value);}
    }catch(e){status.textContent=e.message;confirm.disabled=false;}
  };
}
document.body.append(dialog);
dialog.querySelector('#rd-close').onclick=()=>dialog.close();
dialog.querySelector('form').onsubmit=async e=>{
  e.preventDefault();const button=dialog.querySelector('[type=submit]');button.disabled=true;
  const submittedProject=project, view=importView;
  try {
    const files=new FormData(e.target);
    if(files.getAll('routes').length<2||files.getAll('routes').length>6)throw Error('请选择 2 至 6 个线路文件');
    if(project.id){files.set('projectId',project.id);files.set('projectVersion',project.version);if(project.generation)files.set('projectGeneration',project.generation);}
    const data=await request('/api/kml-jobs',{method:'POST',body:files});
    if(project!==submittedProject)return;
    if(!dialog.open||view!==importView){restore();return;}
    ids=[data.id,...ids];localStorage.setItem(slot,JSON.stringify(ids));dialog.close();enterTask(data.id,section()==='overview'?'comparison':section());
  }catch(err){if(view===importView)dialog.querySelector('[role=alert]').textContent=err.message;}finally{button.disabled=false;}
};
if(requested)sessionStorage.removeItem('rd-demo');
else if(sessionStorage.getItem('rd-demo'))selected=null;
const app=document.querySelector('#app');
new MutationObserver(()=>{draw();const top=document.querySelector('.top-tools');if(!shared&&!selected&&ids.length&&top?.querySelector('.rd-import')&&!top.querySelector('.rd-return')){const b=document.createElement('button');b.className='rd-return';b.textContent='查看报告任务';b.onclick=()=>{const last=sessionStorage.getItem('rd-active');enterTask(validJob(last)?last:ids[0]);};top.prepend(b);}
 if(selected && top?.querySelector('.rd-import')){top.querySelector('.rd-return')?.remove();for(const b of top.querySelectorAll('.project-switch,.demo-badge,.header-clock'))b.hidden=true;}
}).observe(app,{childList:true,subtree:true});
window.addEventListener('popstate',()=>{
  const id=new URL(location.href).searchParams.get('job');
  if(validJob(id)&&id!==selected&&id!==requested)location.reload();
});
document.addEventListener('rd-imported-case',({detail})=>{
  if(detail.projectId!==project.id||detail.projectVersion!==project.version)return;
  clearTimeout(timer);++seq;
  selected=detail.id;requested=selected;job=null;
  history.replaceState(history.state,'',taskUrl(selected,section()));
  restore();
});
document.addEventListener('rd-revision-change',e=>{if(e.detail===selected)refresh();});
async function restore(){
  const current=++generation;
  if(shared && !project.id){
    ids=[];selected=null;job=null;listLoaded=true;
    if(requested)listError='无法定位链接中的案例所属工程。请先选择工程，必要时通过「归入已有案例」关联历史报告。';
    draw();return;
  }
  try{
    const query=shared?'?'+new URLSearchParams({projectId:project.id||'',projectVersion:project.version||''}):'';
    const result=await request('/api/kml-jobs/recent'+query);
    if(current!==generation)return;
    listError='';jobs=new Map((result.jobs||[]).map(item=>[item.id,item]));
    ids=result.ids;localStorage.setItem(slot,JSON.stringify(ids));
    if(requested&&!ids.includes(requested)){
      selected=null;job=null;listLoaded=true;
      listError='链接中的案例不存在或尚未归入当前工程。可返回项目总览选择已有案例，或将历史案例归入本工程。';
      draw();return;
    }
    if(!ids.includes(selected)&&!sessionStorage.getItem('rd-demo')) selected=(result.jobs||[]).find(item=>item.has_report)?.id || ids[0];
  }catch(e){if(current!==generation)return;listError='无法读取任务列表：'+e.message;}
  listLoaded=true;
  if(selected)sessionStorage.setItem('rd-active',selected);
  if(selected && !requested && Object.hasOwn(groups,section()))history.replaceState(history.state,'',taskUrl(selected,section()));
  draw();refresh();
}
restore();

document.addEventListener('workspace-project',event=>{
  project=event.detail;
  if(dialog.open)dialog.close();
  clearTimeout(timer);
  ++seq;
  ids=[];jobs.clear();job=null;requested=null;selected=sessionStorage.getItem('rd-active');error='';listError='';listLoaded=false;
  if(attachDialog.open)attachDialog.close();
  history.replaceState(history.state,'',taskUrl(null,section()));
  restore();
});
