// Use the same PostgreSQL queries on a laptop and on an external PostgreSQL server.
import fs from 'node:fs/promises';
import path from 'node:path';
import {PGlite} from '@electric-sql/pglite';

export async function workspacePool(repository, stateDir) {
 if (repository.pool) return repository.pool;
 const folder = path.join(stateDir,'workspace.pg');
 await fs.mkdir(folder,{recursive:true,mode:0o700});
 await fs.chmod(folder,0o700);
 const db = new PGlite(folder);
 await db.waitReady;
 let tail = Promise.resolve();
 async function connect() {
  const previous = tail;
  let release;
  tail = new Promise(resolve => { release = resolve; });
  await previous;
  return {release, async query(sql, args) {
   if (!args && sql.trim().replace(/;$/, '').includes(';')) {
    await db.exec(sql);
    return {rows:[], rowCount:0};
   }
   const result = await db.query(sql, args);
   return {...result, rowCount:result.affectedRows || result.rows.length};
  }};
 }
 const pool = {connect, async query(sql, args) {
  const client = await connect();
  try {return await client.query(sql, args);} finally {client.release();}
 }};
 await pool.query('CREATE TABLE IF NOT EXISTS tx_projects (id text PRIMARY KEY,revision integer NOT NULL DEFAULT 1,payload jsonb NOT NULL,updated_at timestamptz NOT NULL DEFAULT now())');
 return pool;
}
