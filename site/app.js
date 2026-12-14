const events = JSON.parse(document.getElementById('catalog-data').textContent);
const controls = Object.fromEntries(['search', 'region', 'country', 'mode', 'tech', 'eligibility', 'sort'].map(id => [id, document.getElementById(id)]));
const cards = new Map([...document.querySelectorAll('.event')].map(card => [card.dataset.id, card]));
const grid = document.getElementById('events');
let quick = '';
for (const [field, values] of [['region', events.map(e => e.region)], ['country', events.map(e => e.country).filter(Boolean)], ['tech', events.flatMap(e => e.technologies)]]) {
  [...new Set(values)].sort((a, b) => a.localeCompare(b)).forEach(value => controls[field].add(new Option(value, value)));
}
function datePart(value) { return value.slice(0, 10); }
function daysUntil(value) { return Math.ceil((new Date(datePart(value) + 'T23:59:59Z') - new Date()) / 86400000); }
function render() {
  const query = controls.search.value.trim().toLocaleLowerCase();
  const selected = events.filter(event => {
    const haystack = [event.name, event.organizer, event.description, event.country, event.city, event.eligibility, ...event.technologies, ...event.tracks].filter(Boolean).join(' ').toLocaleLowerCase();
    if (query && !haystack.includes(query)) return false;
    if (controls.region.value && event.region !== controls.region.value) return false;
    if (controls.country.value && event.country !== controls.country.value) return false;
    if (controls.mode.value && event.mode !== controls.mode.value) return false;
    if (controls.tech.value && !event.technologies.includes(controls.tech.value)) return false;
    if (controls.eligibility.value === 'students' && !/student/i.test(event.eligibility || '')) return false;
    if (controls.eligibility.value === 'adults' && !/age of majority/i.test(event.eligibility || '')) return false;
    if (quick === 'soon' && daysUntil(event.deadline) > 7) return false;
    if (quick === 'prize' && !(event.prize?.currency === 'USD' && event.prize.amount >= 25000)) return false;
    if (quick === 'travel' && event.travel_sponsorship !== true) return false;
    if (quick === 'new' && (Date.now() - new Date(event.last_verified + 'T00:00:00Z')) / 86400000 > 7) return false;
    return true;
  });
  selected.sort((a, b) => {
    if (controls.sort.value === 'prize') return (b.prize?.currency === 'USD' ? b.prize.amount : 0) - (a.prize?.currency === 'USD' ? a.prize.amount : 0) || a.deadline.localeCompare(b.deadline);
    if (controls.sort.value === 'new') return b.last_verified.localeCompare(a.last_verified) || a.deadline.localeCompare(b.deadline);
    return a.deadline.localeCompare(b.deadline);
  });
  for (const card of cards.values()) card.hidden = true;
  selected.forEach(event => { const card = cards.get(event.id); card.hidden = false; grid.appendChild(card); });
  document.getElementById('result-count').textContent = selected.length;
  document.getElementById('empty').hidden = selected.length !== 0;
}
Object.values(controls).forEach(control => control.addEventListener(control.tagName === 'INPUT' ? 'input' : 'change', render));
document.querySelectorAll('[data-quick]').forEach(button => button.addEventListener('click', () => {
  quick = quick === button.dataset.quick ? '' : button.dataset.quick;
  document.querySelectorAll('[data-quick]').forEach(item => item.setAttribute('aria-pressed', String(item.dataset.quick === quick)));
  render();
}));
document.getElementById('reset').addEventListener('click', () => {
  Object.values(controls).forEach(control => control.value = '');
  controls.sort.value = 'deadline'; quick = '';
  document.querySelectorAll('[data-quick]').forEach(item => item.setAttribute('aria-pressed', 'false'));
  render();
});
render();
