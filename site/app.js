const events = JSON.parse(document.getElementById('catalog-data').textContent);
const controls = Object.fromEntries(['search', 'region', 'country', 'apply-from', 'mode', 'tech', 'eligibility', 'sort'].map(id => [id, document.getElementById(id)]));
const cards = new Map([...document.querySelectorAll('.event')].map(card => [card.dataset.id, card]));
const grid = document.getElementById('events');
let quick = '';
const byDeadline = (a, b) => deadlineInstant(a.deadline) - deadlineInstant(b.deadline);
for (const [field, values] of [['region', events.map(e => e.region)], ['country', events.map(e => e.country).filter(Boolean)], ['tech', events.flatMap(e => e.technologies)]]) {
  [...new Set(values)].sort((a, b) => a.localeCompare(b)).forEach(value => controls[field].add(new Option(value, value)));
}
// ISO 3166 region codes (plus Kosovo); store catalog geography in English names.
const regionNames = new Intl.DisplayNames(['en'], {type: 'region'});
const isoCountries = 'AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS XK YE YT ZA ZM ZW'.split(' ').map(code => regionNames.of(code));
function countryKey(country) {
  return country.trim().toLowerCase();
}
function geographyMatches(geography, country) {
  if (!country) return true;
  if (!geography || geography.scope === 'unknown') return false;
  const key = countryKey(country);
  if (geography.excluded_countries.some(name => countryKey(name) === key)) return false;
  if (geography.allowed_countries.length) return geography.allowed_countries.some(name => countryKey(name) === key);
  return geography.scope === 'global';
}
const applyCountries = new Map(isoCountries.map(name => [countryKey(name), name]));
for (const event of events) {
  for (const name of [...event.geographic_eligibility.allowed_countries, ...event.geographic_eligibility.excluded_countries, event.country].filter(Boolean)) {
    applyCountries.set(countryKey(name), name);
  }
}
[...applyCountries.values()].sort((a, b) => a.localeCompare(b)).forEach(name => controls['apply-from'].add(new Option(name, name)));
function deadlineInstant(value) { return new Date(value.length === 10 ? value + 'T23:59:59.999Z' : value); }
function daysUntil(value) { return Math.ceil((deadlineInstant(value) - new Date()) / 86400000); }
function render() {
  const current = events.filter(event => deadlineInstant(event.deadline) >= new Date()).sort(byDeadline);
  const heroCount = document.querySelector('.hero .primary');
  heroCount.firstChild.textContent = `Browse ${current.length} current ${current.length === 1 ? 'event' : 'events'} `;
  const next = document.querySelector('.hero-feature');
  if (next) {
    next.hidden = current.length === 0;
    next.style.display = current.length ? '' : 'none';
    if (current.length) {
      const event = current[0];
      next.querySelector('.feature-date').textContent = event.deadline_label;
      next.querySelector('h2 a').textContent = event.name;
      next.querySelector('h2 a').href = `events/${event.id}.html`;
      next.querySelector('.feature-meta').textContent = `${event.region} / ${event.mode === 'offline' ? 'In person' : event.mode[0].toUpperCase() + event.mode.slice(1)}`;
      next.querySelector('.feature-link').href = `events/${event.id}.html`;
    }
  }
  const query = controls.search.value.trim().toLocaleLowerCase();
  const selected = events.filter(event => {
    const haystack = [event.name, event.organizer, event.description, event.country, event.city, event.eligibility, ...event.technologies, ...event.tracks].filter(Boolean).join(' ').toLocaleLowerCase();
    if (query && !haystack.includes(query)) return false;
    if (controls.region.value && event.region !== controls.region.value) return false;
    if (controls.country.value && event.country !== controls.country.value) return false;
    if (!geographyMatches(event.geographic_eligibility, controls['apply-from'].value)) return false;
    if (controls.mode.value && event.mode !== controls.mode.value) return false;
    if (controls.tech.value && !event.technologies.includes(controls.tech.value)) return false;
    if (controls.eligibility.value === 'students' && !/student/i.test(event.eligibility || '')) return false;
    if (controls.eligibility.value === 'adults' && !event.adult_minimum) return false;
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
