import {agreementsFromRows, parseTableText, workbookToLetters,workbookProjects, TABLE_FIELDS} from '../../../ConsultationLetters/dist/letter-table.mjs';
import {LETTER_TEMPLATES, validateLettersInput} from '../../../ConsultationLetters/dist/letters-core.mjs';
import {readLettersDocument} from '../../../ConsultationLetters/dist/letter-input-document.mjs';
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const active = selector => !!$(selector)?.closest('dialog')?.open;
function bytes64(bytes) { let text = ''; for (let i=0; i<bytes.length; i+=32768) text += String.fromCharCode(...bytes.subarray(i,i+32768)); return btoa(text); }

export function openLetterTableImport(env, current, api, apply) {
  env.modal('导入工程与协议清单', `<p>${current.project.id?'完整工作簿可包含“工程信息”“协议清单”“附件清单”；只导入单位清单时，保留当前工程信息。':'请上传包含“工程信息”和“协议清单”的完整工作簿，可附“附件清单”。'}</p>
    <button type="button" id="letter-xlsx-drop" class="letter-upload-drop" aria-label="选择或拖入 Excel 工作簿" aria-describedby="letter-xlsx-hint">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6"/></svg>
      <strong>选择或拖入 Excel 工作簿</strong><span id="letter-xlsx-hint">点击选择文件，或将文件拖拽到此处</span><small>支持 .xlsx · 最大 6MB · 每次一个文件</small>
      <span id="letter-xlsx-selected" class="letter-upload-selected" role="status" hidden></span>
    </button>
    <input id="letter-xlsx-file" type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" hidden>
    <button type="button" id="letter-xlsx-clear" class="letter-upload-clear" hidden>清除已选文件</button>
    <div class="letter-upload-downloads"><a class="letter-download-button" href="${new URL('./assets/征询函输入模板.xlsx',import.meta.url).href}" download>下载 Excel 填写模板</a></div>
    <details class="letter-paste-option"><summary>或从 Excel 复制并粘贴表格</summary><label class="field"><span>粘贴包含表头的清单</span><textarea id="letter-paste-table" rows="5" placeholder="行政区域&#9;部门&#9;函件类型&#9;征询事项"></textarea></label><p class="muted">支持“行政区域、部门”两列旧清单。区段、事项等缺项会在解析后列出，按真实资料补充。</p></details>
    <div id="letter-table-error" class="error-msg" role="alert"></div>`, '<button data-action="close">取消</button><button class="primary" id="letter-parse-table">解析表格</button>', true);
  const upload=$('#letter-xlsx-drop'),fileInput=$('#letter-xlsx-file');
  let selectedFile=null,dragDepth=0;
  const validateFile=file=>{
    if(!file||!String(file.name).toLowerCase().endsWith('.xlsx'))throw new Error('请选择 .xlsx 文件；旧版 .xls 请先另存为 .xlsx');
    if(!file.size)throw new Error('文件为空，请重新选择');
    if(file.size>6*1024*1024)throw new Error('Excel文件不能超过6MB');
  };
  const hint=()=>{$('#letter-xlsx-hint').textContent=selectedFile?'点击更换文件，或拖入新文件替换':'点击选择文件，或将文件拖拽到此处';};
  const chooseFile=files=>{
    try{
      if(!files?.length)return;
      if(files.length!==1)throw new Error('每次只能导入一个 Excel 工作簿');
      validateFile(files[0]);selectedFile=files[0];
      $('#letter-xlsx-selected').textContent='已选择：'+selectedFile.name;$('#letter-xlsx-selected').hidden=false;
      $('#letter-xlsx-clear').hidden=false;
      $('#letter-table-error').textContent='';hint();
    }catch(e){selectedFile=null;fileInput.value='';$('#letter-xlsx-selected').hidden=true;$('#letter-xlsx-clear').hidden=true;$('#letter-table-error').textContent=e.message;hint();}
  };
  upload.onclick=()=>fileInput.click();
  fileInput.onchange=()=>chooseFile(fileInput.files);
  $('#letter-xlsx-clear').onclick=()=>{selectedFile=null;fileInput.value='';$('#letter-xlsx-selected').hidden=true;$('#letter-xlsx-clear').hidden=true;$('#letter-table-error').textContent='';hint();};
  upload.ondragenter=e=>{e.preventDefault();e.stopPropagation();dragDepth++;upload.classList.add('is-dragging');$('#letter-xlsx-hint').textContent='松开鼠标，选择这个文件';};
  upload.ondragover=e=>{e.preventDefault();e.stopPropagation();if(e.dataTransfer)e.dataTransfer.dropEffect='copy';};
  upload.ondragleave=e=>{e.preventDefault();e.stopPropagation();if(--dragDepth<=0){dragDepth=0;upload.classList.remove('is-dragging');hint();}};
  upload.ondrop=e=>{e.preventDefault();e.stopPropagation();dragDepth=0;upload.classList.remove('is-dragging');chooseFile(e.dataTransfer?.files);hint();};
  $('#letter-parse-table').onclick = async () => {
    const button = $('#letter-parse-table');
    try {
      button.disabled = true;
      const file = selectedFile||fileInput.files[0], pasted = $('#letter-paste-table').value;
      if (file && pasted.trim()) throw new Error('请在Excel文件与粘贴表格中选择一种输入方式');
      let workbook;
      if (file) {
        validateFile(file);
        workbook = await api('/api/v1/letter-input/parse', {name:file.name, base64:bytes64(new Uint8Array(await file.arrayBuffer()))});
      } else {
        if (!pasted.trim()) throw new Error('请选择Excel文件，或粘贴包含表头的清单');
        workbook = {sheets:[{name:'协议清单',rows:parseTableText(pasted)}]};
      }
      if (!active('#letter-parse-table')) return;
      const projects=workbookProjects(workbook);
      if(projects.length>1){chooseProject(env,workbook,projects,current,api,apply);return;}
      const parsed = workbookToLetters(workbook, current);
      previewImport(env, parsed, api, apply);
    } catch (e) { if(active('#letter-parse-table')) $('#letter-table-error').textContent = e.message; }
    finally { if(button.isConnected) button.disabled = false; }
  };
}
function chooseProject(env,workbook,projects,current,api,apply){
  env.modal('选择本次导入的工程',`<p>此工作簿有 ${projects.length} 个工程。每次只导入一个工程及其对应清单。</p><label class="field"><span>本次工程</span><select id="letter-import-project">${projects.map(p=>`<option value="${esc(p.code)}">${esc(p.code+' · '+p.name)}</option>`).join('')}</select></label><div id="letter-table-error" class="error-msg" role="alert"></div>`,'<button data-action="close">取消</button><button class="primary" id="letter-project-next">解析该工程清单</button>',true);
  $('#letter-project-next').onclick=()=>{try{previewImport(env,workbookToLetters(workbook,current,$('#letter-import-project').value),api,apply);}catch(e){$('#letter-table-error').textContent=e.message;}};
}
function previewImport(env, parsed, api, apply) {
  const {input,warnings,pendingAssets}=parsed;
  // Workbook IDs are recommendations only. A re-import must never reselect a unit.
  const selection=new Set();
  parsed.selectedIds=[];
  const rows=input.agreements.map(a=>`<tr><td><label class="checklabel"><input type="checkbox" data-import-agreement="${esc(a.id)}" aria-label="本次选择 ${esc(a.unit)}（${esc(a.id)}）">${esc(a.id)}</label></td><td>${esc(a.scope)}</td><td>${esc(a.unit)}</td><td>${esc(LETTER_TEMPLATES.find(t=>t.id===a.type)?.name)}</td><td>${esc(a.points)||'<span class="error-msg">待补充</span>'}</td></tr>`).join('');
  env.modal('确认表格解析结果',`
    <div class="letter-import-summary"><b>${esc(input.project.name)}</b><p>路径 ${esc(input.route.id)} · ${esc(input.project.version)} · 解析到 ${input.agreements.length} 项协议</p>
    <p>每次导入默认不勾选。请勾选本次需要预览和起草的单位，也可导入后在左侧勾选。</p>
    <p id="letter-import-selection-count">本次已勾选 0 项</p><p>${parsed.newProject?'确认后切换到表格中的工程，并载入本次协议清单。':'确认后替换当前路径的协议清单。'}</p></div>
    ${warnings.length?`<details class="letter-import-warnings"><summary>${warnings.length} 项需补充或核对（点击展开）</summary><ul>${warnings.slice(0,30).map(w=>`<li>${esc(w)}</li>`).join('')}</ul></details>`:''}
    <div class="letter-table-scroll"><table class="letter-input-table"><thead><tr>${['本次选择 / 协议编号','行政区域 / 区段','部门 / 收函单位','函件类型','征询事项'].map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>
    ${pendingAssets.length?`<label class="checklabel letter-import-assets"><input id="letter-import-test-assets" type="checkbox">同时导入 ${pendingAssets.length} 份测试文字附件（仅测试，不是真实图纸）</label>`:''}
    <p class="muted">确认导入只保存资料；点击“生成正文”时才起草。</p><div id="letter-table-error" class="error-msg" role="alert"></div>`,
    '<button data-action="close">取消</button><button class="primary" id="letter-table-confirm">确认导入</button>',true);
  $('#dialog').onchange=e=>{
    const id=e.target.dataset.importAgreement;if(!id)return;
    if(e.target.checked&&selection.size>=30){e.target.checked=false;$('#letter-table-error').textContent='每次最多勾选30项，请分批起草';return;}
    e.target.checked?selection.add(id):selection.delete(id);
    parsed.selectedIds=input.agreements.filter(a=>selection.has(a.id)).map(a=>a.id);
    e.target.closest('tr').classList.toggle('import-selected',e.target.checked);
    $('#letter-import-selection-count').textContent='本次已勾选 '+selection.size+' 项';
    $('#letter-table-error').textContent='';
  };
  $('#letter-table-confirm').onclick=async()=>{
    const button=$('#letter-table-confirm');
    try{
      button.disabled=true;
      if(pendingAssets.length&&$('#letter-import-test-assets').checked){
        for(const asset of pendingAssets){
          if(!active('#letter-table-confirm'))return;
          const uploaded=await api('/api/v1/assets',{name:asset.name,base64:bytes64(new TextEncoder().encode('模拟测试附件 · 非真实工程资料\n'+asset.content))});
          input.agreements.find(a=>a.id===asset.agreementId).attachments[asset.attachmentIndex].assetId=uploaded.id;
        }
      }
      if(!active('#letter-table-confirm'))return;
      await apply(parsed);$('#dialog').close();env.render();
    }catch(e){if(active('#letter-table-confirm'))$('#letter-table-error').textContent=e.message;}
    finally{if(button.isConnected)button.disabled=false;}
  };
}
const samePath=(a,b)=>a.project.id===b.project.id&&a.project.version===b.project.version&&a.route.id===b.route.id;

async function readManagementImport(file, format, current, api) {
  if (format==='json') {
    if (!file.name.toLowerCase().endsWith('.json')||!file.size||file.size>2*1024*1024) throw new Error('请选择 2 MB 以内的 JSON 文件');
    let data;
    try { data=JSON.parse((await file.text()).replace(/^\uFEFF/,'')); }
    catch { throw new Error('无法读取 JSON，请检查文件格式'); }
    const input=Array.isArray(data)||(!data?.project&&Array.isArray(data?.agreements))
      ? {...current,agreements:Array.isArray(data)?data:data.agreements}
      : readLettersDocument(data,{routeId:current.route.id});
    if(!samePath(input,current))throw new Error('文件属于其他工程、版本或路径，请在对应工程中导入');
    validateLettersInput(input,{allowEmpty:true});
    return input.agreements;
  }

  if (!file.name.toLowerCase().endsWith('.xlsx')||!file.size||file.size>6*1024*1024) throw new Error('请选择 6 MB 以内的 .xlsx 文件');
  const workbook=await api('/api/v1/letter-input/parse',{name:file.name,base64:bytes64(new Uint8Array(await file.arrayBuffer()))});
  const projects=workbookProjects(workbook);
  let projectCode;
  if(projects.length>1){
    const matches=projects.filter(({code})=>{
      const rows=workbook.sheets.find(s=>s.name===code+'_工程信息').rows;
      const values=new Map(rows.slice(1).map(([label,value])=>[String(label??'').trim(),String(value??'').trim()]));
      return values.get('工程编号')===current.project.id&&values.get('工程版本')===current.project.version&&values.get('路径编号')===current.route.id;
    });
    if(matches.length!==1)throw new Error('工作簿含多个工程，请确保当前工程、版本和路径只对应一份清单');
    projectCode=matches[0].code;
  }
  const parsed=workbookToLetters(workbook,current,projectCode,{allowMissingUnit:true});
  if(parsed.newProject)throw new Error('工作簿属于其他工程、版本或路径，请在对应工程中导入');
  return parsed.input.agreements;
}

export function manageLetterTable(env, current, api, apply) {
  const originals=new WeakMap();
  const makeRow=original=>{
    const row=structuredClone(original);
    originals.set(row,original);
    return row;
  };
  const rows=current.agreements.map(makeRow), selectedRows=new Set();
  env.modal('协议清单管理', `
    <div class="actions letter-manager-toolbar">
      <span id="letter-manager-selection" class="muted" role="status">已选 0 项</span>
      <div class="letter-manager-control">
        <button id="letter-manager-add" type="button" class="letter-manager-trigger" aria-expanded="false" aria-controls="letter-manager-add-choices">新增</button>
        <div id="letter-manager-add-choices" class="letter-manager-choices" role="group" aria-label="新增方式" hidden>
          <button id="letter-manager-manual" type="button">手动填入</button>
          <button id="letter-manager-json" type="button">导入 JSON</button>
          <button id="letter-manager-excel" type="button">导入 Excel</button>
        </div>
      </div>
      <div class="letter-manager-control">
        <button id="letter-manager-batch" type="button" class="letter-manager-trigger" aria-expanded="false" aria-controls="letter-manager-batch-choices" disabled>批量操作</button>
        <div id="letter-manager-batch-choices" class="letter-manager-choices" role="group" aria-label="批量操作选项" hidden>
          <button id="letter-manager-export-json" type="button">导出 JSON</button>
          <button id="letter-manager-export-excel" type="button">导出 Excel</button>
          <button id="letter-manager-delete-selected" class="letter-manager-delete" type="button">删除所选</button>
        </div>
      </div>
    </div>
    <input id="letter-manager-json-file" type="file" accept=".json,application/json" hidden>
    <input id="letter-manager-excel-file" type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" hidden>
    <div id="letter-table-grid" class="letter-table-scroll"></div>
    <p id="letter-manager-status" class="muted" role="status"></p>
    <div id="letter-table-error" class="error-msg" role="alert"></div>`,
    '<button class="primary" id="letter-table-save">保存清单</button><button data-action="close">取消</button>', true);

  const grid=$('#letter-table-grid'), dialog=grid.closest('dialog');
  const notice=$('#letter-manager-status'), error=$('#letter-table-error'), save=$('#letter-table-save');
  const add=$('#letter-manager-add'), batch=$('#letter-manager-batch');
  const addChoices=$('#letter-manager-add-choices'), batchChoices=$('#letter-manager-batch-choices');
  const selectionLabel=$('#letter-manager-selection');
  const options=(items,value)=>items.map(([id,label])=>`<option value="${esc(id)}" ${id===value?'selected':''}>${esc(label)}</option>`).join('');
  const choices={
    type:LETTER_TEMPLATES.map(t=>[t.id,t.name]),
    round:[['first','首次'],['repeat','再次征询'],['revised','路径调整后重新征询']],
    status:['未发函','已发函待复函','已完成'].map(value=>[value,value]),
    allowAlternatives:[['','否'],['是','是']],
  };
  function cell(row,i,key,label){
    const attrs=`data-row="${i}" data-col="${key}" aria-label="第${i+1}行${label}"`;
    if(!choices[key])return `<textarea rows="2" ${attrs}>${esc(row[key])}</textarea>`;
    const value=key==='allowAlternatives'&&row[key]===true?'是':row[key]||'';
    const items=choices[key].some(([v])=>v===value)||!value?choices[key]:[[value,value],...choices[key]];
    return `<select ${attrs}>${options(items,value)}</select>`;
  }
  function updateSelection(){
    const selectAll=grid.querySelector('#letter-manager-select-all');
    const count=selectedRows.size;
    selectAll.checked=count>0&&count===rows.length;
    selectAll.indeterminate=count>0&&count<rows.length;
    selectionLabel.textContent='已选 '+count+' 项';
    batch.disabled=save.disabled||!count;
  }
  function paint(){
    const content=rows.map((row,i)=>`<tr>
      <td class="letter-selection-cell"><input type="checkbox" data-select-row="${i}" aria-label="选择第${i+1}行" ${selectedRows.has(row)?'checked':''}></td>
      ${TABLE_FIELDS.map(([key,label])=>`<td>${cell(row,i,key,label)}</td>`).join('')}
      <td><button type="button" data-delete-row="${i}" aria-label="删除第${i+1}行">删除</button></td></tr>`).join('');
    grid.innerHTML=`<table class="letter-input-table letter-edit-table" aria-label="协议清单">
      <thead><tr><th class="letter-selection-cell"><input id="letter-manager-select-all" type="checkbox" aria-label="全选协议事项" ${rows.length?'':'disabled'}></th>
      ${TABLE_FIELDS.map(([,label])=>`<th>${label}</th>`).join('')}<th>操作</th></tr></thead>
      <tbody>${content||`<tr><td colspan="${TABLE_FIELDS.length+2}">暂无协议事项</td></tr>`}</tbody></table>`;
    updateSelection();
  }
  function workingInput(source=rows){
    const ids=source.map(row=>String(row.id??'').trim()||originals.get(row).id);
    const values=source.map((row,i)=>TABLE_FIELDS.map(([key])=>key==='id'?ids[i]:row[key]??''));
    const recorded=source.map((row,i)=>({...originals.get(row),id:ids[i]}));
    const agreements=source.length?agreementsFromRows([TABLE_FIELDS.map(([,label])=>label),...values],recorded,{allowMissingUnit:true}).agreements:[];
    const input={...current,agreements};
    validateLettersInput(input,{allowEmpty:true});
    return input;
  }
  function toggleChoices(selected){
    for(const [button,menu] of [[add,addChoices],[batch,batchChoices]]){
      menu.hidden=menu!==selected;
      button.setAttribute('aria-expanded',String(!menu.hidden));
    }
  }
  async function perform(operation){
    if(save.disabled)return;
    save.disabled=add.disabled=batch.disabled=true;
    grid.inert=true;
    error.textContent='';
    notice.textContent='';
    toggleChoices(null);
    try { await operation(); }
    catch(e){ if(grid.isConnected)error.textContent=e.message; }
    finally { save.disabled=add.disabled=false;grid.inert=false;updateSelection(); }
  }
  const updateCell=({target})=>{if(target.dataset.col)rows[+target.dataset.row][target.dataset.col]=target.value;};
  grid.oninput=updateCell;
  grid.onchange=event=>{
    const input=event.target;
    if(input.id==='letter-manager-select-all'){
      selectedRows.clear();
      if(input.checked)rows.forEach(row=>selectedRows.add(row));
      for(const checkbox of grid.querySelectorAll('[data-select-row]'))checkbox.checked=input.checked;
    }else if(input.hasAttribute('data-select-row')){
      const row=rows[+input.dataset.selectRow];
      if(input.checked)selectedRows.add(row);
      else selectedRows.delete(row);
    }else{
      updateCell(event);
      return;
    }
    updateSelection();
  };
  grid.onclick=e=>{
    const button=e.target.closest('[data-delete-row]');
    if(button){
      const [row]=rows.splice(+button.dataset.deleteRow,1);
      selectedRows.delete(row);
      paint();notice.textContent='';error.textContent='';
    }
  };
  const toolbar=dialog.querySelector('.letter-manager-toolbar');
  toolbar.closest('.modal-body').addEventListener('click',event=>{
    if(!toolbar.contains(event.target))toggleChoices(null);
  });
  toolbar.addEventListener('focusout',event=>{
    if(event.relatedTarget&&!toolbar.contains(event.relatedTarget))toggleChoices(null);
  });
  toolbar.addEventListener('keydown',event=>{
    if(event.key!=='Escape'||addChoices.hidden&&batchChoices.hidden)return;
    event.preventDefault();
    const trigger=addChoices.hidden?batch:add;
    toggleChoices(null);
    trigger.focus();
  });
  add.onclick=()=>toggleChoices(addChoices.hidden?addChoices:null);
  batch.onclick=()=>toggleChoices(batchChoices.hidden?batchChoices:null);
  $('#letter-manager-manual').onclick=()=>{
    toggleChoices(null);
    if(rows.length>=500){error.textContent='最多 500 项协议';return;}
    rows.push(makeRow({id:'AGR-'+crypto.randomUUID(),scope:'',unit:'',type:'general',points:'',round:'first',status:'未发函',facts:{},attachments:[]}));
    error.textContent='';
    notice.textContent='';
    paint();
    grid.querySelector(`[data-row="${rows.length-1}"][data-col="unit"]`)?.focus();
  };
  for(const format of ['json','excel']){
    const field=$('#letter-manager-'+format+'-file');
    $('#letter-manager-'+format).onclick=()=>{toggleChoices(null);field.click();};
    field.onchange=async()=>{
      const file=field.files[0];
      field.value='';
      if(!file)return;
      await perform(async()=>{
        const imported=await readManagementImport(file,format,current,api);
        if(!dialog.open||!grid.isConnected)return;
        const existingIds=new Set(rows.map(row=>String(row.id??'').trim()||originals.get(row).id));
        const fresh=imported.filter(row=>!existingIds.has(row.id));
        if(rows.length+fresh.length>500)throw new Error('导入后协议事项不能超过 500 项');
        rows.push(...fresh.map(makeRow));
        paint();
        const duplicates=imported.length-fresh.length;
        notice.textContent=`已加入 ${fresh.length} 项${duplicates?`，跳过 ${duplicates} 项重复编号`:''}。保存清单后生效。`;
      });
    };
  }
  $('#letter-manager-delete-selected').onclick=()=>{
    const count=selectedRows.size;
    if(!count)return;
    for(let i=rows.length-1;i>=0;i--)if(selectedRows.has(rows[i]))rows.splice(i,1);
    selectedRows.clear();
    toggleChoices(null);
    paint();
    error.textContent='';
    notice.textContent='已移除 '+count+' 项。点击「保存清单」后生效。';
  };
  const selectedInput=()=>workingInput(rows.filter(row=>selectedRows.has(row)));
  $('#letter-manager-export-json').onclick=()=>perform(async()=>{
    env.download('协议征询函输入.json',JSON.stringify(selectedInput(),null,2),'application/json');
  });
  $('#letter-manager-export-excel').onclick=()=>perform(async()=>{
    const file=await api('/api/v1/letter-input/export',{input:selectedInput()});
    if(!dialog.open||!grid.isConnected)return;
    env.download(file.name,Uint8Array.from(atob(file.base64),letter=>letter.charCodeAt(0)),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
  });
  save.onclick=()=>perform(async()=>{
    await apply({input:workingInput(),newProject:false,hasProject:false});
    if(grid.isConnected)dialog.close();
    env.render();
  });
  paint();
}
