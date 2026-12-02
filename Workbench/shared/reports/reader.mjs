import {lastScheme,rememberScheme,reportKey,workspaceProject} from './selection.mjs';
import {reportPages} from '../../modules/registry.mjs';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(url,body){
  const r=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
  const data=await r.json().catch(()=>null);
  if(!r.ok)throw Error(data?.error||(r.status===401?'登录已过期，请重新登录工作台。':'报告请求失败（HTTP '+r.status+'），请稍后重试。'));
  if(!data)throw Error('服务未返回有效报告数据，请稍后重试。');
  return data;
}
window.addEventListener('popstate',()=>{
  for(const reader of document.querySelectorAll('.rd-reader'))reader.parentElement.dispatchEvent(new Event('rd-location'));
});
export async function reader(host,jid,agent,routes){
  const page=reportPages[agent];
  const documents=page?.documents && routes?.length ? Object.fromEntries(routes.map(r=>[r.id,r.name||page.documents[r.id]])) : page?.documents;
  let kind=documents?Object.keys(documents)[0]:agent,section=0,doc,sections,seq=0;
  const project=workspaceProject();
  const key=reportKey(project,'rd-position/'+jid+'/'+agent);
  let memory={};
  try{memory=JSON.parse(sessionStorage.getItem(key))||{};}catch{}
  const accepts=k=>documents?Object.hasOwn(documents,k):k===agent;
  const locationFits=()=>!new URL(location.href).searchParams.has('job')||new URL(location.href).searchParams.get('job')===jid;
  const specified=new URL(location.href).searchParams.get('doc');
  if(accepts(specified))kind=specified;
  else if(documents && accepts(lastScheme(project,jid)))kind=lastScheme(project,jid);
  else if(accepts(memory.kind))kind=memory.kind;
  function positionUrl(k,i){
    const url=new URL(location.href);
    url.searchParams.set('job',jid);url.searchParams.set('doc',k);url.searchParams.set('at',String(i+1));url.searchParams.delete('chapter');
    return url;
  }
  function remember(){
    if(host.isConnected){
      const route=routes?.find((r,i)=>sections[section]?.title.startsWith('3.3.'+(i+1)+' ')&&sections[section].title.includes(r.name||({upper:'北方案',lower:'南方案'})[r.id]));
      if(documents||route)rememberScheme(project,jid,documents?kind:route.id);
    }
    memory={...memory,kind,[kind]:{source:doc.source,index:section}};
    sessionStorage.setItem(key,JSON.stringify(memory));
  }
  function navigate(i){
    const previous=positionUrl(kind,section);
    const next=positionUrl(kind,i);
    if(previous.href!==next.href){
      history.replaceState(history.state,'',previous);
      history.pushState(null,'',next);
    }
    section=i;remember();paint();host.scrollIntoView({block:'start'});
  }
  function position(){
    const url=new URL(location.href),args=url.searchParams;
    if(locationFits()&&args.get('doc')===kind){
      const number=Number(args.get('at'));
      if(Number.isInteger(number)&&number>=1&&number<=sections.length)return number-1;
      const chapter=args.get('chapter');
      if(chapter){const i=sections.findIndex(s=>s.title.split(/\s+/)[0]===chapter);if(i>=0)return i;}
    }
    const saved=memory[kind];
    if(saved?.source===doc.source && sections[saved.index])return saved.index;
    return page?.firstChapter?Math.max(0,sections.findIndex(s=>s.title.startsWith(page.firstChapter))):0;
  }
  host.addEventListener('rd-location',()=>{
    if(!locationFits()||!doc)return;
    const k=new URL(location.href).searchParams.get('doc');
    if(!accepts(k))return;
    if(kind!==k){kind=k;load();return;}
    section=position();paint();
  });
  const base=()=>'/api/kml-jobs/'+jid+'/document/'+kind+'/';
  function img(name,label){
    const src=base()+'image?name='+encodeURIComponent(name);
    return '<a class="plate-image" target="_blank" rel="noopener" href="'+src+'" title="查看原图"><img loading="lazy" alt="'+esc(label||'报告图件')+'" src="'+src+'"></a>';
  }
  function editLink(b){
    return kind!=='assembly'&&b?.id?'<button class="margin-edit" data-edit="'+esc(b.id)+'">编辑此段</button>':'';
  }
  function grid(title,headers,rows,source){
    const cells=(row)=>row.map((value,i)=>'<td class="'+(/^(K?\d+(\.\d+)?)(～K?\d+(\.\d+)?)?$/.test(value)?'measure':'')+'">'+esc(value).replace(/；(?=\S)/g,'；<wbr>')+'</td>').join('');
    const extra=rows.length>8;
    return '<section class="data-panel"><div class="table-scroll"><table><caption>'+esc(title||'数据明细')+editLink(source)+'</caption><thead><tr>'+headers.map(h=>'<th scope="col">'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map((row,i)=>'<tr'+(extra&&i>=6?' hidden':'')+'>'+cells(row)+'</tr>').join('')+'</tbody></table></div>'+
      (extra?'<button class="more-rows" aria-expanded="false" data-rows="'+rows.length+'">展开全部 '+rows.length+' 行 ↓</button>':'')+'</section>';
  }
  function sentences(text){
    const lines=text.match(/[^。！？\n]+[。！？]?|[。！？]/g)||[text];
    const parts=lines.map(line=>{
      // Only promote a sentence to a table when every field matches the source format.
      const village=line.match(/^按村级界图层，从起点沿线路依次经过以下区段：(.+)。$/);
      if(village){
        const rows=village[1].split('，').map(s=>s.match(/^(K[\d.]+)～(K[\d.]+) (.+)$/));
        if(rows.every(Boolean))return grid('村级区域分段',['起始里程','结束里程','村级区域'],rows.map(r=>r.slice(1)));
      }
      const area=line.match(/^线路自(.+)境内起步，在该(县区|乡镇)范围内走线约([\d.]+)公里，(.+)。$/);
      if(area){
        const rows=area[4].split(/，(?=至K)/).map(s=>s.match(/^至(K[\d.]+)进入(.+)，境内走线约([\d.]+)公里$/));
        if(rows.every(Boolean))return grid(area[2]+'分段里程',['进入里程','行政区划','长度 / km'],[['K0.000',area[1],area[3]],...rows.map(r=>r.slice(1))]);
      }
      return '<p>'+esc(line)+'</p>';
    });
    if(parts.length>5 && !parts.some(p=>p.includes('data-panel'))){
      return parts.slice(0,3).join('')+'<details class="para-details"><summary>展开其余 '+(parts.length-3)+' 句</summary>'+parts.slice(3).join('')+'</details>';
    }
    return parts.join('');
  }
  function theme(text){
    if(/^需复核的具体冲突/.test(text))return '需复核事项';
    if(/^线路自|^按村级界/.test(text))return '沿线行政区划';
    if(/^线路部分区段/.test(text))return '并行区段';
    if(/方案线路长度约/.test(text))return '线路指标';
    if(/方案从|^随后向/.test(text))return '线路走向与跨越';
    return '';
  }
  function layout(blocks){
    const html=[];
    for(let i=0;i<blocks.length;i++){
      const b=blocks[i],next=blocks[i+1];
      if(b.type==='table'||(next?.type==='table'&&['paragraph','caption'].includes(b.type)&&b.text.length<85&&!/[。！？]$/.test(b.text))){
        const hasTitle=b.type!=='table',table=hasTitle?blocks[++i]:b;
        const cells=table.rows.flat();
        if(cells.some(c=>c.images.length)&&cells.every(c=>c.images.length||!c.text.trim())){
          const caption=blocks[i+1]?.type==='caption'?blocks[++i].text:'';
          html.push('<section class="gallery-panel"><h3>'+esc(caption||'沿线图件')+'</h3><div class="plate-grid">'+cells.filter(c=>c.images.length).map(c=>'<figure>'+c.images.map(n=>img(n,c.text)).join('')+'<figcaption>'+esc(c.text.trim())+'</figcaption></figure>').join('')+'</div></section>');
        }else if(cells.some(c=>c.images.length)){
          html.push('<div class="paper-table"><table>'+table.rows.map(row=>'<tr>'+row.map(c=>'<td>'+c.images.map(n=>img(n,c.text)).join('')+esc(c.text)+'</td>').join('')+'</tr>').join('')+'</table></div>');
        }else if(table.rows.length){
          html.push(grid(hasTitle?b.text:'',table.rows[0].map(c=>c.text),table.rows.slice(1).map(r=>r.map(c=>c.text)),hasTitle&&b.type==='paragraph'?b:null));
        }
      }else if(b.type==='image'){
        const caption=next?.type==='caption'?blocks[++i].text:'图件';
        html.push('<figure class="plate-single">'+img(b.file,caption)+'<figcaption>'+esc(caption)+'<small>点击缩略图查看原图 ↗</small></figcaption></figure>');
      }else if(b.type==='contents_entry'){
        const title=b.text.replace(/\s+[·.…]{2,}\s+(?:\d+|—)$/,'').trim();
        const idx=sections.findIndex(s=>s.title===title);
        html.push(idx<0?'<p>'+esc(b.text)+'</p>':'<button class="rd-toc-link" data-sec="'+idx+'">'+esc(title)+' →</button>');
      }else if(b.type==='caption'){
        html.push('<p class="paper-caption">'+esc(b.text)+'</p>');
      }else{
        const group=[b],label=theme(b.text);
        while(blocks[i+1]?.type==='paragraph'&&blocks[i+2]?.type!=='table'&&theme(blocks[i+1].text)===label)group.push(blocks[++i]);
        html.push('<section class="prose-panel'+(label==='需复核事项'?' review-panel':'')+'">'+(label?'<h3>'+label+'</h3>':'')+group.map(item=>'<div class="prose-item">'+sentences(item.text)+editLink(item)+'</div>').join('')+'</section>');
      }
    }
    return html.join('');
  }
  function relatedLink(title){
    const number=title.match(/^3\.3\.\d+(?=\s.*路径)/)?.[0];
    if(!number||!['description','assembly'].includes(kind))return '';
    const url=new URL(location.href),toBook=kind==='description';
    if(toBook&&!host.closest('.rd-report')?.querySelector('.rd-book'))return '';
    url.searchParams.set('job',jid);url.searchParams.delete('at');url.searchParams.set('chapter',number);
    url.searchParams.set('doc',toBook?'assembly':'description');url.hash=toBook&&!document.body.dataset.workspaceAccount?'overview':'description';
    return '<a class="rd-jump" href="'+esc(url.href)+'">'+(toBook?'查看合册原稿中的本节':'打开本节路径描述与审校')+' →</a>';
  }
  function reviewedBook(){
    if(kind==='assembly'||!doc.can_assemble||!host.closest('.rd-report')?.querySelector('.rd-book'))return '';
    let links='';
    if(doc.book){
      const url=base()+'book-',q='?edition='+encodeURIComponent(doc.book.edition);
      links='<a href="'+url+'pdf'+q+'&amp;view=1" target="_blank" rel="noopener">预览审校合册</a> <a href="'+url+'docx'+q+'">合册 Word ↓</a> <a href="'+url+'pdf'+q+'">合册 PDF ↓</a>';
    }
    return '<div class="rd-reviewed"><strong>审校合册</strong><small>汇入描述、比选及各方案合规分册已保存的段落</small>'+
      (links||'<button type="button" data-assemble>生成审校合册</button>')+'<span role="status"></span></div>';
  }
  function paint(){
    const current=sections[section];
    const questions=page?.chapterQuestions?.({api,base,doc,esc,host,key,section});
    host.innerHTML='<div class="rd-reader"><aside><h3>章节目录</h3>'+ (documents?'<div class="scheme-tabs">'+Object.entries(documents).map(([k,label])=>'<button data-kind="'+k+'" aria-pressed="'+(kind===k)+'">' +esc(label)+'</button>').join('')+'</div>':'')+
      sections.map((s,i)=>'<button class="toc-entry" aria-current="'+(section===i)+'" data-sec="'+i+'">'+esc(s.title)+'</button>').join('')+
      '</aside><article class="rd-paper"><div class="paper-top"><span>报告正文</span><span>'+ (doc.version?'审校版 · 第 '+doc.version+' 版':'生成稿')+'</span>'+ (doc.version?'<a href="'+base()+'docx">审校 Word ↓</a><a href="'+base()+'pdf">审校 PDF ↓</a>':'')+ (kind!=='assembly'&&current.blocks.some(b=>b.type==='paragraph')?'<button class="edit-open" data-start>智能审校</button>':'')+'</div><h2>'+esc(current.title)+'</h2>'+relatedLink(current.title)+reviewedBook()+(questions?.panel(current)||'')+layout(current.blocks)+
      '<nav class="chapter-nav" aria-label="章节翻页">'+
      (section>0?'<button class="prev-section" data-sec="'+(section-1)+'"><small>← 上一节</small><b>'+esc(sections[section-1].title)+'</b></button>':'')+
      (section+1<sections.length?'<button class="next-section" data-sec="'+(section+1)+'"><small>下一节 →</small><b>'+esc(sections[section+1].title)+'</b></button>':'')+'</nav>'+

      (doc.version?'<div class="rd-actions"><a href="'+base()+'docx">下载审校 Word</a><a href="'+base()+'pdf">下载审校 PDF</a></div>':'')+'</article></div>';
    questions?.bind();
  }
  async function load(){
    const ticket=++seq;host.textContent='正在读取章节和图件…';
    try{
      const data=await api(base()+'read');if(ticket!==seq)return;doc=data;sections=[];
      for(const b of doc.blocks){
        if(b.type==='heading'){sections.push({title:b.text,blocks:[]});continue;}
        if(!sections.length)sections.push({title:'核查依据与范围',blocks:[]});
        sections.at(-1).blocks.push(b);
      }
      if(!sections.length){host.textContent='此文档没有可读章节。';return;}
      section=position();remember();
      paint();
    }catch(e){if(ticket===seq)host.textContent=e.message;}
  }
  function edit(b){
    const endpoint=base(),source=doc.source,version=doc.version;
    const d=document.createElement('dialog');d.className='rd-editor';
    d.innerHTML='<form><header><div><small>'+esc(sections[section].title)+'</small><h2>段落审校</h2></div><button type="button" data-close aria-label="关闭">关闭</button></header><label>编辑正文<textarea required maxlength="16000" rows="6"></textarea></label><div class="edit-instruction"><label>交给智能体修改<input maxlength="1500" placeholder="例如：按走向拆成两句，保留村名和里程"></label><button type="button" data-suggest>生成建议</button></div><section hidden><h3>智能体建议</h3><p></p><button type="button" data-use>采用到编辑框</button></section><div role="status"></div><footer><small>保存后可下载本分册的审校 Word 和 PDF。</small><button class="primary" type="submit">保存审校稿</button></footer></form>';
    document.body.append(d);const find=s=>d.querySelector(s),text=find('textarea'),msg=find('[role=status]');text.value=b.text;
    const slot=key+'/draft/'+kind+'/'+doc.source+'/'+b.id, instructionField=find('input');
    const keepDraft=()=>{
      try{
        if(text.value===b.text&&!instructionField.value)sessionStorage.removeItem(slot);
        else sessionStorage.setItem(slot,JSON.stringify({original:b.text,text:text.value,instruction:instructionField.value}));
      }catch{}
    };
    let previous;
    try{previous=JSON.parse(sessionStorage.getItem(slot));}catch{}
    if(previous && typeof previous.text==='string'){
      const restore=()=>{text.value=previous.text;instructionField.value=previous.instruction||'';msg.textContent='已恢复本标签页尚未保存的内容。';};
      if(previous.original===b.text)restore();
      else{
        msg.textContent='此段已有新版本。';
        const recover=document.createElement('button');recover.type='button';recover.textContent='恢复此前草稿以便对照';
        recover.onclick=restore;msg.append(recover);
      }
    }
    const discard=()=>{
      if((text.value!==b.text||instructionField.value)&&!window.confirm('放弃本段尚未保存的修改和要求？'))return false;
      sessionStorage.removeItem(slot);return true;
    };
    const leavePage=()=>{if(d.open)d.close();};
    window.addEventListener('popstate',leavePage);
    d.oncancel=e=>{if(text.readOnly||!discard())e.preventDefault();};
    d.onclose=()=>{window.removeEventListener('popstate',leavePage);d.remove();};find('[data-close]').onclick=()=>{if(discard())d.close();};
    const payload=()=>({version,source,id:b.id,text:text.value});
    find('[data-suggest]').onclick=async e=>{
      if(!find('input').value.trim()){msg.textContent='请先填写修改要求。';return;}
      const btn=e.currentTarget;btn.disabled=true;msg.textContent='智能体正在修改此段…';find('section').hidden=true;
      const sent=payload(),instruction=find('input').value;
      try{const result=await api(endpoint+'suggest',{...sent,instruction});if(text.value!==sent.text||find('input').value!==instruction){msg.textContent='正文或要求已变更，请重新生成建议。';return;}find('section p').textContent=result.text;find('section').hidden=false;msg.textContent=result.model+' · 请核对数值与专名后采用建议。';}catch(err){msg.textContent=err.message;}finally{btn.disabled=false;}
    };
    for(const field of [text,find('input')])field.oninput=()=>{find('section').hidden=true;keepDraft();};
    find('[data-use]').onclick=()=>{text.value=find('section p').textContent;find('section').hidden=true;keepDraft();text.focus();};
    find('form').onsubmit=async e=>{e.preventDefault();const btn=find('[type=submit]');btn.disabled=true;try{const sent=payload();text.readOnly=true;const result=await api(endpoint+'save',sent);sessionStorage.removeItem(slot);if(doc.source===source){doc.version=result.version;doc.can_assemble=result.can_assemble;doc.book=null;b.text=sent.text.trim();paint();}if(d.open)d.close();document.dispatchEvent(new CustomEvent('rd-revision-change',{detail:jid}));}catch(err){msg.textContent=err.message;}finally{text.readOnly=false;btn.disabled=false;}};
    const label=document.createElement('label');label.textContent='所在段落';
    const select=document.createElement('select');
    for(const para of sections[section].blocks.filter(x=>x.type==='paragraph')){
      const opt=document.createElement('option');opt.value=para.id;opt.textContent=para.text.slice(0,46);select.append(opt);
    }
    select.value=b.id;select.onchange=()=>{
      if(!discard()){select.value=b.id;return;}
      d.close();edit(sections[section].blocks.find(x=>x.id===select.value));
    };
    label.append(select);find('header').after(label);d.showModal();
  }
  host.onclick=async e=>{const btn=e.target.closest('button');if(!btn)return;
    if(btn.dataset.rows){
      const expanded=btn.getAttribute('aria-expanded')!=='true';
      btn.closest('.data-panel').querySelectorAll('tbody tr:nth-child(n+7)').forEach(tr=>{tr.hidden=!expanded;});
      btn.setAttribute('aria-expanded',String(expanded));btn.textContent=expanded?'收起明细 ↑':'展开全部 '+btn.dataset.rows+' 行 ↓';
    }
    if(btn.hasAttribute('data-assemble')){
      btn.disabled=true;
      const status=btn.parentElement.querySelector('[role=status]');status.textContent='正在汇入正文并核对目录页码…';
      const version=doc.version;
      try{const result=await api(base()+'assemble',{version,source:doc.source});
        if(doc.version===version){doc.book=result;paint();document.dispatchEvent(new CustomEvent('rd-revision-change',{detail:jid}));}
      }catch(err){status.textContent=err.message;}finally{btn.disabled=false;}
    }
    if(btn.dataset.kind && btn.dataset.kind!==kind){
      const k=btn.dataset.kind;
      history.replaceState(history.state,'',positionUrl(kind,section));
      const next=positionUrl(k,0);next.searchParams.delete('at');
      history.pushState(null,'',next);kind=k;load();
    }
    if(btn.dataset.sec!==undefined)navigate(Number(btn.dataset.sec));
    if(btn.hasAttribute('data-start'))edit(sections[section].blocks.find(b=>b.type==='paragraph'));
    if(btn.dataset.edit){const para=sections[section].blocks.find(b=>b.type==='paragraph'&&b.id===btn.dataset.edit);if(para)edit(para);}
  };
  await load();
}
