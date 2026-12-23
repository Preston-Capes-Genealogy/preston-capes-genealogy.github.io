"""Turn parsed records into linked people and families. Every link carries the evidence it rests on."""
import collections as C, csv, hashlib, os, re
from difflib import SequenceMatcher
from pathlib import Path
from parse import parse, rows, SUR, DATES

MON = dict(Jan=1, Feb=2, Mar=3, Apr=4, May=5, Jun=6, Jul=7, Aug=8, Sep=9, Oct=10, Nov=11, Dec=12)
MRE = r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*'
TITLE = r"(?:the |Reverend |Rev\.? |Sir |Dr\.? |Mrs?\.? |Lady |Captain |Capt\.? |Major |Lord |Colonel |Esq\.? |Honourable |Hon\.? )*"
TOK = r"[A-ZÀ-Þ][a-zß-ÿ'’\-]*(?:[A-Z][a-z]+)?(?![A-Za-zÀ-ÿ'’])\.?"
GIV = rf"{TOK}(?: {TOK})*"
PERSON = rf"{TITLE}(?P<g>{GIV})(?: (?P<s>{SUR})(?![a-z]))?"
FULLDATE = rf"(?:\d{{1,2}} )?{MRE} \d{{4}}(?:/\d{{1,2}})?|~?\d{{4}}(?:/\d{{1,2}})?"
WHEN = rf"(?P<q>about |around |circa |before |after |early in |late in |~)?(?P<d>{FULLDATE}|\d{{1,2}} {MRE})(?!\d)"
review = []
def flag(kind, who, detail): review.append((kind, who, detail))

def years(s):
    out = []
    for a, b in re.findall(r'(\d{4})(?:/(\d{1,4}))?', s or ''):
        out.append(int(a))
    return out
def span(p):
    y = years(p['dates'])
    return (y[0], y[-1]) if y else (None, None)
def toks(g): return [t.strip('.').lower() for t in re.split(r'[\s]+', re.sub(r'\(.*?\)', '', g)) if t.strip('.')]
def compat(a, b):
    """Same first name; later names equal, initialled, or absent on one side."""
    a, b = toks(a), toks(b)
    if not a or not b: return False
    if a[0] != b[0]: return False
    return all(x == y or (min(len(x), len(y)) == 1 and x[0] == y[0]) for x, y in zip(a[1:], b[1:]))
def norm(s): return re.sub(r"[^A-Z]", '', s.upper())

def corrections():
    path = Path(os.environ.get('CORRECTIONS') or Path(__file__).resolve().parent / 'corrections.csv')
    with open(path, encoding='utf-8-sig', newline='') as fh:
        return [{k: (v or '').strip() for k, v in r.items()} for r in csv.DictReader(fh) if (r['action'] or '').strip()]

class Tree:
    def __init__(t):
        P, S, _ = parse()
        t.p = {p['id']: p for p in P}
        t.fixes = corrections()
        for f in t.fixes:
            if f['action'] == 'set':
                if f['id'] not in t.p or f['other'] not in ('given', 'surname', 'dates', 'sex'): raise SystemExit(f'corrections.csv: cannot apply {f}')
                if f['other'] != 'sex': t.p[f['id']][f['other']] = f['value']
        for p in P:
            p['text'] = ' '.join(p['bio']); p['alias'] = {norm(p['surname']): p['surname']}
            p['stub'] = False; p['spouses'] = []; p['events'] = {}
        t.key = C.defaultdict(list)
        for p in P: t.key[(norm(p['surname']), ' '.join(toks(p['given'])), p['dates'])].append(p)
        t.see = {}
        for s in S:
            m = re.match(rf'({SUR})[,.]?\s*(.*)', s['target'])
            if not m: flag('see entry unreadable', '', str(s)); continue
            hit = t.key.get((norm(m[1]), ' '.join(toks(m[2])), s['dates']), [])
            if not hit:
                y = years(s['dates'])
                hit = [p for p in P if norm(p['surname']) == norm(m[1]) and compat(p['given'], m[2])
                       and (not y or not span(p)[0] or abs(span(p)[0]-y[0]) <= 1 or span(p)[1] == y[-1])]
                if len(hit) > 1 and y: hit = [p for p in hit if span(p) == (y[0], y[-1])] or hit
            if len(hit) == 1:
                hit[0]['alias'].setdefault(norm(s['surname']), s['surname'])
                t.see[(norm(s['surname']), ' '.join(toks(s['given'])), s['dates'])] = hit[0]
            else: flag('see entry not matched', '', f"{s['surname']}, {s['given']} see {s['target']} {s['dates']} ({len(hit)} candidates)")
        t.by = C.defaultdict(list)
        for p in P:
            for a in p['alias']: t.by[a].append(p)
        t.fam = {}; t.nstub = 0
        for p in P: t.narrative(p)
        # first names whose sex is certain ("son of", "daughter of") settle the unknown or pronoun-guessed ones
        t.names = C.defaultdict(C.Counter)
        for p in P:
            if p['sure'] and toks(p['given']): t.names[toks(p['given'])[0]][p['sex']] += 1
        for p in P:
            s = t.namesex(p['given'])
            if s and not p['sure'] and s != p['sex']: p['sex'] = s
        t.children(); t.marriages(); t.orphans(); t.dedupe(); t.correct(); t.events(); t.checks()

    def namesex(t, given):
        n = t.names[toks(given)[0]] if toks(given) else {}
        if sum(n.values()) < 3: return None
        s, k = n.most_common(1)[0]
        return s if k / sum(n.values()) >= .97 else None

    def stubid(t, *parts):
        # built from who they are and whose entry names them, so it survives rebuilds and corrections
        for n in range(99):
            i = 'X' + str(int(hashlib.sha256('|'.join(map(str, (*parts, n))).encode()).hexdigest(), 16) % 10**8).zfill(8)
            if i not in t.p: return i

    def stub(t, given, surname, dates='', sex=None, why='', place='', anchor=''):
        t.nstub += 1; sex = sex or t.namesex(given or '')
        p = dict(id=t.stubid(anchor, why, given, surname, dates), surname=surname or '', given=given or '', dates=dates, bio=[], sections=[], text='',
                 alias={norm(surname or ''): surname or ''}, stub=True, spouses=[], events={}, sex=sex, why=why, place=place, parents=None, mentions=[])
        t.p[p['id']] = p
        return p

    def narrative(t, p):
        x = p['text']; p['parents'] = None; p['mentions'] = []; p['sex'] = None
        m = re.search(rf"\b(son|daughter|twin|child)\b[^.;]{{0,25}}? o[fn] {TITLE}(?P<a>{GIV})?(?: (?P<as>{SUR}))?(?: of [A-Z][a-z]+)?(?: and {TITLE}(?P<b>{GIV})(?: (?P<bs>{SUR}))?)?(?: \((?:née|nee|formerly) (?P<nee>{SUR}))?", x[:260])
        if m and (m['a'] or m['as']) and re.match(r"^(.{0,90}\b)?(The|Born|was|the)\b", x[:m.start()+1] or 'The') and not re.search(r'\b(his|her|their|with)\b', x[:m.start()]):
            g = m.groupdict(); s = g['bs'] or g['as']
            p['parents'] = dict(kind='pair' if g['b'] else 'one', a=g['a'] or '', b=g['b'], asur=g['as'] or s, bsur=g['bs'] if g['as'] else s, nee=g['nee'], natural='natural' in x[:m.end(1)])
            p['sex'] = {'son': 'M', 'daughter': 'F'}.get(m[1])
        p['sure'] = bool(p['sex']); h = x[:200]
        if not p['sex']:
            w = re.search(r'\b(wife|husband|widow|widower) of\b', h)
            if w: p['sex'] = 'F' if w[1] in ('wife', 'widow') else 'M'; p['sure'] = bool(re.match(r'The (wife|husband|widow|widower) of', h))
        if not p['sex']:
            f, mm = len(re.findall(r'\b(she|her|née|herself)\b', x, re.I)), len(re.findall(r'\b(he|his|him|himself)\b', x, re.I))
            if f != mm: p['sex'] = 'F' if f > mm else 'M'
        for m in re.finditer(rf"(?P<v>\b[Mm]arried(?: again)?(?: to)?|marriage to|marrying|[Ww]ife of|[Hh]usband of|[Ww]idow of|[Ww]idower of) (?:(?:firstly|secondly|his cousin|her cousin|a|an|widow|widower),? )*{PERSON}(?P<r>[^;]{{0,170}})", x):
            before = x[max(0, m.start()-45):m.start()]
            if re.search(r"\b(daughter|son|mother|father|sister|brother|parents|whose|who|widow|husband|children)\b[^.,]*$", before) and 'parents' not in before[-0:] and not re.search(r'\band $', before):
                continue
            g, s = m['g'], m['s']
            if g.split()[0] in ('Preston', 'In', 'At', 'He', 'She', 'They', 'St', 'The'): continue
            r = re.split(rf"\. (?=[A-Z])|\b(?:died|buried|moved|moving|bapti[sz]ed|worked|left|born|came|became|voted|voting|exercised|cast|employed|appointed|held|owned|leased|inherited)\b", m['r'])[0]
            d = re.search(rf"\b(?:on|in|about|dated|licence being issued on) {WHEN}", r)
            lic = bool(re.search(r'licence being (issued|dated)|licence (issued|dated)', r))
            pl = re.search(r"\bat (?!the same|the parish|the age)([A-Z][^,.(]*?(?:, [A-Z][a-z]+)?)(?= on | in |,| by |\.|$| \()", r)
            p['mentions'].append(dict(given=g, surname=s or p['surname'], known=bool(s), date=d['d'] if d and re.search(r'\d{4}', d['d']) and not lic else None,
                                      licdate=d['d'] if d and lic and re.search(r'\d{4}', d['d']) else None, approx=bool(d and d['q']) or bool(d and re.match(r'about', d[0])), licence=lic, place=pl[1].strip() if pl else None))

    # ---- children
    def children(t):
        rowsby = C.defaultdict(list)      # child -> parents that list it
        t.childinfo = {}
        for p in list(t.p.values()):
            merged = []
            for r in rows(p, 'Children'):
                if re.match(r'step', r[0], re.I): break       # step-children are not this person's own
                isdate = re.match(rf'^(?:born|bap\.?|bur\.?|<|~|\d{{4}})', r[0])
                if isdate and merged and len(merged[-1]) == 1: merged[-1] += r
                else: merged.append(['?'] + r if isdate else list(r))
            anon = 0
            for r in merged:
                m = re.match(rf'^({SUR})[,.]?\s*(.*)$', r[0])
                sur, giv = (m[1], m[2]) if m else (p['surname'], '' if r[0].lower() in ('?', 'child', 'son', 'daughter') else r[0])
                d = r[1] if len(r) > 1 else ''; pl = r[2] if len(r) > 2 else ''
                c = t.find_child(p, sur, giv, d)
                if c: k = c['id']
                else:
                    if not giv: anon += 1
                    k = ('stub', norm(sur), ' '.join(toks(giv)) or f'anon{anon}', d)
                    t.childinfo.setdefault(k, (sur, giv, d, pl))
                if p['id'] not in rowsby[k]: rowsby[k].append(p['id'])
        t.single = []
        for k, ps in rowsby.items():
            for grp in t.couples(k, ps):
                if isinstance(k, tuple):
                    sur, giv, d, pl = t.childinfo[k]
                    kid = t.stub(giv, sur, d, why='listed as a child', place=pl, anchor='+'.join(sorted(grp)) + k[2])
                    if k[2].startswith('anon') and not d: kid['anon'] = True
                else: kid = t.p[k]
                if len(grp) == 2: t.add(grp[0], grp[1], kid, 'listed by both parents')
                else: t.single.append((grp[0], kid))

    def find_child(t, p, sur, giv, d):
        if not giv: return None
        k = (norm(sur), ' '.join(toks(giv)), d)
        hit = [q for q in t.key.get(k, []) if q is not p]
        if len(hit) == 1: return hit[0]
        if len(hit) > 1:
            h2 = [q for q in hit if q['parents'] and (compat(q['parents']['a'], p['given']) or compat(q['parents']['b'] or '', p['given']))]
            if len(h2) == 1: return h2[0]
            flag('identical name and dates', p['id'], f'child {sur}, {giv} {d}: {[q["id"] for q in hit]}'); return None
        if k in t.see: return t.see[k]
        y = years(d)
        if not y: return None
        cand = [q for q in t.by[norm(sur)] if q is not p and compat(q['given'], giv) and span(q)[0] and abs(span(q)[0]-y[0]) <= 2]
        ok = [q for q in cand if q['parents'] and (compat(q['parents']['a'], p['given']) or compat(q['parents']['b'] or '', p['given']))]
        if len(ok) == 1:
            o = ok[0]['dates']; closed = lambda z: re.search(r'-\d{4}$', z)
            if y[0] != span(ok[0])[0] or (closed(d) and closed(o) and y[-1] != years(o)[-1]): flag('child dates differ (linked)', p['id'], f'lists {sur}, {giv} {d}; entry {ok[0]["id"]} says {ok[0]["dates"]}')
            return ok[0]
        if cand: flag('child might have an entry (not linked)', p['id'], f'lists {sur}, {giv} {d}; possible {[(q["id"], q["dates"]) for q in cand]}')
        return None

    def mentions(t, a, b):
        return any(compat(m['given'], b['given']) and (not m['known'] or norm(m['surname']) in b['alias']) for m in a['mentions'])

    def couples(t, k, ps):
        P = [t.p[i] for i in ps]
        if len(P) == 1: return [(ps[0],)]
        def pair(a, b):
            s = 0
            par = None if isinstance(k, tuple) else t.p[k]['parents']
            if a['sex'] and a['sex'] == b['sex']:
                # the child's biography names father first, mother second: trust it over a sex guessed from pronouns
                for f, m in ((a, b), (b, a)):
                    if par and par['b'] and compat(par['a'], f['given']) and compat(par['b'], m['given']):
                        flag('sex corrected from child biography', f['id'], f"{f['id']} father, {m['id']} mother of {k}")
                        f['sex'], m['sex'] = 'M', 'F'; break
                else: return -1
            if par and par['b'] and ((compat(par['a'], a['given']) and compat(par['b'], b['given'])) or (compat(par['a'], b['given']) and compat(par['b'], a['given']))): s += 3
            if t.mentions(a, b): s += 2
            if t.mentions(b, a): s += 2
            if norm(a['surname']) in b['alias'] or norm(b['surname']) in a['alias']: s += 1
            return s
        if len(P) == 2:
            s = pair(*P)
            if s > 0 or (s == 0 and (not isinstance(k, tuple) or not k[2].startswith('anon'))):
                if s == 0: flag('parents share a child but nothing else connects them (linked)', ps[0], f'and {ps[1]}, child {k}')
                return [tuple(ps)]
            if not isinstance(k, tuple): flag('conflicting parents (not linked)', k, str(ps)); return []
            return [(i,) for i in ps]
        sc = sorted(((pair(a, b), a['id'], b['id']) for i, a in enumerate(P) for b in P[i+1:]), reverse=True)
        used, out = set(), []
        for s, a, b in sc:
            if s > 0 and a not in used and b not in used: out.append((a, b)); used |= {a, b}
        if not isinstance(k, tuple):
            flag('more than two people list this child', k, f'{ps}; used {out[:1]}'); return out[:1]
        return out + [(i,) for i in ps if i not in used]

    # ---- families
    def add(t, a, b, kid=None, why='', **m):
        a, b = (t.p[a] if a else None), (t.p[b] if b else None)
        if a and b and (a['sex'] == 'F' or b['sex'] == 'M'): a, b = b, a
        elif a and not b and a['sex'] == 'F': a, b = None, a
        elif b and not a and b['sex'] == 'M': a, b = b, None
        if a and b:
            a['sex'] = a['sex'] or ('M' if b['sex'] == 'F' else None); b['sex'] = b['sex'] or ('F' if a['sex'] == 'M' else None)
        k = (a and a['id'], b and b['id'])
        f = t.fam.setdefault(k, dict(husb=k[0], wife=k[1], kids=[], evidence=[], marriages=[]))
        if why and why not in f['evidence']: f['evidence'].append(why)
        if kid:
            if kid.get('famc') and kid['famc'] != k: flag('child already has different parents', kid['id'], f'{kid["famc"]} vs {k}'); return f
            kid['famc'] = k
            if kid['id'] not in [x[0] for x in f['kids']]: f['kids'].append((kid['id'], why))
        if m: f['marriages'].append(m)
        for x, y in ((a, b), (b, a)):
            if x and y and y['id'] not in x['spouses']: x['spouses'].append(y['id'])
        return f

    def marriages(t):
        for p in [q for q in t.p.values() if not q['stub']]:
            for m in p['mentions']:
                cur = [s for s in p['spouses'] if compat(t.p[s]['given'], m['given']) and (not m['known'] or norm(m['surname']) in t.p[s]['alias'] or norm(m['surname']) == norm(p['surname']))]
                info = dict(by=p['id'], date=m['date'], approx=m['approx'], place=None if m['licence'] else m['place'], licdate=m['licdate'])
                if cur:
                    if not m['known'] or len(cur) == 1: t.add(p['id'], cur[0], None, 'marriage in biography', **info)
                    continue
                lo, hi = span(p)
                C1 = [q for q in t.by[norm(m['surname'])] if q is not p and compat(q['given'], m['given']) and not (p['sex'] and p['sex'] == q['sex'])
                      and span(q)[0] and lo and span(q)[0] <= hi + 1 and span(q)[1] >= lo - 1]
                rec = [q for q in C1 if t.mentions(q, p)]
                y = years(m['date'])
                if len(rec) > 1 and y: rec = [q for q in rec if any(compat(n['given'], p['given']) and years(n['date'])[:1] == y[:1] for n in q['mentions'])] or rec
                if len(rec) == 1: t.add(p['id'], rec[0]['id'], None, 'each biography names the other', **info); continue
                if not rec:
                    al = [q for q in C1 if norm(p['surname']) in q['alias'] and norm(m['surname']) != norm(p['surname'])]
                    if len(al) == 1:
                        t.add(p['id'], al[0]['id'], None, 'name, dates and married surname agree', **info)
                        continue
                if C1: flag('spouse might have an entry (kept separate)', p['id'], f"{m['given']} {m['surname']} {m['date'] or ''}: possible {[(q['id'], q['dates']) for q in (rec or C1)][:6]}")
                s = t.stub(m['given'], m['surname'] if m['known'] else '', '', {'M': 'F', 'F': 'M'}.get(p['sex']), 'named as spouse', anchor=p['id'])
                t.add(p['id'], s['id'], None, 'marriage in biography', **info)
        # children listed by one parent only: find the other parent
        for pid, kid in t.single:
            p = t.p[pid]; par = kid['parents']; other = None; why = 'listed by one parent'
            if par and par['b']:
                oth = [(par['b'], par['nee'] or par['bsur'])] if compat(par['a'], p['given']) else [(par['a'], par['asur'])]
                on, os = oth[0]
                sp = [s for s in p['spouses'] if compat(t.p[s]['given'], on)]
                if len(sp) == 1: other = sp[0]
                elif not sp:
                    s = t.stub(on, os if par['nee'] or on == par['a'] else '', '', {'M': 'F', 'F': 'M'}.get(p['sex']), "named in a child's biography", anchor=pid)
                    other = s['id']
                why = "listed by one parent; other parent named in child's biography"
            elif not par and len(p['spouses']) == 1 and (t.p[p['spouses'][0]]['stub'] or not rows(t.p[p['spouses'][0]], 'Children')):
                f = next(f for f in t.fam.values() if pid in (f['husb'], f['wife']) and p['spouses'][0] in (f['husb'], f['wife']))
                my = [y for m in f['marriages'] for y in years(m['date'])]; ky = years(kid['dates'])
                if my and ky and my[0] <= ky[0]: other = p['spouses'][0]; why = 'listed by one parent, whose only known marriage came first (inferred)'
            t.add(pid, other, kid, why)

    # ---- people whose biography names parents who do not list them
    def orphans(t):
        groups = C.defaultdict(list)
        for c in [q for q in t.p.values() if not q['stub'] and not q.get('famc') and q['parents']]:
            par = c['parents']; cy = span(c)[0]
            hit = []
            if par['b'] and cy:
                for k, f in t.fam.items():
                    if not (k[0] and k[1]): continue
                    h, w = t.p[k[0]], t.p[k[1]]
                    if compat(h['given'], par['a']) and compat(w['given'], par['b']) and norm(par['asur'] or '') in h['alias'] and (not par['nee'] or norm(par['nee']) in w['alias']):
                        ys = [y for i, _ in f['kids'] for y in years(t.p[i]['dates'])[:1]] + [y for m in f['marriages'] for y in years(m['date'])]
                        if ys and min(ys)-22 <= cy <= max(ys)+22 and all(q['stub'] or (span(q)[0] is None or (span(q)[0] <= cy-13 or '<' in q['dates'][:2]) and span(q)[1] >= cy-1) for q in (h, w)): hit.append(k)
            if len(hit) == 1:
                t.add(*hit[0], c, "parents' names and dates agree; not in their own list of children (inferred)")
                flag('parents inferred from names and dates (linked)', c['id'], str(hit[0]))
            else:
                if hit: flag('several couples could be the parents (kept separate)', c['id'], str(hit))
                groups[(par['a'], par['asur'], par['b'], par['bsur'] if not par['nee'] else '', par['nee'], par['kind'])].append(c)
        for (a, asur, b, bsur, nee, kind), cs in groups.items():
            cs.sort(key=lambda c: span(c)[0] or 0); run = []
            for c in cs + [None]:
                if run and (c is None or not b or (span(c)[0] or 0) - (span(run[-1])[0] or 0) > 10 or (span(c)[0] or 0) - (span(run[0])[0] or 0) > 28):
                    kid = run[0]; mother_only = not b and (kid['parents']['natural'])
                    why = "parents named in biography" + ('; siblings grouped by identical parents (inferred)' if len(run) > 1 else '')
                    A = t.stub(a, asur or kid['surname'], '', 'F' if mother_only else ('M' if b else None), "named in a child's biography", anchor=kid['id'] + 'a')
                    B = t.stub(b, nee or (bsur if asur != bsur and bsur else ''), '', 'F', "named in a child's biography", anchor=kid['id'] + 'b') if b else None
                    for x in run: t.add(A['id'], B and B['id'], x, why)
                    run = []
                if c: run.append(c)

    # ---- one person spelled two ways (NEWBERY / NEWBURY): merge only when they also share a parent or a spouse
    def dedupe(t):
        alike = lambda a, b: SequenceMatcher(None, norm(a), norm(b)).ratio() >= .75
        g = C.defaultdict(list)
        for p in t.p.values():
            if p['given'] and years(p['dates']): g[(' '.join(toks(p['given'])), p['dates'])].append(p)
        for ps in g.values():
            for s in [q for q in ps if q['stub']]:
                hit = [q for q in ps if q is not s and q['id'] in t.p and alike(q['surname'], s['surname'])
                       and set(filter(None, q.get('famc') or ())) & set(filter(None, s.get('famc') or ()))]
                hit.sort(key=lambda q: q['stub'])
                if s['id'] in t.p and hit and (len(hit) == 1 or not hit[0]['stub'] and hit[1]['stub']):
                    flag('spelling variants merged', hit[0]['id'], f"{s['given']} {s['surname']} {s['dates']}"); t.merge(hit[0]['id'], s['id'])
        for p in list(t.p.values()):
            for b in list(p['spouses']):
                if b not in t.p or not t.p[b]['stub'] or not t.p[b]['surname']: continue
                hit = [a for a in p['spouses'] if a != b and a in t.p and toks(t.p[a]['given']) == toks(t.p[b]['given']) and t.p[a]['surname'] and alike(t.p[a]['surname'], t.p[b]['surname'])]
                if len(hit) == 1: flag('spelling variants merged', hit[0], f"{t.p[b]['given']} {t.p[b]['surname']}, spouse of {p['id']}"); t.merge(hit[0], b)
        t.fam = {k: f for k, f in t.fam.items() if f['kids'] or (k[0] and k[1])}

    # ---- corrections.csv
    def correct(t):
        for f in t.fixes:
            a, i, o = f['action'], f['id'], f['other']
            need = [i] + ([] if a in ('set', 'no-parents') else [x for x in o.split('+') if x])
            if any(x not in t.p for x in need): raise SystemExit(f'corrections.csv: unknown person in {f}')
            if a == 'set':
                if o == 'sex': t.p[i]['sex'] = f['value']
            elif a == 'same': t.merge(keep=i, drop=o)
            elif a in ('parents', 'no-parents'):
                old = t.p[i].pop('famc', None)
                if old: t.fam[old]['kids'] = [c for c in t.fam[old]['kids'] if c[0] != i]
                if a == 'parents': t.add(*(o.split('+') + [None])[:2], t.p[i], 'corrected by hand')
            elif a == 'married': t.add(i, o, None, 'corrected by hand')
            else: raise SystemExit(f'corrections.csv: unknown action {a}')

    def merge(t, keep, drop):
        if not t.p[drop]['stub']: raise SystemExit(f'corrections.csv: {drop} has its own entry by Phil; only mentioned-only people can be merged away')
        sw = lambda x: keep if x == drop else x
        old, t.fam = t.fam, {}
        for k, f in old.items():
            n = (sw(k[0]), sw(k[1])); g = t.fam.setdefault(n, dict(husb=n[0], wife=n[1], kids=[], evidence=[], marriages=[]))
            for c, why in f['kids']:
                c = sw(c)
                if c == keep and t.p[keep].get('famc') and (sw(t.p[keep]['famc'][0]), sw(t.p[keep]['famc'][1])) != n: continue
                if c not in [x[0] for x in g['kids']]: g['kids'].append((c, why))
                t.p[c]['famc'] = n
            g['evidence'] += [e for e in f['evidence'] if e not in g['evidence']]; g['marriages'] += f['marriages']
        for p in t.p.values(): p['spouses'] = list(dict.fromkeys(map(sw, p['spouses'])))
        t.p[keep]['spouses'] = list(dict.fromkeys(t.p[keep]['spouses'] + t.p[drop]['spouses']))
        for a, b in t.p[drop]['alias'].items():
            if a: t.p[keep]['alias'].setdefault(a, b)
        del t.p[drop]

    # ---- events, always cross-checked against the dates in Phil's heading
    def events(t):
        SUBJ = re.compile(r"\b(daughters?|sons?|mother|father|husband|wife|sister|brother|parents|children|child|whose|twins?|widow|family)\b[^.,;]*$")
        for p in t.p.values():
            x, (lo, hi) = p['text'], span(p); seen = {}
            pats = dict(BIRT=r'\b[Bb]orn', BAPM=r'\bbapti[sz]ed', DEAT=r'\b[Dd]ied', BURI=r'\b[Bb]uried')
            for tag, v in pats.items():
                for m in re.finditer(v + rf"(?P<mid>(?:(?!\bborn\b|\bbapti|\bdied\b|\bburied\b|\bmarried\b|\bmoved\b|\bcame\b|\. [A-Z]).){{0,110}}?)\b(?:on|in|about) {WHEN}", x):
                    if SUBJ.search(x[max(0, m.start()-50):m.start()]) and not re.search(r'\b(née|wife of|husband of|son of|daughter of)\b', x[max(0, m.start()-90):m.start()]): continue
                    d = m['d']; approx = bool(m['q']) or 'about '+d in m[0]
                    if not re.search(r'\d{4}', d):
                        base = {'BAPM': seen.get('BIRT'), 'BURI': seen.get('DEAT'), 'BIRT': None, 'DEAT': None}[tag]
                        if not base:   # year only given elsewhere in the sentence
                            nx = re.search(rf'{MRE} (\d{{4}})', x[m.end():m.end()+60]) if tag in ('DEAT', 'BIRT') else None
                            if not nx: continue
                            d = f'{d} {nx[1]}'
                        else:
                            by = years(base)[-1]; bm = re.search(MRE, base); mm = MON[re.search(MRE, d)[0][:3]]
                            d = f"{d} {by + 1 if bm and mm < MON[bm[0][:3]] else by}"
                    y = years(d)[0]; ref = lo if tag in ('BIRT', 'BAPM') else hi
                    if ref and abs(y-ref) > (1 if tag != 'BAPM' else 90):
                        if tag == 'BIRT' or (tag in ('DEAT', 'BURI') and not p['dates'].rstrip().endswith(('>', 'Present'))): flag('date disagrees with heading (not used)', p['id'], f"{tag} {d} vs {p['dates']}")
                        continue
                    if tag == 'BAPM' and not (lo - 1 <= y <= hi + 1): continue
                    mid = m['mid']
                    pl = re.search(r"\b(?:at|in) (?!the |her |his |which|a |an )([A-Z][^.(]*?)(?=\s*$|,? (?:and|by|on|in|at|to|where|with|when|while|by)\b)", mid)
                    place = pl[1].strip(' ,') if pl and not re.search(r'\d', pl[1]) else ('Preston Capes' if 'in the churchyard' in mid and 'there' not in mid else None)
                    p['events'][tag] = dict(date=d, approx=approx, place=place); seen[tag] = d
                    break
            if p['stub'] and p['dates']:
                m = re.match(rf'(born|bap\.?|bur\.?)\s*(?:on |in |about |~)?(.*)', p['dates'])
                if m: p['events']['BAPM' if m[1].startswith('bap') else 'BIRT'] = dict(date=m[2], approx='~' in p['dates'], place=p['place'] or None)

    def checks(t):
        for k, f in t.fam.items():
            for m in f['marriages']:       # a wedding must fall inside both adult lives
                for i in filter(None, k):
                    lo, hi = span(t.p[i]); y = years(m['date'])
                    if y and lo and not t.p[i]['stub'] and (('Present' not in t.p[i]['dates'] and y[0] > hi + 1) or (y[0] < lo + 12 and not t.p[i]['dates'].startswith('<'))):
                        flag('impossible marriage date (not used)', i, f"{m['date']} against {t.p[i]['dates']}"); m['date'] = None; break
            ds = {}
            for m in f['marriages']:
                if m['date'] and not m['approx']: ds.setdefault(m['date'], m['by'])
            ys = {years(d)[0] for d in ds}
            if len(ys) > 1 or len([d for d in ds if re.match(r'\d+ [A-Z]', d)]) > 1: flag('spouses give different marriage dates', k[0] or k[1], f'{k}: {ds}')
            for i, _ in f['kids']:
                cy = years(t.p[i]['dates'])[:1]
                for who, par in (('father', k[0]), ('mother', k[1])):
                    if not par or not cy or t.p[par]['stub'] or t.p[par]['dates'].startswith('<'): continue
                    lo, hi = span(t.p[par]); age = cy[0] - (lo or cy[0]-30)
                    if age < 14 or age > (50 if who == 'mother' else 75): flag('implausible parent age', i, f'{who} {par} aged {age}')
        # nobody may be their own ancestor
        state = {}
        def walk(i, path):
            if state.get(i) == 2: return
            if i in path: flag('CYCLE', i, str(path)); return
            for q in (t.p[i].get('famc') or ()):
                if q: walk(q, path + [i])
            state[i] = 2
        for i in t.p: walk(i, [])

if __name__ == '__main__':
    import sys; sys.setrecursionlimit(10000)
    t = Tree(); full = [p for p in t.p.values() if not p['stub']]
    print('entries', len(full), 'mentioned only', len(t.p)-len(full), C.Counter(p['why'] for p in t.p.values() if p['stub']))
    print('families', len(t.fam), 'children linked', sum(len(f['kids']) for f in t.fam.values()))
    print('child link evidence', C.Counter(w for f in t.fam.values() for _, w in f['kids']).most_common())
    print('sex unknown', sum(not p['sex'] for p in full), 'parents parsed', sum(bool(p['parents']) for p in full), 'mentions', sum(len(p['mentions']) for p in full))
    print('events', C.Counter(k for p in full for k in p['events']), 'marriages dated', sum(any(m['date'] for m in f['marriages']) for f in t.fam.values()))
    print('REVIEW', C.Counter(r[0] for r in review).most_common())
    seen = C.Counter()
    for r in review:
        seen[r[0]] += 1
        if seen[r[0]] <= 5: print('  ', r)
    # connectivity
    par = {i: i for i in t.p}
    def find(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for (a, b), f in t.fam.items():
        ids = [x for x in (a, b) if x] + [k for k, _ in f['kids']]
        for i in ids[1:]: par[find(i)] = find(ids[0])
    print('separate trees', C.Counter(find(i) for i in t.p).most_common(6), len({find(i) for i in t.p}))
