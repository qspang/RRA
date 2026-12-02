const stable=value=>JSON.stringify(value,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
const bodyOf=record=>({entry:record.entry,workingCopies:record.workingCopies||{},deleted:!!record.deleted});
export function projectRecords(projects,storage){
 return projects.map(entry=>({entry,deleted:false})).map(record=>{
  const copies={};for(const route of record.entry.context.routes){try{const s=JSON.parse(storage.getItem('tx-letters-v2-'+record.entry.context.project.id+'-'+record.entry.context.project.version+'-'+route.id));if(s?.input){const {importToken,syncError,...persistent}=s;copies[route.id]=persistent;}}catch{}}
  return {...record,workingCopies:copies};
 });
}
export function createDatabaseSync({request,storage,onStatus=()=>{},onError=()=>{}}){
 let ready=false,timer,chain=Promise.resolve();
 const revisions=new Map(),generations=new Map(),signatures=new Map(),pending=new Map(),removing=new Set(),removed=new Set();
 const remember=()=>storage.setItem('tx-database-sync',JSON.stringify([
  ...[...revisions].map(([key,revision])=>({key,revision,generation:generations.get(key),signature:signatures.get(key)})),
  ...[...removed].map(key=>({key,removed:true})),
 ]));
 const expected=key=>({expectedRevision:revisions.get(key),expectedGeneration:generations.get(key)});
 const enqueue=records=>{if(!ready)return;for(const record of records){const key=record.entry.key;if(!removing.has(key)&&(pending.has(key)||stable(bodyOf(record))!==signatures.get(key)))pending.set(key,structuredClone(record));}
  if(pending.size){onStatus('saving');clearTimeout(timer);timer=setTimeout(()=>flush().catch(onError),300);timer?.unref?.();}
 };
 const flush=()=>{clearTimeout(timer);if(!ready)return Promise.resolve();
  chain=chain.catch(()=>{}).then(async()=>{
   while(pending.size){const [key,record]=pending.entries().next().value,signature=stable(bodyOf(record));
    if(signature===signatures.get(key)){pending.delete(key);continue;}
    try{const r=await request('/api/v1/projects',{...bodyOf(record),...expected(key)});revisions.set(key,r.revision);generations.set(key,r.generation);signatures.set(key,signature);removed.delete(key);if(pending.get(key)===record)pending.delete(key);remember();}
    catch(error){onStatus('error');throw error;}
   }onStatus('saved');
  });return chain;
 };
 return {enqueue,flush,
  async load(localRecords){
   const result=await request('/api/v1/projects');if(!['postgresql','embedded-postgresql'].includes(result.engine)){onStatus('local');return null;}
   let metadata=[];try{metadata=JSON.parse(storage.getItem('tx-database-sync')||'[]')}catch{}
   const old=new Map(metadata.map(x=>[x.key,x])),records=new Map(result.records.map(x=>[x.key,x]));
   if(localRecords.length && !storage.getItem('tx-before-database')){
    storage.setItem('tx-before-database',JSON.stringify({at:new Date().toISOString(),records:localRecords}));
   }
   for(const record of localRecords){const key=record.entry.key,remote=records.get(key),prior=old.get(key),signature=stable(bodyOf(record));
    if((!remote&&!prior)||remote&&!remote.hidden&&!remote.deleted&&prior&&remote.revision===prior.revision&&remote.generation===prior.generation&&signature!==prior.signature){
     const r=await request('/api/v1/projects',{...bodyOf(record),expectedRevision:remote?.revision,expectedGeneration:remote?.generation});
     records.set(key,{...record,key,revision:r.revision,generation:r.generation});
    }
   }
   for(const key of old.keys())if(!records.has(key))removed.add(key);
   for(const [key,record] of records){revisions.set(key,record.revision);generations.set(key,record.generation);signatures.set(key,stable(bodyOf(record)));}
   ready=true;remember();onStatus('saved');return [...records.values()];
  },
  async reset(key){await flush();if(!ready)return;const r=await request('/api/v1/projects',{action:'reset',key,...expected(key)});revisions.set(key,r.revision);signatures.delete(key);pending.delete(key);remember();},
  async remove(key){
   if(!ready)throw new Error('工程数据库尚未加载，请刷新后重试');
   removing.add(key);
   try{
    await flush();
    await request('/api/v1/projects',{action:'delete',key,...expected(key)});
    revisions.delete(key);generations.delete(key);signatures.delete(key);pending.delete(key);removed.add(key);remember();
   }finally{removing.delete(key);}
  },
  get enabled(){return ready;}
 };
}
