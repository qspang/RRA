import {randomUUID} from 'node:crypto';

const count = value => Number.isSafeInteger(value) && value >= 0 ? value : null;

export function tokenCounts(usage) {
 const input = count(usage?.prompt_tokens ?? usage?.input_tokens);
 const output = count(usage?.completion_tokens ?? usage?.output_tokens);
 const supplied = count(usage?.total_tokens);
 return {
  input, output,
  total: supplied ?? (input !== null && output !== null ? count(input + output) : null),
 };
}

export async function modelUsageStore(pool) {
 await pool.query(`
  CREATE TABLE IF NOT EXISTS tx_model_usage (
   id uuid PRIMARY KEY, account_id uuid NOT NULL, username text NOT NULL,
   account_role text NOT NULL CHECK (account_role IN ('admin','user')),
   source text NOT NULL, task_id text,
   provider text NOT NULL, model text NOT NULL,
   input_tokens bigint, output_tokens bigint, total_tokens bigint,
   status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','completed','failed')),
   started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz
  );
  CREATE INDEX IF NOT EXISTS tx_model_usage_account_start ON tx_model_usage(account_id, started_at DESC);
 `);

 async function begin(config, account, {source,taskId=null}) {
  const id=randomUUID();
  try {
   await pool.query(`
    INSERT INTO tx_model_usage(id,account_id,username,account_role,source,task_id,provider,model)
    VALUES($1,$2,$3,$4,$5,$6,$7,$8)
   `,[id,account.id,account.username,account.role,source,taskId,new URL(config.baseUrl).hostname,config.model]);
  } catch {
   throw new Error('用量记录服务暂不可用，本次模型请求尚未发送');
  }
  return id;
 }

 async function finish(id, {usage, model, completed}) {
  const {input,output,total}=tokenCounts(usage);
  const reported=typeof model==='string' && model.length>0 && model.length<=160 ? model : null;
  const persist=()=>pool.query(`
   UPDATE tx_model_usage SET model=COALESCE($2,model),input_tokens=$3,output_tokens=$4,total_tokens=$5,
    status=$6,finished_at=now() WHERE id=$1 AND status='pending'
  `,[id,reported,input,output,total,completed?'completed':'failed']);
  try {await persist();} catch {await persist();}
 }

 function tracked(config,account,context) {
  if(!account)return config;
  return {...config, async beginUsage() {
   const id=await begin(config,account,context);
   return result=>finish(id,result);
  }};
 }

 async function report(user, selectedId) {
  if (selectedId && !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(selectedId)) {
   throw Object.assign(new Error('账号标识无效'), {status:400});
  }
  if (user.role !== 'admin' && selectedId && selectedId !== user.id) {
   throw Object.assign(new Error('只能查看本人的用量'), {status:403});
  }
  const scope = user.role === 'admin' ? (selectedId || null) : user.id;
  const [{rows:accounts}, {rows:recent}] = await Promise.all([
   pool.query(`
    WITH totals AS (
     SELECT account_id,count(*) AS calls,count(*) FILTER (WHERE total_tokens IS NULL) AS unreported,
       count(*) FILTER (WHERE status='pending') AS pending,
       sum(input_tokens) AS input,sum(output_tokens) AS output,sum(total_tokens) AS total
     FROM tx_model_usage WHERE $1::uuid IS NULL OR account_id=$1
     GROUP BY account_id
    ), identities AS (
     SELECT id,username,display_name,role,enabled,false AS deleted
     FROM tx_accounts WHERE $1::uuid IS NULL OR id=$1
     UNION ALL
     SELECT t.account_id, h.username, h.username, h.account_role, false, true FROM totals t
     CROSS JOIN LATERAL (
      SELECT username,account_role FROM tx_model_usage u
      WHERE u.account_id=t.account_id ORDER BY started_at DESC LIMIT 1
     ) h
     WHERE NOT EXISTS (SELECT 1 FROM tx_accounts WHERE id=t.account_id)
    )
    SELECT a.id,a.username,a.display_name AS "displayName",a.role,a.enabled,a.deleted,
     COALESCE(t.calls,0)::text AS calls,COALESCE(t.unreported,0)::text AS unreported,
     COALESCE(t.pending,0)::text AS pending,
     COALESCE(t.input,0)::text AS "inputTokens",COALESCE(t.output,0)::text AS "outputTokens",
     COALESCE(t.total,0)::text AS "totalTokens"
    FROM identities a LEFT JOIN totals t ON t.account_id=a.id ORDER BY a.role,a.username,a.id
   `, [scope]),
   pool.query(`
    SELECT id,source,task_id AS "taskId",provider,model,status,started_at AS "startedAt",
      input_tokens::text AS "inputTokens",output_tokens::text AS "outputTokens",total_tokens::text AS "totalTokens"
    FROM tx_model_usage WHERE account_id=$1 ORDER BY started_at DESC LIMIT 30
   `, [selectedId || user.id]),
  ]);
  return {accounts, recent, selectedId:selectedId || user.id};
 }

 return {tracked, report, begin, finish};
}
