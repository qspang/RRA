// Active case and scheme belong to one account, project version and browser tab.
export function workspaceProject(){
  return JSON.parse(document.body.dataset.workspaceProject || '{}');
}

export function reportKey(project,key){
  const account=document.body.dataset.workspaceAccount;
  return account ? JSON.stringify([account,project.id,project.version,project.generation||''])+':'+key : key;
}

export function lastScheme(project,jid){
  return sessionStorage.getItem(reportKey(project,'rd-scheme/'+jid));
}

export function rememberScheme(project,jid,scheme){
  sessionStorage.setItem(reportKey(project,'rd-scheme/'+jid),scheme);
}

export function caseGroups(jobs){
  const groups=new Map();
  for(const job of jobs){
    const id=job.case_id||job.id;
    if(!groups.has(id))groups.set(id,[]);
    groups.get(id).push(job);
  }
  return groups;
}

export function versionLabel(job){
  return (job.created_at||'').slice(0,19).replace('T',' ')+' · '+job.id.slice(0,8);
}
