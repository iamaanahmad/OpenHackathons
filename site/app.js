const events = JSON.parse(document.getElementById('catalog-data').textContent);
const controls = Object.fromEntries(['search', 'region', 'country', 'mode', 'tech', 'eligibility', 'sort'].map(id => [id, document.getElementById(id)]));
const cards = new Map([...document.querySelectorAll('.event')].map(card => [card.dataset.id, card]));
const grid = document.getElementById('events');
let quick = '';
const byDeadline = (a, b) => deadlineInstant(a.deadline) - deadlineInstant(b.deadline);
for (const [field, values] of [['region', events.map(e => e.region)], ['country', events.map(e => e.country).filter(Boolean)], ['tech', events.flatMap(e => e.technologies)]]) {
  [...new Set(values)].sort((a, b) => a.localeCompare(b)).forEach(value => controls[field].add(new Option(value, value)));
}
function deadlineInstant(value) { return new Date(value.length === 10 ? value + 'T23:59:59.999Z' : value); }
function daysUntil(value) { return Math.ceil((deadlineInstant(value) - new Date()) / 86400000); }
function render() {
  const current = events.filter(event => deadlineInstant(event.deadline) >= new Date()).sort(byDeadline);
  const heroCount = document.querySelector('.hero .primary');
  heroCount.firstChild.textContent = `Explore ${current.length} current events `;
  const next = document.querySelector('.hero-feature');
  if (next) {
    next.hidden = current.length === 0;
    next.style.display = current.length ? '' : 'none';
    if (current.length) {
      const event = current[0];
      next.querySelector('.feature-date').textContent = event.deadline_label;
      next.querySelector('h2 a').textContent = event.name;
      next.querySelector('h2 a').href = `events/${event.id}.html`;
      next.querySelector('.feature-meta').textContent = `${event.region} / ${event.mode[0].toUpperCase()}${event.mode.slice(1)}`;
      next.querySelector('.feature-link').href = `events/${event.id}.html`;
    }
  }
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
    if (deadlineInstant(event.deadline) < new Date()) return false;
    if (quick === 'soon' && daysUntil(event.deadline) > 7) return false;
    if (quick === 'prize' && !(event.prize?.currency === 'USD' && event.prize.amount >= 25000)) return false;
    if (quick === 'travel' && event.travel_sponsorship !== true) return false;
    if (quick === 'new' && (Date.now() - new Date(event.added_at + 'T00:00:00Z')) / 86400000 > 7) return false;
    return true;
  });
  selected.sort((a, b) => {
    if (controls.sort.value === 'prize') return (b.prize?.currency === 'USD' ? b.prize.amount : 0) - (a.prize?.currency === 'USD' ? a.prize.amount : 0) || byDeadline(a, b);
    if (controls.sort.value === 'new') return b.added_at.localeCompare(a.added_at) || byDeadline(a, b);
    return byDeadline(a, b);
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
