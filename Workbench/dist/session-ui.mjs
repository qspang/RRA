export let currentAccount = null;
const esc = value => String(value ?? '').replace(/[&<>"']/g, character =>
 ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[character]);
const adminPath = '/api/v1/admin/users';
const authPath = '/api/v1/auth';
const sessionChange = 'rra-session-change';
function notifySessionChange() {
 try { localStorage.setItem(sessionChange, crypto.randomUUID()); } catch {}
}


export function workspaceStorage(storage) {
 if (!currentAccount) return storage;
 const prefix = 'tx-account-' + currentAccount.id + ':';
 return {
  getItem: key => storage.getItem(prefix + key),
  setItem: (key, value) => storage.setItem(prefix + key, value),
  removeItem: key => storage.removeItem(prefix + key),
 };
}

async function request(path, method = 'GET', body) {
 const response = await fetch(path, {
  method, credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(15000),
  ...(body === undefined ? {} : {
   headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
  }),
 });
 const payload = await response.json().catch(() => ({}));
 if (!response.ok) throw Object.assign(new Error(payload.error?.message || '账号服务暂时不可用'), {status: response.status});
 return payload;
}

const brand = '<p class="signin-brand">输电设计工作台</p>';

function mountSignin(content) {
 document.getElementById('app').innerHTML = `<main class="signin-shell"><section class="signin-card">${brand}${content}</section></main>`;
}

function wireForm(form, submit) {
 form.addEventListener('submit', async event => {
  event.preventDefault();
  const button = form.querySelector('[type="submit"]');
  const message = form.querySelector('[role="alert"]');
  message.textContent = '';
  button.disabled = true;
  try { await submit(Object.fromEntries(new FormData(form))); }
  catch (error) {
   message.textContent = error.message;
   button.disabled = false;
  }
 });
}

function loginForm() {
 mountSignin(`<h1>登录工作台</h1><form id="signin-form" class="account-form">
  <label>用户名<input name="username" autocomplete="username" required maxlength="32" autofocus></label>
  <label>密码<input name="password" type="password" autocomplete="current-password" required maxlength="256"></label>
  <p class="account-error" role="alert"></p>
  <button class="primary" type="submit">登录</button>
 </form>`);
 wireForm(document.getElementById('signin-form'), async credentials => {
  const {user} = await request(authPath + '/login', 'POST', credentials);
  notifySessionChange();
  await startAccountWorkspace(user);
 });
}

function passwordFields(user) {
 return `<form id="change-password-form" class="account-form">
  <label class="account-username">用户名<input name="username" value="${esc(user.username)}" autocomplete="username" readonly></label>
  <label>当前密码<input name="currentPassword" type="password" autocomplete="current-password" required maxlength="256"></label>
  <label>新密码<input name="password" type="password" autocomplete="new-password" minlength="10" maxlength="256" required></label>
  <label>确认新密码<input name="confirmPassword" type="password" autocomplete="new-password" minlength="10" maxlength="256" required></label>
  <p class="account-note">新密码至少 10 个字符。保存后请重新登录。</p>
  <p class="account-error" role="alert"></p>
  <button class="primary" type="submit">保存密码</button>
 </form>`;
}

function bindPassword() {
 wireForm(document.getElementById('change-password-form'), async ({currentPassword, password, confirmPassword}) => {
  if (password !== confirmPassword) throw new Error('两次输入的新密码不一致');
  await request(authPath + '/password', 'POST', {currentPassword, password});
  notifySessionChange();
  location.reload();
 });
}

export function changeAccountPassword(modal) {
 modal('修改密码', passwordFields(currentAccount));
 bindPassword();
}

export async function logOut() {
 await request(authPath + '/logout', 'POST', {});
 notifySessionChange();
 location.reload();
}

async function startAccountWorkspace(user) {
 const query=new URLSearchParams(location.search);
 if (query.get('open')==='coordinates') {
  query.delete('open');
  location.replace('/coordinates'+(query.size?'?'+query.toString():''));
  return;
 }
 currentAccount = user;
 document.body.dataset.workspaceAccount = user.id;
 const {workspaceReady}=await import('./app.mjs');
 if(new URLSearchParams(location.search).has('job'))await workspaceReady;
 await import('../shared/reports/routes.mjs');
}

export async function bootWorkspace(authRequired) {
 if (!authRequired) return import('./app.mjs');
 window.addEventListener('storage', event => {
  if (event.key === sessionChange) location.reload();
 });
 mountSignin('<h1>正在检查登录</h1>');
 try {
  const {user} = await request(authPath + '/session');
  if (user) await startAccountWorkspace(user);
  else loginForm();
 } catch (error) {
  mountSignin(`<h1>登录服务暂不可用</h1><p role="alert">${esc(error.message)}</p><button id="retry-signin">重试</button>`);
  document.getElementById('retry-signin').onclick = () => bootWorkspace(true);
 }
}

export async function openUserAdministration({modal, toast}) {
 if (currentAccount?.role !== 'admin') return;
 const showList = async () => {
  const {users} = await request(adminPath);
  modal('用户管理', `<div class="account-list-toolbar">
    <input id="account-search" type="search" aria-label="搜索普通用户" placeholder="搜索用户名或姓名">
    <button id="account-add" class="primary">新增用户</button>
   </div><div class="table-wrap"><table class="account-table">
    <thead><tr><th>用户名</th><th>姓名</th><th>状态</th><th>操作</th></tr></thead>
    <tbody id="account-rows"></tbody></table></div>`, '', true);
  const search = document.getElementById('account-search');
  const rows = document.getElementById('account-rows');
  const render = () => {
   const term = search.value.trim().toLowerCase();
   const matching = users.filter(user => [user.username, user.displayName].some(value => value.toLowerCase().includes(term)));
   rows.innerHTML = matching.map(user => `<tr>
    <td>${esc(user.username)}</td><td>${esc(user.displayName)}</td>
    <td><span class="tag ${user.enabled ? '' : 'gray'}">${user.enabled ? '启用' : '停用'}</span></td>
    <td class="account-row-actions"><button class="small" data-edit-account="${esc(user.id)}">编辑</button>
    <button class="small" data-remove-account="${esc(user.id)}">删除</button></td>
   </tr>`).join('') || '<tr><td colspan="4">没有符合条件的普通用户</td></tr>';
  };
  render();
  search.oninput = render;
  document.getElementById('account-add').onclick = () => showEditor();
  rows.onclick = event => {
   const button = event.target.closest('[data-edit-account], [data-remove-account]');
   if (!button) return;
   const user = users.find(item => item.id === (button.dataset.editAccount || button.dataset.removeAccount));
   if (button.dataset.editAccount) showEditor(user);
   else showRemoval(user);
  };
 };

 const back = () => showList().catch(error => toast(error.message));

 function showEditor(user) {
  modal(user ? '编辑普通用户' : '新增普通用户', `<form id="account-editor" class="account-form">
   <label>用户名<input name="username" autocomplete="off" value="${esc(user?.username)}" required minlength="3" maxlength="32"></label>
   <label>姓名<input name="displayName" value="${esc(user?.displayName)}" maxlength="60"></label>
   <label>${user ? '重置密码' : '密码'}<input name="password" type="password" minlength="10" maxlength="256" autocomplete="new-password"
    ${user ? 'placeholder="留空保留当前密码"' : 'required'}></label>
   ${user ? `<label>状态<select name="enabled"><option value="true" ${user.enabled ? 'selected' : ''}>启用</option><option value="false" ${!user.enabled ? 'selected' : ''}>停用</option></select></label>` : ''}
   <p class="account-note">新密码至少 10 个字符。</p>
   <p class="account-error" role="alert"></p>
   <div class="account-form-actions"><button id="account-back" type="button">返回</button><button class="primary" type="submit">${user ? '保存' : '新增'}</button></div>
  </form>`);
  document.getElementById('account-back').onclick = back;
  wireForm(document.getElementById('account-editor'), async fields => {
   if (user) {
    await request(adminPath + '/' + user.id, 'PATCH', {...fields, enabled: fields.enabled === 'true'});
   } else await request(adminPath, 'POST', fields);
   toast(user ? '用户已更新' : '用户已新增');
   await showList();
  });
 }

 function showRemoval(user) {
  modal('删除普通用户', `<form class="account-form" id="account-removal">
   <p>删除「${esc(user.username)}」后，该账号将立即退出工作台。已保存的工程和成果会保留。</p>
   <p class="account-error" role="alert"></p>
   <div class="account-form-actions"><button id="account-back" type="button">取消</button><button class="danger-outline" type="submit">删除用户</button></div>
  </form>`);
  document.getElementById('account-back').onclick = back;
  wireForm(document.getElementById('account-removal'), async () => {
   await request(adminPath + '/' + user.id, 'DELETE');
   toast('用户已删除');
   await showList();
  });
 }

 await showList();
}

const usageSources = {
 'report-paragraph_revision':'报告段落修改', 'report-chapter_question':'报告章节问答',
 'report-review_consistency':'报告一致性核查', 'report-review_text':'报告文字审阅', 'report-review_page':'报告图页审阅',
 'report-generation':'路径报告生成', 'letter-generation':'函件起草', 'letter-simulation':'函件模拟',
 comparison:'路径方案比选', compliance:'路径合规分析', description:'路径描述章节',
 letters:'协议征询函', 'letters-simulation':'征询函模拟', 'model-test':'模型连接测试',
};
const usageStates = {pending:'待回传', completed:'已返回', failed:'响应失败'};
const numberFormat = new Intl.NumberFormat('zh-CN');
const tokenText = value => value === null ? '—' : numberFormat.format(BigInt(value));
const timeFormat = new Intl.DateTimeFormat('zh-CN', {dateStyle:'short', timeStyle:'short', timeZone:'Asia/Shanghai'});

export async function openTokenUsage({modal, toast}) {
 if (!currentAccount) return;
 let sequence = 0;
 const admin = currentAccount.role === 'admin';

 async function show(accountId) {
  const ticket = ++sequence;
  const {accounts, recent, selectedId} = await request('/api/v1/usage' + (accountId ? '?' + new URLSearchParams({accountId}) : ''));
  if (ticket !== sequence) return;
  const selected = accounts.find(account => account.id === selectedId);
  const accountRows = accounts.map(account => `<tr>
   <td><strong>${esc(account.username)}</strong> ${account.role === 'admin' ? '<span class="tag">管理员</span>' : ''}
     ${account.deleted ? '<span class="tag gray">已删除</span>' : !account.enabled ? '<span class="tag gray">停用</span>' : ''}</td>
   <td>${tokenText(account.calls)}</td><td>${tokenText(account.inputTokens)}</td>
   <td>${tokenText(account.outputTokens)}</td><td><strong>${tokenText(account.totalTokens)}</strong></td>
   <td>${tokenText(account.unreported)}</td>${admin ? `<td><button class="small" data-usage-id="${esc(account.id)}">查看明细</button></td>` : ''}
  </tr>`).join('');
  const detailRows = recent.map(call => `<tr>
   <td>${esc(timeFormat.format(new Date(call.startedAt)))}</td>
   <td>${esc(usageSources[call.source] || call.source)}</td>
   <td title="${esc(call.provider)}">${esc(call.model)}</td>
   <td>${tokenText(call.inputTokens)}</td><td>${tokenText(call.outputTokens)}</td>
   <td>${tokenText(call.totalTokens)}</td><td>${esc(usageStates[call.status] || call.status)}</td>
  </tr>`).join('') || '<tr><td colspan="7">暂无模型调用记录</td></tr>';
  const heading = selected?.username || currentAccount.username;
  modal('Token 使用量', `<section class="usage-section">
   ${admin && accountId ? '<button class="small" id="usage-all">返回全部用户</button>' : ''}
   <p class="account-note">从启用统计起累计，按模型服务返回的用量记录。未回传的调用单独计数。</p>
   <div class="table-wrap"><table class="account-table">
    <thead><tr><th>账号</th><th>调用次数</th><th>输入 Token</th><th>输出 Token</th><th>总 Token</th><th>未回传</th>${admin ? '<th>操作</th>' : ''}</tr></thead>
    <tbody>${accountRows || '<tr><td colspan="7">没有匹配的账号</td></tr>'}</tbody></table></div>
   </section><section class="usage-section">
    <h3>${esc(heading)} · 最近 30 次调用</h3>
    <div class="table-wrap"><table class="account-table">
    <thead><tr><th>时间</th><th>用途</th><th>模型</th><th>输入</th><th>输出</th><th>合计</th><th>状态</th></tr></thead>
    <tbody>${detailRows}</tbody></table></div>
   </section>`, '', true);
  const dialog = document.getElementById('dialog');
  const load = id => show(id).catch(error => toast(error.message));
  for (const button of dialog.querySelectorAll('[data-usage-id]')) button.onclick = () => load(button.dataset.usageId);
  const all = dialog.querySelector('#usage-all');
  if (all) all.onclick = () => load();
 }
 await show();
}
