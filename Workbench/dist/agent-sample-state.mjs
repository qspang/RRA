import {SAMPLE,clone,makeTask} from '../../ConsultationLetters/dist/engine.mjs';

export const SAMPLE_AGENT_TYPES=['comparison','compliance','description'];
export function shouldShowAgentSample(context,type){
 return SAMPLE_AGENT_TYPES.includes(type)&&(!context?.project?.id||context.contextType==='letters');
}
export function runAgentSample(state,type){
 if(!SAMPLE_AGENT_TYPES.includes(type))throw new Error('该页面不使用样例任务');
 const ids=type==='comparison'?state.selected:[state.routeId];
 const task=makeDemoTask(state.context,type,ids,state.weights);
 task.id='AGENT-SAMPLE-'+type;task.isSample=true;
 state.tasks=[task,...state.tasks.filter(item=>item.agentType!==type)];
 return task;
}
export function createAgentSample(){
 const context=clone(SAMPLE);
 // Only the built-in illustration uses these sample IDs. Never rewrite a project's evidence.
 const exampleIssues={
  'C-01':{title:'道路跨越条件',detail:'县道跨越净空按道路等级、路面设计标高和导线弧垂确定。'},
  'C-02':{title:'临近生态保护范围',detail:'线路临近青山林地边界。保护范围以现行有效的边界资料为准。'},
  'C-04':{title:'线路涉及生态保护红线',object:'生态保护红线',detail:'图示线路与生态保护红线相交，该方案不参与推荐。',need:['权威红线图层','线路与边界的空间关系']}
 };
 for(const issue of context.issues)Object.assign(issue,exampleIssues[issue.id]);
 for(const rule of context.rules){
  if(rule.id==='R-01')rule.text='跨越净空计算以设施等级、标高及净空测量资料为依据。';
  if(rule.id==='R-02')Object.assign(rule,{name:'生态保护范围',text:'本示例中，涉及生态保护红线的方案不参与推荐。'});
 }
 const state={context,routeId:context.routes[0].id,selected:context.routes.map(r=>r.id),weights:{economy:50,ecology:30,construction:20},issueId:context.issues[0]?.id,tasks:[]};
 for(const type of SAMPLE_AGENT_TYPES)runAgentSample(state,type);
 return state;
}

// The shared demo engine supplies the calculations. Report wording belongs to the workbench.
export function makeDemoTask(context,type,ids,weights){
 const task=makeTask(context,type,ids,weights);
 if(!SAMPLE_AGENT_TYPES.includes(type))return task;
 const {result}=task;
 const route=id=>context.routes.find(r=>r.id===id);
 function describe(r){
  const {start,end}=context.project;
  const line=start&&end?('起于'+start+'，止于'+end):'';
  const via=r.via.length?'途经'+r.via.join('、'):'';
  const path=[line,via].filter(Boolean).join('，');
  return r.name+(path?path+'。线路':'')+'全长'+r.length.toFixed(1)+'km，拟设杆塔'+r.towers+'基。'+
    '沿线地形为'+r.terrain+'，其中林地区段长'+r.forest.toFixed(1)+'km，房屋拆迁面积约'+r.demolition.toLocaleString()+'m²。'+
    '线路有主要跨越'+r.crossings+'处，涉及生态敏感点'+r.sensitive+'处，与生态保护红线相交'+r.redline+'处。';
 }
 if(type==='comparison'){
  task.steps.at(-1).name='方案确认';
  const best=result.ranked.find(r=>r.eligible);
  for(const item of result.descriptions)item.text=describe(route(item.routeId));
  result.text=best?'按本示例的经济、生态和施工指标，推荐采用'+best.name+'，综合评分为'+best.score.toFixed(2)+'分，估算费用为'+best.calc.total.toFixed(2)+'万元。':'各方案均涉及生态保护红线，本次未选出推荐方案。';
  if(best&&result.ranked.some(r=>!r.eligible))result.text+='涉及生态保护红线的方案不参与推荐。';
 }else if(type==='description'){
  const r=route(ids[0]);
  result.text=result.chapters[1].text=describe(r);
  const issues=context.issues.filter(i=>i.routeIds.includes(r.id));
  result.chapters[3].text=['线路有主要跨越'+r.crossings+'处。',...issues.map(i=>i.segment+' '+i.title+'。')].join('');
  task.steps[2].name='生成路径章节';
  task.steps.at(-1).name='章节审阅';
 }else{
  result.text=result.issues.map(i=>i.segment+' '+i.title+'：'+i.detail).join('\n')||'现有资料未列出沿线限制事项。';
  task.steps[2].detail=result.issues.length+'项沿线限制及协调事项';
  task.steps[3]={name:'分析结果审阅',detail:'分析范围以工程资料为准'};
 }
 return task;
}

// Legacy demo drafts have no server-side Word publication check.
export function hasDraftNote(text){
 return /复核|未完成|待做|待办|待处理|待定|草稿|初稿|联调样章|资料不足|尚无分项|尚无已归档|TODO|TBD|人工(?:校核|核实|核验|核查|确认|审查|审核)|待(?:核|审阅|补充|确认)|(?:需|请|须)(?:进一步|现场)?(?:核实|核查|核对)/i.test(String(text).replace(/[\s\u200b\ufeff]+/g,''));
}
