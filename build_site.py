#!/usr/bin/env python3
"""Build the website into _site/ from family-tree/output/people.json. Standard library only."""
import collections as C, html, json, re, shutil, unicodedata
from pathlib import Path
import graves, maps, stats, explore

ROOT = Path(__file__).resolve().parent
OUT = ROOT / '_site'
DATA = json.loads((ROOT/'family-tree/output/people.json').read_text(encoding='utf8'))
P = {p['id']: p for p in DATA['people']}
F = {f['id']: f for f in DATA['families']}
PDF_PAGE = json.loads((ROOT/'family-tree/output/pdf-pages.json').read_text(encoding='utf8'))
e = lambda s: html.escape(str(s or ''), quote=True)
years = lambda s: [int(y) for y in re.findall(r'\d{4}', s or '')]

def slug(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s.replace("'", '')).strip('-') or 'unknown'

def name(p, caps=True):
    s = p['surname']
    return f"{p['given']} {s}".strip() or 'Name not recorded'
def url(p): return f"/people/{p['id']}.html"

def life(p):
    """Phil's compact dates in plain words."""
    d = p['dates'].strip()
    if not d: return ''
    if re.match(r'(born|bap|bur|died)', d): return d.replace('bap.', 'baptised').replace('bur.', 'buried').replace('~', 'about ')
    a, _, b = re.sub(r'\s*[-–]\s*', '-', d.lstrip('x')).partition('-')
    def one(x, start):
        y = re.sub(r'[<>~]', '', x)
        if x.startswith('<'): return f'before {y}'
        if x.endswith('>'): return f'after {y}'
        return f'about {y}' if '~' in x else y
    if not b: return one(a, True)
    if b == 'Present': return f'born {one(a, True)}'
    if b.endswith('>') and b.strip('<>') == a.strip('<>~'): return f'recorded in {b[:-1]}' if a.startswith('<') else f'born {one(a, True)}, no later record'
    return f'{one(a, True)} – {one(b, False)}'

def link(p, cls=''):
    l = life(p)
    return f'<a href="{url(p)}"{f" class={cls}" if cls else ""}>{e(name(p))}</a>' + (f' <span class="life">{e(l)}</span>' if l else '')
def parents(p):
    f = F.get(p['childOf'] or '')
    return (P.get(f['husband']), P.get(f['wife'])) if f else (None, None)
def firstyear(p): return (years(p['dates']) or [9999])[0]

NAV = [('/', 'Search'), ('/surnames/', 'Surnames'), ('/houses/', 'Houses and farms'), ('/originals/', 'Original records'), ('/history/', 'Village history'), ('/guide/', 'Research guide'), ('/download/', 'Download'), ('/about/', 'About')]
def page(path, title, body, desc='', cls='', script=False, index=True):
    here = '/' + re.sub(r'index\.html$', '', path)
    navlink = lambda u, t: f'<a href="{u}"{" aria-current=page" if u == here else ""}>{t}</a>'
    nav = ''.join(navlink(u, t) for u, t in NAV[:4])
    more = ''.join(navlink(u, t) for u, t in NAV[4:])
    f = OUT / path; f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f'''<!DOCTYPE html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}{'' if path == 'index.html' else ' | Preston Capes Genealogy'}</title>
<meta name="description" content="{e(desc[:200])}">{'' if index else '<meta name="robots" content="noindex">'}
<link rel="preload" href="/fonts/cabin-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="stylesheet" href="/site.css">{'<script src="/search.js" defer></script>' if script else ''}</head>
<body class="{cls}"><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="brand" href="/">Preston Capes Genealogy</a><nav aria-label="Main">{nav}<details class="menu"><summary><span aria-hidden="true">☰</span> Menu</summary><div class="menu-links">{more}</div></details></nav></div></header>
<main id="main" class="wrap">{body}</main>
<footer><div class="wrap"><p>Research by Phil Harris. Published by Jeremy Conlin to preserve Phil’s work. <a href="/about/">About this site</a></p></div></footer>
</body></html>''', encoding='utf8')

SEARCH = '''<form class="search" role="search" action="/" method="get"><label for="q">Name, with a year if you know it</label>
<div class="field"><input id="q" name="q" type="search" autocomplete="off" spellcheck="false" placeholder="Mary Stratford 1850"><button>Search</button></div></form>
<div id="results" aria-live="polite"></div><noscript><p>Search needs JavaScript. You can still browse by <a href="/surnames/">surname</a>.</p></noscript>'''

# ---------- places
LOCAL = re.compile(r'^(.*?)(?:\s*\(([^)]*)\))?,\s*((?:Preston Capes|Little Preston))$')
houses = C.defaultdict(list)
def residence(p): return [r for s in p['sections'] if s['name'] == 'Residence' for r in s['rows'] if len(r) > 2 and r[0] != 'From']
def house(pl):
    m = LOCAL.match(pl)
    return (m[1].strip(), m[2], m[3]) if m else None
for p in P.values():
    for r in residence(p):
        h = house(', '.join(r[2:]))
        if h: houses[(h[0], h[2])].append((p, r[0], r[1], h[1]))
hurl = lambda k: f'/houses/{slug(k[0] + " " + k[1])}.html'

def stay(a, b):
    if a.strip('<>~') == b.strip('<>~'): return a.strip('<>~')
    return f"{span(a)} to {span(b).lower() if b == 'Present' else span(b)}"
def span(s): return re.sub(r'^<(.*)', r'before \1', re.sub(r'^~', 'about ', re.sub(r'(.*)>$', r'after \1', s))).replace('?', 'not known')

# ---------- person
FACTS = [('BIRT', 'Born'), ('BAPM', 'Baptised'), ('DEAT', 'Died'), ('BURI', 'Buried')]
def when(v):
    d = v.get('date') or ''
    return ('about ' if v.get('approx') and '~' not in d else '') + re.sub(r'^<', 'before ', d.replace('~', 'about '))
def marriage(f):
    ms = [m for m in f['marriages'] if m.get('date') or m.get('place')]
    if ms:
        m = max(ms, key=lambda m: (bool(m['date']), len(m['date'] or ''), bool(m['place'])))
        return ' '.join(x for x in ('married', ('about ' if m['approx'] else '') + m['date'] if m['date'] else '', f"at {m['place']}" if m['place'] else '') if x)
    lic = next((m['licdate'] for m in f['marriages'] if m.get('licdate')), None)
    return f'marriage licence {lic}' if lic else ''

def node(p, role):
    if not p: return f'<div class="node none"><span class="role">{role}</span>not known</div>'
    return f'<a class="node" href="{url(p)}"><span class="role">{role}</span><b>{e(name(p))}</b><span class="life">{e(life(p))}</span></a>'
def pedigree(p):
    fa, mo = parents(p)
    if not (fa or mo): return ''
    gp = [x for q in (fa, mo) for x in (parents(q) if q else (None, None))]
    deep = any(gp)
    out = f'<div class="ped{" deep" if deep else ""}"><div class="col self"><div class="node me"><b>{e(name(p))}</b><span class="life">{e(life(p))}</span></div></div><div class="col par">{node(fa, "Father")}{node(mo, "Mother")}</div>'
    if deep: out += '<div class="col gp">' + ''.join(node(q, r) for q, r in zip(gp, ('Father’s father', 'Father’s mother', 'Mother’s father', 'Mother’s mother'))) + '</div>'
    return out + '</div>'

def person(p):
    o = [f'<h1>{e(name(p))}</h1>']
    al = [n['surname'] for n in p['names'] if n['surname'] and n['surname'] != p['surname']]
    sub = [life(p)] if life(p) else []
    if al: sub.append('also known as ' + ', '.join(f"{p['given']} {a}" for a in al))
    o.append(f'<p class="sub">{e("; ".join(sub))}</p>' if sub else '')
    facts = [(l, ', '.join(x for x in (when(p['events'][k]), p['events'][k].get('place')) if x)) for k, l in FACTS if k in p['events']]
    if facts: o.append('<dl class="facts">' + ''.join(f'<div><dt>{l}</dt><dd>{e(v)}</dd></div>' for l, v in facts) + '</dl>')
    if p['hasEntry']:
        n = PDF_PAGE.get(p['id']); pdf = f'/assets/ABC-PDFs/{p["id"][0]}.pdf'
        o.append(f'<p class="original"><a href="{pdf}#page={n}">Read the original entry</a> <span class="life">PDF, page {n}</span></p>' if n else
                 f'<p class="original"><a href="{pdf}">Read the original records for {p["id"][0]}</a> <span class="life">PDF; search it for this name</span></p>')
    o.append(graves.note(p))
    if p['biography']: o.append(f'<section class="bio"><p>{e(p["biography"])}</p></section>')
    elif not p['hasEntry']:
        o.append(f'<p class="note">This person has no separate entry in the original records. They are {e({"listed as a child": "listed among the children", "named as spouse": "named as a spouse", }.get(p["basis"], "named as a parent"))} in a relative’s entry.</p>')
    fam = [pedigree(p)]
    cf = F.get(p['childOf'] or '')
    if cf:
        why = next(c['evidence'] for c in cf['children'] if c['id'] == p['id'])
        if 'inferred' in why: fam.append('<p class="note">One or both parents were worked out from names and dates, not stated outright. <a href="/about/#inferred">How links were made</a></p>')
        sib = [P[c['id']] for c in cf['children'] if c['id'] != p['id']]
        if sib: fam.append('<h3>Brothers and sisters</h3><ul class="kin">' + ''.join(f'<li>{link(s)}</li>' for s in sib) + '</ul>')
    for fid in p['partnerIn']:
        f = F[fid]; o2 = P.get(f['wife'] if f['husband'] == p['id'] else f['husband']); kids = [P[c['id']] for c in f['children']]
        if not o2 and not kids: continue
        m = marriage(f)
        fam.append(f'<h3>{"With " + link(o2) if o2 else "Children, other parent not known"}</h3>' + (f'<p class="wed">{e(m[0].upper() + m[1:])}</p>' if m else ''))
        if kids: fam.append('<ul class="kin">' + ''.join(f'<li>{link(k)}</li>' for k in kids) + '</ul>')
    if any(fam): o.append('<section><h2>Family</h2>' + ''.join(fam) + '</section>')
    rs = residence(p)
    if rs:
        tr = ''
        for r in rs:
            pl = ', '.join(r[2:]); h = house(pl)
            tr += f'<tr><td>{e(span(r[0]))}</td><td>{e(span(r[1]))}</td><td>' + (f'<a href="{hurl((h[0], h[2]))}">{e(pl)}</a>' if h else e(pl)) + '</td></tr>'
        o.append(f'<section><h2>Where they lived</h2><table><thead><tr><th>From</th><th>To</th><th>Place</th></tr></thead><tbody>{tr}</tbody></table></section>')
    for s in p['sections']:
        if s['name'] in ('Children', 'Residence', 'Sources', 'Last update') or not s['rows']: continue
        o.append(f'<section class="bio"><h2>{e(s["name"])}</h2>' + ''.join(f'<p>{e(" ".join(r))}</p>' for r in s['rows']) + '</section>')
    src = [r for s in p['sections'] if s['name'] == 'Sources' for r in s['rows']]
    if src: o.append('<section class="sources"><h2>Sources</h2><ul>' + ''.join(f'<li>{e(r[0])}' + (f' <span>{e(" ".join(r[1:]))}</span>' if len(r) > 1 else '') + '</li>' for r in src) + '</ul></section>')
    l = p['surname'][:1].upper()
    o.append(f'<p class="ref">Reference {p["id"]}. ' + (f'All people named <a href="/surnames/{slug(p["surname"])}.html">{e(p["surname"])}</a>.' if p['surname'] else '') + '</p>')
    page(f'people/{p["id"]}.html', f'{name(p)} {life(p)}'.strip(), ''.join(o), p['biography'] or f'{name(p)}, a relative of a Preston Capes family.', 'person', index=p['hasEntry'])

def main():
    if OUT.exists(): shutil.rmtree(OUT)
    shutil.copytree(ROOT/'site', OUT)
    shutil.copytree(ROOT/'assets', OUT/'assets')
    shutil.copy(ROOT/'CNAME', OUT/'CNAME'); (OUT/'.nojekyll').touch()
    (OUT/'download').mkdir(); shutil.copy(ROOT/'family-tree/output/preston-capes.ged', OUT/'download/preston-capes.ged')
    entries = [p for p in P.values() if p['hasEntry']]
    for p in P.values(): person(p)

    # surnames
    by = C.defaultdict(list); label = {}
    for p in P.values():
        for s in {n['surname'] for n in p['names'] if n['surname']}:
            k = slug(s); by[k].append((p, s)); label.setdefault(k, s)
    for k, ps in by.items():
        ps.sort(key=lambda x: (x[0]['given'].lower(), firstyear(x[0])))
        rows = ''
        for p, s in ps:
            pa = ' and '.join(e(q['given'] or q['surname']) for q in parents(p) if q)
            rows += f'<tr{"" if p["hasEntry"] else " class=minor"}><td><a href="{url(p)}">{e(p["given"] or "Name not recorded")}</a>' + (f' <span class="aka">as {e(name(p))}</span>' if slug(p['surname']) != k else '') + f'</td><td>{e(life(p))}</td><td>{pa}</td></tr>'
        page(f'surnames/{k}.html', label[k], f'<h1>{e(label[k])}</h1><p class="sub">{len(ps):,} {"person" if len(ps) == 1 else "people"}, including anyone who took or gave up this name on marriage</p><table class="people"><thead><tr><th>First names</th><th>Lived</th><th>Parents</th></tr></thead><tbody>{rows}</tbody></table>', f'People named {label[k]} in the records of Preston Capes, Northamptonshire.')
    letters = C.defaultdict(list)
    for k in by: letters[k[0].upper()].append(k)
    jump = ''.join(f'<a href="#{l}">{l}</a>' for l in sorted(letters))
    body = ''.join(f'<section id="{l}"><h2>{l}</h2><ul class="names">' + ''.join(f'<li><a href="/surnames/{k}.html">{e(label[k])}</a> <span>{len(by[k])}</span></li>' for k in sorted(ks)) + '</ul></section>' for l, ks in sorted(letters.items()))
    page('surnames/index.html', 'Surnames', f'<h1>Surnames</h1><p class="sub">{len(by):,} surnames, with the number of people under each</p><nav class="jump" aria-label="Letters">{jump}</nav>{body}', 'Every surname in the Preston Capes research.')

    # houses
    clash = C.Counter(hurl(k) for k in houses); assert max(clash.values()) == 1, [k for k, v in clash.items() if v > 1]
    for k, rs in houses.items():
        def ys(r): return (years(r[1]) or years(r[2]) or [9999])[0]
        rs.sort(key=lambda r: (ys(r), r[0]['surname'], firstyear(r[0])))
        lo = min((ys(r) for r in rs if ys(r) < 9999), default=0); hi = max((y for r in rs for y in years(r[1]) + years(r[2])), default=0)
        now = max(hi, 2010) if any('Present' in r[2] for r in rs) else hi; w = max(now - lo, 1); rows = ''
        for p, a, b, part in rs:
            x = ys((p, a, b)); y = now if 'Present' in b else (years(b) or [x])[-1]
            bar = f'<span class="bar" style="left:{(x-lo)/w*100:.1f}%;width:{max((y-x)/w*100, 1):.1f}%"></span>' if x < 9999 else ''
            rows += f'<tr><td>{link(p).split(" <span")[0]}' + (f' <span class="aka">{e(part)}</span>' if part else '') + f'</td><td class="yrs">{e(stay(a, b))}</td><td class="track" aria-hidden="true">{bar}</td></tr>'
        n = len({r[0]['id'] for r in rs})
        page(hurl(k)[1:], f'{k[0]}, {k[1]}', f'<h1>{e(k[0])}</h1><p class="sub">{e(k[1])}. {n} recorded {"resident" if n == 1 else "residents"}' + (f', from {lo}' if any('Present' in r[2] for r in rs) else f', {lo} to {hi}' if lo and hi > lo else '') + f'</p>{maps.where(k)}<table class="timeline"><thead><tr><th>Resident</th><th>Years</th><th class="track"><span>{lo or ""}</span><span>{now or ""}</span></th></tr></thead><tbody>{rows}</tbody></table>', f'Who lived at {k[0]}, {k[1]}, Northamptonshire.')
    mapped, placed = maps.section(houses, hurl)
    street = re.compile(r'^\d+\w? ')
    def listing(ks): return '<ul class="names wide">' + ''.join(f'<li><a href="{hurl(k)}">{e(k[0])}</a> <span>{len({r[0]["id"] for r in houses[k]})}</span></li>' for k in sorted(ks, key=lambda k: (re.sub(r'^\d+\w? ', '', k[0]) if street.match(k[0]) else '', re.sub(r'^The ', '', k[0]).lower()))) + '</ul>'
    rest = [k for k in houses if k not in placed]; body = mapped
    body += '<section><h2>Numbered houses</h2><p>The street is known, but not which building.</p>' + listing([k for k in rest if street.match(k[0])]) + '</section>'
    body += '<section><h2>Location not known</h2><p>If you know where any of these stood, please <a href="/about/">get in touch</a>.</p>'
    for v in ('Preston Capes', 'Little Preston'): body += f'<h3>{v}</h3>' + listing([k for k in rest if k[1] == v and not street.match(k[0])])
    page('houses/index.html', 'Houses and farms', f'<h1>Houses and farms</h1><p class="sub">Who lived where, with the number of recorded residents. House names are as they appear in the original records.</p>{body}</section>', 'Maps of Preston Capes and Little Preston, with the recorded residents of each house and farm.')

    # churchyard, charts and records
    yard, buried = graves.body(P, link)
    page('churchyard/index.html', 'Churchyard', yard, 'Who is named on the memorials in Preston Capes churchyard, by plot number.')
    history = explore.build(page, P, houses, hurl, link)
    body, warn = stats.village(P, DATA['families'], link, history)
    body += f'<section id="churchyard"><h2>The churchyard</h2><p>{buried} people have a recorded memorial at the church. <a href="/churchyard/">Find them by plot number</a></p></section>'
    for x in warn: print('CHECK THE RECORDS PAGE:', x)
    page('history/index.html', 'Village history', body, 'History, population, weddings, lifetimes and stories from Preston Capes.')
    page('records/index.html', 'Village records', '<h1>Village records</h1><p>The records are now on the <a href="/history/">Village history page</a>.</p>', index=False)
    old_records = OUT/'records/index.html'
    old_records.write_text(old_records.read_text(encoding='utf8').replace('<head>', '<head><meta http-equiv="refresh" content="0; url=/history/">'), encoding='utf8')

    # home, download, about
    big = C.Counter({k: len(v) for k, v in by.items()}).most_common(24)
    hs = sorted(houses, key=lambda k: -len({r[0]['id'] for r in houses[k]}))[:12]
    page('index.html', 'Preston Capes Genealogy', f'''<h1>Find the people of Preston Capes</h1>
<p class="lead">{len(entries):,} people who were born, married, lived or died in one Northamptonshire village, from the Middle Ages to this century, and the families they belonged to.</p>{SEARCH}
<div id="browse"><p class="teaser">In 1856, more than 40 villagers sailed together for New Zealand. <a href="/history/#voyage">Read their story</a></p><figure class="photo"><img class="view" src="/assets/cropped-header.jpg" width="940" height="198" alt="Fields and hedgerows under a cloudy sky"><figcaption>The view from behind Preston Capes church towards Fawsley. Photo by David Wilkinson, from the <a href="https://www.prestoncapes.org.uk/">Preston Capes village website</a>.</figcaption></figure>
<section><h2>Original records</h2><p>The biographies, homes and sources on people’s pages come from a set of documents about the parish. <a href="/originals/">Read the original records</a></p></section>
<section><h2>Largest families</h2><ul class="names">{''.join(f'<li><a href="/surnames/{k}.html">{e(label[k])}</a> <span>{len(by[k])}</span></li>' for k, _ in big)}</ul><p><a href="/surnames/">All {len(by):,} surnames</a></p></section>
<section><h2>Houses with the most residents</h2><ul class="names wide">{''.join(f'<li><a href="{hurl(k)}">{e(k[0])}</a> <span>{len({r[0]["id"] for r in houses[k]})}</span></li>' for k in hs)}</ul><p><a href="/houses/">All {len(houses)} houses and farms</a></p></section></div>''',
         'Search the people of Preston Capes, Northamptonshire: family trees, biographies, houses and sources.', 'home', script=True)
    mb = (OUT/'download/preston-capes.ged').stat().st_size / 1e6
    pdfs = ''.join(f'<a href="/assets/ABC-PDFs/{l}.pdf">{l}</a>' for l in 'ABCDEFGHIJKLMNOPQRSTUVWY')   # the X and Z files have no entries
    page('originals/index.html', 'Original records', f'''<h1>Original records</h1><p class="lead">Biographies of the people of Preston Capes, with their families, homes and sources.</p>
<section><h2>Choose the first letter of a surname</h2><nav class="jump letters" aria-label="Original records by surname, PDF">{pdfs}</nav><p class="note">Each letter opens a PDF. Entries are in alphabetical order by surname. A woman who married may be listed under either surname, with a pointer from the other.</p></section>
<section><h2>Looking for one person?</h2><p><a href="/">Search for their name</a>. Their page links to these documents, in most cases at the right page. If your phone or browser opens the first page instead, use the page number beside the link.</p></section>
<section><h2>If the two disagree</h2><p>The PDFs are a later edition than the files used to build the pages on this site, so some entries have fuller dates or details. Where they differ, go by the PDF.</p></section>''', 'Read the original records of the people of Preston Capes as PDFs, by first letter of surname.')
    page('download/index.html', 'Download', f'''<h1>Download</h1><section><h2>The family tree</h2>
<p><a class="button" href="/download/preston-capes.ged" download>Download the GEDCOM file</a> <span class="life">{mb:.1f} MB, {len(P):,} people in {len(F):,} families</span></p>
<p>GEDCOM is the format family history programs use to exchange trees. This file uses version 7, the current standard, so you need a program that can import GEDCOM 7. If yours reports an unknown version, look for an update.</p>
<p>The file passes a GEDCOM 7 validator but has not been tried in every program. If it does not open properly in yours, please <a href="/about/">get in touch</a> and say which program you used.</p>
<p>Each person’s notes hold the original wording of the research. Some parents were worked out from names and dates; those links say “inferred” in the file. <a href="/about/#inferred">How links were made</a></p></section>
<section><h2>The original records</h2><p>The documents behind the tree are PDFs, one for each letter. <a href="/originals/">Read the original records</a></p></section>
<section><h2>Using the data</h2><p>The research is dedicated to the public domain under <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>. You may use it freely. Please credit Phil Harris.</p></section>''', 'Download the Preston Capes family tree as a GEDCOM 7 file.')
    inf = sum('inferred' in c['evidence'] for f in F.values() for c in f['children']); tot = sum(len(f['children']) for f in F.values())
    page('about/index.html', 'About', f'''<h1>About this site</h1><section><p>Phil Harris collected the genealogical information on this site. Jeremy Conlin maintains the site to preserve that work.</p>
<p>If you have more information, or have found a mistake, please <a href="mailto:jlconlin@me.com">email Jeremy</a>. Include the reference shown at the foot of the person’s page.</p></section>
<section><h2>Reading the pages</h2><p>Text in this typeface was written for the site or worked out from the research.</p><p class="phil">Text in this typeface is the original wording of the research.</p>
<p>“Before 1750” at the start of someone’s life means they were born by then. “After 1776” at the end means that is the last year they appear in the records.</p>
<p>“Present” means at the time the entry was written, not today.</p></section>
<section id="inferred"><h2>How family links were made</h2><p>The original records have one entry for each person. A computer program joined them into families by comparing the parents, spouses, children and dates that the entries name.</p>
<p>Of {tot:,} links between a child and their parents, {inf:,} are partly inferred. In most of these, a child is listed under one parent, and the other is assumed to be that parent’s only known spouse. These are marked on the child’s page. Check them against the sources before relying on them.</p>
<p>Where it was unclear whether two mentions meant the same person, they were kept apart, so some people may appear twice.</p></section>''', 'About the Preston Capes genealogy research by Phil Harris and how the family tree was made.')
    page('404.html', 'Page not found', '<h1>Page not found</h1><p>That page does not exist. <a href="/">Search for a person</a> or <a href="/surnames/">browse the surnames</a>.</p>', index=False)

    # search index: id, given, surname, other surnames, dates in words, first year, last year, parents, has entry
    idx = []
    for p in P.values():
        if not (p['given'] or p['surname']): continue
        y = years(p['dates']); last = 2015 if 'Present' in p['dates'] else (y or [0])[-1]
        idx.append([p['id'], p['given'], p['surname'], ' '.join(n['surname'] for n in p['names'] if n['surname'] and n['surname'] != p['surname']), life(p), (y or [0])[0], last,
                    ' and '.join(q['given'] for q in parents(p) if q and q['given']), int(p['hasEntry'])])
    (OUT/'people.search.json').write_text(json.dumps(idx, ensure_ascii=False, separators=(',', ':')), encoding='utf8')
    # every internal link must resolve
    broken = C.Counter()
    for f in OUT.rglob('*.html'):
        for u in re.findall(r'(?:href|src)="(/[^"#?]*)', f.read_text(encoding='utf8')):
            t = OUT / u.lstrip('/')
            if not (t.is_file() or (t/'index.html').is_file()): broken[u] += 1
    print(len(P), 'people,', len(by), 'surnames,', len(houses), 'houses; broken links:', dict(broken) or 'none')
    if broken: raise SystemExit(1)

if __name__ == '__main__': main()
