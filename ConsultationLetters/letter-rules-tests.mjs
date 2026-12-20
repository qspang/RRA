import {test} from 'node:test';
import assert from 'node:assert/strict';
import {SAMPLE} from './test-fixtures.mjs';
import {reviewLetter,assertLetterPublicationWording,createLettersInput,planLetters,validateLettersInput,updateLettersInput} from './dist/letters-core.mjs';
import {buildLetterTitle,normalizeAttachmentName,crossingRows} from './dist/letter-rules.mjs';
import {createLetterResources,upgradeLetterResources,updateLetterResources,DEFAULT_BODY} from './backend/letter-resources.mjs';
import {applyModel,letterMessages,previewLetterBody} from './backend/model.mjs';
import {createLettersTask,generateLetters} from './backend/letters-agent.mjs';
import {simulationFields,applySimulationValues} from './backend/letters-simulation.mjs';
const row={facilityName:'测试高速',spanStart:'NA1',spanEnd:'NA2',angleDeg:78,spanLengthM:168,horizontalDistanceM:47.34,clearanceM:29,chainage:'跨越高速匝道'};
function input(){const i=createLettersInput(SAMPLE,SAMPLE.routes[0]);i.agreements=i.agreements.slice(0,1);return i;}
function highway(){const i=input();Object.assign(i.agreements[0],{type:'highway',facts:{},crossings:[{...row},{...row,spanStart:'NA2',spanEnd:'NA3',angleDeg:80,spanLengthM:688,horizontalDistanceM:78.05,clearanceM:27.5,chainage:'K24+750m'}]});return i;}
function task(i=input()){return createLettersTask(SAMPLE,{routeIds:['A'],options:{mode:'llm',lettersInput:i}},{});}
const response=bodyBlocks=>new Response(JSON.stringify({model:'regression-mock',choices:[{finish_reason:'stop',message:{content:JSON.stringify({bodyBlocks})}}]}));

test('多档公路按跨越对象逐档成文，保留全部数值和零值',()=>{
 const i=highway(),l=planLetters(i)[0];assert.deepEqual(l.tables,[]);
 const [first,second]=l.tokens.specialFacts.split('\n\n');
 assert.match(first,/NA1至NA2档跨越测试高速，跨越位置为高速匝道，跨越角为78°，档距为168米。杆塔至公路的最小水平距离为47\.34米，导线至路面的最小距离为29米。/);
 assert.match(second,/NA2至NA3档跨越测试高速，跨越点里程为K24\+750m，跨越角为80°，档距为688米。杆塔至公路的最小水平距离为78\.05米，导线至路面的最小距离为27\.5米。/);
 assert.doesNotMatch(l.text,/参数表|明细表|见下表| \| /);
 i.agreements[0].crossings[1].angleDeg=0;assert.match(planLetters(i)[0].text,/跨越角为0°/);
 assert.ok(!planLetters(i)[0].missingFields.some(m=>m.field==='crossings.1.angleDeg'));
 delete i.agreements[0].crossings[1].spanEnd;assert.ok(planLetters(i)[0].missingFields.some(m=>m.field==='crossings.1.spanEnd'&&m.label.includes('第2处')));
 i.agreements[0].crossings[0].angleDeg=181;assert.throws(()=>validateLettersInput(i),/数值无效/);
 i.agreements[0].crossings=[];assert.throws(()=>validateLettersInput(i),/1至50行/);
});
test('河道多行保留设施和档位，基准留在输入，缺少的杆塔不挪用其他行',()=>{
 const i=input(),a=i.agreements[0];Object.assign(a,{type:'water',facts:{facilityName:'测试河',coordinateSystem:'CGCS2000',spanStart:'OLD1',spanEnd:'OLD2'},crossings:[{spanStart:'N1',spanEnd:'N2'},{facilityName:'第二条测试河',spanStart:'N5'}]});
 const l=planLetters(i)[0];assert.deepEqual(l.tables,[]);
 assert.match(l.tokens.specialFacts,/N1至N2档跨越测试河。/);
 assert.match(l.tokens.specialFacts,/拟跨越第二条测试河，跨越档起点杆塔为N5。/);
 assert.doesNotMatch(l.text,/待补|OLD1|OLD2|明细表|CGCS2000|坐标基准/);
 assert.match(l.title,/测试河、第二条测试河/);assert.ok(l.missingFields.some(m=>m.field==='crossings.1.spanEnd'));
});
test('旧版单档输入仍可生成，编辑迁移不会带入其他专项字段',()=>{
 const i=highway(),a=i.agreements[0];delete a.crossings;a.facts={...row,unrelated:'自定义资料'};assert.match(planLetters(i)[0].tokens.specialFacts,/NA1至NA2档跨越测试高速/);a.crossings=crossingRows(a);assert.equal(a.crossings[0].unrelated,undefined);assert.doesNotThrow(()=>validateLettersInput(i));
});
test('新增专项模板和征询主题形成对应标题，压矿不套一般路径标题',()=>{
 const i=input();for(const [type,word] of [['grounding','接地极址'],['railway','铁路'],['seismic','地震监测'],['military','军事设施'],['mineral','申请核查']]){const a={...i.agreements[0],type,facts:{}};assert.match(buildLetterTitle(a,'测试工程'),new RegExp(word));assert.ok(createLetterResources().templates.some(t=>t.id===type));}
 const a={...i.agreements[0],subject:'紫金段优化调整路径方案',round:'revised'};assert.equal(buildLetterTitle(a,'测试工程'),'关于重新征询测试工程紫金段优化调整路径方案意见的函');
});
test('完整征询事项不重复包裹，短事项由程序组成完整请求；附件编号只输出一次',()=>{
 const i=input(),a=i.agreements[0];a.points='现就上述路径征询贵单位意见，请研究后函复。';a.attachments=[{name:'附件1：1. 路径图.pdf',kind:'路径图'}];const l=planLetters(i,{templateCatalog:createLetterResources().templates})[0];assert.equal(l.tokens.requestItems,a.points);assert.ok(l.bodyBlocks.includes(a.points));assert.ok(!l.text.includes('现就现就'));assert.match(l.text,/1\. 路径图.pdf/);assert.ok(!l.text.includes('1. 1.'));
 a.points='林地管理要求';assert.match(planLetters(i)[0].tokens.requestItems,/现就以下事项/);assert.equal(normalizeAttachmentName('2022.4.28路径图.pdf'),'2022.4.28路径图.pdf');
});
test('内置模板自动升级可追溯且幂等，保留停用、目录、自定义内容和历史任务',()=>{
 const r=createLetterResources();r.templates=r.templates.slice(0,5);const old=[...DEFAULT_BODY];old[4]='现就{{requestItems}}征询贵单位意见，请予指导并函复。';r.templates[0].bodyBlocks=old;r.templates[0].enabled=false;r.templates[1].bodyBlocks=[...DEFAULT_BODY,'自定义结束语'];r.authorities=[{id:'unchanged'}];const before=structuredClone(r),u=upgradeLetterResources(r);
 assert.deepEqual(r,before);assert.equal(u.templates.length,9);assert.equal(u.templates[0].version,'2.0');assert.equal(u.templates[0].enabled,false);assert.deepEqual(u.templates[0].history[0].bodyBlocks,old);assert.deepEqual(u.templates[1].bodyBlocks,r.templates[1].bodyBlocks);assert.deepEqual(u.authorities,r.authorities);assert.equal(upgradeLetterResources(u),u);
});
test('模板维护拒绝在保护段落两侧套话',()=>{
 const r=createLetterResources();assert.throws(()=>updateLetterResources(r,{expectedRevision:r.revision,actor:'维护人',action:'save-template',template:{...r.templates[0],bodyBlocks:['{{projectOverview}}','{{routeSummary}}','现就{{requestItems}}征询意见。']}}),/独立成段/);
});
test('提示词不包含历史模板来源、模板原文、工程专名、参数或联系人',()=>{
 const l=planLetters(highway())[0];l.typeLabel='客户单位私有模板名称';l.templateRef.source='机密来源专名';l.templateRef.bodyBlocks=['历史模板原文机密','{{projectOverview}}','{{routeSummary}}','{{requestItems}}'];const text=JSON.stringify(letterMessages(l));for(const secret of ['客户单位私有模板名称','机密来源专名','历史模板原文机密',l.tokens.projectOverview,l.issuer.contactName||'123notpresent',l.tokens.specialFacts])assert.ok(!text.includes(secret));
});
test('保护段落必须单独且仅出现一次，重复句式和数值不能进入连接文字',()=>{
 const l=planLetters(input())[0],good=['{{projectOverview}}','{{routeSummary}}','{{requestItems}}'];assert.doesNotThrow(()=>applyModel(l,{bodyBlocks:good}));for(const blocks of [[...good,'{{requestItems}}'],[good[0],good[1],'现就{{requestItems}}函复。'],[...good,'现就现就此事函复。'],[...good,'净空99米。'],[...good,'特此函达，盼复。','特此函达，盼复。']])assert.throws(()=>applyModel(l,{bodyBlocks:blocks}));
});
test('编辑多档跨越资料标记正文待重写而不自动调用模型',()=>{
 const i=highway(),t=task(i);t.status='awaiting_confirmation';t.result.letters[0].status='incomplete';t.result.letters[0].bodyBlocks=['已有正文'];const changed=structuredClone(i);changed.agreements[0].crossings[1].clearanceM=28;updateLettersInput(t,{lettersInput:changed,expectedRevision:t.revision});assert.equal(t.result.letters[0].needsRewrite,true);assert.deepEqual(t.result.letters[0].bodyBlocks,['已有正文']);assert.match(t.result.letters[0].tokens.specialFacts,/导线至路面的最小距离为28米/);
});
test('模拟补全按跨越行白名单填入数字，保持原资料且不覆盖其他行',()=>{
 const i=highway();delete i.agreements[0].crossings[1].angleDeg;const ids=i.agreements.map(a=>a.id),fields=simulationFields(i,ids),f=fields.find(f=>f.field==='crossings.1.angleDeg');assert.equal(f.type,'number');const output={values:Object.fromEntries(fields.map(f=>[f.key,f.type==='number'?12:f.field==='project.issueDate'?'2026-10-27':'模拟资料'])),attachmentNotes:{[ids[0]]:'模拟附件'}};const filled=applySimulationValues(i,ids,fields,output);assert.equal(filled.agreements[0].crossings[1].angleDeg,12);assert.equal(filled.agreements[0].crossings[0].angleDeg,78);assert.equal(i.agreements[0].crossings[1].angleDeg,undefined);
});
test('结构校验失败仅自动修正一次，二次失败不输出；鉴权失败不重试',async()=>{
 const original=globalThis.fetch;try{
  for(const mode of ['repair','invalid','auth']){let calls=0;const t=task();globalThis.fetch=async()=>{calls++;return mode==='auth'?new Response('{}',{status:401}):response(calls===1||mode==='invalid'?['{{projectOverview}}','{{routeSummary}}','现就{{requestItems}}。']:['{{projectOverview}}','{{routeSummary}}','{{requestItems}}']);};await generateLetters(t,{model:'mock',apiKey:'synthetic',baseUrl:'http://mock'},async()=>{});const l=t.result.letters[0];assert.equal(calls,mode==='auth'?1:2);if(mode==='repair'){assert.equal(l.generation.promptVersion,'letters-outgoing-prose-v8');assert.deepEqual(l.generation.attempts.map(a=>a.passed),[false,true]);assert.ok(l.bodyBlocks.length);}else{assert.equal(l.status,'failed');assert.deepEqual(l.bodyBlocks,[]);assert.match(l.error,mode==='auth'?/鉴权失败/:/独立成段/);}}
 }finally{globalThis.fetch=original;}
});

test('平台英文类型与已提供的概况、路径、历史意见、多档参数原样接入',()=>{
 const c=structuredClone(SAMPLE);c.project.overview='平台已确认的工程概况';c.routes[0].summary='平台已确认的路径描述';Object.assign(c.agreements[0],{type:'highway',facts:{facilityName:'模拟高速'},crossings:[{...row}],previousLetter:'已提供的前次函件意见',changeSummary:'已提供的调整原因'});
 const i=createLettersInput(c,c.routes[0]);assert.equal(i.project.overview,c.project.overview);assert.equal(i.route.summary,c.routes[0].summary);assert.equal(i.agreements[0].type,'highway');assert.deepEqual(i.agreements[0].crossings,c.agreements[0].crossings);assert.equal(i.agreements[0].previousLetter,c.agreements[0].previousLetter);i.agreements[0].crossings[0].spanStart='NEW';assert.equal(c.agreements[0].crossings[0].spanStart,'NA1');
});

test('标题保留一次工程名，人工编辑和旧稿导出共用对外用语校验',()=>{
 const letter=planLetters(input())[0];
 assert.equal(buildLetterTitle({round:'first',type:'general',subject:'云山工程路径'},'云山工程'),'关于征询云山工程路径意见的函');
 assert.throws(()=>assertLetterPublicationWording(letter,['内部复核意见：待修改。']),/内部复核/);
 assert.throws(()=>assertLetterPublicationWording({...letter,bodyBlocks:['仅供复核。']}),/内部复核/);
 assert.doesNotThrow(()=>assertLetterPublicationWording(letter,['请贵局复核线路位置。']));
});

test('平台提供摘要时仍补充起终点、途经地点、线路规模及本单位区段，保留单路径约束',()=>{
 const ctx=structuredClone(SAMPLE);
 ctx.routes[0].summary='本次征询线路途经清溪镇。';
 const i=createLettersInput(ctx,ctx.routes[0]);
 const [a,b]=i.agreements;
 a.scope='云峰镇东侧林地区段';b.scope='清溪镇西侧公路区段';
 const [l,other]=planLetters(i);
 assert.match(l.tokens.routeSummary,/粤东变电站.*青山林地、北江支流、云峰镇.*云峰变电站.*42\.6千米.*98基.*丘陵 62%/s);
 assert.equal(l.tokens.routeSummary.split('清溪镇').length,2);
 assert.match(l.tokens.routeSummary,/云峰镇东侧林地区段/);
 assert.doesNotMatch(other.text,/云峰镇东侧林地区段/);
 a.scope='中方案和北方案';assert.equal(planLetters(i)[0].status,'blocked');
});
test('原始位置文字及坐标表附件名称保留，模板、模型预览、成稿均无引表语',()=>{
 const i=highway(),a=i.agreements[0];
 a.points='本次线路跨越测试高速，分别以NA1至NA2、NA2至NA3跨越，各档位置和技术条件详见专项参数表。\n\n请贵公司核查跨越位置，并函复。';
 a.crossings[0].facilityName='测试高速匝道';
 a.attachments=[{name:'杆塔坐标表.xlsx',kind:'坐标表'}];
 const h=createLetterResources().templates.find(t=>t.type==='highway');
 h.bodyBlocks=['{{projectOverview}}','{{routeSummary}}','具体如下表：','{{requestItems}}'];
 const l=planLetters(i,{templateCatalog:[h]})[0];
 const output={bodyBlocks:['{{projectOverview}}','{{routeSummary}}','{{specialFacts}}','{{requestItems}}']};
 assert.deepEqual(applyModel(l,output),l.bodyBlocks);
 assert.equal(previewLetterBody(l,JSON.stringify(output)),l.bodyBlocks.join('\n\n'));
 assert.match(l.text,/NA1至NA2档跨越测试高速匝道，跨越角为78°.*NA2至NA3档.*请贵公司核查.*杆塔坐标表\.xlsx/s);
 assert.doesNotMatch(l.text,/分别以|下表|参数表|明细表| \| /);
 assert.match(a.points,/详见专项参数表/);
 assert.throws(()=>assertLetterPublicationWording(l,['具体如下表：']),/引表/);
 assert.throws(()=>assertLetterPublicationWording({...l,tables:[{}]}),/重新起草/);
 assert.throws(()=>assertLetterPublicationWording(l,['|档号|里程|']),/表格/);
});
test('单档河道路径保留塔号并过滤坐标，征询请求独立成段，跨越数据不重复',()=>{
 const i=input(),a=i.agreements[0];
 Object.assign(a,{type:'water',scope:'清水河跨越段',crossings:[{facilityName:'清水河',spanStart:'J1',spanEnd:'J2',coordinateSystem:'CGCS2000'}],
  points:'拟建线路在甲镇以J1至J2档跨越清水河。坐标采用CGCS2000，J1坐标为123.45、678.90。请贵局核查涉河范围并函复。'});
 const l=planLetters(i)[0];
 assert.equal(l.tokens.requestItems,'请贵局核查涉河范围并函复。');
 assert.match(l.tokens.routeSummary,/甲镇以J1至J2档跨越清水河/);
 assert.doesNotMatch(l.text,/123\.45|678\.90|CGCS2000|坐标采用/);
 assert.match(a.points,/123\.45、678\.90/);
 for(const item of ['J1至J2','甲镇'])assert.equal(l.text.split(item).length,2);
 assert.doesNotMatch(l.text,/明细表| \| /);
});
test('压矿征询合并核查区段和地名，不将演示基准写入正式正文',()=>{
 const i=input(),a=i.agreements[0];
 Object.assign(a,{type:'mineral',scope:'甲镇乙矿附近线路区段',facts:{leftBufferM:300,rightBufferM:500,coordinateSystem:'流程演示基准（工程基准待核实）'},points:'本次征询范围为乙矿附近的线路走廊。请核查矿权范围。'});
 const l=planLetters(i)[0];
 assert.match(l.text,/甲镇乙矿附近的线路走廊。.*左侧300米、右侧500米/s);
 assert.doesNotMatch(l.text,/流程演示|待核实/);
 assert.ok(l.missingFields.some(m=>m.field==='facts.coordinateSystem'));
});

test('五十档跨越的文字稿允许从网页按空行拆段后复核编辑',()=>{
 const i=highway(),a=i.agreements[0];
 a.crossings=Array.from({length:50},(_,j)=>({...row,spanStart:'N'+j,spanEnd:'N'+(j+1),chainage:j===0?'西侧匝道':'K'+j}));
 const t=createLettersTask(SAMPLE,{routeIds:['A'],options:{mode:'template',lettersInput:i}},{});
 const l=t.result.letters[0],blocks=l.bodyBlocks.join('\n\n').split(/\n\s*\n/);
 assert.match(l.text,/N0至N1档.*西侧匝道/);
 assert.match(l.text,/N49至N50档.*K49/);
 assert.equal(blocks.filter(s=>s.includes('档距为')).length,50);
 reviewLetter(t,{action:'edit',letterId:l.id,expectedRevision:l.revision,bodyBlocks:blocks});
 assert.equal(l.revision,2);
});

test('大埔式起终点摘要按路线重排，本事项的镇名、跨河档位在终点之前出现',()=>{
 const i=input(),a=i.agreements[0];
 i.route.summary='本次征询线路由甲站构架引出，接入乙站构架，途经云市甲县、乙县和丙区，线路路径长约45千米。';
 Object.assign(a,{type:'water',scope:'清水河跨越段',crossings:[
  {facilityName:'清水河',spanStart:'J1',spanEnd:'J2',coordinateSystem:'CGCS2000'}],
  points:'线路在甲县北岸镇拟以J1至J2档跨越清水河。塔位采用CGCS2000坐标基准，J1坐标为456419.364、2697140.932。请贵局核查涉河范围并函复。'});
 const original=structuredClone(i),l=planLetters(i)[0];
 assert.match(l.text,/甲站构架引出，途经云市甲县北岸镇，拟以J1至J2档跨越清水河，随后经乙县和丙区，接入乙站构架/);
 assert.equal(l.text.split('J1至J2').length,2);
 assert.doesNotMatch(l.text,/456419|2697140|CGCS/);
 assert.deepEqual(i,original);
});

test('同一条路径按里程穿插区县、乡镇、村庄和真实跨越，触边只用临近，敏感点按事项隔离',()=>{
 const i=input(),a=i.agreements[0];
 const level=(name,at)=>({areas:{x:{name}},runs:[{start_m:at,labels:['x']},{start_m:at+1,labels:['x','y']}]});
 const facts={id:'upper',start:'甲站',end:'乙站',administrative_profile:{
  town:level('春林镇',200),county:level('青县',0),village:level('上村',400)},
  events:[
   {start_m:560,name:'长河',category:'河流',relation:'cross'},
   {start_m:100,name:'翠林保护区',category:'生态保护区',relation:'traverse',fact_id:'U1',length_m:300,xy:[117.65,34.25]},
   {start_m:500,name:'西环铁路',category:'铁路',relation:'overlap'},
   {start_m:310,name:'湖畔湿地公园',category:'湿地',relation:'traverse',fact_id:'U2'},
   {start_m:320,name:'北山隧道',category:'铁路',relation:'cross',tunnel:true},
   {start_m:300,name:'清云高速',category:'高速公路',relation:'traverse'}]};
 Object.assign(i.route,{summary:'',schemeId:'upper',schemes:[facts,{id:'lower',start:'甲站',via:['南湾村'],end:'乙站'}]});
 a.recipientEvidence={sourceScheme:'upper',eventIds:['U1']};
 const second={...structuredClone(a),id:'M2',recipientEvidence:{sourceScheme:'upper',eventIds:['U2']}};
 i.agreements.push(second);
 const [first,other]=planLetters(i);
 assert.match(first.text,/起于甲站，途经青县、春林镇，跨越清云高速，途经上村，临近西环铁路，跨越长河，止于乙站/);
 assert.match(first.text,/本次征询涉及的敏感点为翠林保护区。/);
 assert.doesNotMatch(first.text,/湖畔|北山隧道|南湾|北方案|300米|117\.65|34\.25|占用/);
 assert.match(other.text,/湖畔湿地公园/);
 assert.doesNotMatch(other.text,/翠林保护区/);
 a.recipientEvidence.sourceScheme='lower';
 assert.equal(planLetters(i)[0].status,'blocked');
});

test('首次只写所选方案，确认比较后按明确选择逐条叙述且仍然过滤敏感细节',()=>{
 const i=input(),a=i.agreements[0];
 i.route.schemes=[{id:'A',name:'东方案',start:'甲站',end:'乙站',via:['北镇','跨越青河','东镇']},
  {id:'B',name:'西方案',start:'甲站',end:'乙站',via:['南镇','跨越长云铁路','投影点P3','西村']},
  {id:'C',name:'其他方案',summary:'另经未选乡。'}];
 a.comparisonSchemeIds=['A','B'];
 const l=planLetters(i)[0];assert.match(l.text,/甲站，途经北镇，跨越青河，途经东镇，止于乙站/);
 assert.doesNotMatch(l.text,/方案[AB]|东方案|南镇|西村|投影点|未选乡/);
 Object.assign(a,{round:'revised',allowAlternatives:true,previousLetter:'前次要求避开厂区。复合冲突等级高。',changeSummary:'经核查调整线路。'});
 const next=planLetters(i)[0];
 assert.match(next.text,/东方案：.*跨越青河.*西方案：.*南镇，跨越长云铁路，途经西村/s);
 assert.doesNotMatch(next.text,/投影点|复合冲突|未选乡/);
 assert.throws(()=>assertLetterPublicationWording(next,['投影点为P3。']),/坐标|投影点/);
});

test('坐标、投影和冲突不进入标题、模型预览、编辑、旧稿同步、导出，正常地名和道路编号保留',()=>{
 const i=input(),a=i.agreements[0];
 a.unit='青山森林公园管理处';
 i.project.overview='拟建输电线路。投影点为Q5。';
 i.route.summary='线路途经北镇（116.43,24.52），经X123县道后跨越Y005乡道。沿线敏感点为青山保护区、无关学校。';
 a.points='线路在甲镇跨越长河，N1坐标为116.43，24.52，复合冲突等级为高。请核查是否涉及饮用水水源保护区，并书面函复。';
 a.sensitiveNames=['青山保护区'];
 const l=planLetters(i)[0];assert.notEqual(l.status,'blocked');
 assert.match(l.text,/北镇，经X123县道后跨越Y005乡道/);
 assert.match(l.text,/在甲镇跨越长河/);
 assert.match(l.text,/请核查是否涉及饮用水水源保护区/);
 assert.match(l.text,/敏感点为青山保护区/);
 assert.doesNotMatch(l.text,/116\.43|24\.52|无关学校|复合冲突|Q5|坐标为/);
 for(const raw of ['坐标为（116.43，24.52）','X=456419.3，Y=2697140.92','东经116°24′12″，北纬24°23′','投影点 P04','复合冲突为高','456419.364、2697140.932','沿线经过青山保护区，距中心线20米，风险等级为高。','敏感点为无关学校。','本次征询涉及的敏感点为青山保护区。该点距线路20米。']){
  assert.throws(()=>assertLetterPublicationWording(l,[raw]),/定位|坐标|敏感/);
  assert.equal(previewLetterBody(l,JSON.stringify({bodyBlocks:[raw]})),'');
 }
 const t=task(i);t.status='awaiting_confirmation';
 Object.assign(t.result.letters[0],{status:'confirmed',bodyBlocks:['旧稿坐标为116.43、24.52。']});
 updateLettersInput(t,{lettersInput:i,expectedRevision:t.revision});
 const old=t.result.letters[0];
 assert.equal(old.needsRewrite,true);assert.doesNotMatch(old.text,/116\.43|24\.52/);
 assert.throws(()=>reviewLetter(t,{letterId:old.id,action:'edit',expectedRevision:old.revision,bodyBlocks:['投影点P5']}),/坐标|投影点/);
});
test('仅有两端且无沿线依据时提示补充，手动补充后按给定顺序写入',()=>{
 const i=input();
 i.route.summary='线路起于甲站，止于乙站。';
 assert.ok(planLetters(i)[0].missingFields.some(f=>f.field==='route.via'));
 i.route.via=['东镇','跨越国道G123','西村'];
 assert.match(planLetters(i)[0].text,/起于甲站，途经东镇，跨越国道G123，途经西村，止于乙站/);
});
test('按手工顺序把跨越放在两地之间，多个收函单位不共用敏感点名单',()=>{
 const i=input(),a=i.agreements[0];
 Object.assign(i.route,{summary:'本线由甲站引出，途经南村、北村，接至乙站。',via:['南村','跨越南河','北村'],
  sensitivePoints:[{name:'东沟湿地公园',agreementIds:[a.id]},{name:'山谷保护区',agreementIds:['B']}]});
 const l=planLetters(i)[0];
 assert.match(l.text,/甲站引出，途经南村，跨越南河，途经北村，接至乙站/);
 assert.match(l.text,/敏感点为东沟湿地公园/);
 assert.doesNotMatch(l.text,/山谷保护区/);
});
test('道路仅临近时不称跨越，不展示内部冲突字段，流式预览隐藏模型自行添加的坐标',()=>{
 const i=highway(),a=i.agreements[0];
 a.relationType='临近';a.facts={projection:'P06',longitude:116.445,compoundConflict:'道路/河流'};
 const tpl=createLetterResources().templates.find(t=>t.type==='highway');
 tpl.required.push(['projection','投影点'],['longitude','经度'],['compoundConflict','复合冲突']);
 const l=planLetters(i,{templateCatalog:[tpl]})[0];
 assert.match(l.title,/临近测试高速/);assert.match(l.tokens.specialFacts,/临近测试高速/);
 assert.doesNotMatch(l.text,/投影点|P06|116\.445|复合冲突|跨越角/);
 assert.equal(previewLetterBody(l,'{"bodyBlocks":["456419.36'), '');
});
