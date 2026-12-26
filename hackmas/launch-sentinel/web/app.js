const $ = id => document.getElementById(id);
let source = 'demo';
const text = (id, value) => { $(id).textContent = value; };
function setMode(next) {
  source = next;
  for (const mode of ['demo', 'live']) {
    $(`${mode}-tab`).classList.toggle('active', mode === next);
    $(`${mode}-tab`).setAttribute('aria-pressed', mode === next);
  }
  text('source-note', next === 'demo'
    ? 'Demo uses a synthetic two-app fleet. No production data appears here.'
    : 'Live checks use the scoped Fly connector. App and machine names stay private.');
  load();
}
function clearFindings(message) {
  const empty = document.createElement('div');
  empty.className = 'empty';
  const p = document.createElement('p');
  p.textContent = message;
  empty.append(p);
  $('findings').replaceChildren(empty);
}
function render(data) {
  if (!data) { text('apps', '—'); text('machines', '—'); text('findings-count', '—'); text('status', 'READY'); text('checked-at', 'Awaiting first check'); clearFindings('Run a check to see a prioritized report.'); return; }
  text('apps', data.apps); text('machines', data.machines); text('findings-count', data.findings.length);
  text('status', data.status === 'no_inventory' ? 'NO APPS' : data.status === 'clear' ? 'ALL CLEAR' : 'ATTENTION');
  text('checked-at', `Checked ${new Date(data.at).toLocaleString()}`);
  if (!data.findings.length) { clearFindings(data.apps ? 'No flagged machines in this check.' : 'No apps found in this Fly organization.'); return; }
  $('findings').replaceChildren(...data.findings.map(item => {
    const row = document.createElement('article'); row.className = 'finding';
    const badge = document.createElement('span'); badge.className = `badge ${item.severity}`; badge.textContent = item.severity.toUpperCase();
    const body = document.createElement('div'); const heading = document.createElement('h4'); heading.textContent = item.title;
    const app = document.createElement('span'); app.className = 'app'; app.textContent = item.app; heading.append(app);
    const detail = document.createElement('p'); detail.textContent = item.detail;
    const next = document.createElement('p'); next.className = 'next'; next.textContent = `Next: ${item.next}`;
    body.append(heading, detail, next); row.append(badge, body); return row;
  }));
}
async function load() {
  try { const response = await fetch(`/api/${source}`); const data = await response.json(); render(data.latest); }
  catch { clearFindings('Check history is unavailable. Try again shortly.'); }
}
async function run() {
  $('run-current').disabled = true; $('run-demo').disabled = true;
  text('run-state', `Checking ${source === 'demo' ? 'the demo fleet' : 'Fly inventory'}…`);
  try {
    const response = await fetch(`/api/${source}/check`, {method:'POST'});
    const data = await response.json();
    if (!response.ok) throw Error(data.error || 'Check failed');
    render(data); text('run-state', `Check #${data.check_id} saved. Inventory was not changed.`);
  } catch (error) { text('run-state', `Check failed: ${error.message}`); }
  finally { $('run-current').disabled = false; $('run-demo').disabled = false; }
}
$('demo-tab').addEventListener('click', () => setMode('demo'));
$('live-tab').addEventListener('click', () => setMode('live'));
$('run-demo').addEventListener('click', () => { setMode('demo'); run(); document.getElementById('console-title').scrollIntoView({behavior:'smooth', block:'start'}); });
$('run-current').addEventListener('click', run);
load();
