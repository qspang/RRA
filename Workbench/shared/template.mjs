// Views supply escaped text or known HTML for each named slot. Never evaluate template code.
export async function loadTemplate(url) {
  let html;
  if (url.protocol === 'file:' && typeof process !== 'undefined' && process.versions?.node) {
    const {readFile} = await import('node:fs/promises');
    html = await readFile(url, 'utf8');
  } else {
    const response = await fetch(url);
    if (!response.ok) throw new Error('页面模板加载失败：' + url.pathname);
    html = await response.text();
  }
  return slots => html.replace(/\{\{(\w+)\}\}/g, (_, key) => {
    if (!Object.hasOwn(slots, key)) throw new Error(url.pathname + ' 缺少模板字段 ' + key);
    return slots[key] ?? '';
  });
}
