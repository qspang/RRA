const present=v=>v!==undefined&&v!==null&&String(v).trim()!=='';
export const SPECIAL_LETTER_TEMPLATES=[
 {id:'grounding',name:'接地极址与接地极线路征询',version:'1.0',source:'接地极址及接地极线路发函样例',required:[],attachments:['路径图'],purpose:'征询接地极址及配套接地极线路方案，不代替选址或审批结论'},
 {id:'railway',name:'铁路协调征询',version:'1.0',source:'铁路协调发函样例',required:[['facilityName','铁路或相关设施名称']],attachments:['路径图','坐标表'],purpose:'征询线路与现状或规划铁路平行、交叉等关系的协调意见'},
 {id:'seismic',name:'地震监测协调征询',version:'1.0',source:'地震监测协调发函样例',required:[],attachments:['路径图','坐标表'],purpose:'征询线路与地震监测设施的协调意见，监测设施名称和范围须按实际资料填写'},
 {id:'military',name:'军事设施协调征询',version:'1.0',source:'军事设施协调发函样例',required:[],attachments:['路径图','坐标表'],purpose:'征询线路路径与相关军事设施的协调意见，不推断设施位置或审批结果'}
];
export const CROSSING_FIELDS={
 highway:[['facilityName','公路名称'],['spanStart','起点杆塔'],['spanEnd','终点杆塔'],['angleDeg','交叉角 °'],['spanLengthM','档距 m'],['horizontalDistanceM','塔路最小水平距离 m'],['clearanceM','导线至路面最小距离 m'],['chainage','跨越点里程']],
 water:[['facilityName','河流或航道名称'],['spanStart','起点杆塔'],['spanEnd','终点杆塔'],['coordinateSystem','坐标基准']]
};
const rowNumbers=new Set(['angleDeg','spanLengthM','horizontalDistanceM','clearanceM']);
export function crossingRows(a){
 if(!CROSSING_FIELDS[a.type])return [];
 const rows=a.crossings===undefined?[a.facts||{}]:a.crossings;
 return rows.map(row=>Object.fromEntries(CROSSING_FIELDS[a.type].map(([k])=>[k,row[k]??(['facilityName','coordinateSystem'].includes(k)?a.facts?.[k]:'')??''])));
}
export function validateCrossingRows(a){
 if(a.crossings===undefined)return;
 const fields=CROSSING_FIELDS[a.type];
 if(!fields||!Array.isArray(a.crossings)||!a.crossings.length||a.crossings.length>50)throw new Error('跨越明细仅适用于公路/河道，每份协议须为1至50行');
 const allowed=new Set(fields.map(([k])=>k));
 for(const [i,row] of a.crossings.entries()){
  if(!row||typeof row!=='object'||Array.isArray(row))throw new Error('第'+(i+1)+'行跨越明细格式无效');
  for(const [k,v] of Object.entries(row)){
   if(!allowed.has(k))throw new Error('跨越明细存在未支持字段：'+k);
   if(!present(v))continue;
   if(rowNumbers.has(k)){
    if(typeof v!=='number'||!Number.isFinite(v)||v<0||k==='angleDeg'&&v>180)throw new Error('第'+(i+1)+'行跨越明细的'+k+'数值无效');
   }else if(typeof v!=='string'||v.length>500)throw new Error('跨越明细的'+k+'须为不超过500字的文字');
  }
 }
}
export function crossingTables(a){
 const rows=crossingRows(a),value=v=>present(v)?String(v):'待补';
 if(a.type==='highway')return [{title:'公路跨越技术参数表',headers:['序号','公路','跨越档','交叉角','档距 m','塔路距离 m','导线至路面 m','里程'],rows:rows.map((f,i)=>[String(i+1),value(f.facilityName),value(f.spanStart)+'～'+value(f.spanEnd),present(f.angleDeg)?f.angleDeg+'°':'待补',value(f.spanLengthM),value(f.horizontalDistanceM),value(f.clearanceM),value(f.chainage)])}];
 if(a.type==='water')return [{title:'河道与航道跨越明细表',headers:['序号','河流或航道','起点杆塔','终点杆塔','坐标基准'],rows:rows.map((f,i)=>[String(i+1),value(f.facilityName),value(f.spanStart),value(f.spanEnd),value(f.coordinateSystem)])}];
 return [];
}
export function normalizeAttachmentName(value){
 let text=String(value??'').trim();
 for(let i=0;i<3;i++){const next=text.replace(/^(?:附件\s*)?(?:\d{1,2}|[一二三四五六七八九十]+)\s*[.．、:：）)]\s*/,'');if(next===text||!next.trim())break;text=next.trim();}
 return text;
}
const recipientStyles = [
 [/人民政府$/, 'government', '贵府', '属地协调与组织研究'],
 [/林场$/, 'forest', '贵场', '林场与林地管理'],
 [/公司$/, 'operator', '贵公司', '运营管理与工程衔接'],
 [/中心$/, 'center', '贵中心', '管理范围与专业协调'],
 [/林业.*局$/, 'forestry', '贵局', '林地与林业管理'],
 [/生态环境.*局$/, 'environment', '贵局', '生态保护与环境管理'],
 [/自然资源.*局$/, 'resources', '贵局', '规划用地与自然资源'],
 [/局$/, 'department', '贵局', '部门职责范围内的核查与意见'],
];
const topicStyles = {
 water: ['河道或航道跨越', '工程及跨越位置和档位在前，图表紧接其后；再写本轮已经列明的河道或通航管理事项。'],
 highway: ['公路跨越', '用路径和跨越位置引出技术参数表，表后征询跨越意见；只在已列明时提及后续手续。'],
 mineral: ['矿产资源核查', '说明核查区段、范围及坐标资料；主管部门用申请核查的口吻，矿权单位用商请核对和协调的口吻。'],
 aviation: ['民航协调', '写明线位、塔位与相关设施的关系，以及本次提请核对的高程或净空事项。'],
 grounding: ['接地极址与配套线路', '区分极址与配套线路，征询两者实际涉及的事项。'],
 railway: ['铁路设施协调', '按已给事实说明临近、平行或跨越等关系，再提请核对所列协调事项。'],
 seismic: ['地震监测设施协调', '围绕本次线路与监测设施的协调事项请对方研究。'],
 military: ['军事设施协调', '仅就已提供的线路协调事项请对方研究。'],
};

export function letterProseStyle({type,unit=''}) {
 const [, recipient, address, focus] = recipientStyles.find(([pattern]) => pattern.test(unit.trim()))
  ?? [null, 'other', '贵单位', '本轮具体征询事项'];
 const [topic, guidance] = topicStyles[type] ?? ['线路路径', recipient === 'government'
  ? '交代属地线路段和征询范围，请对方组织研究已明确的事项。'
  : '聚焦本单位对应区段和职责。林业、生态环境、自然资源等部门分别写各自的核查事项。'];
 return {recipient, address, focus, topic, guidance};
}

export const letterReplyRequested = /函复|(?:请|望|并|后|书面|尽快|及时)(?:回函|回复|答复|反馈)/;
export const internalLetterNote = /模拟(?:测试事项|复核|演示|件)|仅供(?:测试|复核|演示)|流程复测|内部(?:审校|复核|复审|核查)(?:稿|意见|备注)?|待人工复核|草稿待复核/;
const leadingRequest = /^(?!(?:核查|协调|研究)(?:范围|结果|意见|内容|安排)(?:[：:]|为|是|如下))(?:核[查对实]|复核|审查|确认|明确|协调|组织|提供|研判|研究|说明|提出|告知|反馈|书面回复)/;

export function requestParagraph(value, agreement={}){
 const text=String(value??'').trim();if(!text)return '';
 const {address, recipient, topic} = letterProseStyle(agreement);
 let paragraph = text;
 if (leadingRequest.test(text)) paragraph = '请'+address+text;
 else if (!/[。！？!?]/.test(text) && !/^(?:现|请|恳请|敬请|烦请|望|为|本次|兹|拟)/.test(text)) {
  const lead = agreement.type === 'mineral'
   ? (recipient === 'operator' ? '现商请'+address+'核对以下事项' : '现申请'+address+'核查以下事项')
   : recipient === 'government' ? '请'+address+'组织研究以下事项'
   : agreement.type === 'general' ? '现就以下事项征询'+address+'意见' : '现就'+topic+'事项征询'+address+'意见';
  paragraph = lead+'：'+text.replace(/[；;，,]+$/,'');
 }
 // Preserve authored requests and use a single reply sentence when the input has none.
 if (letterReplyRequested.test(paragraph)) return paragraph;
 paragraph = /[。！？!?]$/.test(paragraph) ? paragraph : paragraph.replace(/[；;，,]+$/,'')+'。';
 const reply = agreement.type==='mineral' ? '请将核查意见书面函复。'
  : recipient==='government' ? '请将研究意见书面函复。' : '请研究后书面函复。';
 return paragraph+reply;
}
export function buildConsultationTitle(projectName,subject,action='征询'){
 const name=String(projectName??'').trim();
 subject=String(subject??'').trim();
 if(name && subject.startsWith(name))subject=subject.slice(name.length).trimStart();
 // Keep the full project name and move the action after the subject when it starts with the same wording.
 return /^(?:再次|重新)?征询/.test(name)
  ? '关于'+name+subject+'的'+action+'意见函'
  : '关于'+action+name+subject+'意见的函';
}
export function buildLetterTitle(a,projectName){
 const action=a.round==='repeat'?'再次征询':a.round==='revised'?'重新征询':'征询';
 const explicitSubject=a.subject?.trim();
 if(explicitSubject)return buildConsultationTitle(projectName,explicitSubject,action);
 if(a.type==='mineral')return '关于'+(a.round==='repeat'?'再次申请核查':a.round==='revised'?'重新申请核查':'申请核查')+projectName+'线路有无压覆矿产资源的函';
 let subject='路径方案';
 if(a.type==='grounding')subject='接地极址及接地极线路方案';
 if(a.type==='railway')subject='线路路径与'+(a.facts?.facilityName||'铁路设施')+'协调事项';
 if(a.type==='seismic')subject='线路路径与地震监测设施协调事项';
 if(a.type==='military')subject='线路路径与军事设施协调事项';
 if(CROSSING_FIELDS[a.type]){const names=[...new Set(crossingRows(a).map(r=>r.facilityName).filter(Boolean))];subject='跨越'+(names.length>2?(a.type==='water'?'河道及航道':'公路'):names.join('、')||(a.type==='water'?'河道':'公路'))+'路径方案';}
 return buildConsultationTitle(projectName,subject,action);
}

const factParagraph = /^\{\{(projectOverview|routeSummary|requestItems|specialFacts|historySummary)\}\}$/;
const introduction = /^([^\r\n。.!?！？；;：:{}]*如下(?:所示|所述)?)[ \t]*[。．.：:]?$/;
const paragraphLabel = /^([^\r\n。.!?！？；;：:{}]+)[：:]$/;

// Raw fact placeholders are validated on their own before this display step.
export function joinFactIntroductions(blocks, tokens) {
 const paragraphs = [];
 for (let i = 0; i < blocks.length; i++) {
  const block = blocks[i];
  const text = block.trim();
  const leadIn = text.match(introduction)?.[1];
  const lead = leadIn ?? text.match(paragraphLabel)?.[1]?.trimEnd();
  const fact = lead && blocks[i + 1]?.trim().match(factParagraph)?.[1];
  if (!fact) {
   // An unfinished “如下” transition adds no content on its own.
   if (!leadIn) paragraphs.push(block);
  } else {
   if (tokens[fact]) paragraphs.push(lead + '：{{' + fact + '}}');
   i++;
  }
 }
 return paragraphs;
}

export function assembleTemplateBody(blocks,tokens){
 // v1 templates wrapped requestItems, which is now a complete protected paragraph.
 const paragraphs = blocks.map(block => block.includes('{{requestItems}}') ? '{{requestItems}}' : block);
 return joinFactIntroductions(paragraphs, tokens)
  .map(block => block.replace(/\{\{(\w+)\}\}/g, (_, key) => tokens[key] || ''))
  .filter(block => block.trim());
}
