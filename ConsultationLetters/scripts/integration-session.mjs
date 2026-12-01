// Use an ephemeral administrator in the integration suite's private database.
import {randomBytes} from 'node:crypto';

export function integrationSession(origin) {
 const username = 'integration-admin', password = randomBytes(24).toString('hex');
 const nativeFetch = globalThis.fetch;
 let cookie;
 globalThis.fetch = (url, options={}) => {
  if (!cookie || new URL(url).origin !== origin) return nativeFetch(url, options);
  const headers = new Headers(options.headers);
  headers.set('Cookie',cookie);
  return nativeFetch(url,{...options,headers});
 };
 return {
  env:{TX_ADMIN_USERNAME:username, TX_ADMIN_PASSWORD:password},
  async login() {
   const r = await nativeFetch(origin+'/api/v1/auth/login',{method:'POST',
    headers:{'Content-Type':'application/json'},body:JSON.stringify({username,password})});
   if (!r.ok) throw new Error('集成测试账号登录失败，HTTP '+r.status);
   cookie = r.headers.get('set-cookie').split(';',1)[0];
  }
 };
}
