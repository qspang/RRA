export function chapterQuestions({api,base,doc,esc,host,key,section}) {
  function questionPanel(current){
    const pictures=new Map();
    for(const [i,b] of current.blocks.entries()){
      if(b.type==='image')pictures.set(b.file,current.blocks[i+1]?.type==='caption'?current.blocks[i+1].text:b.file);
      if(b.type==='table')for(const cell of b.rows.flat())for(const file of cell.images)pictures.set(file,cell.text||file);
    }
    const options=[...pictures].map(([file,label])=>'<option value="'+esc(file)+'">'+esc(label)+'</option>').join('');
    return '<details class="rd-ask"><summary>问本节内容或图件</summary><form>'+
      '<label>你的问题<textarea name="question" required maxlength="1500" rows="2" placeholder="例如：本节哪些跨越情况还需要现场核实？"></textarea></label>'+
      (options?'<label>回答依据<select name="image"><option value="">本节文字和表格</option>'+options+'</select></label>':'')+
      '<button class="primary" type="submit">提问</button><p role="status"></p><div class="rd-answer"></div></form></details>';
  }
  const questionKey=()=>key+'/question/description/'+section;
  function showAnswer(form,r,image){
    const out=form.querySelector('.rd-answer');
    form.querySelector('[role=status]').textContent=r.channel.toUpperCase()+' · '+r.model+(r.partial?' · 本节过长，本次仅使用节选':'');
    const answer=document.createElement('p');answer.textContent=r.answer;out.replaceChildren(answer);
    if(!r.sources.length)return;
    const sources=document.createElement('details'),summary=document.createElement('summary');
    summary.textContent='查看回答依据（'+r.sources.length+'）';sources.append(summary);
    for(const item of r.sources){
      const line=document.createElement('p');line.textContent='['+item.id+'] '+item.text;sources.append(line);
      const id=r.paragraphs?.[item.id];
      if(id){
        const button=document.createElement('button');button.type='button';button.dataset.edit=id;button.textContent='审校引用段落';sources.append(button);
      }else if(item.id==='图'&&image){
        const link=document.createElement('a');link.href=base()+'image?name='+encodeURIComponent(image);link.target='_blank';link.rel='noopener';link.textContent='查看所引图件 ↗';sources.append(link);
      }
    }
    out.append(sources);
  }
  async function ask(e){
    e.preventDefault();
    const form=e.currentTarget,button=form.querySelector('button'),msg=form.querySelector('[role=status]'),out=form.querySelector('.rd-answer');
    const fields=new FormData(form),image=fields.get('image')||null,question=fields.get('question');
    const slot=questionKey(),source=doc.source,version=doc.version;
    button.disabled=true;msg.textContent=image?'正在结合所选图件回答…':'正在查阅本节正文…';out.replaceChildren();
    try{
      const r=await api(base()+'ask',{source,version,section,question,image});
      showAnswer(form,r,image);
      try{sessionStorage.setItem(slot,JSON.stringify({source,version,question,image,result:r}));}catch{}
    }catch(err){msg.textContent=err.message;}finally{button.disabled=false;}
  }
  function bind(){
    const form=host.querySelector('.rd-ask form');
    if(form){
      form.onsubmit=ask;
      let last;
      try{last=JSON.parse(sessionStorage.getItem(questionKey()));}catch{}
      if(last?.source===doc.source&&last.version===doc.version){
        form.elements.question.value=last.question;
        if(form.elements.image)form.elements.image.value=last.image||'';
        showAnswer(form,last.result,last.image);
      }
    }
  }
  return {panel:questionPanel,bind};
}
