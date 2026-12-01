import {createHash, randomBytes, randomUUID, scrypt, timingSafeEqual} from 'node:crypto';
import {promisify} from 'node:util';

const deriveKey = promisify(scrypt);
const scryptOptions = {N: 131072, r: 8, p: 1, maxmem: 160 * 1024 * 1024};
const cookieName = '__Host-tx-session';
const sessionSeconds = 8 * 60 * 60;
const fields = 'id, username, display_name, role, enabled, must_change_password, created_at, updated_at';
const fallbackHash = 'scrypt$' + '0'.repeat(32) + '$' + '0'.repeat(64);
const error = (status, message) => Object.assign(new Error(message), {status});

export async function initializeAccounts(pool) {
 if (!pool) throw new Error('账号登录需要启用 PostgreSQL');
 await pool.query(`
   CREATE TABLE IF NOT EXISTS tx_accounts (
     id uuid PRIMARY KEY, username text NOT NULL UNIQUE, display_name text NOT NULL,
     role text NOT NULL CHECK (role IN ('admin', 'user')),
     password_hash text NOT NULL, enabled boolean NOT NULL DEFAULT true,
     must_change_password boolean NOT NULL DEFAULT false,
     created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
   );
   CREATE TABLE IF NOT EXISTS tx_account_sessions (
     token_hash text PRIMARY KEY, account_id uuid NOT NULL REFERENCES tx_accounts(id) ON DELETE CASCADE,
     expires_at timestamptz NOT NULL
   );
   CREATE INDEX IF NOT EXISTS tx_account_sessions_account ON tx_account_sessions(account_id);
   CREATE INDEX IF NOT EXISTS tx_account_sessions_expires ON tx_account_sessions(expires_at);
   WITH legacy_setup_accounts AS (
     UPDATE tx_accounts SET must_change_password = false WHERE must_change_password RETURNING id
   )
   DELETE FROM tx_account_sessions WHERE account_id IN (SELECT id FROM legacy_setup_accounts);
 `);
}

function nameOf(value) {
 return typeof value === 'string' ? value.trim().toLowerCase() : '';
}

function username(value) {
 const name = nameOf(value);
 if (!/^[a-z0-9][a-z0-9_.-]{2,31}$/.test(name)) throw error(400, '用户名须为 3–32 位字母、数字、点、下划线或连字符，并以字母或数字开头');
 return name;
}

function displayName(value, name) {
 if (value === undefined || value === '') return name;
 if (typeof value !== 'string' || value.trim().length > 60 || /[\x00-\x1f\x7f]/.test(value)) throw error(400, '姓名须为 60 个字符以内的单行文字');
 return value.trim() || name;
}

function acceptablePassword(value, min = 10) {
 if (typeof value !== 'string' || value.length < min || Buffer.byteLength(value) > 256 || !value.trim()) {
  throw error(400, `密码至少需要 ${min} 个字符，最多 256 字节`);
 }
 return value;
}

async function hashPassword(password) {
 const salt = randomBytes(16).toString('hex');
 const digest = await deriveKey(password, salt, 32, scryptOptions);
 return `scrypt$${salt}$${digest.toString('hex')}`;
}

async function matches(password, hash) {
 const [, salt, hex] = hash.split('$');
 const actual = await deriveKey(password, salt, 32, scryptOptions);
 return timingSafeEqual(actual, Buffer.from(hex, 'hex'));
}

function publicAccount(row) {
 return {
  id: row.id, username: row.username, displayName: row.display_name, role: row.role,
  enabled: row.enabled, mustChangePassword: row.must_change_password,
  createdAt: row.created_at, updatedAt: row.updated_at,
 };
}

function sessionHash(token) {
 return createHash('sha256').update(token).digest('hex');
}

function findCookie(header = '') {
 return header.split(';').map(cookie => cookie.trim())
  .find(cookie => cookie.startsWith(cookieName + '='))?.slice(cookieName.length + 1);
}

export function sessionCookie(token = '', seconds = 0) {
 return `${cookieName}=${token}; Path=/; Max-Age=${seconds}; Secure; HttpOnly; SameSite=Strict`;
}

async function transaction(pool, work) {
 const client = await pool.connect();
 try {
  await client.query('BEGIN');
  const result = await work(client);
  await client.query('COMMIT');
  return result;
 } catch (cause) {
  await client.query('ROLLBACK');
  throw cause;
 } finally {
  client.release();
 }
}

async function uniqueAccount(write) {
 try { return await write(); }
 catch (cause) {
  if (cause.code === '23505') throw error(409, '该用户名已存在');
  throw cause;
 }
}

export async function seedAdministrator(pool, {username: input, password}) {
 const name = username(input);
 const hash = await hashPassword(acceptablePassword(password, 6));
 const result = await pool.query(`
  INSERT INTO tx_accounts(id, username, display_name, role, password_hash)
  VALUES ($1, $2, $2, 'admin', $3)
  ON CONFLICT (username) DO NOTHING RETURNING id
 `, [randomUUID(), name, hash]);
 if (result.rowCount) return true;
 const {rows: [existing]} = await pool.query('SELECT role, enabled FROM tx_accounts WHERE username = $1', [name]);
 if (existing?.role !== 'admin' || !existing.enabled) throw error(409, '已有同名账号，且不是可用管理员');
 return false;
}

export function manageAccounts(pool) {
 let passwordChecks = 0;

 async function guarded(work) {
  if (passwordChecks >= 3) throw error(429, '请求较多，请稍后再试');
  passwordChecks++;
  try { return await work(); }
  finally { passwordChecks--; }
 }

 return {
  async current(req) {
   const token = findCookie(req.headers.cookie);
   if (!token || !/^[A-Za-z0-9_-]{43}$/.test(token)) return null;
   const {rows: [row]} = await pool.query(`
    SELECT a.* FROM tx_account_sessions s JOIN tx_accounts a ON a.id = s.account_id
    WHERE s.token_hash = $1 AND s.expires_at > now() AND a.enabled
   `, [sessionHash(token)]);
   return row ? publicAccount(row) : null;
  },
  async login(input, previousCookie) {
   const name = nameOf(input?.username);
   const pass = input?.password;
   const failure = () => error(401, '账号或密码错误，或账号已停用');
   if (!/^[a-z0-9][a-z0-9_.-]{2,31}$/.test(name) || typeof pass !== 'string' || Buffer.byteLength(pass) > 256) throw failure();
   return guarded(async () => {
    const {rows: [row]} = await pool.query('SELECT * FROM tx_accounts WHERE username = $1', [name]);
    if (!await matches(pass, row?.password_hash ?? fallbackHash) || !row?.enabled) throw failure();
    const token = randomBytes(32).toString('base64url');
    await transaction(pool, async client => {
     const inserted = await client.query(`
      INSERT INTO tx_account_sessions(token_hash, account_id, expires_at)
      SELECT $1, id, now() + $2::integer * interval '1 second' FROM tx_accounts
      WHERE id = $3 AND enabled AND password_hash = $4 AND username = $5 FOR SHARE
     `, [sessionHash(token), sessionSeconds, row.id, row.password_hash, name]);
     if (!inserted.rowCount) throw failure();
     const previous = findCookie(previousCookie);
     if (previous || Math.random() < 0.05) {
      await client.query('DELETE FROM tx_account_sessions WHERE expires_at <= now() OR token_hash = $1',
       [previous ? sessionHash(previous) : null]);
     }
    });
    return {user: publicAccount(row), cookie: sessionCookie(token, sessionSeconds)};
   });
  },
  async logout(req) {
   const token = findCookie(req.headers.cookie);
   if (token) await pool.query('DELETE FROM tx_account_sessions WHERE token_hash = $1', [sessionHash(token)]);
  },
  async changePassword(account, data) {
   const current = data?.currentPassword;
   if (typeof current !== 'string' || Buffer.byteLength(current) > 256) throw error(400, '请输入当前密码');
   const password = acceptablePassword(data?.password);
   if (password === current) throw error(400, '新密码需要与当前密码不同');
   await guarded(async () => {
    const {rows: [row]} = await pool.query('SELECT password_hash FROM tx_accounts WHERE id = $1 AND enabled', [account.id]);
    if (!row || !await matches(current, row.password_hash)) throw error(400, '当前密码错误');
    const hash = await hashPassword(password);
    await transaction(pool, async client => {
     const result = await client.query(`
      UPDATE tx_accounts SET password_hash = $2, must_change_password = false, updated_at = now()
      WHERE id = $1 AND enabled AND password_hash = $3
     `, [account.id, hash, row.password_hash]);
     if (!result.rowCount) throw error(409, '账号已更新，请重新登录');
     await client.query('DELETE FROM tx_account_sessions WHERE account_id = $1', [account.id]);
    });
   });
  },
  async list() {
   const result = await pool.query(`SELECT ${fields} FROM tx_accounts WHERE role = 'user' ORDER BY username`);
   return result.rows.map(publicAccount);
  },
  async create(data) {
   const name = username(data?.username);
   const label = displayName(data?.displayName, name);
   const password = acceptablePassword(data?.password);
   const hash = await guarded(() => hashPassword(password));
   const result = await uniqueAccount(() => pool.query(`
    INSERT INTO tx_accounts(id, username, display_name, role, password_hash)
    VALUES ($1, $2, $3, 'user', $4) RETURNING ${fields}
   `, [randomUUID(), name, label, hash]));
   return publicAccount(result.rows[0]);
  },
  async update(id, data) {
   const name = username(data?.username);
   const label = displayName(data?.displayName, name);
   if (typeof data?.enabled !== 'boolean') throw error(400, '请选择账号状态');
   const hash = data.password === undefined || data.password === '' ? null
    : await guarded(() => hashPassword(acceptablePassword(data.password)));
   return uniqueAccount(() => transaction(pool, async client => {
    const {rows: [previous]} = await client.query("SELECT username, enabled FROM tx_accounts WHERE id = $1 AND role = 'user' FOR UPDATE", [id]);
    if (!previous) throw error(404, '普通用户不存在');
    const {rows: [row]} = await client.query(`
     UPDATE tx_accounts SET username = $2, display_name = $3, enabled = $4,
       password_hash = COALESCE($5, password_hash), updated_at = now()
     WHERE id = $1 AND role = 'user' RETURNING ${fields}
    `, [id, name, label, data.enabled, hash]);
    if (hash || previous.enabled !== data.enabled || previous.username !== name) {
     await client.query('DELETE FROM tx_account_sessions WHERE account_id = $1', [id]);
    }
    return publicAccount(row);
   }));
  },
  async remove(id) {
   const result = await pool.query("DELETE FROM tx_accounts WHERE id = $1 AND role = 'user'", [id]);
   if (!result.rowCount) throw error(404, '普通用户不存在');
  },
 };
}
