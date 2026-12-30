"""Builds data/zme (airspace.json, positions.json, ownership/default.json).

Inputs: tools/src (with the HSV and LIT position airspace) and a ZME Airspace Explorer checkout (SOP split rules, region pieces,
BNA/M03/FSM position airspace).
Usage: python tools/build.py <airspace-explorer path>      Requires shapely >= 2.1.
"""
import json, math, re, sys
from pathlib import Path
import shapely
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union

HERE = Path(__file__).parent
EXP = Path(sys.argv[1])
load = lambda p: json.loads(Path(p).read_text(encoding='utf8'))

# ── coordinates ──
def dec(s):
    v = s.lstrip('-')
    v = int(v[:-4]) + int(v[-4:-2]) / 60 + int(v[-2:]) / 3600
    return -v if s[0] == '-' else v
def dms(v, width):
    t = round(abs(v) * 3600)
    return ('-' if v < 0 else '') + f'{t // 3600:0{width}d}{t // 60 % 60:02d}{t % 60:02d}'
def poly(points): return Polygon([(dec(b), dec(a)) for a, b in points]).buffer(0)
def points(ring):
    out = []
    for x, y in ring:
        p = [dms(y, 2), dms(x, 3)]
        if not out or out[-1] != p: out.append(p)
    return out[:-1] if out[0] == out[-1] else out

src = load(HERE / 'src' / 'airspace.json')
airspace, airports = src['airspace'], src['airports']
# ── ZME Center SOP V1.3 split rules (explorer src/sectors.ts) ──
LO, HI, UH = 'LO', 'HI', 'UH'
AREA = {s + k: a for a, by in {
    1: {LO: '05 07', HI: '25 26', UH: '33 34'}, 2: {LO: '03 04', HI: '22 27', UH: '19 35'},
    3: {LO: '01 02', HI: '21 28 44', UH: '20 44'}, 4: {LO: '15 65 66 67', HI: '45 46', UH: '43'},
    5: {LO: '41 40 60', HI: '62 63', UH: '61'}, 6: {LO: '12 13 14 42', HI: '30 31', UH: '32'}}.items()
    for s, ids in by.items() for k in ids.split()}
WAYS = {  # area 1..6: 4-way, 3-way, 2-way owners; then the stratum primary
    LO: (['05 01 01 15 05 13', '05 01 01 15 05 05', '05 15 15 15 05 05'], '05'),
    HI: (['63 22 22 45 63 31', '63 22 22 45 63 45', '63 22 22 22 63 63'], '22'),
    UH: (['33 20 20 32 61 32', '33 20 20 32 33 32', '33 20 20 20 33 33'], '33')}
COMBINED = {'NW': ['22'] * 3, 'CW': ['44', '22', '22'], 'SW': ['44', '46', '22'], 'SE': ['46', '46', '63'], 'NE': ['63'] * 3}
STRATUM = {}
for k in AREA: STRATUM.setdefault(k[2:], k[:2])  # 44 is HI first

pieces = [(f['properties'], shape(f['geometry'])) for f in load(EXP / 'public/data/pieces.geojson')['features']]
regions = {f['properties']['region']: shape(f['geometry']).buffer(0) for f in load(EXP / 'public/data/regions.geojson')['features']}
def most(pairs):
    t = {}
    for k, a in pairs:
        if k: t[k] = t.get(k, 0) + a
    return max(t, key=t.get) if t else None
def uniq(*ls): return list(dict.fromkeys(x for l in ls for x in l))

HI_OF = {p['pid']: p['sector'] for p, _ in pieces if p['stratum'] == HI}
def mine(s, k):
    k = '40' if k == '60' else k  # 60 lies under 40
    return [(p, g) for p, g in pieces if (p['stratum'], p['sector']) == (s, k)]
def region(s, k): return most((p['region'], g.area) for p, g in mine(s, k))
def over(k, s): return most((HI_OF.get(p['hi']), g.area) for p, g in mine(s, k))
def under(k, s): return most((p['sector'], g.area) for p, g in pieces if p['stratum'] == s and HI_OF.get(p['hi']) == k)
def ways(s, k): return [w.split()[AREA[s + k] - 1] for w in WAYS[s][0]]

def own_chain(s, k): return uniq([k], ways(s, k), [WAYS[s][1]])
def blend(hi, reg):
    """HI owner chain with the combined owners worked in: they only differ from the HI ones where 22/63/46/44 are open."""
    w, c = ways(HI, hi), COMBINED[reg]
    return uniq([hi], c[:2], w, ['22'], c) if w[0] == '22' else uniq([hi], w[:2], c, w[2:], ['22'])
def hi_chain(k): return blend(k, region(HI, k))
ALL = uniq(['22', '63', '46', '44', '05', '15', '13', '01', '45', '31', '33', '20', '32', '61'], sorted(STRATUM))
def chain(k):
    s = STRATUM[k]
    if s == HI: c = uniq(hi_chain(k), own_chain(UH, under(k, UH)), own_chain(LO, under(k, LO)))
    else: c = uniq(own_chain(s, k), blend(over(k, s), region(s, k)))
    return uniq(c, ALL)  # one position alone online works all of ZME

center = {k: chain(k) for k in airspace if k in STRATUM}

# ── positions ──
crc = load(HERE / 'src' / 'frequencies.json')  # frequencies, from CRC ZME.json
PALETTE = ['#0a84ff', '#34c759', '#af52de', '#ff9f0a', '#30b0c7', '#ff6482', '#5e5ce6', '#ac8e68', '#ffd60a', '#64d2ff']
geom = {k: unary_union([poly(s['points']) for s in a['sectors']]) for k, a in airspace.items()}
together = [{'22', '63', '46', '44'}, {'05', '15', '13', '01'}, {'22', '63', '45', '31'}, {'33', '20', '61', '32'}]
colour = {}
for k in ALL:
    near = {j for j in colour if any({j, k} <= t for t in together)
            or (STRATUM[j] == STRATUM[k] or '44' in (j, k)) and geom[j].buffer(.02).intersects(geom[k])}
    free = [c for c in PALETTE if c not in {colour[j] for j in near}]
    colour[k] = min(free, key=lambda c: list(colour.values()).count(c))
positions = {k: {'callsign': 'Memphis Center', 'frequency': crc[f'MEM_{k}_CTR'], 'type': 'CTR', 'pre': ['MEM'],
                 'colours': [{'hex': colour[k]}]} for k in sorted(STRATUM)}

# ── TRACON position airspace ──
WHITE = [{'hex': '#ffffff'}]
TINTS = ['#ffffff', '#ffb3ba', '#bae1ff', '#baffc9', '#ffffba', '#e0bbff', '#ffd9a8']
RUNWAYS = {'BNA': ('KBNA', {'N': '02', 'S': '20', '13': '13', '31': '31'}), 'M03': ('KMEM', {'N': '36', 'S': '18'}),
           'FSM': ('KFSM', {'26': '26', '8': '08'}), 'HSV': ('KHSV', {'S': '18', 'N': '36'}), 'LIT': ('KLIT', {'N': '04', 'S': '22'})}
CATCH_ALL = {'BNA': [('BNAAPP', 'Approach', 'APP'), ('BNADEP', 'Departure', 'DEP')], 'M03': [('M03APP', 'Approach', 'APP'), ('M03DEP', 'Departure', 'DEP')],
             'FSM': [('FSMAPP', 'Approach', 'APP')], 'HSV': [('HSVAPP', 'Approach', 'APP')], 'LIT': [('LITAPP', 'Approach', 'APP')]}
ownership = {k: v for k, v in center.items()}
lo_ref = {k: unary_union([g for p, g in mine(LO, k)]) for k in center if STRATUM[k] == LO and k != '60'}
def center_for(tracon):
    g = geom[tracon]
    low = most((k, r.intersection(g).area) for k, r in lo_ref.items())
    reg = most((r, x.intersection(g).area) for r, x in regions.items())
    c = uniq(own_chain(LO, low), COMBINED[reg], center[low])
    print(f'{tracon}: under LO {low}, region {reg}: {c[:8]}')
    return c

def one_per_level(layers):
    """Explorer layerAt(): where layers overlap the higher floor wins, then the narrower; a hole belongs to the layer below."""
    cuts = sorted({v for l in layers for v in (l[2], l[3] + 1)})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        inside = [l for l in layers if l[2] <= a and l[3] >= b - 1]
        l = min(inside, key=lambda l: (-l[2], l[3])) if inside else max((l for l in layers if l[3] < a), key=lambda l: l[3])
        if out and out[-1][:2] == l[:2]: out[-1][3] = b - 1
        else: out.append([l[0], l[1], a, b - 1])
    return out

def split(fid):
    home = HERE / 'src' / 'tracon' / fid
    if not home.exists(): home = EXP / 'airspace' / 'tracon' / fid
    f = load(home / 'facility.json')
    pid = {p['code']: fid + p['letter'] for p in f['positions']}
    dup = {}
    for i, p in enumerate(f['positions']):
        prefix, _, kind = p['callsign'].split('_')
        sig = (prefix, kind, p['freq'])
        if sig in dup:  # VATGlasses matches on prefix + type + frequency, so a shared frequency is one position
            print(f"{fid}: {p['callsign']} shares {p['freq']} with {dup[sig]}; not a position of its own"); pid[p['code']] = None; continue
        dup[sig] = p['callsign']
        positions[pid[p['code']]] = {'callsign': f"{f['short'] if fid != 'M03' else 'Memphis'} {'Departure' if kind == 'DEP' else 'Approach'}",
                                     'frequency': p['freq'], 'type': kind, 'pre': [prefix], 'colours': [{'hex': TINTS[i % len(TINTS)]}]}
    for key, word, kind in CATCH_ALL[fid]:  # bare or relief callsigns on another frequency
        assert key not in positions, key
        positions[key] = {'callsign': f"{f['short']} {word}", 'type': kind, 'pre': [p for p in f['prefixes'] if p != 'M03'], 'colours': WHITE}
    icao, cfgs = RUNWAYS[fid]
    airports[icao]['runways'] = list(cfgs.values())
    base, order = airspace[fid]['sectors'], [p['code'] for p in f['positions']]
    top, ctr = max(s['max'] for s in base), center_for(fid)
    # The enroute file's own TRACON shape is kept, per altitude slab, so nothing gaps or overlaps with the centre.
    cuts = sorted({s['min'] for s in base} | {s['max'] + 1 for s in base})
    slabs = [(a, b - 1, unary_union([poly(s['points']) for s in base if s['min'] <= a and s['max'] >= b - 1])) for a, b in zip(cuts, cuts[1:])]
    out = {}
    for c in f['configs']:
        faces = []
        for x in load(home / c['file'])['features']:
            layers = []
            for who, lo, hi in re.findall(r'(\S+) (SFC|\d+)-(\d+)', x['properties']['layers']):
                code, _, via = who.partition('>')
                layers.append([code, via, 0 if lo == 'SFC' else int(lo) - 4, int(hi) + 5])  # SOPs: the 500 ft above a layer stay with it
            faces.append((shape(x['geometry']).buffer(0), one_per_level(layers)))
        gs = shapely.coverage_simplify([g for g, _ in faces], .004)
        for a, b, area in slabs:
            for g, (_, layers) in list(zip(gs, faces)) :
                for code, via, lo, hi in layers:
                    hi2 = top if hi >= f['ceiling'] else hi
                    if max(a, lo) <= min(b, hi2):
                        out.setdefault((code, via), []).append([g.intersection(area), max(a, lo), min(b, hi2), cfgs[c['id']]])
            # Slivers between the two outlines, and anything a face leaves undelegated, go to the nearest face's position.
            levels = sorted({a, b + 1} | {v for _, ls in faces for l in ls for v in (l[2], l[3] + 1) if a < v <= b})
            for l0, l1 in zip(levels, levels[1:]):
                here = [(g, l) for g, (_, ls) in zip(gs, faces) for l in ls if l[2] <= l0 and (top if l[3] >= f['ceiling'] else l[3]) >= l1 - 1]
                rest = area.difference(unary_union([g for g, _ in here]).buffer(1e-7))
                for r in shapely.get_parts(rest):
                    if r.area < 2e-6 or not here: continue
                    g, l = max(here, key=lambda h: (h[0].buffer(.01).intersection(r).area, -h[0].distance(r)))
                    out.setdefault((l[0], l[1]), []).append([r, l0, l1 - 1, cfgs[c['id']]])
    del airspace[fid]
    def merged(items):
        """Same position, same band, same runway: one shape. Then the same shape in several configs: one block."""
        by = {}
        for g, lo, hi, r in items: by.setdefault((r, lo, hi), []).append(g)
        res = {}
        for (r, lo, hi), gs in by.items():
            u = unary_union([g.buffer(2e-5, join_style='mitre') for g in gs]).buffer(-2e-5, join_style='mitre')
            for p in shapely.get_parts(u):
                if p.geom_type != 'Polygon' or p.area < 5e-5: continue
                for q in on_grid(p): res.setdefault((lo, hi, json.dumps(points(q.exterior.coords))), []).append(r)
        return res
    for (code, via), items in out.items():
        key = (pid[code] or fid + next(p['letter'] for p in f['positions'] if p['code'] == code)) + (via and '-' + via)
        p = next(p for p in f['positions'] if p['code'] == code)
        airspace[key] = {'id': f"{f['short']} {p['name']}", 'group': 'APP', 'sectors': [
            {'min': lo, 'max': hi, **({'runways': [{'icao': icao, 'runway': rs}]} if len(rs) < len(cfgs) else {}), 'points': json.loads(pts)}
            for (lo, hi, pts), rs in sorted(merged(items).items(), key=lambda t: (t[0][0], t[1]))]}
        peers = [c for c in f['finals'] if c != code] if code in f['finals'] else []
        who = [pid[c] for c in uniq([code], peers, [via] if via else [], p['fallback'], order) if pid[c]]
        ownership[key] = uniq(who, [c[0] for c in CATCH_ALL[fid]], ctr)

def on_grid(p):
    """Whole-second polygons without holes, valid after rounding."""
    todo, out = [p], []
    while todo:
        for g in shapely.get_parts(shapely.set_precision(todo.pop(), 1 / 3600)):
            if g.geom_type != 'Polygon' or g.area < 2e-5: continue
            cut = no_holes(g)
            if len(cut) > 1: todo += cut; continue
            pts = points(g.exterior.coords)
            if poly(pts).area and Polygon([(dec(b), dec(a)) for a, b in pts]).is_valid: out.append(g)
            else: todo += list(shapely.get_parts(poly(pts).buffer(-1e-5).buffer(1e-5)))
    return out

def no_holes(p):
    """VATGlasses has no holes: cut a polygon through its first hole until none is left."""
    if not p.interiors: return [p]
    x = round(p.interiors[0].centroid.x * 3600) / 3600; a, b, c, d = p.bounds
    return [r for h in (shapely.box(a, b, x, d), shapely.box(x, b, c, d)) for q in shapely.get_parts(p.intersection(h)) if q.geom_type == 'Polygon' for r in no_holes(q)]

for fid in ('BNA', 'M03', 'FSM', 'HSV', 'LIT'): split(fid)
for k, name, pre in [('CBM', 'Columbus', 'CBM'), ('HOP', 'Campbell', 'HOP'),
                     ('JAN', 'Jackson', 'JAN'), ('NMM', 'Meridian', 'NMM')]:
    positions[k] = {'callsign': f'{name} Approach', 'type': 'APP', 'pre': [pre], 'colours': WHITE}
    ownership[k] = uniq([k], center_for(k))

# ── airports: towered fields only, each to the airspace over it ──
own_airports = load(HERE / 'src' / 'airports.json')
airports['KUTA']['pre'] = ['UTA']

callsigns = {'DEL': 'Clearance', 'RMP': 'Ramp', 'GND': 'Ground', 'TWR': 'Tower', 'APP': 'Approach', 'DEP': 'Departure'}
def inline(v):
    """One line, with the spacing used in the repository."""
    if isinstance(v, dict): return '{ ' + ', '.join(f'{json.dumps(k)}: {inline(x)}' for k, x in v.items()) + ' }'
    if isinstance(v, list): return '[' + ', '.join(map(inline, v)) + ']'
    return json.dumps(v, ensure_ascii=False)
def block(v, depth, tab, at=0):
    """Indented down to `depth` levels, inline below that."""
    if depth == 0 or not isinstance(v, (dict, list)) or not v: return inline(v)
    rows = [f'{json.dumps(k)}: {block(x, 0 if k == "runways" else depth - 1, tab, at + 1)}' for k, x in v.items()] if isinstance(v, dict) \
        else [block(x, depth - 1, tab, at + 1) for x in v]
    o, c = '{}' if isinstance(v, dict) else '[]'
    return o + '\n' + ',\n'.join(tab * (at + 1) + x for x in rows) + '\n' + tab * at + c
def write(name, parts, tab):
    path = HERE.parent / 'data' / 'zme' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    body = ',\n'.join(f'{tab}{json.dumps(k)}: {block(v, d, tab, 1)}' for k, (v, d) in parts.items())
    path.write_text('{\n' + body + '\n}\n', encoding='utf8', newline='\n')
write('airspace.json', {'airspace': (airspace, 5), 'groups': (src['groups'], 2), 'airports': (airports, 1)}, '    ')
write('positions.json', {'positions': (positions, 1), 'callsigns': ({k: {'': v} for k, v in callsigns.items()}, 2)}, '  ')
order = ['05 07 25 26 33 34 03 04 22 27 19 35 01 02 21 28 44 20 15 65 66 67 45 46 43 40 41 60 62 63 61 12 13 14 42 30 31 32'.split(), sorted(k for k in ownership if len(k) > 2)]
write('ownership/default.json', {'name': ('<b>Default</b>', 0), 'description': ('Supports 2, 3, or 4-way lateral split at combined level and for LO/HI/UH configurations. BNA, M03, FSM, HSV and LIT by position.', 0),
      'type': ('ownership', 0), 'airspace': ({k: ownership[k] for k in uniq(*order)}, 1), 'airports': (own_airports, 1)}, '  ')
print(len(airspace), 'airspaces', sum(len(a['sectors']) for a in airspace.values()), 'blocks', len(positions), 'positions')
