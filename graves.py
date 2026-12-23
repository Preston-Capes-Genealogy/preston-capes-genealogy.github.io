"""Churchyard plots, read from the memorial notes in Phil's research, and a plan of the churchyard redrawn from the one on the village website."""
import collections as C, csv, html, re
from pathlib import Path
PLAN = 'https://www.prestoncapes.org.uk/history/genealogy/graveyard-plan/'
LAST = 215          # highest plot number drawn on that plan
SHOW_PLAN = True    # False leaves out our redrawn plan and links to the village website's plan instead
FILE = Path(__file__).resolve().parent/'map-data/churchyard.csv'
SPOTS = {r['plot']: tuple(int(r[k]) for k in ('x', 'y', 'width', 'height')) for r in csv.DictReader(open(FILE))} if SHOW_PLAN else {}
e = lambda s: html.escape(str(s), quote=True)

def plots(p):
    """Plot codes for one person, such as ['205'] or ['D']."""
    out = []
    for s in p['sections']:
        if s['name'].lower().startswith('memorial'):
            for r in s['rows']: out += re.findall(r'\blocation (\w+) on the (?:chur?chyard plan|north wall of the church)', ' '.join(map(str, r)))
    return list(dict.fromkeys(out))

def spot(c):
    """The plan's code for one of Phil's: numbers are the same, and his letters A, B, C... follow the plan's C1, C2, C3..."""
    k = c if c.isdigit() else f'C{ord(c) - 64}' if len(c) == 1 and c.isalpha() else ''
    return k if k in SPOTS else ''

def note(p):
    o = ''
    for c in plots(p):
        where = f'plot {c} in Preston Capes churchyard' if c.isdigit() else f'the place marked {c} at Preston Capes church'
        if SHOW_PLAN and spot(c): see = f'<a href="/churchyard/#grave-{spot(c)}">See it on the plan</a>'
        elif not SHOW_PLAN and c.isdigit() and int(c) <= LAST: see = f'<a href="{PLAN}">See the plan</a> on the village website'
        else: see = f'<a href="/churchyard/#plot-{c}">See the churchyard list</a>'
        o += f'<p class="note">Memorial at {where}. {see}.</p>'
    return o

def draw(g):
    """Every plot on the plan. Those with someone recorded link to their row in the list."""
    who = {spot(c): (c, ps) for c, ps in g.items() if spot(c)}
    o = ['<path class="yard" d="M143 8H778V554H610V628H530V1176H376V1369H8z"/>',
         '<path class="walk" d="M282 587Q288 760 298 860Q308 960 335 1020L421 1176H455L374 1020Q341 940 331 860Q322 760 313 587z"/>',
         '<path class="church" d="M172 332H419V379H577V495H419V542H327V586H265V542H172V495H150V400H172z"/>']
    boxes = [(x-1, y-1, x+w+1, y+h+1) for x, y, w, h in SPOTS.values()] + [(263, 540, 267, 588), (325, 540, 329, 588), (170, 540, 267, 544), (170, 330, 421, 334), (417, 330, 421, 381), (417, 493, 421, 544)]
    hit = lambda b: sum(b[0] < q[2] and q[0] < b[2] and b[1] < q[3] and q[1] < b[3] for q in boxes) + 9*(b[0] < 146 - .0992*(b[1]-8) or b[2] > 776)
    for k, (x, y, w, h) in SPOTS.items():
        t = who[k][0] if k in who else k; tw, cx, cy = len(t)*6.6, x+w/2, y+h/2
        if w > 20 and h > 9: tx, ty, cls = cx, cy+4, 'in'
        else:
            opts = [(x+w+2+tw/2, cy), (x-2-tw/2, cy), (cx, y-6), (cx, y+h+7), (x+w+2+tw/2, y-3), (x+w+2+tw/2, y+h+3), (x-2-tw/2, y-3), (x-2-tw/2, y+h+3)]
            opts = {'136': [(cx-2, y+h+7)], '137': [(cx+2, y+h+17)], '138': [opts[0]]}.get(k, opts)   # four stones side by side
            tx, m = min(opts, key=lambda q: hit((q[0]-tw/2, q[1]-4.5, q[0]+tw/2, q[1]+4.5))); boxes.append((tx-tw/2, m-4.5, tx+tw/2, m+4.5)); ty, cls = m+4, 'out'
        shape = f'<circle cx="{cx}" cy="{cy}" r="{w/2}"/>' if k in ('31', '142') else f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="1.5"/>'
        text = f'<text class="{cls}" x="{tx:.1f}" y="{ty:.1f}">{t}</text>'
        if k in who:
            c, ps = who[k]; names = ', '.join(f"{p['given']} {p['surname']}" for p in ps)
            o.append(f'<a id="grave-{k}" class="g" href="#plot-{c}" aria-label="Plot {c}: {e(names)}"><title>Plot {c}: {e(names)}</title><rect class="tap" x="{x-4}" y="{y-3}" width="{w+8}" height="{h+6}"/>{shape}{text}</a>')
        else: o.append(f'<g class="g empty">{shape}{text}</g>')
    return f'<div class="yardwrap" tabindex="0" role="region" aria-label="Churchyard plan, scrolls sideways on small screens"><svg class="yardplan" viewBox="0 0 786 1377" role="group" aria-label="Plan of Preston Capes churchyard">{"".join(o)}<text class="lab" x="510" y="440">Church</text></svg></div>'

def body(P, link):
    g = C.defaultdict(list)
    for p in P.values():
        for c in plots(p): g[c].append(p)
    def table(cs):
        num = lambda c: f'<a href="#grave-{spot(c)}" aria-label="Plot {c} on the plan">{c}</a>' if SHOW_PLAN and spot(c) else c
        return '<table class="plots"><thead><tr><th>Plot</th><th>Who is named there</th></tr></thead><tbody>' + ''.join(
            f'<tr id="plot-{c}"><th scope="row">{num(c)}</th><td><ul>' + ''.join(f'<li>{link(p)}</li>' for p in sorted(g[c], key=lambda p: (p['surname'], p['given']))) + '</ul></td></tr>' for c in cs) + '</tbody></table>'
    nums = sorted((c for c in g if c.isdigit()), key=int); on = [c for c in nums if int(c) <= LAST]; off = nums[len(on):]; let = sorted((c for c in g if not c.isdigit()), key=lambda c: (len(c), c))
    n = len({p['id'] for ps in g.values() for p in ps})
    src = f'<a href="{PLAN}">churchyard plan</a> on the Preston Capes village website'
    check = 'The numbers come from the original records and appear to match the plan, but they have not been checked against the headstones.'
    top = (f'<section><h2>Plan</h2><p>Choose a coloured plot to see who is named there. Grey plots have nobody in the original records. <span class="swipe">Swipe sideways to see the rest of the plan.</span></p>{draw(g)}<p class="note">Redrawn from the {src}. {check}</p></section>' if SHOW_PLAN else '')
    return (f'<h1>Churchyard</h1><p class="sub">{n} people with a recorded memorial at the church of St Peter and St Paul</p>{top}'
        f'<section><h2>Numbered plots</h2><p>{"" if SHOW_PLAN else f"Find a plot number here, then look for it on the {src}. {check} "}Many people buried here have no recorded plot.</p>{table(on)}</section>'
        + (f'<section><h2>Memorials marked with letters</h2><p>Some memorials have letters instead of numbers, most of them inside the church. The plan uses C1, C2, C3 and so on, and these letters seem to follow the same order, so their places here are likely but not certain.</p>{table(let)}</section>' if let else '')
        + (f'<section><h2>Plots not on the plan</h2><p>The plan stops at {LAST}. Most of these are later burials.</p>{table(off)}</section>' if off else '')), n
