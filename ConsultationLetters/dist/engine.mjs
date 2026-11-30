export function clone(v){return JSON.parse(JSON.stringify(v));}
export function validateContext(c){
 if(c?.contextType==='letters'){
  if(!c.project?.id||!c.project?.name||!c.project?.version||!Array.isArray(c.routes)||!c.routes.length||c.routes.some(r=>!r.id||!r.name)||new Set(c.routes.map(r=>r.id)).size!==c.routes.length)throw new Error('征询函工程缺少工程编号、名称、版本或路径');
  if(!Array.isArray(c.agreements)||c.agreements.length>500||c.agreements.some(a=>!a||!a.id||a.unit!==undefined&&typeof a.unit!=='string')||!Array.isArray(c.issues)||!Array.isArray(c.rules))throw new Error('征询函协议清单无效');
  return c;
 }
 const errors=[];
 if(!c?.project?.id||!c?.project?.name)errors.push('缺少工程编号或名称');
 if(!Array.isArray(c?.routes)||!c.routes.length||c.routes.length>20)errors.push('路径应为 1–20 条');
 const ids=new Set();
 for(const r of c?.routes||[]){if(!r.id||ids.has(r.id))errors.push('路径编号缺失或重复');ids.add(r.id);if(!r.name)errors.push('路径名称缺失'); for(const k of ['length','towers','forest','demolition','sensitive','redline','crossings','unitCost','areaRate','crossingCost'])if(typeof r[k]!=='number'||!Number.isFinite(r[k])||r[k]<0)errors.push(`${r.id} 的 ${k} 必须为非负数`);if(r.length===0)errors.push('路径长度必须大于 0');if(!Array.isArray(r.via)||typeof r.terrain!=='string')errors.push('路径须提供经过点 via 和地形 terrain');}
 for(const key of ['issues','agreements','rules'])if(!Array.isArray(c?.[key]))errors.push(`缺少 ${key} 数组`);
 for(const i of c?.issues||[])if(!i.id||!i.title||!Array.isArray(i.routeIds)||i.routeIds.some(id=>!ids.has(id))||!Array.isArray(i.need)||!i.detail||!i.source||!i.segment)errors.push('审查问题字段不完整');
 for(const a of c?.agreements||[])if(!a.id||!a.unit||!a.type||!a.template||!a.points||!Array.isArray(a.attachments))errors.push('协议事项字段不完整');
 for(const r of c?.rules||[])if(!r.id||!r.name||!r.version||!r.text||!r.source)errors.push('规则字段不完整');
 if(errors.length)throw new Error([...new Set(errors)].join('；')); return c;
}
