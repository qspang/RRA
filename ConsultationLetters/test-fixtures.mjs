// Synthetic engineering context for tests.
export const SAMPLE = {
 project:{id:'PRJ-2026-018',name:'粤东—云峰 500kV 输电线路工程',voltage:'500kV',stage:'可行性研究',start:'粤东变电站',end:'云峰变电站',version:'v1.0',dataDate:'2026-10-20',isDemo:true},
 routes:[
 {id:'A',name:'方案 A · 北线方案',length:42.6,towers:98,forest:12.8,demolition:1260,sensitive:2,redline:0,crossings:6,unitCost:245,areaRate:0.32,crossingCost:18,terrain:'丘陵 62%、平地 38%',via:['清溪镇','青山林地','北江支流','云峰镇']},
 {id:'B',name:'方案 B · 中线方案',length:39.8,towers:92,forest:8.4,demolition:2180,sensitive:1,redline:0,crossings:8,unitCost:245,areaRate:0.32,crossingCost:18,terrain:'丘陵 45%、平地 55%',via:['清溪镇','石岭村','北江支流','云峰镇']},
 {id:'C',name:'方案 C · 南线方案',length:45.2,towers:105,forest:15.6,demolition:860,sensitive:3,redline:1,crossings:5,unitCost:245,areaRate:0.32,crossingCost:18,terrain:'丘陵 71%、平地 29%',via:['清溪镇','南山林场','生态约束区','云峰镇']}
 ],
 issues:[
 {id:'C-01',routeIds:['A','B'],title:'道路跨越资料待补充',type:'missing',segment:'S-03',object:'县道 X204 跨越点',source:'跨越对象清单 v1.0',ruleId:'R-01',detail:'现有资料缺少道路等级、设计标高和净空测量值，尚不具备计算核验条件。',need:['道路等级与管理单位','跨越点设计标高','净空测量资料']},
 {id:'C-02',routeIds:['A','C'],title:'生态保护范围邻近核查',type:'review',segment:'S-05',object:'青山林地边界',source:'生态约束图层 v1.0',ruleId:'R-02',detail:'路径邻近生态约束图层边界，需要核对图层时效、保护范围和坐标基准，不能据此判定已满足要求。',need:['现行有效的保护范围图层','坐标基准与边界确认记录']},
 {id:'C-03',routeIds:['A','B','C'],title:'河道跨越外部协调',type:'coordination',segment:'S-08',object:'北江支流跨越点',source:'协议事项清单 v1.0',ruleId:'R-03',detail:'本区段涉及河道跨越，应确认管理单位与征询要点，关联函件后继续跟踪。',need:['河道管理单位确认','征询范围与附件示意图']},
 {id:'C-04',routeIds:['C'],title:'约束红线交叉待核实',type:'review',segment:'S-06',object:'生态约束区交叉点',source:'演示空间叠加结果 v1.0',ruleId:'R-02',detail:'演示叠加结果提示 1 处红线交叉，该方案暂不参与推荐；应核实权威边界及交叉关系。',need:['权威红线图层','空间交叉关系复核']}
 ],
 agreements:[{id:'L-01',unit:'示例林业主管部门',type:'林地协调',segment:'S-05',template:'林业征询模板 v2.0',points:'路径与林地的空间关系、管理要求、后续办理程序',attachments:['路径示意图','林地区段与征询事项清单']},{id:'L-02',unit:'示例交通管理单位',type:'道路跨越',segment:'S-03',template:'交通征询模板 v2.0',points:'道路等级、跨越净空、施工组织与安全要求',attachments:['路径示意图','道路跨越位置表']},{id:'L-03',unit:'示例水务管理单位',type:'河道跨越',segment:'S-08',template:'水务征询模板 v1.0',points:'河道管理范围、防洪要求及需补充的办理材料',attachments:['路径示意图','河道跨越事项清单']}],
 rules:[{id:'R-01',name:'跨越资料完整性检查',version:'v1.0',kind:'资料校验',text:'缺少设施等级、标高或净空数据时保留待核状态。',source:'业务规则示例；正式条款待业务方关联'},{id:'R-02',name:'生态约束空间关系复核',version:'v1.0',kind:'空间审查',text:'红线交叉不参与推荐；邻近边界需核对图层及适用范围。',source:'演示筛查规则，不替代正式规范审查'},{id:'R-03',name:'外部协调事项完整性',version:'v1.0',kind:'协调检查',text:'征询单位、事项、附件与落款须经人工确认。',source:'业务模板示例'}]
};
