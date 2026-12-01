import {reader} from './reader.mjs';
import {reportPages} from '../../modules/registry.mjs';
const groups = {...Object.fromEntries(Object.entries(reportPages).map(([id,page])=>[id,page.title])), assembly:'综合报告'};
const chapters = {...Object.fromEntries(Object.entries(reportPages).map(([id,page])=>[id,page.chapters])), assembly:'三个智能体合册'};
const stages = {queued:'排队中',running:'生成中',loading:'读取地图',extracting_facts:'核查地物与区划',generating_figures:'绘制路径图',writing:'撰写路径描述',rendering:'排版',running_agents:'生成章节',quality_review:'审阅成稿',reviewing_reports:'审阅成稿',completed:'生成完成',review_required:'待复核',failed:'生成失败',interrupted:'服务中断',cancelled:'已取消',cancelling:'取消中'};
const shared = !!document.body.dataset.workspaceAccount;
let project = JSON.parse(document.body.dataset.workspaceProject || '{}');
let generation = 0;
function scoped(storage) {
  const prefix = () => shared ? JSON.stringify([document.body.dataset.workspaceAccount,project.id,project.version])+':' : '';
  return {getItem:k=>storage.getItem(prefix()+k),setItem:(k,v)=>storage.setItem(prefix()+k,v),removeItem:k=>storage.removeItem(prefix()+k)};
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
function form() {
  const dialog=document.querySelector('#route-import');
  dialog.querySelector('form').reset();
  dialog.querySelector('[role=alert]').textContent='';
  dialog.showModal();
}
function taskUrl(id,page){
  const url=new URL(location.href);
  for(const key of ['doc','at','chapter'])url.searchParams.delete(key);
  if(id)url.searchParams.set('job',id);else url.searchParams.delete('job');
  url.hash=page;
  return url;
}
function enterTask(id){
  if(!validJob(id))return;
  sessionStorage.setItem('rd-active',id);
  sessionStorage.removeItem('rd-demo');
  location.assign(taskUrl(id,section()).href);
}
function card(key) {
  const files=job?.groups[key]||[];
  const links=files.map(name=>{
    const ext=name.split('.').pop().toUpperCase();
    const label=key==='compliance'? (name.includes('/upper/')?'北方案 ':'南方案 '):'';
    const url='/api/reports/'+selected+'/files/'+escUrl(name);
    const preview=ext==='PDF'?'<a class="rd-file rd-preview" href="'+url+'?view=1#zoom=page-width" target="_blank" rel="noopener">'+label+'预览 PDF</a>':'';
    return preview+'<a class="rd-file" href="'+url+'" download>'+label+ext+' ↓</a>';
  }).join('');
  return '<article class="rd-card"><h3>'+groups[key]+'</h3><small>'+chapters[key]+'</small><div>'+ ((key!==section()&&files.length?'<a class="rd-file" href="'+escape(taskUrl(selected,key).href)+'">阅读'+groups[key]+' →</a>':'')+(links||'<span>暂无成稿</span>'))+'</div></article>';
}
function historyLabel(id) {
  const item = jobs.get(id);
  if (!item) return '任务 ' + id.slice(0,8);
  const date = (item.created_at||'').slice(5,16).replace('T',' ');
  return [date, item.title, stages[item.status] || item.status].filter(Boolean).join(' · ');
}
function deliveryPanel() {
  const files = job?.groups?.assembly || [];
  const pdf = files.find(f=>f.endsWith('.pdf')), word = files.find(f=>f.endsWith('.docx'));
  if (!pdf || !word) return '';
  const base = '/api/reports/'+selected+'/files/';
  const review = job.review;
  let note = '分册与合册已生成';
  if (review?.status==='passed') note = '成稿审阅已通过';
  else if (review) note = '待复核 · '+review.failed+' 项审阅调用失败，'+review.blocking+' 项审阅有阻断意见';
  else if (job.status==='running') note = '合册可读，任务仍在运行';
  else if (job.status==='review_required') note = '待复核';
  let reviewed='';
  if(job.reviewed_book){
    const edition=encodeURIComponent(job.reviewed_book.edition),path='/api/kml-jobs/'+selected+'/document/description/book-';
    reviewed='<div class="rd-reviewed"><strong>审校合册</strong><small>已汇入 '+job.reviewed_book.applied+' 段修订正文</small>'+
      '<a href="'+path+'pdf?edition='+edition+'&amp;view=1" target="_blank" rel="noopener">打开审校 PDF ↗</a>'+
      '<a href="'+path+'docx?edition='+edition+'">下载审校合册 Word</a></div>';
  }
  return '<section class="rd-delivery" aria-label="完整报告"><div><h2>完整报告</h2><p>'+escape(note)+'</p></div><div class="rd-delivery-links"><a href="'+base+escUrl(pdf)+'?view=1" target="_blank" rel="noopener">打开原稿 PDF ↗</a><a href="'+base+escUrl(word)+'" download>下载原稿 Word</a></div></section>'+reviewed+
    '<details class="rd-book"><summary>在线阅读合册</summary><div class="rd-book-body"></div></details>';
}
function draw(){
  const main=document.querySelector('#app main');
  const top=document.querySelector('.top-tools');
  if(!main || !top || !(Object.hasOwn(groups,section()) || (section()==='overview' && !shared)))return;
  if(!top.querySelector('.rd-import')){
    const b=document.createElement('button');b.className='primary rd-import';b.textContent='导入南北方案';b.onclick=form;top.prepend(b);
  }
  if(!selected){
    if(listLoaded&&!sessionStorage.getItem('rd-demo')){
      const message=listError||'暂无报告任务，导入同一工程的南北方案 KML 后即可生成。';
      if(main.dataset.rdEmpty!==message||!main.querySelector('.rd-empty')){
        main.dataset.rdEmpty=message;
        const emptyState='<p>'+escape(message)+'</p><div class="rd-actions"><button data-new>导入南北方案</button><button data-list>刷新任务列表</button><button data-original>打开原工作空间</button></div>';
        const page=reportPages[section()];
        main.innerHTML=page ? page.render({
          stateClass:'rd-empty', projectTitle:'', history:'', emptyState, status:'', delivery:'', error:'',
          reader:'', filesAttributes:'hidden', cards:'', preview:'', evidence:'', map:'', actions:''
        }) : '<section class="rd-report rd-empty"><h1>路径报告工作台</h1>'+emptyState+'</section>';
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
  const title=job?.title||'南北方案报告';
  const history=ids.map(id=>'<option value="'+escape(id)+'" '+(id===selected?'selected':'')+'>'+escape(historyLabel(id))+'</option>').join('');
  const current=job?.active?.replace('route_','');
  const canCancel=['running','queued'].includes(job?.status);
  const canRegenerate=['failed','interrupted','cancelled','review_required'].includes(job?.status);
  const summaries=(job?.summary||[]).map(r=>'<tr><th>'+escape(r.name)+'</th><td>'+r.km.toFixed(3)+' km</td><td>'+r.tortuosity.toFixed(3)+'</td><td>'+escape(r.counties.join('、'))+'</td></tr>').join('');
  const evidence=summaries?'<section class="rd-evidence"><h3>沿线路径</h3><table><thead><tr><th>方案</th><th>长度</th><th>曲折系数</th><th>行经县区</th></tr></thead><tbody>'+summaries+'</tbody></table></section>':'';
  const map=job?.has_map?'<details class="rd-map"><summary>查看南北方案与敏感区叠加图</summary><a href="/api/kml-jobs/'+selected+'/map" target="_blank" rel="noopener"><img loading="lazy" src="/api/kml-jobs/'+selected+'/map" alt="南北方案与沿线敏感区叠加图"></a></details>':'';
  const page=reportPages[key];
  const previewRows=job?.previews?.[key]||[];
  const preview=previewRows.length?'<section class="rd-evidence"><h3>'+groups[key]+'摘要</h3><table><thead><tr>'+page.summaryColumns.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+previewRows.map(row=>'<tr>'+row.map(cell=>'<td>'+escape(cell)+'</td>').join('')+'</tr>').join('')+'</tbody></table></section>':'';
  const hasReader=key!=='overview'&&key!=='assembly'&&job?.groups[key]?.length;
  const metrics=(job?.routes||[]).map(r=>'<div class="route-metric"><small>'+(r.id==='upper'?'北方案':'南方案')+'长度</small><div><b>'+r.km.toFixed(3)+'</b> <span>km</span></div></div>').join('');
  const slots={
    stateClass:'', projectTitle:escape(title), emptyState:'',
    history:'<select aria-label="切换报告任务" id="rd-history">'+history+'</select>',
    status:'<div class="rd-status" role="status"><div class="route-status"><small>报告状态</small><strong>'+escape(status)+'</strong>'+escape(groups[current]||'')+'</div>'+metrics+'</div>',
    delivery:deliveryPanel(),
    error:(error||job?.error?'<p role="alert">'+escape(error||job.error)+'</p>':'')+
      (error?'<button id="rd-retry">重新读取任务</button>':''),
    reader:hasReader?'<div id="rd-reading"></div>':'', filesAttributes:hasReader?'':'open',
    cards:visible.map(card).join(''), preview, evidence, map,
    actions:'<div class="rd-actions"><a href="/api/reports/'+selected+'/log" target="_blank" rel="noopener">查看任务日志</a>'+(canCancel?'<button id="rd-cancel">取消生成</button>':'')+
      (canRegenerate?'<button id="rd-regenerate">使用原 KML 重新生成</button>':'')+'<button id="rd-demo">返回原工作空间</button></div>'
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
    else reader(host,selected,key);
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
    if(shared){location.hash='overview';return;}
    sessionStorage.setItem('rd-active',selected);
    sessionStorage.setItem('rd-demo','1');
    location.assign(taskUrl(null,section()).href);
  });
  page?.mount?.(main,job);
  const retry=main.querySelector('#rd-retry');if(retry)retry.onclick=refresh;
  const regenerate=main.querySelector('#rd-regenerate');
  if(regenerate)regenerate.onclick=async()=>{
    if(!window.confirm('将使用原南北方案和地图，以当前服务的模型配置创建新任务，重新生成报告并消耗 Token。继续？'))return;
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
      listError='此报告属于其他工程或版本。请进入协议征询函，在工程管理中切换，或刷新当前工程的任务列表。';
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
dialog.innerHTML='<form><div class="modal-head"><h2>导入南北方案</h2></div><div class="modal-body"><p>选择同一工程起终点的两条 KML 线路。提交后将生成路径描述、方案比选和合规分析。</p>'+['upper','lower'].map((id,i)=>'<label class="field"><span>'+(i?'南方案':'北方案')+'路径</span><input type="file" required name="'+id+'" accept=".kml"></label>').join('')+'<small>每个文件限一条连续路线，最大 2 MB。使用当前服务配置的 GIS 地图，需覆盖两条线路。</small><p role="alert"></p></div><div class="modal-footer"><button type="button" id="rd-close">关闭</button><button type="submit" class="primary">导入并生成报告</button></div></form>';
document.body.append(dialog);
dialog.querySelector('#rd-close').onclick=()=>dialog.close();
dialog.querySelector('form').onsubmit=async e=>{
  e.preventDefault();const button=dialog.querySelector('[type=submit]');button.disabled=true;
  const submittedProject=project;
  try {
    const files=new FormData(e.target);
    if(project.id){files.set('projectId',project.id);files.set('projectVersion',project.version);}
    const data=await request('/api/kml-jobs',{method:'POST',body:files});
    if(project!==submittedProject)return;
    ids=[data.id,...ids].slice(0,30);localStorage.setItem(slot,JSON.stringify(ids));dialog.close();enterTask(data.id);
  }catch(err){dialog.querySelector('[role=alert]').textContent=err.message;}finally{button.disabled=false;}
};
if(requested)sessionStorage.removeItem('rd-demo');
else if(sessionStorage.getItem('rd-demo'))selected=null;
const app=document.querySelector('#app');
new MutationObserver(()=>{draw();const top=document.querySelector('.top-tools');if(!selected&&ids.length&&top?.querySelector('.rd-import')&&!top.querySelector('.rd-return')){const b=document.createElement('button');b.className='rd-return';b.textContent='查看报告任务';b.onclick=()=>{const last=sessionStorage.getItem('rd-active');enterTask(validJob(last)?last:ids[0]);};top.prepend(b);}
 if(selected && top?.querySelector('.rd-import')){top.querySelector('.rd-return')?.remove();for(const b of top.querySelectorAll('.project-switch,.demo-badge,.header-clock'))b.hidden=true;}
}).observe(app,{childList:true,subtree:true});
document.addEventListener('rd-revision-change',e=>{if(e.detail===selected)refresh();});
async function restore(){
  const current=++generation;
  try{
    const query=shared?'?'+new URLSearchParams({projectId:project.id||'',projectVersion:project.version||''}):'';
    const result=await request('/api/kml-jobs/recent'+query);
    if(current!==generation)return;
    listError='';jobs=new Map((result.jobs||[]).map(item=>[item.id,item]));
    ids=result.ids;localStorage.setItem(slot,JSON.stringify(ids));
    if(requested&&!ids.includes(requested))ids=[requested,...ids];
    if(!ids.includes(selected)&&!sessionStorage.getItem('rd-demo')) selected=(result.jobs||[]).find(item=>item.has_report)?.id || ids[0];
  }catch(e){if(current!==generation)return;listError='无法读取任务列表：'+e.message;}
  listLoaded=true;
  if(selected && !requested && Object.hasOwn(groups,section()))history.replaceState(history.state,'',taskUrl(selected,section()));
  draw();refresh();
}
restore();

document.addEventListener('workspace-project',event=>{
  project=event.detail;
  if(dialog.open)dialog.close();
  clearTimeout(timer);
  ++seq;
  ids=[];jobs.clear();job=null;requested=null;selected=null;error='';listLoaded=false;
  history.replaceState(history.state,'',taskUrl(null,section()));
  restore();
});
