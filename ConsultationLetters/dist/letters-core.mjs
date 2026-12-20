import {SPECIAL_LETTER_TEMPLATES,CROSSING_FIELDS,crossingRows,validateCrossingRows,crossingProse,describeRoute,letterPath,routeDetails,routeAndRequest,withoutTableLead,hasInlineTable,unconfirmedDatum,normalizeAttachmentName,requestParagraph,buildLetterTitle,assembleTemplateBody,internalLetterNote} from './letter-rules.mjs';
import {jsonEqual} from './json-values.mjs';
import {hasPositionDetail,hasPrivateLetterText,allowedSensitiveName,outwardText,publicationFields,allowsRouteAlternatives,conflictsWithSingleRoute,findAlternativeWording,letterAlternativeWording,singleRouteWording} from './letter-scenario.mjs';
// 函件结构来自两批用户参考资料的字段归纳；以下为可审阅模板，不复用历史印章、联系人或批复事实。
export const LETTER_TEMPLATES = [
 {id:'general',name:'一般路径征询',version:'1.0',source:'部门发函样例／林业、政府、生态环境',required:[],attachments:['路径图'],purpose:'征询所辖范围内线路路径方案的意见及后续协调要求'},
 {id:'water',name:'河道与航道征询',version:'1.0',source:'肇庆水利局发函／跨河档号与坐标附件',required:[['facilityName','河流或航道名称'],['spanStart','跨越档起点杆塔'],['spanEnd','跨越档终点杆塔'],['coordinateSystem','坐标基准']],attachments:['路径图','坐标表'],purpose:'征询河道或航道跨越路径方案及管理要求'},
 {id:'highway',name:'公路跨越征询',version:'1.0',source:'大埔电厂项目／S12梅龙高速跨越函技术表',required:[['facilityName','公路名称'],['spanStart','跨越档起点杆塔'],['spanEnd','跨越档终点杆塔'],['angleDeg','跨越角 °'],['spanLengthM','档距 m'],['horizontalDistanceM','杆塔至公路最小水平距离 m'],['clearanceM','导线至路面最小距离 m'],['chainage','跨越点里程']],attachments:['航带图','平断面图'],purpose:'征询线路跨越公路路径方案及相关协调意见'},
 {id:'mineral',name:'压覆矿产资源核查',version:'1.0',source:'压矿核查函／中心线范围及转角坐标表',required:[['leftBufferM','中心线左侧核查范围 m'],['rightBufferM','中心线右侧核查范围 m'],['coordinateSystem','坐标基准']],attachments:['路径图','坐标表'],purpose:'申请核查指定线路区段及经确认范围内的矿产资源情况'},
 {id:'aviation',name:'民航协调征询',version:'1.0',source:'民航发函／杆塔经纬度和拟建绝对高程附件',required:[['facilityName','机场名称'],['coordinateSystem','经纬度坐标基准'],['elevationDatum','高程基准']],attachments:['路径图','杆塔坐标高程表'],purpose:'征询相关线路与杆塔布置的航空协调意见'},
 ...SPECIAL_LETTER_TEMPLATES
];
export const TYPE_LABELS=Object.fromEntries(LETTER_TEMPLATES.map(t=>[t.id,t.name]));
export function resolveLetterTemplate(a,catalog=LETTER_TEMPLATES){
 if(a.templateId){const t=catalog.find(t=>t.id===a.templateId&&(t.type||t.id)===a.type);if(!t||t.enabled===false)throw new Error('所选模板不存在或已停用，请选择有效模板：'+a.templateId);if(t.unitIds?.length&&!t.unitIds.includes(a.authorityId))throw new Error('所选模板不适用于当前收函单位');return t;}
 const specific=catalog.filter(t=>(t.type||t.id)===a.type&&t.enabled!==false&&t.unitIds?.includes(a.authorityId));if(specific.length>1)throw new Error('当前单位有多个适用模板，请在协议资料中明确选择');if(specific.length===1)return specific[0];
 const general=catalog.filter(t=>(t.type||t.id)===a.type&&t.enabled!==false&&!t.unitIds?.length),standard=general.find(t=>t.id===a.type);if(standard)return standard;if(general.length===1)return general[0];throw new Error('没有唯一可用的通用模板，请在协议资料中选择有效模板');
}
export function agreementSelectionSignature(input,ids){return JSON.stringify({projectId:input.project.id,version:input.project.version,routeId:input.route.id,routeVersion:input.route.version,agreements:input.agreements.filter(a=>ids.includes(a.id)).map(a=>({id:a.id,unit:a.unit,type:a.type,scope:a.scope,points:a.points,subject:a.subject||'',round:a.round,...(a.allowAlternatives===true?{allowAlternatives:true,previousLetter:a.previousLetter||'',changeSummary:a.changeSummary||''}:{}),authorityId:a.authorityId||'',adminAreaCodes:a.adminAreaCodes||[]})).sort((a,b)=>a.id.localeCompare(b.id))});}
const numeric=new Set(['angleDeg','spanLengthM','horizontalDistanceM','clearanceM','leftBufferM','rightBufferM']);
const present=v=>v!==null&&v!==undefined&&String(v).trim()!=='';
const clean=(v,max=12000)=>String(v??'').trim().slice(0,max);
export function inferType(s=''){if(LETTER_TEMPLATES.some(t=>t.id===s))return s;if(/接地极/.test(s))return 'grounding';if(/铁路|铁投|高铁/.test(s))return 'railway';if(/地震|监测台/.test(s))return 'seismic';if(/军区|军事|军队|部队|舰队/.test(s))return 'military';if(/民航|机场/.test(s))return 'aviation';if(/河|水|航道/.test(s))return 'water';if(/高速|道路|交通|公路/.test(s))return 'highway';if(/矿/.test(s))return 'mineral';return 'general';}
function copyFields(value,keys){
 return Object.fromEntries(keys.filter(key=>value[key]!==undefined).map(key=>[key,structuredClone(value[key])]));
}
export function createLettersInput(c,r){return {schemaVersion:'letters-v2',project:{id:c.project.id,name:c.project.name,version:c.project.version,voltage:c.project.voltage,stage:c.project.stage,isDemo:!!c.project.isDemo,overview:c.project.overview||`${c.project.name}，电压等级${c.project.voltage}，目前处于${c.project.stage}阶段。`,issuer:'',issueDate:'',documentNumber:'',contactName:'',contactPhone:'',replyAddress:''},route:{id:r.id,version:c.project.version,summary:r.summary||describeRoute(c.project,r),...(r.summary?routeDetails(c.project,r):{}),...copyFields(r,['events','administrative_profile','sensitivePoints','schemeId','schemes'])},agreements:c.agreements.map(a=>({id:a.id,unit:a.unit,type:inferType(a.type),...copyFields(a,['featureId','featureName','relationType','segmentId','recipientEvidence','sensitiveNames','comparisonSchemeIds']),scope:a.scope||a.segment||[a.city,a.county,a.administrativeRegion].filter(Boolean).join(' / '),points:a.points,subject:a.subject||'',status:a.status||a.completionStatus||'未发函',round:a.round||'first',replySummary:a.replySummary||'',previousLetter:a.previousLetter||'',changeSummary:a.changeSummary||'',...(a.allowAlternatives===true?{allowAlternatives:true}:{}),facts:structuredClone(a.facts||{}),...(a.crossings!==undefined?{crossings:structuredClone(a.crossings)}:{}),attachments:(a.attachments||[]).map(name=>({name,kind:/坐标/.test(name)?'坐标表':/断面/.test(name)?'平断面图':/航带/.test(name)?'航带图':/路径|示意/.test(name)?'路径图':'其他',assetId:'',routeVersion:c.project.version}))})),templateConfirmed:false};}
export function validateLettersInput(input,{allowEmpty=false}={}){
 if(!input||typeof input.project!=='object'||typeof input.route!=='object'||input.schemaVersion!=='letters-v2'||!input.project?.id||!input.project?.name||!input.project?.version||!input.route?.id)throw new Error('函件输入缺少工程编号、名称、版本或路径编号');
 if(input.route.via!==undefined && (!Array.isArray(input.route.via)||input.route.via.some(s=>typeof s!=='string'))){
  throw new Error('沿线地点与主要跨越请按途经顺序填写文字数组');
 }
 if(!Array.isArray(input.agreements)||(!allowEmpty&&!input.agreements.length)||input.agreements.length>500)throw new Error('协议清单需包含 '+(allowEmpty?'0':'1')+'–500 条事项');
 if(input.project.issueDate&&(!/^\d{4}-\d{2}-\d{2}$/.test(input.project.issueDate)||!Number.isFinite(Date.parse(input.project.issueDate))||new Date(input.project.issueDate).toISOString().slice(0,10)!==input.project.issueDate))throw new Error('发函日期无效');
 for(const [k,v] of Object.entries(input.project)){if(k!=='isDemo'&&typeof v!=='string')throw new Error('工程字段 '+k+' 须为文字');if(typeof v==='string'&&v.length>12000)throw new Error('工程字段过长：'+k)}
 const ids=new Set();for(const a of input.agreements){if(!a||!a.id||ids.has(a.id))throw new Error('协议事项编号缺失或重复');ids.add(a.id);if(a.templateId!==undefined&&(typeof a.templateId!=='string'||a.templateId.length>100))throw new Error('模板编号无效');if(a.adminAreaCodes!==undefined&&(!Array.isArray(a.adminAreaCodes)||a.adminAreaCodes.length>50||a.adminAreaCodes.some(x=>typeof x!=='string'||x.length>100)))throw new Error('区划代码须为文字数组');if(a.subject!==undefined&&(typeof a.subject!=='string'||a.subject.length>180||/[\r\n<>]/.test(a.subject)))throw new Error('征询主题须为不超过180字的单行文字');if(a.facts!==undefined&&(!a.facts||typeof a.facts!=='object'||Array.isArray(a.facts)))throw new Error('专项资料须为字段对象');validateCrossingRows(a);for(const k of ['id','unit','scope','points','previousLetter','changeSummary'])if(a[k]!==undefined&&(typeof a[k]!=='string'||a[k].length>12000))throw new Error('协议字段格式无效：'+k);if(!LETTER_TEMPLATES.some(t=>t.id===a.type))throw new Error(`事项 ${a.id} 的征询类型无对应模板`);if(!['first','repeat','revised'].includes(a.round))throw new Error('征询轮次无效');if(a.allowAlternatives!==undefined&&typeof a.allowAlternatives!=='boolean')throw new Error('允许多方案比较须为布尔值');if(a.allowAlternatives===true&&a.round!=='revised')throw new Error('仅路径调整后重新征询可确认多方案比较');for(const [key,v] of Object.entries(a.facts||{})){if(numeric.has(key)&&present(v)&&(typeof v!=='number'||!Number.isFinite(v)||v<0))throw new Error(`${a.id} 的 ${key} 须为非负数`)}if(present(a.facts?.angleDeg)&&a.facts.angleDeg>180)throw new Error('跨越角须位于 0–180°');if(!Array.isArray(a.attachments)||a.attachments.length>20||a.attachments.some(x=>!x||typeof x.name!=='string'||!x.name.trim()||typeof x.kind!=='string'||x.assetId!==undefined&&typeof x.assetId!=='string'))throw new Error('附件列表无效或超过 20 项');}
 for(const a of input.agreements){
  if(a.sensitiveNames!==undefined && (!Array.isArray(a.sensitiveNames)||a.sensitiveNames.length>50||a.sensitiveNames.some(name=>!allowedSensitiveName(name)))){
   throw new Error('本事项敏感点请逐项填写名称，不填写坐标、距离或分析结果');
  }
  if(a.comparisonSchemeIds!==undefined && (!Array.isArray(a.comparisonSchemeIds)||a.comparisonSchemeIds.some(id=>typeof id!=='string'||!id)||new Set(a.comparisonSchemeIds).size!==a.comparisonSchemeIds.length)){
   throw new Error('参与比较的方案编号须为不重复的文字数组');
  }
 }
 if(JSON.stringify(input).length>2000000)throw new Error('函件输入过大，请按区段拆分');return input;
}
export function planLetters(input,options={},assets={}){
 validateLettersInput(input);const ids=options.agreementIds||input.agreements.filter(a=>a.status!=='已完成').map(a=>a.id);
 if(!ids.length||ids.some(id=>!input.agreements.some(a=>a.id===id)))throw new Error('请至少选择一条有效协议事项');
 if(ids.length>30)throw new Error('每次最多起草30份函件，请在清单中分批勾选');
 return [...new Set(ids)].map((id,index)=>{
 const a=input.agreements.find(x=>x.id===id),t=resolveLetterTemplate(a,options.templateCatalog),missing=[],warnings=[];const add=(field,label,blocking=false)=>missing.push({field,label,blocking});
 if(!clean(a.unit))add('unit','收函单位正式全称',true);if(!clean(a.scope))add('scope','征询行政区或区段');if(!clean(a.points))add('points','征询事项',true);if(!clean(input.project.overview))add('project.overview','工程概况',true);
 const rowFields=CROSSING_FIELDS[a.type]||[];
 for(const [k,label] of t.required)if(!(a.crossings!==undefined&&rowFields.some(([field])=>field===k))&&!present(a.facts?.[k]))add('facts.'+k,label);
 if(a.crossings!==undefined)for(const [i,row] of crossingRows(a).entries())for(const [k,label] of rowFields)if(!present(row[k]))add('crossings.'+i+'.'+k,'第'+(i+1)+'处跨越 · '+label);
 for(const [k,label] of [['issuer','发函单位'],['issueDate','发函日期'],['contactName','联系人'],['contactPhone','联系电话'],['replyAddress','复函地址']])if(!clean(input.project[k]))add('project.'+k,label);
 if(input.route.version!==input.project.version)add('route.version','工程和路径版本不一致',true);
 if(a.round!=='first'&&!clean(a.previousLetter))add('previousLetter','前次函件与意见');if(a.round==='revised'&&!clean(a.changeSummary))add('changeSummary','本次路径调整原因');
 if(!input.templateConfirmed)add('templateConfirmed','模板已经业务人工核对');
 const attachments=a.attachments.map((v,i)=>({...v,name:normalizeAttachmentName(v.name),number:i+1,available:!!(v.assetId&&assets[v.assetId]),fileName:assets[v.assetId]?.name||v.name}));
 for(const kind of t.attachments)if(!attachments.some(v=>v.kind===kind&&v.available))add('attachments.'+kind,kind+'实际文件');
 for(const x of attachments){if(!x.available&&!t.attachments.includes(x.kind))add('attachments.'+x.number,x.name+'实际文件');if(x.routeVersion&&x.routeVersion!==input.project.version)add('attachments.'+x.number+'.version',x.name+'路径版本冲突',true)}
 if(a.status==='已完成')warnings.push('该事项在输入清单中已完成，本次为用户主动选择重新起草。');
 const allowAlternatives=allowsRouteAlternatives(a);
 if(a.allowAlternatives===true&&!allowAlternatives)add('publication.comparison','多方案比较须补齐前次函件与意见、本次路径调整原因',true);
 const path=letterPath(input.project,input.route,a,allowAlternatives);
 if(path.summary.length>12000)add('publication.length','路径文字过长，请核对本次主要途经地和跨越对象后再起草',true);
 if(path.mismatch)add('publication.scheme','请核对本次路径及所属方案、版本和沿线资料',true);
 else if(!path.summary)add('route.summary','路径描述',true);
 const publish=value=>outwardText(value,path.names,path.excluded);
 const sourceFields=[
  ['project.overview','工程概况',input.project.overview],
  ['route.summary','本次路径描述',path.summary],
  ['scope','征询行政区或区段',a.scope],
  ['points','征询事项',a.points],
  ['subject','征询主题',a.subject],
  ...(a.round==='first'?[]:[['previousLetter','前次函件与意见',a.previousLetter],['changeSummary','本次路径调整原因',a.changeSummary]])
 ];
 if(!allowAlternatives&&conflictsWithSingleRoute(sourceFields.map(([, ,v])=>v)))add('publication.path','输入涉及不同方案标识，请核对并只保留本次征询路径',true);
 const outward={};
 for(const [key,label,value] of sourceFields){
  const original=clean(value);
  const display=allowAlternatives||key==='previousLetter'?original:singleRouteWording(original);
  outward[key]=publish(withoutTableLead(display));
  if(display && !outward[key] && ['route.summary','points','project.overview'].includes(key)){
   add('publication.'+key+'.empty',label+'缺少可用于对外函件的内容，请补充文字说明',true);
  }
  if(display!==original)warnings.push(label+'中的方案标识已转为本次征询路径表述，请复核');
  const risk=!allowAlternatives&&findAlternativeWording(display);
  if(risk)add('publication.'+key,label+'涉及方案标识或比较，请核对并只填写本次征询路径（'+risk+'）',true);
  if(internalLetterNote.test(display))add('publication.'+key+'.internal',label+'含内部演示或复核字样，请从对外正文资料中移除',true);
  if(a.round==='first'&&/(?:前次|上次)(?:函件与意见|征询情况|发函情况)[：:]/.test(display))add('publication.'+key+'.round',label+'含前次征询段，首次发函只使用本轮资料',true);
 }
 if(internalLetterNote.test(clean(input.project.documentNumber)))add('publication.documentNumber','发函文号含内部演示或复核字样，请填写实际文号或留空',true);
 const title=buildLetterTitle({...a,subject:outward.subject},input.project.name);
 const rows=crossingRows(a);
 let {routeSummary,points}=routeAndRequest(outward['route.summary'],outward.scope,outward.points,rows);
 if(a.featureName && ['跨越','临近','邻近','穿越'].includes(a.relationType) &&
    !routeSummary.includes(a.featureName) && !rows.some(r=>r.facilityName===a.featureName) &&
    !path.names.includes(a.featureName) && publish(a.featureName)===a.featureName){
  routeSummary+='本段线路'+publish(a.relationType)+a.featureName+'。';
 }
 if(!/(?:途经|经过|沿途|沿线经|跨越|穿越|临近|[镇乡村]境内|涉及.{1,30}[镇乡村]|经[^，。]{1,18}[县区镇乡村])/.test(routeSummary) && !rows.some(r=>r.facilityName)){
  const hint='请在编辑工程中按线路方向补充具体途经地或主要跨越对象';
  if(/(?:起于|从|由|起点).{1,100}(?:止于|终点|接入|接至|至)/.test(routeSummary))add('route.via',hint,true);
  else warnings.push(hint);
 }
 const named=path.names.filter(name=>!routeSummary.includes(name));
 if(named.length)routeSummary+='本次征询涉及的敏感点为'+named.join('、')+'。';
 const {leftBufferM,rightBufferM,coordinateSystem}=a.facts||{};
 if(a.type==='water' && a.crossings!==undefined){
  rows.forEach((row,i)=>{
   if(unconfirmedDatum(row.coordinateSystem))add('crossings.'+i+'.coordinateSystem','第'+(i+1)+'处跨越 · 请核实坐标基准');
  });
 }else if(t.required.some(([k])=>k==='coordinateSystem')&&unconfirmedDatum(coordinateSystem))add('facts.coordinateSystem','请核实工程坐标基准');
 const describeMineralRange=a.type==='mineral'&&present(leftBufferM)&&present(rightBufferM)
  && ['leftBufferM','rightBufferM'].every(key=>t.required.some(([k])=>k===key));
 const mineralFacts=describeMineralRange?(leftBufferM===rightBufferM
  ? '本次核查范围为线路中心线两侧各'+leftBufferM+'米。'
  : '本次核查范围为线路中心线左侧'+leftBufferM+'米、右侧'+rightBufferM+'米。'):'';
 const fields=t.required.filter(([key,label])=>present(a.facts?.[key])
  && !/coordinate|projection|conflict|longitude|latitude|^xy$|^x$|^y$|^lon$|^lat$/i.test(key)
  && !/坐标|经纬度|投影|冲突/.test(label)
  && !rowFields.some(([field])=>field===key)
  && !(describeMineralRange&&['leftBufferM','rightBufferM','coordinateSystem'].includes(key)))
  .map(([key,label])=>publish(label+'为'+a.facts[key]+'。'));
 const special=[mineralFacts+fields.join(''),crossingProse(rows,a.type,routeSummary,a.relationType)].filter(Boolean).join('\n\n');
 const tokens={projectName:clean(input.project.name),projectOverview:outward['project.overview'],routeSummary,requestItems:requestParagraph(points,a),specialFacts:special,historySummary:[outward.previousLetter?'前次函件与意见：'+outward.previousLetter:'',outward.changeSummary?'本次路径调整说明：'+outward.changeSummary:''].filter(Boolean).join('\n')};
 const letter={id:`LETTER-${index+1}`,agreementIds:[a.id],routeId:input.route.id,unit:clean(a.unit)||'收函单位待补充',type:a.type,typeLabel:t.name,scope:clean(a.scope),sourceStatus:a.status,replySummary:a.replySummary||'',round:a.round,...(allowAlternatives?{allowAlternatives:true}:{}),title,template:t.name+' v'+t.version,templateRef:{id:t.id,version:t.version,source:t.source,bodyBlocks:t.bodyBlocks||null,required:t.required,attachments:t.attachments},status:missing.some(m=>m.blocking)?'blocked':'draft',revision:1,missingFields:missing,warnings,attachments,tables:[],sensitiveNames:path.names,tokens,issuer:JSON.parse(JSON.stringify(input.project)),confirmations:[],edits:[],generation:{mode:'template'},bodyBlocks:[]};
 letter.bodyBlocks=assembleTemplateBody(t.bodyBlocks||['{{projectOverview}}','{{routeSummary}}','{{specialFacts}}',...(a.round!=='first'?['{{historySummary}}']:[]),'{{requestItems}}','专此函达，请予支持。'],tokens);
 if(hasPrivatePublication(letter) || path.excluded.some(name=>publicationFields(letter).some(field=>field?.includes(name)))){
  add('publication.sensitive','请核对正文、标题或附件名称中的定位信息及敏感细节',true);
 }
 if(letter.bodyBlocks.some(hasInlineTable))add('publication.table','正文含未转换的表格或引表文字，请将相关资料写为具体描述',true);
 if(internalLetterNote.test(special))add('publication.specialFacts','专项资料含内部演示或复核字样，请核对',true);
 const risk=letterAlternativeWording(letter);
 if(risk&&!missing.some(m=>m.field.startsWith('publication.')))add('publication.output','函件或附件名称涉及方案标识或比较，请核对（'+risk+'）',true);
 if(missing.some(m=>m.field.startsWith('publication.'))){letter.status='blocked';letter.bodyBlocks=[];letter.text='请先处理对外函件检查项再起草。';}
 else letter.text=renderLetterText(letter);
 return letter;
 });
}
export function hasPrivatePublication(letter,body=letter.bodyBlocks){
 return publicationFields(letter,body).some(hasPositionDetail)
  || hasPrivateLetterText([letter.title,...(body||[])].join('\n'),letter.sensitiveNames);
}
export function renderLetterText(l){
 if(hasPrivatePublication(l))return '原稿含定位或敏感细节，请重新起草。';
 return `${l.simulation?'【模拟测试 · 非真实工程资料 · 未经人工复核】\n\n':''}${l.title}\n\n${l.unit}：\n\n${l.bodyBlocks.join('\n\n')}\n\n附件：\n${l.attachments.map(a=>`${a.number}. ${a.name}${a.available?'':'（文件待关联/核对）'}`).join('\n')||'无已关联附件'}\n\n${l.issuer.issuer||'发函单位待填写'}\n${l.issuer.issueDate||'日期待填写'}\n联系人：${l.issuer.contactName||'待填写'}　联系电话：${l.issuer.contactPhone||'待填写'}\n复函地址：${l.issuer.replyAddress||'待填写'}`;}
export function letterReadyStatus(letter){return letter.missingFields.some(x=>x.blocking)?'blocked':letter.missingFields.length?'incomplete':'draft';}
export function visibleLetterWarnings(warnings=[]){return warnings.filter(warning=>warning!=='当前工程为演示数据，正文及参数仅供演示。');}
export function refreshSummary(task){const ls=task.result.letters;task.result.summary={planned:ls.length,pending:ls.filter(l=>['pending','generating','checking'].includes(l.status)).length,draft:ls.filter(l=>l.status==='draft').length,incomplete:ls.filter(l=>l.status==='incomplete').length,needsRewrite:ls.filter(l=>l.status==='needs_rewrite').length,blocked:ls.filter(l=>l.status==='blocked').length,failed:ls.filter(l=>l.status==='failed').length,confirmed:ls.filter(l=>l.status==='confirmed').length,simulated:ls.filter(l=>l.status==='simulated').length};if(ls.length&&ls.every(l=>l.status==='confirmed'))task.status='confirmed';return task;}
// These fields affect the body, rather than its heading, footer, or attached files.
function draftingFacts(input,id){const a=input.agreements.find(x=>x.id===id);return {projectName:input.project.name,overview:input.project.overview,start:input.project.start,end:input.project.end,route:input.route,sensitiveNames:a.sensitiveNames,featureId:a.featureId,featureName:a.featureName,relationType:a.relationType,segmentId:a.segmentId,eventIds:a.recipientEvidence?.eventIds,scheme:a.recipientEvidence?.sourceScheme,comparisonSchemeIds:a.comparisonSchemeIds,scope:a.scope,type:a.type,points:a.points,subject:a.subject||'',crossings:a.crossings,round:a.round,allowAlternatives:a.allowAlternatives===true,templateId:a.templateId||a.type,facts:a.facts||{},previousLetter:a.previousLetter||'',changeSummary:a.changeSummary||''};}
export function updateLettersInput(task,b,assets={}){
 if(task.simulation)throw new Error('模拟记录不能覆盖真实资料，请重新运行模拟流程');
 if(task.status==='running')throw new Error('任务仍在生成，请稍后更新资料');
 if(b.expectedRevision!==task.revision)throw new Error('任务版本已变化，请刷新任务状态后重试');
 const input=validateLettersInput(b.lettersInput,{allowEmpty:true});
 if(input.project.id!==task.projectId||input.project.version!==task.projectVersion||input.route.id!==task.routeIds[0])throw new Error('更新资料须保持工程、版本和路径一致');
 const inputIds=new Set(input.agreements.map(a=>a.id));
 const remaining=task.result.letters.filter(l=>l.agreementIds.every(id=>inputIds.has(id)));
 const removed=task.result.letters.filter(l=>!remaining.includes(l));
 const ids=remaining.flatMap(l=>l.agreementIds);
 const planned=ids.length?planLetters(input,{agreementIds:ids,templateCatalog:task.templateCatalog},assets):[];
 const at=new Date().toISOString();let changed=!jsonEqual(task.input,input);
 const letters=remaining.map((old,index)=>{
  const fresh=planned[index];
  const contentChanged=!jsonEqual(draftingFacts(task.input,old.agreementIds[0]),draftingFacts(input,old.agreementIds[0]));
  const scopeBlocked=fresh.missingFields.some(item=>item.field.startsWith('publication.'));
  const privatePriorBody=hasPrivatePublication(fresh,old.bodyBlocks);
  const unsafePriorBody=privatePriorBody||!!letterAlternativeWording(fresh,old.bodyBlocks);
  const legacyTable=!!old.tables?.length;
  const needsRewrite=old.needsRewrite===true||contentChanged||unsafePriorBody||legacyTable;
  let next={...old,...fresh,id:old.id,revision:old.revision,confirmations:old.confirmations,correspondence:old.correspondence,correspondenceHistory:old.correspondenceHistory,edits:old.edits,generation:old.generation,bodyBlocks:old.bodyBlocks,bodyTemplate:old.bodyTemplate,needsRewrite};
  if(legacyTable)next.tables=old.tables;
  if(!fresh.allowAlternatives)delete next.allowAlternatives;
  next.status=letterReadyStatus(fresh);
  if(next.status!=='blocked'){
   if(task.mode==='llm'&&(old.status==='failed'||!old.bodyBlocks?.length))next.status=old.status==='failed'?'failed':'needs_rewrite';
   else if(needsRewrite)next.status='needs_rewrite';
  }
  if(next.status!=='failed')delete next.error;
  next.text=scopeBlocked?fresh.text:privatePriorBody?'原稿含定位或敏感细节，请重新起草。':legacyTable?'原函件使用旧版跨越表，请根据当前资料重新起草正文。':unsafePriorBody?'旧稿含方案标识或比较表述，请核对后重新起草或编辑正文。':renderLetterText(next);
  const affected=!jsonEqual({...next,status:undefined,revision:undefined},{...old,warnings:visibleLetterWarnings(old.warnings),needsRewrite:old.needsRewrite===true,status:undefined,revision:undefined});
  if(!affected&&old.status==='confirmed'&&next.status==='draft')next.status='confirmed';
  if(affected||next.status!==old.status){next.revision++;changed=true;next.updatedAt=at;}
  return next;
 });
 if(changed){task.inputUpdates??=[];task.inputUpdates.push({at,revision:task.revision,input:task.input});if(removed.length){task.removedLetters??=[];task.removedLetters.push(...removed.map(letter=>({at,taskRevision:task.revision,letter:structuredClone(letter)})));}task.input=structuredClone(input);task.result.letters=letters;task.revision++;task.updatedAt=at;task.status='awaiting_confirmation';}
 return refreshSummary(task);
}
export function reviewLetter(task,b){
 if(task.simulation)throw new Error('模拟确认不属于人工复核');
 const l=task.result.letters.find(l=>l.id===b.letterId);if(!l)throw new Error('函件不存在');if(b.expectedRevision!==l.revision)throw new Error('函件版本已变化，请刷新后重试');
 if(b.action==='edit'){
 if(!['draft','confirmed','incomplete','needs_rewrite'].includes(l.status))throw new Error('请先补齐阻断资料或重新起草正文');if(!Array.isArray(b.bodyBlocks)||b.bodyBlocks.length<1||b.bodyBlocks.length>70||b.bodyBlocks.some(x=>typeof x!=='string'||!x.trim()||x.length>6000))throw new Error('正文段落无效');
 const edited=b.bodyBlocks.map(v=>clean(v,6000));assertLetterPublicationWording(l,edited);
 l.edits.push({revision:l.revision,bodyBlocks:l.bodyBlocks,at:new Date().toISOString()});l.bodyBlocks=edited;l.needsRewrite=false;l.status=letterReadyStatus(l);l.revision++;l.text=renderLetterText(l);task.status='awaiting_confirmation';
 }else{
 if(l.missingFields.length)throw new Error('资料未齐：'+l.missingFields.map(x=>x.label).join('、'));if(l.status!=='draft'||l.needsRewrite)throw new Error('仅待复核草稿可以确认，请先完成正文起草和检查');if(!clean(b.reviewer)||!clean(b.note))throw new Error('请填写复核人员和意见');
 assertLetterPublicationWording(l);
 l.confirmations.push({reviewer:clean(b.reviewer,80),note:clean(b.note,3000),revision:l.revision,at:new Date().toISOString()});l.status='confirmed';l.revision++;
 }
 task.revision++;return refreshSummary(task);
}

export function assertLetterPublicationWording(letter,body=letter.bodyBlocks){
 if(hasPrivatePublication(letter,body))throw new Error('函件中不能包含具体坐标、投影点、冲突分析或无关敏感点，请仅列本事项相关名称');
 if(letter.tables?.length)throw new Error('旧版函件含跨越表，请重新起草正文，将各档资料转为文字后再复核和导出');
 if(body.some(hasInlineTable))throw new Error('函件正文含表格或引表文字，请改为具体文字描述');
 if(publicationFields(letter,body).some(field=>internalLetterNote.test(field||'')))throw new Error('函件含内部复核或演示字样，请修正对外正文及附件名称');
 const wording=letterAlternativeWording(letter,body);
 if(wording)throw new Error('函件含方案标识或比较表述（'+wording+'），请核对本次征询路径后重新起草或编辑正文');
}
