"""Find the PDF page of each person's original entry. Writes output/pdf-pages.json. Needs pdftotext (brew install poppler).

References number the entries in document order, so names are matched in that order. Entries whose names differ
between the PDF and the Word file (they are different editions) are given a page only when the wording, or a very
similar name with the same surname, is found there. The rest get no page number, and the site links to the whole PDF."""
import collections as C, difflib, json, re, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
norm = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())
people = C.defaultdict(list)
for p in json.loads((HERE/'output/people.json').read_text(encoding='utf8'))['people']:
    if p['hasEntry']: people[p['id'][0]].append(p)

pages, how = {}, C.Counter()
for letter, ps in sorted(people.items()):
    ps.sort(key=lambda p: p['id'])
    text = subprocess.run(['pdftotext', '-layout', str(HERE.parent/f'assets/ABC-PDFs/{letter}.pdf'), '-'], capture_output=True, check=True).stdout.decode('utf8').split('\f')
    flat = [norm(t) for t in text]
    heads = [(norm(m[1]), n) for n, t in enumerate(text, 1) for line in t.splitlines()
             if (m := re.match(r'\s{0,3}(\S.*?)(?:\s{2,}(.*))?$', line)) and not (m[2] or '').startswith('see ')]
    want = [norm(p['surname'] + p['given']) for p in ps]
    known = set(want); every = heads; heads = [h for h in heads if h[0] in known]
    found = {}
    for b in difflib.SequenceMatcher(None, want, [h[0] for h in heads], autojunk=False).get_matching_blocks():
        for i in range(b.size): found[b.a + i] = heads[b.b + i][1]
    for i, p in enumerate(ps):
        lo = max((found[j] for j in found if j < i), default=1); hi = min((found[j] for j in found if j > i), default=len(text))
        bio = norm(p['biography'])[:60]
        said = [n for n in range(1, len(flat) + 1) if len(bio) >= 30 and bio in flat[n-1]]
        near = [n for n in said if lo <= n <= hi]
        if i in found:
            n = found[i]
            if near and n not in said and n + 1 not in said: n = near[0]   # a namesake was matched; trust the wording
            pages[p['id']] = n; how['name'] += 1
        elif near: pages[p['id']] = near[0]; how['wording'] += 1
        else:
            alike = [(difflib.SequenceMatcher(None, want[i], h).ratio(), n) for h, n in every if lo <= n <= hi and h.startswith(norm(p['surname'])) and h not in known]
            if alike and max(alike)[0] >= .85: pages[p['id']] = max(alike)[1]; how['similar name'] += 1
            else: how['no page'] += 1
(HERE/'output/pdf-pages.json').write_text(json.dumps(dict(sorted(pages.items())), indent=0) + '\n', encoding='utf8')
print(dict(how))
