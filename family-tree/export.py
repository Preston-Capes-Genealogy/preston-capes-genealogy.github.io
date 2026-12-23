"""Write preston-capes.ged (GEDCOM 7), people.json (master data) and review.csv."""
import csv, json, re, sys, uuid
from pathlib import Path
import link
from link import MON, MRE, norm, years, span
from parse import rows

OUT = Path(__file__).resolve().parent / 'output'
NS = uuid.uuid5(uuid.NAMESPACE_URL, 'http://www.prestoncapes-genealogy.org/')
MID = {'1': 'FEB', '2': 'MAY', '3': 'AUG', '4': 'NOV'}
FULLSEC = {'Children', 'Residence', 'Sources', 'Last update'}

def date(s, approx=False):
    """Phil's date -> (GEDCOM 7 date, original wording when it could not be carried over exactly)."""
    s = s.strip(); y = years(s)
    if not y: return None, s
    q = re.search(r'(\d)(?:st|nd|rd|th)\s+Qtr\.?\s+(\d{4})', s)
    if q and q[1] in MID: return f'ABT {MID[q[1]]} {q[2]}', s
    m = re.search(rf'(?:(\d{{1,2}}) )?({MRE}) (\d{{4}})(?:/(\d{{1,2}}))?', s)
    dual = re.search(r'(\d{4})/(\d{1,4})', s)
    if dual:
        a, b = dual[1], dual[2]; b = a[:4-len(b)] + b
        if int(b) != int(a)+1: return f'ABT {a}', s
        if m: return ' '.join(x for x in (m[1], m[2][:3].upper(), b) if x), s     # Old Style year, shown New Style
        if '<' in s: return f'BEF {b}', s
        return f'BET {a} AND {b}', s
    core = ' '.join(x for x in (m[1], m[2][:3].upper(), m[3]) if x) if m else str(y[0])
    if s.startswith('<') or 'before' in s: return f'BEF {core}', None
    if s.endswith('>'): return f'AFT {core}', None
    if approx or '~' in s or 'about' in s: return f'ABT {core}', None
    return core, None

def place(s):
    s = s.strip(' .,;')
    return re.sub(r'\b(Preston Capes|Little Preston)$', r'\1, Northamptonshire, England', s)

class Ged:
    def __init__(g): g.L = []
    def w(g, lvl, tag, val=None, xref=None):
        head = f'{lvl} ' + (f'@{xref}@ ' if xref else '') + tag
        if val is None or val == '': g.L.append(head); return
        if re.fullmatch(r'@[A-Z0-9_]+@', val): g.L.append(f'{head} {val}'); return
        for i, x in enumerate(str(val).split('\n')):
            x = '@' + x if x.startswith('@') else x
            g.L.append((head if i == 0 else f'{lvl+1} CONT') + (f' {x}' if x else ''))
    def date(g, lvl, s, approx=False):
        d, phrase = date(s, approx)
        if not d: return False
        g.w(lvl, 'DATE', d)
        if phrase: g.w(lvl+1, 'PHRASE', phrase)
        return True

REPO = re.compile(r'Office|Archives|www\.|\.com|\.org|\.uk|Library|Registry|Church|Incumbent|Gazette|Council|Museum|College|University|Centre|Trust')
def citations(p):
    out = []
    for r in rows(p, 'Sources'):
        if len(r) == 1 and out and re.match(r'(RG|HO|vol|PN)', r[0]): out[-1][2] = (out[-1][2] + ' ' + r[0]).strip(); continue
        rest = ' '.join(r[1:]); m = re.match(r'^(.*?)\s*[-–]\s+(.*)$', rest) or re.match(r'^(.*?)\s+[-–]\s*(.*)$', rest)
        repo, page = (m[1], m[2]) if m else (rest, '')
        if not REPO.search(repo): repo, page = '', rest
        out.append([r[0], repo, page])
    return out

def main():
    sys.setrecursionlimit(10000); OUT.mkdir(exist_ok=True)
    t = link.Tree(); g = Ged(); w = g.w
    fid = {k: f'FAM{i:05d}' for i, k in enumerate(sorted(t.fam, key=str), 1)}
    fams = {}
    for k in t.fam:
        for i in k:
            if i: fams.setdefault(i, []).append(fid[k])
    srcs, repos = {}, {}
    w(0, 'HEAD'); w(1, 'GEDC'); w(2, 'VERS', '7.0'); w(1, 'SUBM', '@U1@')
    w(1, 'COPR', 'CC0 1.0 Universal (public domain dedication)'); w(1, 'LANG', 'en-GB')
    w(1, 'NOTE', 'People of Preston Capes, Northamptonshire, England. Research by Phil Harris. Each person\'s NOTE holds his original wording; family links were derived from it by program, and links marked "inferred" should be checked.')
    w(0, 'SUBM', xref='U1'); w(1, 'NAME', 'Preston Capes Genealogy (research by Phil Harris)'); w(1, 'WWW', 'http://www.prestoncapes-genealogy.org')
    data = []
    for p in t.p.values():
        i = p['id']; w(0, 'INDI', xref=i)
        birth = (p['parents'] or {}).get('asur')
        husb = {norm(t.p[s]['surname']) for s in p['spouses']}
        names = [p['surname']] + [v for a, v in p['alias'].items() if a != norm(p['surname'])]
        given = re.sub(r'\s+', ' ', p['given'].replace('/', ' ')).strip()
        kinds = []
        for s in names:
            k = 'BIRTH' if birth and norm(birth) == norm(s) else 'MARRIED' if p['sex'] == 'F' and s and norm(s) in husb else None
            kinds.append((s, k))
        kinds.sort(key=lambda x: x[1] == 'MARRIED')
        for s, k in kinds:
            if not (given or s): continue
            w(1, 'NAME', f'{given} /{s}/'.strip() if s else given)
            if k: w(2, 'TYPE', k)
            if given: w(2, 'GIVN', given)
            if s: w(2, 'SURN', s)
        w(1, 'SEX', p['sex'] or 'U')
        ev = dict(p['events']); d = p['dates']; lo, hi = span(p)
        for tag in ('BIRT', 'BAPM', 'DEAT', 'BURI'):
            e = ev.get(tag)
            if e:
                w(1, tag); ok = g.date(2, e['date'], e['approx'])
                if e['place']: w(2, 'PLAC', place(e['place']))
                if not ok and not e['place']: g.L.pop(); w(1, tag, 'Y')
            elif tag == 'BIRT' and lo and link.DATES.match(d):
                w(1, tag); first = re.split(r'\s*[-–]\s*', d)[0].lstrip('x')
                bapt = ev.get('BAPM') and years(ev['BAPM']['date'])[-1] in (lo, lo+1)
                g.date(2, first, approx=bool(bapt))
            elif tag == 'DEAT' and lo and 'BURI' in ev: w(1, tag); w(2, 'DATE', 'BEF ' + date(ev['BURI']['date'])[0].split('AND ')[-1].replace('ABT ', '').replace('BEF ', '').replace('AFT ', ''))
            elif tag == 'DEAT' and lo and re.search(r'[-–]', d) and 'Present' not in d:
                last = re.split(r'\s*[-–]\s*', d)[-1]
                if not last.endswith('>'):
                    w(1, tag); g.date(2, last)
                elif lo < 1900: w(1, tag); g.date(2, last)          # last recorded then, and certainly dead since
        if p['stub'] and re.match(r'died|dead', d): w(1, 'DEAT', 'Y')
        for r in rows(p, 'Residence'):
            if r[0] == 'From' or len(r) < 3: continue
            a, b = years(r[0]), years(r[1])
            if not (a or b): continue
            w(1, 'RESI'); per = ' '.join(x for x in (f'FROM {a[0]}' if a else '', f'TO {b[-1]}' if b else '') if x)
            w(2, 'DATE', per)
            if not re.fullmatch(r'\d{4}\d{4}', r[0]+r[1]): w(3, 'PHRASE', f'{r[0]} to {r[1]}')
            w(2, 'PLAC', place(', '.join(x.strip(' ,') for x in r[2:])))
        if p.get('famc'):
            why = next(y for x, y in t.fam[p['famc']]['kids'] if x == i)
            w(1, 'FAMC', f'@{fid[p["famc"]]}@')
            if 'inferred' in why: w(2, 'NOTE', 'Parent link: ' + why)
        for f in fams.get(i, []): w(1, 'FAMS', f'@{f}@')
        w(1, 'REFN', i); w(2, 'TYPE', 'Preston Capes Genealogy'); w(1, 'UID', str(uuid.uuid5(NS, i)))
        if p['text']: w(1, 'NOTE', p['text'] + (f'\n(Dates given by Phil Harris: {d})' if d else ''))
        if p['stub']: w(1, 'NOTE', f"No entry of their own in the research; {p['why']}." + (f' Listed as: {d}' if d else '') + (f', {p["place"]}' if p.get('place') else ''))
        for s in p['sections']:
            if s['name'] in FULLSEC or not s['rows']: continue
            w(1, 'NOTE', s['name'] + ':\n' + '\n'.join(' | '.join(r) for r in s['rows']))
        for title, repo, page in citations(p):
            if repo: repos.setdefault(repo, f'REPO{len(repos)+1:04d}')
            sid = srcs.setdefault((title, repo), f'SRC{len(srcs)+1:04d}')
            w(1, 'SOUR', f'@{sid}@')
            if page: w(2, 'PAGE', page)
        data.append(dict(id=i, surname=p['surname'], given=p['given'], names=[dict(surname=s, type=k) for s, k in kinds], dates=d, sex=p['sex'], hasEntry=not p['stub'],
                         basis=p.get('why'), biography=p['text'], events=p['events'], sections=p['sections'], childOf=p.get('famc') and fid[p['famc']], partnerIn=fams.get(i, [])))
    fdata = []
    for k, f in t.fam.items():
        w(0, 'FAM', xref=fid[k])
        ms = f['marriages']
        if k[0] and k[1] and ms:
            best = max(ms, key=lambda m: (bool(m['date']), len(m['date'] or ''), bool(m['place'])))
            pl = best['place'] or next((m['place'] for m in ms if m['place'] and m['date'] == best['date']), None)
            if best['date'] or pl:
                w(1, 'MARR')
                if best['date']: g.date(2, best['date'], best['approx'])
                if pl: w(2, 'PLAC', place(pl))
            else: w(1, 'MARR', 'Y')
            lic = next((m['licdate'] for m in ms if m['licdate']), None)
            if lic: w(1, 'MARL'); g.date(2, lic)
        if k[0]: w(1, 'HUSB', f'@{k[0]}@')
        if k[1]: w(1, 'WIFE', f'@{k[1]}@')
        kids = sorted(f['kids'], key=lambda c: (years(t.p[c[0]]['dates']) or [9999])[0])
        for c, _ in kids: w(1, 'CHIL', f'@{c}@')
        fdata.append(dict(id=fid[k], husband=k[0], wife=k[1], marriages=ms, evidence=f['evidence'], children=[dict(id=c, evidence=y) for c, y in kids]))
    for (title, repo), sid in srcs.items():
        w(0, 'SOUR', xref=sid); w(1, 'TITL', title)
        if repo: w(1, 'REPO', f'@{repos[repo]}@')
    for repo, rid in repos.items(): w(0, 'REPO', xref=rid); w(1, 'NAME', repo)
    w(0, 'TRLR')
    for n in range(len(g.L)-1):     # an event with no date or place still has to say it happened
        if re.fullmatch(r'1 (BIRT|BAPM|DEAT|BURI|MARR|MARL)', g.L[n]) and not g.L[n+1].startswith('2'): g.L[n] += ' Y'
    ids = re.findall(r'^0 @(\w+)@', '\n'.join(g.L), re.M); assert len(ids) == len(set(ids)), 'duplicate record ids'
    (OUT/'preston-capes.ged').write_text('\ufeff' + '\n'.join(g.L) + '\n', encoding='utf8')
    (OUT/'people.json').write_text(json.dumps(dict(people=data, families=fdata), ensure_ascii=False, indent=1), encoding='utf8')
    nm = lambda i: f"{t.p[i]['given']} {t.p[i]['surname']} {t.p[i]['dates']}".strip() if i in t.p else ''
    # consistency test independent of how the link was made
    ok = bad = 0; ex = []; odd = []
    for p in t.p.values():
        if p.get('famc') and p['parents'] and p['parents']['b'] and all(p['famc']):
            h, m = (t.p[x] for x in p['famc']); q = p['parents']
            if link.compat(h['given'], q['a']) and link.compat(m['given'], q['b']): ok += 1
            else:
                bad += 1
                from difflib import SequenceMatcher as SM
                if min(SM(None, q['a'].lower(), h['given'].lower()).ratio(), SM(None, q['b'].lower(), m['given'].lower()).ratio()) < .7: odd.append(('linked parents differ from biography', p['id'], f"biography says {q['a']} and {q['b']}; listed by '{h['id']}' and '{m['id']}'"))
                ex.append((p['id'], q['a'], q['b'], nm(h['id']), nm(m['id'])))
    link.review.extend(odd)
    with open(OUT/'review.csv', 'w', newline='', encoding='utf-8-sig') as fh:
        c = csv.writer(fh); c.writerow(['Issue', 'ID', 'Person', 'Detail'])
        for k, i, d in sorted(set(link.review)): c.writerow([k, i, nm(i), re.sub(r"'([A-Z]\d{4,5})'", lambda m: f"{m[1]} {nm(m[1])}", d)])
    print('people', len(data), 'families', len(fdata), 'sources', len(srcs), 'review', len(set(link.review)))
    print('linked parents agree with biography', ok, 'disagree', bad, *ex[:0], sep='\n ')
    dd = [f for f in t.fam.values() if len({m['by'] for m in f['marriages'] if m['date']}) > 1]
    print('couples where both give a date', len(dd), 'same year', sum(len({years(m['date'])[0] for m in f['marriages'] if m['date']}) == 1 for f in dd))
if __name__ == '__main__': main()
