"""Charts and checked records for the Village records page. Charts are plain SVG drawn at build time."""
import collections as C, html, re
e = lambda s: html.escape(str(s), quote=True)
Y = lambda s: [int(x) for x in re.findall(r'\d{4}', s or '')]
MAG, ORA, INK, SOFT, GRID = '#a80f55', '#c8742c', '#17261f', '#4b5b52', '#dfe7de'
EXACT = re.compile(r'\d{4}(/\d+)?-\d{4}(/\d+)?')
MON = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()

# ---------- data
def residents(E):
    """People whom Phil's residence tables place in the parish, year by year."""
    n = C.Counter()
    for p in E:
        ys = set()
        for s in p['sections']:
            if s['name'] != 'Residence': continue
            for r in s['rows']:
                if len(r) < 3 or not re.search(r'(Preston Capes|Little Preston)$', r[-1]): continue
                a, b = Y(r[0]), Y(r[1])
                if not (a or b): continue
                x, y = (a or b)[0], 2010 if 'Present' in r[1] else (b or a)[-1]
                if 0 <= y - x <= 100: ys |= set(range(x, y + 1))       # reversed or impossible spans are typing slips
        n.update(ys)
    return n
def local(p, tag):
    ev = p['events'].get(tag)
    if not ev: return False
    if ev['place']: return ev['place'].endswith(('Preston Capes', 'Little Preston'))
    born = (p['events'].get('BIRT') or {}).get('place')
    return tag == 'BAPM' and 'church there' not in p['biography'] and (not born or 'Preston' in born)
def decades(E, tag): return C.Counter(Y(p['events'][tag]['date'])[-1] // 10 * 10 for p in E if local(p, tag))
def months(F):
    n = C.Counter()
    for f in F:
        m = next((x for m in f['marriages'] if (x := re.match(r'\d+ (\w{3})\w* (\d{4})', m['date'] or ''))), None)
        if m and int(m[2]) < 1900 and m[1] in MON: n[m[1]] += 1
    return n
BINS = [(0, 5, 'under 5'), (5, 20, '5–19'), (20, 40, '20–39'), (40, 60, '40–59'), (60, 80, '60–79'), (80, 130, '80 and over')]
def ages(E, a, b):
    v = [Y(p['dates'])[-1] - Y(p['dates'])[0] for p in E if EXACT.fullmatch(p['dates']) and a <= Y(p['dates'])[0] < b]
    return len(v), [sum(lo <= x < hi for x in v) for lo, hi, _ in BINS]

# ---------- drawing
class Plot:
    def __init__(s, w, h, x0, x1, ymax, step, left=44, right=14, top=26, bottom=30):
        s.w, s.h, s.l, s.r, s.t, s.b = w, h, left, right, top, bottom; s.x0, s.x1, s.ymax = x0, x1, ymax; s.o = []
        for v in range(0, ymax + 1, step):
            s.o.append(f'<line x1="{left}" x2="{w-right}" y1="{s.y(v):.1f}" y2="{s.y(v):.1f}" stroke="{SOFT if v == 0 else GRID}"/>'); s.text(left - 8, s.y(v) + 5, v, 'end', SOFT)
    def x(s, v): return s.l + (v - s.x0) / (s.x1 - s.x0) * (s.w - s.l - s.r)
    def y(s, v): return s.h - s.b - v / s.ymax * (s.h - s.t - s.b)
    def text(s, x, y, t, anchor='start', fill=INK, bold=False): s.o.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" fill="{fill}"{" font-weight=600" if bold else ""}>{e(t)}</text>')
    def line(s, pts, c): s.o.append(f'<polyline fill="none" stroke="{c}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="{" ".join(f"{s.x(a):.1f},{s.y(b):.1f}" for a, b in pts)}"/>')
    def dot(s, a, b, c): s.o.append(f'<circle cx="{s.x(a):.1f}" cy="{s.y(b):.1f}" r="5" fill="{c}" stroke="#fff" stroke-width="2"/>')
    def hit(s, x, w, tip): s.o.append(f'<rect class="hit" x="{x:.1f}" y="{s.t}" width="{w:.1f}" height="{s.h-s.t-s.b}" fill="transparent" data-tip="{e(tip)}"/>')
    def svg(s, label, cls): return f'<svg class="{cls}" viewBox="0 0 {s.w} {s.h}" role="img" aria-label="{e(label)}">{"".join(s.o)}</svg>'

def bar(x, y, w, h, c):
    r = min(4, w / 2, h)
    return f'<path fill="{c}" d="M{x:.1f} {y+h:.1f}v{-(h-r):.1f}q0 {-r} {r} {-r}h{w-2*r:.1f}q{r} 0 {r} {r}v{h-r:.1f}z"/>'
def both(draw): return draw(900, 'wide') + draw(360, 'narrow')
def figure(title, chart, note, head, rows, legend=''):
    t = '<table><thead><tr>' + ''.join(f'<th>{e(h)}</th>' for h in head) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{e(c)}</td>' for c in r) + '</tr>' for r in rows) + '</tbody></table>'
    return f'<figure class="chart"><h3>{e(title)}</h3>{legend}{chart}<figcaption>{note}</figcaption><details><summary>Show the numbers</summary>{t}</details></figure>'
def key(*items): return '<p class="key">' + ''.join(f'<span><i style="background:{c}"></i>{e(t)}</span>' for c, t in items) + '</p>'

def population(E):
    n = residents(E); ys = range(1615, 2011)
    marks = [(1871, 320, '320 in a gazetteer, 1870–72', '320, gazetteer'), (2011, 216, '216 in the 2011 census', '216, census')]
    events = [(1665, 'Plague deaths, 1665', 'plague'), (1826, 'Swan Inn leased, c. 1826', 'swan'), (1853, 'Church restored, 1853', 'church'), (1856, 'Emma Colvin sails to New Zealand, 1856', 'voyage'), (1871, 'Gazetteer, 1870–72', 'gazetteer')]
    def draw(w, cls):
        g = Plot(w, 440, 1615, 2011, 450, 100, right=16, top=126); narrow = w < 500
        g.o.append(f'<path fill="{MAG}" fill-opacity=".1" d="M{g.x(1615):.1f} {g.y(0):.1f}' + ''.join(f'L{g.x(y):.1f} {g.y(n[y]):.1f}' for y in ys) + f'V{g.y(0):.1f}z"/>'); g.line([(y, n[y]) for y in ys], MAG)
        for y in (1650, 1750, 1850, 1950) if narrow else range(1650, 2001, 50): g.text(g.x(y), g.h - 8, y, 'middle', SOFT)
        event_labels = []
        for i, (year, label, anchor) in enumerate(events):
            x = g.x(year)
            label_y = 18 + i * 21
            label_x = 48 if narrow else (max(48, x - 8) if i < 2 else min(w - (310 if i == 3 else 180), x + 8))
            g.o.append(f'<path d="M{x:.1f} {g.y(n[year]):.1f}V{label_y+5:.1f}H{label_x-4:.1f}" fill="none" stroke="{SOFT}" stroke-dasharray="4 4"/>')
            event_labels.append(f'<a href="/history/#{anchor}" tabindex="-1" aria-hidden="true"><text x="{label_x:.1f}" y="{label_y:.1f}" class="event-label">{e(label)}</text></a>')
        g.o.extend(event_labels)
        for y, v, long, short in marks:
            g.dot(y, v, ORA); g.text(g.x(y) + (10 if y < 1900 else 4), g.y(v) - (12 if y > 1900 else -1 if narrow else 4), short if narrow else long, 'start' if y < 1900 else 'end')
        step = 5
        for y in range(1615, 2011, step): g.hit(g.x(y - step/2), g.x(y + step/2) - g.x(y - step/2), f'{y}: {n[y]} people on record')
        return g.svg(f'Line chart of people on record in the parish each year, from {n[1615]} in 1615 to {max(n[y] for y in ys)} at the peak and {n[2010]} in 2010. Historical events: ' + '; '.join(label for _, label, _ in events) + '.', cls)
    top = max(ys, key=lambda y: n[y])
    accessible = '<ul class="event-access">' + ''.join(f'<li><a href="/history/#{anchor}">{e(label)}</a></li>' for _, label, anchor in events) + '</ul>'
    return figure('People on record in the parish, year by year', both(draw) + accessible, f'Everyone Phil’s residence notes place in Preston Capes or Little Preston that year. The peak is {n[top]} in {top}. It counts only people who left a record, so the true population was often higher, above all before about 1800. Some sharp peaks, including 1841, fall in census years, when more people were written down. The two orange points are independent figures, from John Marius Wilson’s <cite>Imperial Gazetteer</cite> and the 2011 census. The gazetteer was published in 1870–72; the year of its population count is not stated. Choose an event label to read its history. Dates for the Swan and gazetteer are approximate; the events do not necessarily explain changes in the line. Medieval events precede the chart’s range.',
                  ('Year', 'People on record'), [(y, n[y]) for y in range(1620, 2011, 10)], key((MAG, 'Phil’s records'), (ORA, 'Independent figures')))

def vital(E):
    ba, bu = decades(E, 'BAPM'), decades(E, 'BURI'); ds = list(range(1620, 1990, 10))
    def draw(w, cls):
        g = Plot(w, 300, 1620, 1980, 150, 50, right=16)
        for y in (1650, 1750, 1850, 1950) if w < 500 else range(1650, 1951, 50): g.text(g.x(y), g.h - 8, y, 'middle', SOFT)
        g.line([(d, bu[d]) for d in ds], ORA); g.line([(d, ba[d]) for d in ds], MAG)
        for d in ds: g.hit(g.x(d - 5), g.x(d + 5) - g.x(d - 5), f'{d}s: {ba[d]} baptisms, {bu[d]} burials')
        return g.svg('Line chart of baptisms and burials at Preston Capes in each decade', cls)
    return figure('Baptisms and burials in each decade', both(draw), 'Those with a date and place in Phil’s biographies; the earliest are from 1614. Baptisms drop by about half after the 1850s, when the village was also shrinking.', ('Decade', 'Baptisms', 'Burials'), [(f'{d}s', ba[d], bu[d]) for d in ds], key((MAG, 'Baptisms'), (ORA, 'Burials')))

def weddings(F):
    n = months(F); tot = sum(n.values())
    def draw(w, cls):
        g = Plot(w, 260, 0, 12, 150, 50, right=8); slot = g.x(1) - g.x(0); bw = min(24, slot - 6)
        for i, m in enumerate(MON):
            c = g.x(i) + slot / 2; g.o.append(bar(c - bw/2, g.y(n[m]), bw, g.y(0) - g.y(n[m]), MAG)); g.text(c, g.h - 8, m if w > 500 else m[0], 'middle', SOFT)
            if m == 'Oct': g.text(c, g.y(n[m]) - 8, n[m], 'middle', INK, True)
            g.hit(g.x(i), slot, f'{m}: {n[m]} weddings')
        return g.svg(f'Column chart of weddings by month; October is highest with {n["Oct"]}', cls)
    return figure('Weddings by month, before 1900', both(draw), f'{tot} weddings with a full date. October has {n["Oct"]/tot:.0%} of them. A likely reason is farm hiring: servants were often engaged for a year ending at Michaelmas, 29 September, so October found them paid and free to marry.', ('Month', 'Weddings'), [(m, n[m]) for m in MON])

def lifetimes(E):
    G = [(1600, 1700), (1700, 1800), (1800, 1900)]; D = [ages(E, a, b) for a, b in G]
    out = ''
    for (a, b), (n, v) in zip(G, D):
        o = ''
        for i, (x, (_, _, lab)) in enumerate(zip(v, BINS)):
            pc = x / n * 100; y = 6 + i * 30
            o += f'<text x="92" y="{y+15}" text-anchor="end" fill="{SOFT}">{lab}</text><path fill="{MAG}" d="M100 {y}h{max(pc*3-4, 0):.1f}q4 0 4 4v12q0 4 -4 4h{-max(pc*3-4, 0):.1f}z"/><text x="{100+max(pc*3, 4)+7:.1f}" y="{y+15}" fill="{INK}">{pc:.0f}%</text><rect class="hit" x="0" y="{y-5}" width="290" height="30" fill="transparent" data-tip="Born {a}–{b-1}, died {lab}: {x} of {n} people"/>'
        out += f'<div><h4>Born {a} to {b-1}</h4><svg viewBox="0 0 290 186" role="img" aria-label="Age at death of {n} people born {a} to {b-1}">{o}</svg></div>'
    return figure('Age at death', f'<div class="multi">{out}</div>', 'Only people whose birth and death years are both known. Someone who stayed in the village is more likely to have both, and so is a child who died young, so read this as a comparison between centuries rather than true life expectancy.',
                  ('Age', *(f'Born {a}–{b-1}' for a, b in G)), [(lab, *(v[i] for _, v in D)) for i, (_, _, lab) in enumerate(BINS)])

def names(E):
    P4 = [(1600, 1700), (1700, 1800), (1800, 1900), (1900, 2000)]; rows = ''
    for a, b in P4:
        cs = []
        for s in 'MF':
            c = C.Counter(p['given'].split()[0] for p in E if p['sex'] == s and p['given'] and Y(p['dates']) and a <= Y(p['dates'])[0] < b)
            cs.append(', '.join(f'{k} {v/sum(c.values()):.0%}' for k, v in c.most_common(3)))
        rows += f'<tr><td>{a}s</td><td>{cs[0]}</td><td>{cs[1]}</td></tr>'
    return f'<section><h2>Favourite names</h2><p>The three commonest first names among people born in each century, with their share.</p><table><thead><tr><th>Born</th><th>Men and boys</th><th>Women and girls</th></tr></thead><tbody>{rows}</tbody></table></section>'

# ---------- records: each is checked against the data on every build
def records(P, F, link):
    E = [p for p in P.values() if p['hasEntry']]; warn = []
    def check(ok, what): (None if ok else warn.append(what))
    L = lambda i: link(P[i]).split(' <span')[0]
    stated = sorted(((int(a), p['id']) for p in E for a in re.findall(r'at the age of (\d+)', p['biography'])), reverse=True)
    check(stated[0] == (100, 'W0393'), f'oldest is now {stated[0]}'); check((98, 'G0342') in stated, 'Mary Gregory no longer 98')
    kids = C.Counter()
    for f in F:
        for i in (f['husband'], f['wife']):
            if i: kids[i] += len(f['children'])
    check(kids.most_common(1)[0] == ('S0131', 18), f'most children is now {kids.most_common(2)}')
    big = max(F, key=lambda f: len(f['children']) if f['husband'] and f['wife'] else 0); check(big['husband'] == 'C0119' and len(big['children']) == 16, f'largest couple is now {big["id"]}')
    def length(f):
        h, w = P.get(f['husband']), P.get(f['wife']); y = [v for m in f['marriages'] for v in Y(m['date'])]
        return min(Y(h['dates'])[-1], Y(w['dates'])[-1]) - min(y) if h and w and y and EXACT.fullmatch(h['dates']) and EXACT.fullmatch(w['dates']) else 0
    lm = max(F, key=length); check(lm['husband'] == 'H0280', f'longest marriage is now {lm["id"]}')
    fam = {f['id']: f for f in F}; chain = ['C0231']; line = 'F0209 S0747 S0775 C0097 C0106 C0089 C0088 C0087 C0086 C0085'.split()
    for i in line:
        f = fam.get(P[chain[-1]]['childOf']); check(f and i in (f['husband'], f['wife']), f'line broken at {i}'); chain.append(i)
    lab = sum(bool(re.search('(farm|agricultural) labourer', p['biography'])) for p in E)
    plague = [p for p in E if 'plague' in p['biography'] and p['dates'].endswith('1665')]; check(len(plague) == 8, f'{len(plague)} plague deaths')
    ship = sum('Emma Colvin' in p['biography'] for p in E); check(ship >= 40, f'only {ship} on the Emma Colvin')
    old = P['E0052']; check('26 Jan 1840' in old['biography'], 'Elizabeth Edinborough remarriage')
    item = lambda h, t: f'<li><h3>{h}</h3><p>{t}</p></li>'
    html_ = '<section><h2>Stories from the records</h2><ul class="records">' + ''.join((
        item('Robbed on the Maidford road', f'In April 1850 {L("F0102")}, aged 70, was attacked by a gang and lost 42 sovereigns and his watch. He lived to 96, and his only recorded home is Tunningham Farm.'),
        item('Ordered out after two weeks, married for 63 years', f'{L("H0280")} and {L("H0212")} married on 19 December 1798. A removal order dated 2 January 1799 sent them to Byfield, where Rachel died in 1862.'),
        item('A bride at 70', f'{L("E0052")} was widowed in 1839 and married {L("W0614")} the following January.'))) + '</ul></section>'
    html_ += '<section><h2>Village records</h2><ul class="records">' + ''.join((
        item('Longest life', f'{L("W0393")} died in 2002, aged 100. {L("G0342")}, who kept the Swan Inn after her husband’s death, lived to 98.'),
        item('Most children', f'{L("S0131")} had 18, with two wives. For a single couple the record is 16: {L("C0119")} and {L(big["wife"])}, in New Zealand.'),
        item('Longest family line', f'{len(chain)} generations, from {L("C0085")}, buried in 1627, to {L("C0231")}, born in 1861.'),
        item('Commonest work', f'{lab} biographies mention work as a farm or agricultural labourer.'))) + '</ul></section>'
    return html_, warn

SCRIPT = '''<div id="tip" hidden></div><script>
const tip=document.getElementById('tip');
document.querySelectorAll('.chart').forEach(f=>{const show=e=>{const h=e.target.closest('.hit');if(!h){tip.hidden=true;return}
tip.textContent=h.dataset.tip;tip.hidden=false;const x=Math.min(Math.max(e.clientX-tip.offsetWidth/2,8),document.documentElement.clientWidth-tip.offsetWidth-8);tip.style.left=x+'px';tip.style.top=e.clientY-tip.offsetHeight-14+'px'};
f.addEventListener('pointermove',show);f.addEventListener('pointerdown',show);f.addEventListener('pointerleave',()=>tip.hidden=true)});
addEventListener('scroll',()=>tip.hidden=true,{passive:true});
</script>'''
def village(P, F, link, history):
    E = [p for p in P.values() if p['hasEntry']]; rec, warn = records(P, F, link)
    a, b = rec.split('<section><h2>Village records</h2>')
    return ('<h1>Village history</h1><p class="sub">People, places and the records of Preston Capes and Little Preston.</p>'
            + '<nav class="contents" aria-label="On this page"><a href="#population">Population</a><a href="#history-stories">History and stories</a><a href="#vital-records">Births, marriages and deaths</a><a href="#record-holders">Record holders and names</a><a href="#churchyard">Churchyard</a></nav>'
            + '<section id="population">' + population(E) + '</section>' + history + a + '<section id="vital-records"><h2>Births, marriages and deaths</h2>' + vital(E) + weddings(F) + lifetimes(E) + '</section>'
            + '<section id="record-holders"><h2>Record holders</h2>' + b + names(E) + SCRIPT), warn
