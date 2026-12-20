import {versionLabel,lastScheme,rememberScheme,reportKey,workspaceProject} from '../../shared/reports/selection.mjs';
import {TYPE_LABELS} from '../../../ConsultationLetters/dist/letters-core.mjs';
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export async function importReportMatters(env,api,input,onApply){
  const project=workspaceProject();
  const trigger=document.querySelector('[data-op=import-report]');
  const stillCurrent=()=>{
    const current=workspaceProject();
    return location.hash==='#letters'&&current.id===project.id&&current.version===project.version&&current.generation===project.generation;
  };
  const query=new URLSearchParams({projectId:input.project.id,projectVersion:input.project.version});
  const request=async path=>{
    const response=await fetch(path);
    const value=await response.json();
    if(!response.ok)throw Error(value.error||'读取报告失败');
    return value;
  };
  const history=await request('/api/kml-jobs/recent?'+query);
  if(!trigger?.isConnected||!stillCurrent())return;
  const currentId=sessionStorage.getItem(reportKey(project,'rd-active'))||new URL(location.href).searchParams.get('job');
  const hasFacts=job=>job.has_facts??job.has_report;
  const jobs=history.jobs.filter(job=>hasFacts(job)||job.id===currentId);
  if(!jobs.length){env.toast('当前工程版本暂无可读取的 GIS 事实。请在路径报告页导入多方案或归入已有案例。');return;}
  env.modal('从路径报告导入征询事项',
    '<p>选择当前工程的报告和一个方案，按 GIS 事件准备征询事项。</p><label class="field"><span>报告任务</span><select id="gis-job">'+
    jobs.map(j=>'<option value="'+esc(j.id)+'">'+esc(j.title)+' · '+esc(versionLabel(j))+'</option>').join('')+
    '</select></label><label class="field"><span>本次征询方案</span><select id="gis-scheme"></select></label><p id="gis-error" role="status"></p>',
    '<button data-action="close">关闭</button><button id="gis-load" class="primary">读取事项与单位候选</button>',true);
  const jobSelect=document.querySelector('#gis-job'),schemeSelect=document.querySelector('#gis-scheme');
  const load=document.querySelector('#gis-load');
  if(jobs.some(job=>job.id===currentId))jobSelect.value=currentId;
  const showRoutes=()=>{
    const job=jobs.find(j=>j.id===jobSelect.value);
    load.disabled=!hasFacts(job);
    document.querySelector('#gis-error').textContent=load.disabled?'当前案例尚无 GIS 事实，可稍后再试或手动选择其他案例。':'';
    const routes=job?.routes?.length?job.routes:[{id:'upper',name:'北方案'},{id:'lower',name:'南方案'}];
    schemeSelect.replaceChildren(...routes.map(r=>new Option(r.name||({upper:'北方案',lower:'南方案'})[r.id],r.id)));
    const saved=lastScheme(project,jobSelect.value);
    if(routes.some(r=>r.id===saved))schemeSelect.value=saved;
  };
  showRoutes();jobSelect.onchange=showRoutes;
  load.onclick=async event=>{
    const button=event.currentTarget,dialog=button.closest('dialog'),message=dialog.querySelector('#gis-error');
    const jid=dialog.querySelector('#gis-job').value,scheme=dialog.querySelector('#gis-scheme').value;
    button.disabled=true;jobSelect.disabled=true;schemeSelect.disabled=true;
    try{
      const data=await request('/api/kml-jobs/'+jid+'/letter-candidates?'+query);
      const route=data.schemes.find(s=>s.id===scheme);
      if(!route)throw Error('此报告缺少所选方案');
      const relations=route.items.map(r=>({...r,projectId:input.project.id,routeId:input.route.id,routeVersion:input.project.version}));
      const matches=await api('/api/v1/letter-resources',{action:'recommend',lettersInput:input,relations});
      if(button.isConnected&&dialog.open&&stillCurrent())show(data,route,matches);
    }catch(error){if(message.isConnected)message.textContent=error.message;}finally{button.disabled=false;jobSelect.disabled=false;schemeSelect.disabled=false;}
  };
  function show(data,route,matches){
    const candidates=new Map(matches.items.map(item=>[item.relation.id,item.candidates]));
    const available=route.items.filter(item=>!input.agreements.some(a=>a.recipientEvidence?.relationId===item.id&&a.recipientEvidence?.sourceJob===data.job_id));
    const rows=available.map((item,index)=>{
      const units=candidates.get(item.id)||[];
      return '<tr><td><input type="checkbox" data-pick="'+index+'" aria-label="选择'+esc(item.featureName)+'"></td><td><strong>'+esc(item.featureName)+'</strong><small>'+esc(item.relationType)+' · '+esc(TYPE_LABELS[item.type])+'</small><p>'+esc(item.scope)+'</p><small>'+esc(item.evidence)+'</small></td><td><select data-unit="'+index+'" aria-label="收函单位"><option value="">待填写单位</option>'+
        units.map((u,i)=>'<option value="'+i+'">'+esc(u.unit)+'</option>').join('')+
        '<option value="manual">手工填写经确认单位</option></select><div data-manual="'+index+'" hidden><input data-name="'+index+'" placeholder="单位正式名称" aria-label="单位正式名称"><input data-basis="'+index+'" placeholder="管理归属依据" aria-label="管理归属依据"></div></td></tr>';
    }).join('');
    env.modal('核对 GIS 征询事项 · '+route.name,
      '<p>本次读取 '+available.length+' 项，已导入同任务的事项会自动排除。单位按维护目录匹配，缺少目录时可先导入待补事项。</p>'+
      '<div class="letter-table-scroll"><table class="gis-matters"><thead><tr><th>选择</th><th>对象、范围与依据</th><th>收函单位</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
      '<label class="field"><span>核对人员</span><input id="gis-reviewer"></label><label class="checklabel"><input id="gis-confirm" type="checkbox">已核对所选方案及空间关系，单位与工程资料按实际资料补充</label><p id="gis-error" role="status"></p>',
      '<button data-action="close">取消</button><button id="gis-apply" class="primary">加入协议清单</button>',true);
    const dialog=document.querySelector('#gis-apply').closest('dialog');
    for(const select of dialog.querySelectorAll('[data-unit]'))select.onchange=()=>{dialog.querySelector('[data-manual="'+select.dataset.unit+'"]').hidden=select.value!=='manual';};
    dialog.querySelector('#gis-apply').onclick=async event=>{
      const button=event.currentTarget;button.disabled=true;
      try{
        if(!stillCurrent())throw Error('工程或页面已切换，请重新打开对应工程的导入窗口。');
        const reviewer=dialog.querySelector('#gis-reviewer').value.trim();
        if(!reviewer||!dialog.querySelector('#gis-confirm').checked)throw Error('请填写核对人员并确认方案与空间关系');
        const additions=[];
        for(const checkbox of dialog.querySelectorAll('[data-pick]:checked')){
          const index=Number(checkbox.dataset.pick),item=available[index],value=dialog.querySelector('[data-unit="'+index+'"]').value;
          const candidate=value!==''&&value!=='manual'?(candidates.get(item.id)||[])[Number(value)]:null;
          const unit=candidate?.unit||(value==='manual'?dialog.querySelector('[data-name="'+index+'"]').value.trim():'');
          const basis=candidate?.basis||(value==='manual'?dialog.querySelector('[data-basis="'+index+'"]').value.trim():'');
          if(value==='manual'&&(!unit||!basis))throw Error('手工填写单位时，请同时填写正式名称和管理归属依据');
          additions.push({id:'AGR-'+crypto.randomUUID(),unit,type:item.type,scope:item.scope,points:item.points,
            round:'first',status:'未发函',facts:{facilityName:item.featureName},attachments:[],
            ...(candidate?{authorityId:candidate.authorityId,adminAreaCodes:item.areaCodes}:{}),
            featureId:item.featureId,featureName:item.featureName,relationType:item.relationType,segmentId:item.segmentId,
            recipientEvidence:{relationId:item.id,relationVersion:input.project.version,resourcesRevision:matches.revision,
              sourceJob:data.job_id,sourceScheme:route.id,sourceHash:data.source_hash,eventIds:item.eventIds,
              areaCodes:item.areaCodes,evidence:item.evidence,basis,upstreamReviewed:true,
              confirmedBy:unit?reviewer:'',spatialReviewedBy:reviewer,confirmedAt:new Date().toISOString()}});
        }
        if(!additions.length)throw Error('请至少选择一个事项');
        await onApply(additions);
        if(!stillCurrent())return;
        rememberScheme(project,data.job_id,route.id);
        document.dispatchEvent(new CustomEvent('rd-imported-case',{detail:{id:data.job_id,projectId:project.id,projectVersion:project.version}}));
        if(dialog.open)dialog.close();
        env.toast('已加入 '+additions.length+' 项征询事项，请补齐单位、专项资料和附件。');
      }catch(error){dialog.querySelector('#gis-error').textContent=error.message;}finally{button.disabled=false;}
    };
  }
}
