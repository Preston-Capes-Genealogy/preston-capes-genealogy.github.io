"""Read Phil Harris's Word files into plain records. Interprets layout only; draws no family conclusions."""
import html, re, subprocess
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / 'Surnames'   # the Surnames repo, cloned beside this one
YEAR = r'\d{4}(?:/\d{1,4})?'
DATES = re.compile(rf'^x?[<>~]*\s*{YEAR}|^Between \d{{4}}')
PART = r"(?:(?:de la|de le|de|le|la|van|von|du|atte|del) )?"
SUR = PART + r"(?:Mc|Mac|O['’]|D['’]|Fitz)?[A-ZÀ-Þ][A-ZÀ-Þ'’]+(?:-[A-ZÀ-Þ'’]+)*(?: [A-ZÀ-Þ][A-ZÀ-Þ'’\-]+)*"
HEAD = re.compile(rf"^({SUR})(?:\s*\(.*?\))?(?:\s*[,.]\s*(.*))?$")

def paragraphs(letter):
    out = subprocess.run(['textutil', '-convert', 'html', '-stdout', str(SRC / f'{letter}.doc')],
                         capture_output=True, check=True).stdout.decode('utf8')
    for p in re.findall(r'<p[^>]*>(.*?)</p>', out, re.S):
        bold = bool(re.match(r'\s*(<span[^>]*>\s*</span>)?\s*<b>', p))
        t = html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'<br\s*/?>', ' ', p)))
        t = re.sub(r'DATE\s*\\@\s*"[^"]*"\s*', '', t).replace('\xa0', ' ').replace('\n', ' ')
        t = re.sub(r'[\u2028\u2029\x00-\x08\x0b-\x1f\x7f-\x9f]', ' ', t)
        yield bold, t.rstrip()

def cells(t):
    return [re.sub(r'\s+', ' ', c).strip() for c in t.split('\t') if c.strip()]

def parse():
    people, sees, odd = [], [], []
    for letter in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
        cur, sec, n = None, None, 0
        for bold, t in paragraphs(letter):
            c = cells(t)
            if not c: continue
            m = HEAD.match(c[0]) if bold else None
            if bold and not m and len(c) > 1 and DATES.match(c[-1].strip('[]')) or bold and len(c) == 2 and c[1].startswith('[Early'):
                m = re.match(rf'^({SUR}) ([A-Z][a-z].*)$', c[0]) or re.match(r'^()([A-Z][a-z]+)$', c[0])  # comma or surname missing
            see = len(c) > 1 and c[1].startswith('see ')
            if m and (see or (len(c) > 1 and (DATES.match(c[-1]) or c[-1].startswith('['))) or (m[2] and not c[0].endswith(':') and len(c) == 1)):
                name = dict(surname=m[1].strip(), given=(m[2] or '').strip())
                if see:
                    sees.append(dict(**name, target=c[1][4:].strip(), dates=c[2] if len(c) > 2 else ''))
                    cur = None
                    continue
                n += 1
                cur = dict(id=f'{letter}{n:04d}', **name, dates=c[-1] if len(c) > 1 else '', bio=[], sections=[])
                people.append(cur); sec = None
                continue
            if bold and len(t.strip()) > 1: odd.append((letter, t))
            if not cur: continue
            m = re.match(r'^([A-Z][A-Za-z ]{2,40}):\s*(.*)$', t)
            if not m and len(c) == 1 and c[0] in ('Residence', 'Children', 'Sources', 'Parish Offices', 'Administration', 'Named Beneficiary', 'Will', 'Probate', 'Memorial'):
                m = re.match(r'(.*)()', c[0])  # section heading typed without its colon
            if m and len(m[1].split()) <= 4:
                sec = dict(name=m[1].strip(), rows=[]); cur['sections'].append(sec)
                if m[2]: sec['rows'].append(cells(m[2]))
            elif sec: sec['rows'].append(c)
            else: cur['bio'].append(' '.join(c))
    return people, sees, odd

def rows(p, name):
    return [r for s in p['sections'] if s['name'] == name for r in s['rows']]

if __name__ == '__main__':
    import collections as C
    P, S, O = parse()
    print(len(P), len(S)); print(*O, sep='\n')
    print([ (p['id'],p['surname'],p['given']) for p in P if not p['dates']])
    print(C.Counter(s['name'] for p in P for s in p['sections']).most_common(60))
    bad = [(p['id'], r) for p in P for r in rows(p,'Children') if not HEAD.match(r[0]) or ',' not in r[0]]
    print(len(bad), bad[:40])
    print('see without target', [s for s in S if ',' not in s['target']][:20])
    src=C.Counter(r[0] for p in P for r in rows(p,'Sources')); print(len(src), src.most_common(40))
    rep=C.Counter(re.split(r' - ',r[1])[0] for p in P for r in rows(p,'Sources') if len(r)>1); print(len(rep), rep.most_common(30))
    print(C.Counter(len(r) for p in P for r in rows(p,'Residence')), [r for p in P for r in rows(p,'Residence') if len(r) not in(2,3)][:15])
    par=[' '.join(p['bio']) for p in P]
    print(*[b[:130] for b in par if re.search(r'\b(son|daughter|twin|child)\b',b[:60]) and not re.match(r"The (natural |eldest |youngest )?(son|daughter) of ",b)][:40],sep='\n')
