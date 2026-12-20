import {outwardText,allowedSensitiveName,sensitiveFeature} from './letter-scenario.mjs';
const present=v=>v!==undefined&&v!==null&&String(v).trim()!=='';
export const SPECIAL_LETTER_TEMPLATES=[
 {id:'grounding',name:'接地极址与接地极线路征询',version:'1.0',source:'接地极址及接地极线路发函样例',required:[],attachments:['路径图'],purpose:'征询接地极址及配套接地极线路方案，不代替选址或审批结论'},
 {id:'railway',name:'铁路协调征询',version:'1.0',source:'铁路协调发函样例',required:[['facilityName','铁路或相关设施名称']],attachments:['路径图','坐标表'],purpose:'征询线路与现状或规划铁路平行、跨越等关系的协调意见'},
 {id:'seismic',name:'地震监测协调征询',version:'1.0',source:'地震监测协调发函样例',required:[],attachments:['路径图','坐标表'],purpose:'征询线路与地震监测设施的协调意见，监测设施名称和范围须按实际资料填写'},
 {id:'military',name:'军事设施协调征询',version:'1.0',source:'军事设施协调发函样例',required:[],attachments:['路径图','坐标表'],purpose:'征询线路路径与相关军事设施的协调意见，不推断设施位置或审批结果'}
];
export const CROSSING_FIELDS={
 highway:[['facilityName','公路名称'],['spanStart','起点杆塔'],['spanEnd','终点杆塔'],['angleDeg','跨越角 °'],['spanLengthM','档距 m'],['horizontalDistanceM','塔路最小水平距离 m'],['clearanceM','导线至路面最小距离 m'],['chainage','跨越点里程']],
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
// Keep the source rows for validation and editing. Only publish values supplied for this span.
const textValue = value => typeof value === 'string' ? value.trim() : '';
const sentence = text => !text || /[。！？!?]$/.test(text) ? text : text+'。';
export const unconfirmedDatum = value => /演示基准|待核实|待确认|待补充/.test(value);
const knownPlace = value => {
 const text = textValue(value);
 return /待补|待定|待核|待确|未提供|未知|^[-—]+$/.test(text) ? '' : text;
};

export function routeDetails(project, route) {
 const start = knownPlace(route.start) || knownPlace(project.start);
 const end = knownPlace(route.end) || knownPlace(project.end);
 const via = Array.isArray(route.via) ? route.via.map(knownPlace).filter(Boolean) : [];
 const length = route.lengthKm ?? route.length;
 const towers = route.towers;
 const terrain = knownPlace(route.terrain);
 return {
  ...(start && {start}), ...(end && {end}), ...(via.length && {via}),
  ...(Number.isFinite(length) && length > 0 && {length}),
  ...(terrain && {terrain}),
  ...(Number.isSafeInteger(towers) && towers > 0 && {towers}),
 };
}

const array = value => Array.isArray(value) ? value : [];
const linearFeature = /道路|公路|高速|国道|省道|县道|乡道|铁路|河流|河道|航道|水系|输电|电力线/;
const privateArea = /生态|保护|红线|水源|湿地|公园|矿区|军事|敏感|机场|监测台/;
const nameOf = item => textValue(typeof item==='string'?item:(item?.name || item?.label || item?.featureName));
const featureOf = item => item?.feature_uid || item?.featureId;
const sensitiveEvent = item => item?.sensitive===true || privateArea.test(item?.category) || sensitiveFeature(nameOf(item));
const ordered = values => array(values).filter(item=>Number.isFinite(item?.start_m) && item.start_m>=0)
 .sort((a,b)=>a.start_m-b.start_m);

// Only the reviewed route and this recipient's own associations can supply names.
// No raw points, rule assessments or distances are passed into the outgoing fields.
export function letterGeography(route,agreement){
 const evidence=agreement.recipientEvidence;
 const references=new Set([agreement.segmentId,...array(evidence?.eventIds)].filter(Boolean));
 const permitted=new Set(array(agreement.sensitiveNames).map(allowedSensitiveName).filter(Boolean));
 const excluded=new Set();
 const feature=agreement.featureName || agreement.facts?.facilityName;
 const direct=[agreement.scope,agreement.subject].filter(Boolean);
 if(sensitiveFeature(feature) && allowedSensitiveName(feature))permitted.add(feature);
 for(const point of [...array(route.sensitivePoints),...array(route.events).filter(sensitiveEvent)]){
  const name=allowedSensitiveName(nameOf(point));
  if(!name || (name===point?.category && !point?.name))continue;
  const linked=permitted.has(name) || name===feature || direct.some(field=>field.includes(name)) ||
   (agreement.featureId && featureOf(point)===agreement.featureId) ||
   references.has(point?.fact_id) || array(point?.agreementIds).includes(agreement.id);
  if(linked)permitted.add(name);
  else excluded.add(name);
 }
 return {names:[...permitted],excluded:[...excluded].filter(name=>!permitted.has(name))};
}

// Use the same chainage ordering and relationships as the route comparison report.
// An overlap or a contact alone never establishes occupation or a physical crossing.
function measuredSteps(route,clean){
 const steps=[];
 for(const level of ['county','town','village']){
  const profile=route.administrative_profile?.[level];
  for(const run of ordered(profile?.runs)){
   if(run.labels?.length!==1)continue;
   const name=clean(knownPlace(profile.areas?.[run.labels[0]]?.name));
   if(name)steps.push({at:run.start_m,name,verb:'途经'});
  }
 }
 for(const event of ordered(route.events)){
  if(sensitiveEvent(event) || event.major===false || /^(?:true|1|是|隧道)$/i.test(String(event.tunnel)))continue;
  const name=clean(nameOf(event)),category=textValue(event.category);
  if(!name || name===category || /保护|范围|缓冲/.test(category))continue;
  let verb='';
  if(['contact','overlap','near'].includes(event.relation))verb='临近';
  else if(['cross','traverse'].includes(event.relation)){
   if(linearFeature.test(category || name))verb='跨越';
   else if(event.relation==='traverse' && event.major===true)verb='穿越';
  }
  if(verb && (linearFeature.test(category || name) || event.design || event.major===true)){
   steps.push({at:event.start_m,name,verb});
  }
 }
 return steps.sort((a,b)=>a.at-b.at);
}

function waypointSteps(values,clean){
 const result=[];
 for(const value of values){
  const text=clean(value);
  if(!text)continue;
  const match=text.match(/^(途经|经过|跨越|穿越|临近|经)(.+)$/);
  result.push({name:match?match[2]:text,verb:match?.[1] || '途经'});
 }
 return result;
}

function stepText(steps){
 const clauses=[];
 let last;
 for(const step of steps){
  if(last?.name===step.name && last.verb===step.verb)continue;
  if(last?.verb===step.verb)clauses[clauses.length-1]+='、'+step.name;
  else clauses.push(step.verb+step.name);
  last=step;
 }
 return clauses.join('，');
}

function routeNarrative(project,route,geography){
 const {names,excluded}=geography;
 const clean=value=>outwardText(value,names,excluded);
 const place=value=>sensitiveFeature(value)||names.some(name=>value.includes(name))?'':clean(value);
 let summary=clean(textValue(route.summary));
 const {start,end,via=[],length,towers,terrain}=routeDetails(project,route);
 const from=clean(start),to=clean(end);
 // Reorder an explicitly supplied end-before-via sentence, without guessing direction.
 summary=summary.replace(/(引出|出发|起于[^，。]+)，(接入|接至|止于)([^，。]+)，((?:途经|经过|依次经)[^，。]+)/g,'$1，$4，$2$3');
 const measured=measuredSteps(route,place);
 const manual=waypointSteps(via.filter(item=>item!==from && item!==to),place);
 // Without measured administrative runs, keep the supplied waypoint order.
 // A separate clause describes measured actions without assigning them to a town.
 const orderedPlaces=measured.some(s=>s.verb==='途经');
 const steps=orderedPlaces ? measured : [...manual,...measured.filter(s=>!manual.some(m=>m.name===s.name))];
 const sequence=stepText(steps);
 const line=[];
 if(!summary){
  if(from)line.push('起于'+from);
  if(sequence)line.push(sequence);
  if(to)line.push('止于'+to);
 }else{
  if(sequence){
   // Replace an abbreviated place list only when all its places occur in the
   // supplied sequence, so intermediate crossings stay between the right towns.
   summary=summary.replace(/(?:途经|经过)([^，。；]+)/, (original,places)=>{
    const entries=places.split(/[、和及]/).filter(Boolean);
    return entries.every(name=>steps.some(step=>step.name.includes(name)))?sequence:original;
   });
   summary=summary.replace(/^((?:本次征询)?(?:拟建)?线路)(?:由|从)([^，。]+?)至([^，。]+)(?=[，。]|$)/,'$1起于$2，止于$3');
  }
  const terminal=summary.match(/(?:，|。)?(?:止于|接入|接至|终至|终点为)[^，。]+/);
  const extra=stepText(steps.filter(step=>!summary.includes(step.name)));
  if(from && !summary.includes(from) && !/起于|起点|引出|出发/.test(summary))summary='拟建线路起于'+from+'，'+summary;
  if(extra && terminal){
   summary=summary.replace(terminal[0],'，'+extra+'，'+terminal[0].replace(/^[，。]/,''));
  }else if(extra)line.push(extra);
  if(to && !summary.includes(to) && !terminal)line.push('止于'+to);
 }
 const scale=[];
 if(length && !/(?:全长|路径长|长度|[\d.]\s*(?:公里|千米|km))/i.test(summary))scale.push('线路路径长约'+length+'千米');
 if(towers && !/杆塔.{0,10}基|\d+\s*基/.test(summary))scale.push('拟设杆塔'+towers+'基');
 if(terrain && clean(terrain) && !summary.includes(terrain) && !summary.includes('地形'))scale.push('沿线地形为'+clean(terrain));
 return [sentence(summary),line.length?sentence('拟建线路'+line.join('，')):'',sentence(scale.join('，'))].join('');
}

export function describeRoute(project,route,agreement={}){
 return routeNarrative(project,route,letterGeography(route,agreement));
}

export function letterPath(project,route,agreement,compare){
 const schemes=array(route.schemes);
 const selected=route.schemeId || route.id;
 const ids=compare && agreement.comparisonSchemeIds?.length ? agreement.comparisonSchemeIds : [selected];
 const paths=schemes.length?ids.map(id=>{
  const matches=schemes.filter(s=>s?.id===id);
  return matches.length===1 ? matches[0] : null;
 }):[route];
 if((route.schemes!==undefined && !schemes.length) || (ids.length>1 && !schemes.length) ||
    paths.some(s=>!s || (s.version && s.version!==route.version)) ||
    (schemes.length && agreement.recipientEvidence?.sourceScheme && !ids.includes(agreement.recipientEvidence.sourceScheme))){
  return {summary:'',names:[],excluded:[],mismatch:true};
 }
 const names=new Set(),excluded=new Set(),blocks=[];
 for(const path of paths){
  const geography=letterGeography(path,agreement);
  for(const name of geography.names)names.add(name);
  for(const name of geography.excluded)excluded.add(name);
  const text=routeNarrative(project,path,geography);
  if(!text)return {summary:'',names:[],excluded:[],mismatch:schemes.length>0};
  const label=paths.length>1?(textValue(path.name)||'方案'+path.id)+'：':'';
  blocks.push(label+text);
 }
 return {summary:blocks.join('\n\n'),names:[...names],excluded:[...excluded].filter(name=>!names.has(name))};
}

// Strip only references to an inline table. Named attachments such as 杆塔坐标表 stay intact.
export function withoutTableLead(value) {
 return value
  .replace(/(?:本次相关技术资料如下[：:]\s*)?本次涉及\d+处跨越，逐项参数见(?:公路跨越技术参数表|河道与航道跨越明细表)。?/g,'')
  .replace(/[，,；;]?[ \t]*(?:(?:各档|各处|具体|相关|详细|逐项|跨越点)?(?:位置和技术条件|跨越位置及参数|跨越参数|技术参数|参数|技术条件|情况|数据|明细))?(?:具体|详)?(?:见|如)(?:[上下附]表|表格|表\s*[\d一二三四五六七八九十]+|(?:专项|公路跨越|河道与航道跨越|跨越)?(?:技术)?(?:参数表|明细表))(?:所示|所列)?[：:]?(?=[。；，\n]|$)/g,'')
  .replace(/(^|[。！？])\s*。/g,'$1').trim();
}

export function hasInlineTable(text){
 return /(?:见|如)(?:[上下附]表|表格|表\s*[\d一二三四五六七八九十])|(?:跨越|专项|技术)(?:技术)?(?:参数表|明细表)|[|｜][^\n]*[|｜]|\S\t[^\n]+\t\S|<table\b/i.test(text);
}

export function routeAndRequest(summary, scope, points, rows){
 // Some imports put a location paragraph (including original coordinates) before the request.
 const boundary = points.search(/(?:(?<=[。！？])\s*|\n\s*\n)(?=(?:现请|请|恳请|敬请|烦请|望贵|现就))/u);
 let local = '';
 if(boundary>0 && !/^(?:请|现请|恳请|敬请|烦请|现就|望贵)/.test(points)
    && /线路|路径|线位|跨越|塔位|站址|征询范围|沿线/.test(points.slice(0,boundary))){
  local = points.slice(0,boundary);
  points = points.slice(boundary).trim();
 }
 // A collective “分别以…” may enumerate facilities in a different order from the rows.
 if(rows.length>1 && rows.every(r=>r.spanStart && r.spanEnd && r.facilityName)){
  const spans = rows.map(r=>r.spanStart+'至'+r.spanEnd).join('、');
  const collective = '，分别以'+spans+'跨越。';
  if(local.includes(collective)){
   local = local.replace(collective,'。').replace(/^本次专项涉及/,'本段线路拟跨越');
  }
 }
 // A location in the current matter may refine a county on the route. Only
 // insert an action at a named match, never guess where an unlocated crossing lies.
 const crossing = local.match(/^线路在([^，。]{1,16}?[县区])([^，。]{1,12}?[镇乡村])拟以([^，。]{1,60})档跨越([^，。]{1,70})。/);
 if(crossing && rows.some(row=>row.spanStart+'至'+row.spanEnd===crossing[3] && row.facilityName===crossing[4])){
  const [,county,town,span,object]=crossing;
  const prefix='途经';
  const start=summary.indexOf(prefix),at=summary.indexOf(county,start);
  const rest=summary.slice(at+county.length);
  if(start>=0 && at>start && !summary.includes(town) && !/[。]/.test(summary.slice(start,at)) && /^[、，和]/.test(rest)){
   const onward=rest.replace(/^[、和]/,'，随后经');
   summary=summary.slice(0,at)+county+town+'，拟以'+span+'档跨越'+object+onward;
   local=local.slice(crossing[0].length);
  }
 }
 const town=local.match(/([^，。]{1,8}[县区])(?:内|境内)涉及([^，。]{1,12}[镇乡村])，/);
 if(town && summary.includes(town[1]) && !summary.includes(town[2])){
  summary=summary.replace(town[1],town[1]+town[2]);
  local=local.replace(town[0],'');
 }
 const area = scope.split(/[；;\n]/).map(knownPlace).filter(Boolean).join('、');
 // Retain the township prefix when the authored paragraph already names the same site.
 const site = local.match(/^本次征询范围为([^。，]+附近)/)?.[1];
 const section = area.replace(/(?:线路)?区段$/,'') || area;
 if(site && section.endsWith(site))local=local.replace(site,section);
 const covered = local+(/[县区市镇乡村]$/.test(area) && !town?'':summary);
 const areaParts = section.replace(/跨越段$/,'').split(/及其|[、，/]|(?<=[县区市])(?=.)/).map(x=>x.trim());
 const includeArea = area && !covered.includes(area)
  && !areaParts.every(place=>covered.includes(place) || rows.some(r=>r.facilityName===place));
 let range = '';
 if(includeArea){
  if(/^[A-Za-z]+-\d+$/.test(area))range='本次征询涉及'+area+'区段。';
  else if(/[县区市镇乡村]$/.test(area))range='本函就'+area+'境内的线路路径征询意见。';
  else range=sentence('本次征询范围为'+area);
 }
 const detail = local && !summary.includes(local) ? local : '';
 // A short scope belongs with the route. A supplied account of the site gets its own paragraph.
 const routeSummary = detail.length>28 ? [summary,range+detail].filter(Boolean).join('\n\n') : summary+range+detail;
 return {routeSummary,points};
}

const nearby = relation => ['contact','overlap','near','临近','邻近','触边'].includes(relation);
export function crossingProse(rows, type, routeSummary, relation){
 if(nearby(relation)){
  const facilities=[...new Set(rows.map(r=>r.facilityName).filter(Boolean))];
  return facilities.length?'本段线路临近'+facilities.join('、')+'。':'';
 }
 return rows.map(row=>{
  const {facilityName,spanStart,spanEnd,angleDeg,spanLengthM,horizontalDistanceM,clearanceM,chainage} = row;
  const span = spanStart && spanEnd ? spanStart+'至'+spanEnd : '';
  const crossing = facilityName || (type==='water'?'河道':'公路');
  const position = span ? '拟在'+span+'档跨越'+crossing : '拟跨越'+crossing;
  const facts = [];
  if(!Object.values(row).some(present))return '';
  // The route may already state the river, location and both towers.
  const described = type==='water' && span && facilityName && routeSummary.includes(span+'档跨越'+facilityName);
  if(!described)facts.push('线路'+position);
  if(!span && spanStart)facts.push('跨越档起点杆塔为'+spanStart);
  if(!span && spanEnd)facts.push('跨越档终点杆塔为'+spanEnd);
  if(type==='water')return sentence(facts.join('，'));
  if(present(chainage)){
   const location = String(chainage).replace(/^跨越/,'');
   const roadPart = /匝道|主线|辅道|出入口/.test(location);
   const redundant = crossing.endsWith(location) || /^(?:高速|高速公路)(匝道|主线)$/.test(location) && crossing.endsWith(location.slice(-2));
   if(!redundant){
    facts.push((roadPart?'跨越位置为':'跨越点里程为')+location);
   }
  }
  if(present(angleDeg))facts.push('跨越角为'+angleDeg+'°');
  if(present(spanLengthM))facts.push('档距为'+spanLengthM+'米');
  const distances = [];
  if(present(horizontalDistanceM))distances.push('杆塔至公路的最小水平距离为'+horizontalDistanceM+'米');
  if(present(clearanceM))distances.push('导线至路面的最小距离为'+clearanceM+'米');
  return sentence(facts.join('，'))+sentence(distances.join('，'));
 }).filter(Boolean).join('\n\n');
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
 water: ['河道或航道跨越', '先交代沿线区段，再按档叙述河流和两侧杆塔，最后说明河道或通航管理事项。'],
 highway: ['公路跨越', '先说明线路走向，按档叙述跨越对象、杆塔、里程、角度、档距和距离，再征询跨越意见。'],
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
 if(CROSSING_FIELDS[a.type]){const names=[...new Set(crossingRows(a).map(r=>r.facilityName).filter(Boolean))];subject=(nearby(a.relationType)?'临近':'跨越')+(names.length>2?(a.type==='water'?'河道及航道':'公路'):names.join('、')||(a.type==='water'?'河道':'公路'))+'路径方案';}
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
 const paragraphs = blocks.map(block => block.includes('{{requestItems}}') ? '{{requestItems}}' : withoutTableLead(block)).filter(Boolean);
 // Older custom templates relied on the exporter to append the crossing data.
 if(tokens.specialFacts && !paragraphs.some(block=>block.trim()==='{{specialFacts}}')){
  paragraphs.splice(paragraphs.findIndex(block=>block.trim()==='{{routeSummary}}')+1,0,'{{specialFacts}}');
 }
 return joinFactIntroductions(paragraphs, tokens)
  .map(block => block.replace(/\{\{(\w+)\}\}/g, (_, key) => tokens[key] || ''))
  .filter(block => block.trim());
}
