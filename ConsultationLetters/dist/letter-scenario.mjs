// 单方案函件只披露本次征询路径。纯方案标签可以转换，比较事实交由经办人核对。
const directionLabel=/(?<![其当之文图档明表书函案施行作程])(?:东|西|南|北|中)(?:线|走廊)?(?:路径)?方案/g;
const recommendation=/推荐(?:的)?(?:(?:线路)?路径方案|线路方案|方案|(?:线路)?路径|线路)/g;
const decisionWording=[
 /(?:多种|多套|多条|多个|几种|两种|两套|两个|三种|三套|三个|若干|[二三四五\d]+个)(?:线路|路径)?方案|多方案/,
 /(?:备选|候选|可选|替代|比选|比较|优化(?:调整|设计|后)?|优选|最优|原|旧|调整前|调整后)(?:的)?(?:线路|路线|路径|线位)?方案/,
 /方案[一二三四五六七八九十甲乙丙丁A-Da-d\d]+(?=$|[、，,。；;：:（）()《》【】“”/\\_.-]|采用|选用|为|与|和|及|相较|优于|较|比|需要|需|拟|将|均|由|在|经|自|起|止|走向|长|路径|线路|线位|的)|[一二三四五六七八九十甲乙丙丁A-Da-d\d]+号方案/,
 /各(?:个|条|类)?(?:路径|线路)?方案|(?:两条|三条|多条|若干条)(?:备选|候选|可选|不同)(?:线路|路径)/,
 /(?:同时|分别|一并)(?:提供|报送|征询|提交).{0,18}方案|(?:方案|路径)(?:之间|比选|比较|优劣|择优)|先后采用.{0,25}方案/
];
const comparisonContext=/相比|对比|比较|比选|排序|优于|劣于|不及|优先于|更优|择优|优缺点|二选一|任选|候选|备选|替代|供选择|供选|另(?:一|有|拟|设|备)|其余|其他(?:线路|路径)?方案|方案(?:不同|差异)|(?:而|比).{0,16}(?:更长|更短|更低|更高)/;

const comparable=value=>String(value??'').normalize('NFKC').replace(/[\s\u200B-\u200D\uFEFF]/g,'');

export function findAlternativeWording(value){
 const text=comparable(value);
 return decisionWording.map(pattern=>text.match(pattern)?.[0]).find(Boolean)||text.match(directionLabel)?.[0]||text.match(recommendation)?.[0]||'';
}

export function allowsRouteAlternatives(item){
 return item.round==='revised'&&item.allowAlternatives===true&&Boolean(String(item.previousLetter??'').trim()&&String(item.changeSummary??'').trim());
}

export function conflictsWithSingleRoute(values){
 const labels=new Set(values.flatMap(value=>(comparable(value).match(directionLabel)||[]).map(label=>label[0])));
 return labels.size>1;
}

export function singleRouteWording(value){
 const text=String(value??'');
 const comparisonText=comparable(text);
 if(decisionWording.some(pattern=>pattern.test(comparisonText))||comparisonContext.test(comparisonText)||conflictsWithSingleRoute([text]))return text;
 return text
  .replace(/(?:本次采用|本工程采用|本工程选用|本次选用)\s*(?:东|西|南|北|中)(?:线|走廊)?(?:路径)?方案\s*[（(]\s*推荐(?:路径)?方案\s*[）)]\s*[，,]/g,'本次征询范围内，')
  .replace(/((?:东|西|南|北|中)(?:线|走廊)?(?:路径)?方案)\s*[（(]\s*推荐(?:路径)?方案\s*[）)]/g,'$1')
  .replace(/(?:推荐方案|推荐线路|推荐路径方案)\s*(?:线路)?路径长度/g,'本次征询路径长度')
  .replace(/(?:推荐方案|推荐线路|推荐路径方案)\s*(新建路径)/g,'本次征询$1')
  .replace(recommendation,'本次征询路径')
  .replace(directionLabel,'本次征询路径');
}

export function publicationFields(letter,body=letter.bodyBlocks){
 const {issuer={},attachments=[],tables=[]}=letter;
 return [letter.title,letter.unit,(body||[]).join('\n'),...attachments.map(a=>a.name),
  ...tables.flatMap(t=>[t.title,...(t.headers||[]),...(t.rows||[]).flat()]),
  issuer.issuer,issuer.documentNumber,issuer.contactName,issuer.replyAddress];
}

export function letterAlternativeWording(letter,body){
 if(letter.round==='revised'&&letter.allowAlternatives===true)return '';
 return publicationFields(letter,body).map(findAlternativeWording).find(Boolean)||'';
}

// Outgoing text is a projection of the engineering record. Never mutate coordinates
// or measurements in the input, which also serves the attachment and review screens.
const normalized = value => String(value??'').normalize('NFKC').replace(/[\u200b-\u200d\ufeff]/g,'');
const coordinatePair = /(?<![\d.])[-+]?(?:\d{1,3}\.\d+|\d{5,}(?:\.\d+)?)\s*(?:[,，、；;\/\s]\s*)[-+]?(?:\d{1,3}\.\d+|\d{5,}(?:\.\d+)?)(?![\d.])/;
const detail = /(?:[XY]\s*(?:[=:为]\s*[-+]?\d|[-+]?\d{4,}\.\d)|坐标(?:系|基准|值|点|为|采用|[=:]|[（(]|[一二三四\d])|投影(?:位置|点|线|里程|坐标)|平面投影|复合冲突|复合约束冲突|冲突(?:编号|等级|类型|清单|事件)|经纬度(?:为|[(:=])|东经|北纬|西经|南纬|(?:经度|纬度|lon(?:gitude)?|lat(?:itude)?)\s*(?:为|[=:])?\s*[-+]?\d+(?:\.\d+)?|\d+°\s*\d+\s*[′'分]|[NSEW]\s*\d{1,3}\.\d+|\d{1,3}\.\d+\s*[NSEW]\b|CGCS\s*2000|WGS[\s-]*84|EPSG\s*:?\s*\d+|(?:fact_id|feature_uid|event_id|projection_point|compound_conflict)\b)/i;
const genericCheck = /(?:请|核查|核对|明确|确认|涉及|有无|是否|影响).{0,12}(?:是否涉及|是否经过|有无|核查|核对|涉及|进入)(?:饮用水水源保护区|水源保护区|自然保护地|生态保护红线|生态敏感区|敏感点)(?:[、，。和及或]|$)/;
const sensitiveKind = /学校|幼儿园|医院|敏感(?:区|点|目标|对象)|生态(?:保护红线|红线|约束区)|红线区|保护区|保护地|水源地|湿地公园|森林公园|风景名胜区|自然公园|军事禁区|军事管理区/;
export const sensitiveFeature = value => sensitiveKind.test(normalized(value));
export function hasPositionDetail(value){
 const text=normalized(value);
 return detail.test(text) || coordinatePair.test(text) || detail.test(text.replace(/\s/g,'')) ||
  /坐标(?!表|图|清单|资料|文件|附件|成果)[^。；\n]{0,12}[-+]?\d+\.\d+/.test(text);
}

export function allowedSensitiveName(value){
 const name=typeof value==='string'?value.trim():'';
 if(!name || name.length>90 || /[，,。；;：:、\n|]|(?:距离|长约|等级|冲突|缓冲带|风险|影响范围|穿越|跨越|临近|保护级别)|\d+\s*(?:米|公里|千米|m\b|km\b)/i.test(name) || hasPositionDetail(name))return '';
 return name;
}

// A point may be mentioned by name only. Names are scoped to one agreement,
// independently of whether a revised letter is authorised to compare routes.
const nameList = /^(?:本次征询涉及的|本次涉及的|沿线|主要|相关)?(?:主要)?敏感(?:点|目标|对象)(?:名称)?(?:包括|为|有|[：:])\s*(.*)$/;
const followUpDetail = /^(?:其|该点|该处|该敏感点|该区域)?(?:距(?:离|线路|站址|中心线)|风险等级|保护等级|缓冲区|冲突等级|影响等级)/;
const pointDetail = /距(?:离|线路|站址|塔位|中心线)?[^，。；\n]{0,20}\d|(?:风险|影响|冲突|保护)等级|缓冲区|(?:穿越|涉及)长度|\d+(?:\.\d+)?\s*(?:米|千米|公里|km\b|m\b)/i;
export function hasPrivateLetterText(value,names=[]){
 if(hasPositionDetail(value))return true;
 let previousPoint=false;
 for(const part of String(value??'').split(/[。！？；;\n]/)){
  if(!part.trim())continue;
  if(previousPoint && followUpDetail.test(part.trim()) && pointDetail.test(part))return true;
  previousPoint=sensitiveFeature(part)||names.some(name=>part.includes(name));
  if(previousPoint && pointDetail.test(part))return true;
  const list=part.trim().match(nameList);
  if(list){
   if(list[1].split(/[、,，]/).some(s=>!names.includes(s.trim())))return true;
   continue;
  }
  for(const clause of part.split(/[，,]/)){
   let unmatched=clause;
   for(const name of names)unmatched=unmatched.replaceAll(name,'');
   if(sensitiveFeature(unmatched) && !genericCheck.test(unmatched))return true;
  }
 }
 return false;
}

// Remove a complete private clause, never just its label (which would leave numbers
// behind). Protect adjacent towns, descriptions of physical crossings and requests.
export function outwardText(value,names=[],excluded=[]){
 const input=String(value??'');
 if(!hasPositionDetail(input) && !sensitiveFeature(input) && ![...names,...excluded].some(name=>input.includes(name))){
  return reportTerms(input);
 }
 const safe=input.replace(/[（(【\[][^（）()【】\[\]\n]{0,350}[）)】\]]/g,part=>
  hasPositionDetail(part)||/复合冲突|敏感点|保护等级|风险等级/.test(part)?'':part);
 const paragraphs=[];
 let previousPoint=false;
 for(const line of safe.split(/\r?\n/)){
  const pieces=[];
  for(const sentence of line.match(/[^。！？；;]+[。！？；;]?/g)||[]){
   const end=sentence.match(/[。！？；;]$/)?.[0]||'';
   const raw=(end?sentence.slice(0,-1):sentence).trim();
   if(!raw)continue;
   if(previousPoint && followUpDetail.test(raw) && pointDetail.test(raw))continue;
   const sensitive=sensitiveFeature(raw)||names.some(name=>raw.includes(name))||excluded.some(name=>raw.includes(name));
   previousPoint=sensitive;
   if(nameList.test(raw))continue;
   const clauses=[];
   // Plain number pairs may themselves use a comma as separator.
   const text=raw.replace(new RegExp(coordinatePair.source,'g'),'坐标值');
   for(let clause of text.split(/[，,]/)){
    clause=clause.trim();
    if(!clause || (sensitive && pointDetail.test(clause)) || /^[\d.+-]+$/.test(clause) && hasPositionDetail(raw))continue;
    if(hasPositionDetail(clause)){
     const before=clause.split(/(?:其|对应|的)?(?:投影点|坐标为|复合冲突|[XY]\s*[=:：])/)[0].trim();
     if(before===clause || !/(?:途经|经过|跨越|起于|止于|接入)/.test(before) || hasPositionDetail(before))continue;
     clause=before;
    }
    const routeList=clause.match(/^(.*?(?:途经|经过|依次经|沿途跨越|跨越))(.+、.+)$/);
    if(routeList){
     const places=routeList[2].split('、').filter(s=>!sensitiveFeature(s)&&!excluded.includes(s)&&!names.includes(s));
     if(!places.length)continue;
     clause=routeList[1]+places.join('、');
    }
    if(excluded.some(name=>clause.includes(name)))continue;
    if(hasPrivateLetterText(clause,names))continue;
    clauses.push(clause);
   }
   if(clauses.length)pieces.push(clauses.join('，')+end);
  }
  if(pieces.length)paragraphs.push(pieces.join(''));
  else if(!line.trim()&&paragraphs.length)paragraphs.push('');
 }
 return reportTerms(paragraphs.join('\n').trim());
}

function reportTerms(text){
 return text.replace(/交叉跨越/g,'跨越').replace(/交叉角/g,'跨越角')
  .replace(/邻近/g,'临近').replace(/(?:存在|发生)交叉/g,'存在空间交叠')
  .replace(/交叉点/g,'相交处').replace(/交叉/g,'相交');
}
