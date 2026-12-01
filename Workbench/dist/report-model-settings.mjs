const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export async function openReportModelSettings({modal,toast}) {
  const request=async(path,body)=>{
    const response=await fetch(path,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:undefined,body:body?JSON.stringify(body):undefined});
    const data=await response.json().catch(()=>({}));
    if(!response.ok)throw Error(data.error||'报告模型配置请求失败');
    return data;
  };
  let state;
  try {state=await request('/api/report-models');}
  catch(error){toast(error.message);return;}
  const show=channel=>{
    const model=state.models[channel];
    const field=(key,label,value,type='text')=>`<label class="field"><span>${label}</span><input name="${key}" type="${type}" value="${escape(value)}"></label>`;
    modal('路径报告模型配置',
      `<p>LLM 用于三个报告智能体和文字审校，VLM 用于图件问答与页面审阅。保存后供后续任务和问答使用。</p>
      <div class="actions"><button id="report-model-llm" class="${channel==='llm'?'primary':''}">文字模型 LLM</button><button id="report-model-vlm" class="${channel==='vlm'?'primary':''}">图像模型 VLM</button></div>
      <form id="report-model-form">
      ${field('api_base','API 地址',model.api_base||'')}${field('model_id','模型名称',model.model_id||'')}
      <label class="field"><span>密钥 · ${model.key_configured?'已配置，留空保留':'待配置'}</span><input name="api_key" type="password" autocomplete="new-password"></label>
      <div class="model-config-grid">${field('max_concurrency','并发数（1–15）',model.max_concurrency??10,'number')}${field('max_tokens','单次输出 Token 上限',model.max_tokens??8192,'number')}${field('timeout_s','超时秒数',model.timeout_s??180,'number')}</div>
      <div class="model-settings-options"><label class="checklabel"><input name="enabled" type="checkbox" ${model.enabled?'checked':''}>启用 ${channel.toUpperCase()}</label>
      <label class="checklabel"><input name="json_mode" type="checkbox" ${model.json_mode!==false?'checked':''}>使用 JSON 模式</label>
      <label class="checklabel"><input name="clear_key" type="checkbox">清除当前密钥</label></div>
      <p role="status"></p></form>`,
      '<button data-action="close">关闭</button><button id="report-model-test">测试已保存配置</button><button id="report-model-save" class="primary">保存配置</button>',true);
    const form=document.querySelector('#report-model-form');
    const message=form.querySelector('[role=status]');
    const save=document.querySelector('#report-model-save'),test=document.querySelector('#report-model-test');
    const switches=[document.querySelector('#report-model-llm'),document.querySelector('#report-model-vlm')];
    switches[0].onclick=()=>show('llm');switches[1].onclick=()=>show('vlm');
    const busy=value=>{for(const button of [save,test,...switches])button.disabled=value;};
    save.onclick=async()=>{
      const values=Object.fromEntries(new FormData(form));
      for(const key of ['enabled','json_mode','clear_key'])values[key]=form.elements[key].checked;
      for(const key of ['max_concurrency','max_tokens','timeout_s'])values[key]=Number(values[key]);
      busy(true);
      try {
        state=await request('/api/report-models',{...values,channel,revision:state.revision});
        if(form.isConnected){show(channel);document.querySelector('#report-model-form [role=status]').textContent='配置已保存，后续任务使用新设置。';}
      } catch(error){message.textContent=error.message;}
      finally{form.elements.api_key.value='';busy(false);}
    };
    test.onclick=async()=>{
      busy(true);message.textContent=channel==='vlm'?'正在发送测试图片并核对图像回答…':'正在测试已保存的文字模型…';
      try {
        const result=await request('/api/report-models/test',{channel});
        message.textContent='测试通过 · '+result.model;
      } catch(error){message.textContent=error.message;}
      finally{busy(false);}
    };
  };
  show('llm');
}
