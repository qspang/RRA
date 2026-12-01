import {sessionCookie} from './accounts.mjs';

const ordinaryWriteActions = new Map([
 ['/api/v1/knowledge', new Set(['search', 'detail'])],
 ['/api/v1/letter-resources', new Set(['recommend'])],
]);

export function accountError(status, code, message) {
 return Object.assign(new Error(message), {status, publicCode: code});
}

export function requireAdministrator(user) {
 if (user && user.role !== 'admin') throw accountError(403, 'ADMIN_REQUIRED', '此操作需要管理员权限');
}

export function checkWorkspaceWrite(user, path, payload) {
 if (!user || user.role === 'admin') return;
 const actions = ordinaryWriteActions.get(path);
 if (path === '/api/v1/model-config' || path === '/api/v1/model-test' || actions && !actions.has(payload?.action)) {
  requireAdministrator(user);
 }
}

export async function authorizeRequest(accounts, req, res, path, send, read) {
 if (!accounts) return {};
 const method = req.method;
 if (path === '/api/v1/auth/login' && method === 'POST') {
  const {user, cookie} = await accounts.login(await read(req), req.headers.cookie);
  res.setHeader('Set-Cookie', cookie);
  send(res, 200, {user});
  return {handled: true};
 }
 const user = await accounts.current(req);
 if (path === '/api/v1/auth/session' && method === 'GET') {
  send(res, 200, {user});
  return {handled: true};
 }
 if (path === '/api/v1/auth/logout' && method === 'POST') {
  await accounts.logout(req);
  res.setHeader('Set-Cookie', sessionCookie());
  send(res, 200, {ok: true});
  return {handled: true};
 }
 if (!user) throw accountError(401, 'LOGIN_REQUIRED', '请先登录工作台');
 if (path === '/api/v1/auth/password' && method === 'POST') {
  await accounts.changePassword(user, await read(req));
  res.setHeader('Set-Cookie', sessionCookie());
  send(res, 200, {ok: true});
  return {handled: true};
 }
 if (path === '/api/v1/auth/access' && method === 'GET') {
  send(res, 200, {ok: true});
  return {handled: true};
 }

 const usersPath = '/api/v1/admin/users';
 const id = path.startsWith(usersPath + '/') ? path.slice(usersPath.length + 1) : '';
 if (path === usersPath || id) {
  requireAdministrator(user);
  if (path === usersPath && method === 'GET') send(res, 200, {users: await accounts.list()});
  else if (path === usersPath && method === 'POST') send(res, 201, {user: await accounts.create(await read(req))});
  else if (/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(id) && method === 'PATCH') {
   send(res, 200, {user: await accounts.update(id, await read(req))});
  } else if (/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(id) && method === 'DELETE') {
   await accounts.remove(id);
   send(res, 200, {ok: true});
  } else throw accountError(404, 'ACCOUNT_ROUTE_NOT_FOUND', '账号接口不存在');
  return {handled: true};
 }
 return {user};
}
