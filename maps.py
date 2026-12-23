"""Maps of the parish and village, drawn at build time from map-data/. No outside map service is used by visitors."""
import csv, html, json, math
from pathlib import Path
D = Path(__file__).resolve().parent / 'map-data'
e = lambda s: html.escape(str(s), quote=True)
BASE = json.loads((D/'basemap.json').read_text())

def grid_to_latlon(E, N):
    """British National Grid to WGS84: inverse Transverse Mercator on Airy 1830, then the OS Helmert shift (good to about 5 m)."""
    a, b, F0, la0, lo0, N0, E0 = 6377563.396, 6356256.909, .9996012717, math.radians(49), math.radians(-2), -100000, 400000
    e2, n = 1 - b*b/(a*a), (a-b)/(a+b); la, M = la0, 0
    while True:
        la += (N - N0 - M)/(a*F0); d, s = la-la0, la+la0
        M = b*F0*((1+n+5/4*n**2+5/4*n**3)*d - (3*n+3*n**2+21/8*n**3)*math.sin(d)*math.cos(s) + (15/8*n**2+15/8*n**3)*math.sin(2*d)*math.cos(2*s) - 35/24*n**3*math.sin(3*d)*math.cos(3*s))
        if abs(N - N0 - M) < 1e-5: break
    nu = a*F0/math.sqrt(1-e2*math.sin(la)**2); rho = a*F0*(1-e2)/(1-e2*math.sin(la)**2)**1.5; h2 = nu/rho-1; t, c, x = math.tan(la), 1/math.cos(la), E-E0
    f = la - t/(2*rho*nu)*x**2 + t/(24*rho*nu**3)*(5+3*t*t+h2-9*t*t*h2)*x**4
    g = lo0 + c/nu*x - c/(6*nu**3)*(nu/rho+2*t*t)*x**3 + c/(120*nu**5)*(5+28*t*t+24*t**4)*x**5
    v = a/math.sqrt(1-e2*math.sin(f)**2); X, Y, Z = v*math.cos(f)*math.cos(g), v*math.cos(f)*math.sin(g), (1-e2)*v*math.sin(f)
    s, rx, ry, rz = 1-20.4894e-6, *(math.radians(q/3600) for q in (.1502, .2470, .8421))
    X, Y, Z = 446.448+s*X-rz*Y+ry*Z, -125.157+rz*X+s*Y-rx*Z, 542.060-ry*X+rx*Y+s*Z
    a, b = 6378137, 6356752.3142; e2 = 1-b*b/(a*a); p = math.hypot(X, Y); f = math.atan2(Z, p*(1-e2))
    for _ in range(6): f = math.atan2(Z + e2*a/math.sqrt(1-e2*math.sin(f)**2)*math.sin(f), p)
    return math.degrees(f), math.degrees(math.atan2(Y, X))

def places():
    out = {}
    for r in csv.DictReader(open(D/'places.csv', encoding='utf8')):
        r['lat'], r['lon'] = grid_to_latlon(float(r['easting']), float(r['northing'])) if r['easting'] else (float(r['lat']), float(r['lon']))
        r['ref'] = f"SP {int(r['easting'])-400000:05d} {int(r['northing'])-200000:05d}" if r['easting'] else ''
        out[(r['house'], r['village'])] = r
    return out

def groups(houses, hurl):
    """One marker for each position; several house names can share it."""
    pl = places(); missing = [k for k in pl if k not in houses]
    if missing: raise SystemExit(f'places.csv names houses that are not in the research: {missing}')
    g = {}
    for k, r in pl.items(): g.setdefault((round(r['lat'], 5), round(r['lon'], 5)), []).append(k)
    out = []
    for (la, lo), ks in g.items():
        ks.sort(key=lambda k: -len({x[0]['id'] for x in houses[k]}))
        names = list(dict.fromkeys(k[0] for k in ks))
        out.append(dict(lat=la, lon=lo, keys=ks, label=names[0] if len(names) < 3 else 'Bramley Cottage row', n=len({x[0]['id'] for k in ks for x in houses[k]}), url=hurl(ks[0])))
    out.sort(key=lambda m: (-m['lat'], m['lon']))
    for i, m in enumerate(out, 1): m['i'] = i
    return out

def draw(ms, box, w, cls, label, scale, places_=(), only=None, inset=None, side={}):
    la0, la1, lo0, lo1 = box; k = math.cos(math.radians((la0+la1)/2)); h = round(w*(la1-la0)/((lo1-lo0)*k)); narrow = w < 500; big = scale >= 1000
    X = lambda lo: (lo-lo0)/(lo1-lo0)*w
    Y = lambda la: (la1-la)/(la1-la0)*h
    def path(g, z=False):
        return 'M' + 'L'.join(f'{X(b):.1f} {Y(a):.1f}' for a, b in g) + ('z' if z else '')
    seen = lambda g: any(la0-.002 < a < la1+.002 and lo0-.003 < b < lo1+.003 for a, b in g)
    u = cls + ('p' if big else 'v'); f = .6 if narrow else 1; o = [f'<clipPath id="{u}"><rect width="{w}" height="{h}" rx="4"/></clipPath><g clip-path="url(#{u})"><rect width="{w}" height="{h}" fill="#f7faf4"/>']
    o.append(f'<path fill="#c9e2b8" d="{"".join(path(g, True) for _, g in BASE["woods"] if seen(g))}"/>')
    o.append(f'<path fill="none" stroke="#8dbcd6" stroke-width="{1.5*f}" d="{"".join(path(g) for g in BASE["water"] if seen(g))}"/>')
    o.append(f'<path fill="none" stroke="#a9b5a8" stroke-width="{1.5*f}" stroke-dasharray="{5*f} {4*f}" d="{"".join(path(g) for g in BASE["paths"] if seen(g))}"/>')
    r = ''.join(path(g) for _, g in BASE['roads'] if seen(g)); rw = (4 if big else 11)*f
    o.append(f'<path fill="none" stroke="#a5743f" stroke-linejoin="round" stroke-width="{rw+2*f}" d="{r}"/><path fill="none" stroke="#fbe3bd" stroke-linejoin="round" stroke-width="{rw}" d="{r}"/>')
    o.append(f'<path fill="#b9b3a6" d="{"".join(path(g, True) for g in BASE["buildings"] if seen(g))}"/>')
    if inset: a, b, c, d = inset; o.append(f'<rect x="{X(c):.1f}" y="{Y(b):.1f}" width="{X(d)-X(c):.1f}" height="{Y(a)-Y(b):.1f}" fill="none" stroke="#17261f" stroke-width="1.5"/>')
    for t, a, b, an in places_: o.append(f'<text class="pl" x="{X(b):.1f}" y="{Y(a):.1f}" text-anchor="{an}">{e(t)}</text>')
    if not big:                         # street names along the longest straight run of each street
        for street in ('High Street', 'Church Way', 'Old Forge Lane', 'Charwelton Road'):
            runs = [(math.hypot(X(q[1])-X(p[1]), Y(q[0])-Y(p[0])), p, q) for n, g in BASE['roads'] if n == street for p, q in zip(g, g[1:]) if all(la0 < a < la1 and lo0 < b < lo1 for a, b in (p, q))]
            if not runs or narrow: continue
            top = street == 'Church Way'; _, p, q = max(runs, key=lambda t: abs(X(t[2][1])-X(t[1][1])) if top else t[0]); x, y = (X(p[1])+X(q[1]))/2, (Y(p[0])+Y(q[0]))/2; ang = math.degrees(math.atan2(Y(q[0])-Y(p[0]), X(q[1])-X(p[1]))); ang = (ang + 90) % 180 - 90
            o.append(f'<text class="st" transform="translate({x:.1f} {y:.1f}) rotate({ang:.1f})" y="{-12 if top else 20}" text-anchor="middle">{street}</text>')
    pos = {m['i']: [X(m['lon']), Y(m['lat'])] for m in ms if not only or only(m)}
    for _ in range(60 if narrow else 0):   # on small screens nudge numbered markers apart so each can be read and tapped
        for i in pos:
            for j in pos:
                if i < j:
                    dx, dy = pos[j][0]-pos[i][0], pos[j][1]-pos[i][1]; dist = math.hypot(dx, dy) or .1
                    if dist < 22:
                        push = (22-dist)/2/dist; pos[i][0] -= dx*push; pos[i][1] -= dy*push; pos[j][0] += dx*push; pos[j][1] += dy*push
    for m in ms:
        if only and not only(m): continue
        x, y = pos[m['i']]; R = 10.5 if narrow else 6 + math.sqrt(m['n'])*.8
        s = side.get(m['label'], 'r'); tx, an = (x+R+6, 'start') if s == 'r' else (x-R-6, 'end')
        o.append(f'<a href="{m["url"]}" aria-label="{e(m["label"])}, {m["n"]} residents"><title>{e(m["label"])}: {m["n"]} recorded residents</title><circle cx="{x:.1f}" cy="{y:.1f}" r="{R:.1f}"/>'
                 + (f'<text class="no" x="{x:.1f}" y="{y+4.5:.1f}" text-anchor="middle">{m["i"]}</text>' if narrow else f'<text class="nm" x="{tx:.1f}" y="{y+5:.1f}" text-anchor="{an}">{e(m["label"])}</text>') + '</a>')
    m_px = w/((lo1-lo0)*k*111320); L = scale*m_px
    o.append(f'</g><path d="M14 {h-16}v5h{L:.1f}v-5" fill="none" stroke="#17261f" stroke-width="1.5"/><text class="sc" x="{20+L:.1f}" y="{h-10}">{"1 km" if scale == 1000 else f"{scale} m"}</text>')
    return f'<svg class="{cls} map" viewBox="0 0 {w} {h}" role="group" aria-label="{e(label)}">{"".join(o)}</svg>'

PARISH, VILLAGE = (52.1725, 52.1965, -1.1925, -1.1235), (52.1857, 52.1899, -1.16515, -1.1560)
inside = lambda m: VILLAGE[0] < m['lat'] < VILLAGE[1] and VILLAGE[2] < m['lon'] < VILLAGE[3]
SIDE = dict.fromkeys(['Forge Cottage', 'The Wilderness', 'Falcon Cottage', 'Danecot', 'Village Farm', 'Tunningham Farm'], 'l')
def banner():
    """The strip of map on the home page."""
    v = [('Preston Capes', 52.1876, -1.1541, 'start'), ('Little Preston', 52.1829, -1.1432, 'middle')]
    lab = 'Map of the countryside around Preston Capes and Little Preston'
    return ('<figure class="banner"><a href="/houses/" aria-label="See the maps of houses and farms">' + draw([], (52.1797, 52.1907, -1.1925, -1.1235), 1000, 'wide', lab, 1000, places_=v)
            + draw([], (52.1797, 52.1907, -1.1715, -1.1335), 360, 'narrow', lab, 1000, places_=v)
            + '</a><figcaption><a href="/houses/">See who lived in each house</a>. Map © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>.</figcaption></figure>')
def section(houses, hurl):
    ms = groups(houses, hurl); mk = lambda box, lab, sc, **q: draw(ms, box, 1000, 'wide', lab, sc, side=SIDE, **q) + draw(ms, box, 360, 'narrow', lab, sc, side=SIDE, **q)
    villages = [('Preston Capes', 52.1905, -1.1606, 'middle'), ('Little Preston', 52.1829, -1.1432, 'middle')]
    li = ''.join(f'<li value="{m["i"]}">' + ', '.join(f'<a href="{hurl(k)}">{e(k[0])}</a>' + (f' ({k[1]})' if sum(j[0] == k[0] for j in m['keys']) > 1 else '') + f' <span>{len({x[0]["id"] for x in houses[k]})}</span>' for k in m['keys']) + '</li>' for m in ms)
    body = (f'<section id="map"><h2>The village</h2>' + mk(VILLAGE, 'Map of Preston Capes village with houses', 100, only=inside)
            + '<h2>The parish</h2>' + mk(PARISH, 'Map of Preston Capes parish with outlying farms', 1000, only=lambda m: not inside(m), inset=VILLAGE, places_=villages)
            + '<p class="note mapnote"><span class="wideonly">Larger circles had more recorded residents. </span>Choose a circle to see who lived there. The maps show today’s roads, woods and streams. A house name can move from one building to another over the years, so treat the positions as a guide. Base map © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>.</p>'
            + f'<h2>Houses on the maps</h2><ol class="names wide placed">{li}</ol></section>')
    return body, {k for m in ms for k in m['keys']}
def where(k):
    r = places().get(k)
    if not r: return '<p class="note">Its position is not known. If you know where it stood, please <a href="/about/">get in touch</a>.</p>'
    return f'<p class="note">{e(r["note"])} {"Grid reference " + r["ref"] + ". " if r["ref"] else ""}<a href="/houses/#map">See the map</a>. Source: <a href="{e(r["url"])}">{e(r["source"])}</a>.</p>'
