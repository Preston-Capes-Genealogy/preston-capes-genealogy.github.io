// Name search over /people.search.json: [id, given, surname, other surnames, life, first year, last year, parents, has entry]
const box = document.getElementById('q'), out = document.getElementById('results'), browse = document.getElementById('browse');
const plain = s => s.normalize('NFKD').replace(/[\u0300-\u036f'’.]/g, '').toLowerCase();
const LIMIT = 60;
let people, surnames, loading;

function load() {
  return loading ??= fetch('/people.search.json').then(r => { if (!r.ok) throw r; return r.json(); }).then(d => {
    people = d.map(p => ({ p, g: plain(p[1]).split(/[\s-]+/), s: plain(p[2] + ' ' + p[3]).split(/[\s-]+/).filter(Boolean) }));
    surnames = [...new Set(people.flatMap(x => x.s))];
  }).catch(e => { loading = null; throw e; });
}
function distance(a, b) {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    let prev = row[0]; row[0] = i;
    for (let j = 1; j <= b.length; j++) [prev, row[j]] = [row[j], Math.min(row[j] + 1, row[j - 1] + 1, prev + (a[i - 1] !== b[j - 1]))];
  }
  return row[b.length];
}
function find(words, year) {
  const hits = [];
  for (const x of people) {
    let score = x.p[8] ? 2 : 0, ok = true;
    for (const w of words) {
      if (x.s.includes(w)) score += 6;
      else if (x.g.includes(w)) score += x.g[0] === w ? 5 : 3;
      else if (x.s.some(t => t.startsWith(w))) score += 2;
      else if (x.g.some(t => t.startsWith(w))) score += 1;
      else { ok = false; break; }
    }
    if (ok && year) ok = x.p[5] && year >= x.p[5] - 2 && year <= x.p[6] + 2;
    if (ok) hits.push([score, x.p]);
  }
  return hits.sort((a, b) => b[0] - a[0] || a[1][5] - b[1][5]).map(h => h[1]);
}
const el = (tag, text, attrs = {}) => { const n = Object.assign(document.createElement(tag), attrs); if (text) n.textContent = text; return n; };
let turn = 0;
async function run() {
  const mine = ++turn, q = box.value.trim(), all = plain(q).split(/[\s,]+/).filter(Boolean);
  history.replaceState(null, '', q ? '?q=' + encodeURIComponent(q) : location.pathname);
  browse.hidden = !!q; if (!q) return out.replaceChildren();
  if (!people) out.replaceChildren(el('p', 'Loading names…'));
  try { await load(); } catch { if (mine === turn) out.replaceChildren(el('p', 'The list of names could not be loaded. Check your connection and search again.')); return; }
  if (mine !== turn) return;
  const year = Number(all.find(w => /^\d{4}$/.test(w))), words = all.filter(w => !/^\d+$/.test(w));
  let hits = find(words, year), note = '';
  if (!hits.length && words.length) {              // try near spellings of the last word, normally the surname
    const last = words.at(-1), near = surnames.filter(s => distance(last, s) <= (last.length > 5 ? 2 : 1));
    hits = near.flatMap(s => find([...words.slice(0, -1), s], year)); hits = [...new Set(hits)];
    if (hits.length) note = 'No exact match. Showing similar spellings.';
  }
  const frag = [];
  if (!hits.length) {
    frag.push(el('p', year ? `Nobody found for “${q}”. Try again without the year.` : `Nobody found for “${q}”. Try just the surname, or its first few letters.`));
  } else {
    frag.push(el('p', note || `${hits.length.toLocaleString('en-GB')} ${hits.length === 1 ? 'person' : 'people'} found`));
    const ol = el('ol');
    for (const p of hits.slice(0, LIMIT)) {
      const a = el('a', '', { href: `/people/${p[0]}.html` });
      const who = el('div'); who.append(el('b', `${p[1]} ${p[2]}`.trim())); if (p[3]) who.append(el('span', ` also ${p[3]}`));
      a.append(who, el('span', p[4]), el('span', p[7] ? `child of ${p[7]}` : ''));
      const li = el('li'); li.append(a); ol.append(li);
    }
    frag.push(ol);
    if (hits.length > LIMIT) frag.push(el('p', `Showing the first ${LIMIT}. Add a first name or a year to narrow the search.`));
  }
  out.replaceChildren(...frag);
}
let timer;
box.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 120); });
box.addEventListener('focus', () => load().catch(() => {}), { once: true });
box.form.addEventListener('submit', e => { e.preventDefault(); run(); });
box.value = new URLSearchParams(location.search).get('q') || '';
if (box.value) run();
