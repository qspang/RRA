const destination = new URL('http://127.0.0.1:5174/#letters');
const reportPages = new Set(['#overview', '#comparison', '#compliance', '#description']);
let previousReport = reportPages.has(location.hash) ? location.hash : '#description';

function updateEntry() {
  if (reportPages.has(location.hash)) previousReport = location.hash;
  if (location.hash !== '#letters') return;

  const returnUrl = new URL('/workbench/' + previousReport, location.origin);
  destination.searchParams.set('return', returnUrl.href);
  location.replace(destination.href);
}

function addEntry() {
  const nav = document.querySelector('#app .sidebar nav');
  if (!nav || nav.querySelector('[data-page="letters"], [href="#letters"]')) return;

  const link = document.createElement('a');
  link.className = 'navitem';
  link.href = '#letters';
  link.textContent = '协议征询函';
  nav.append(link);
}

if (['127.0.0.1', 'localhost'].includes(location.hostname)) {
  updateEntry();
  window.addEventListener('hashchange', updateEntry);
  const app = document.querySelector('#app');
  if (app) {
    addEntry();
    new MutationObserver(addEntry).observe(app, {childList: true, subtree: true});
  }
}
