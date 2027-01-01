import sys, json, re, collections

SRC, MAP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
L = open(SRC, encoding='utf-8').read().split('\n')
h = L[0].rstrip('\r').split('\t')
R = [l.rstrip('\r').split('\t') for l in L[1:] if l.strip()]

MON = {'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6, 'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12}
NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
def month_col(text):
    """Month header -> (year, month), or None. Accepts Sep-26, Sept-26, Sep 26, September 2026, 2026-09, 09/2026."""
    t = text.strip()
    m = re.match(r'^([A-Za-z]+)\.?[\s-]+(\d{2}|\d{4})$', t)
    if m and m.group(1)[:3].lower() in MON:
        y = int(m.group(2)); return (y if y > 99 else 2000 + y, MON[m.group(1)[:3].lower()])
    m = re.match(r'^(\d{4})-(\d{1,2})(?:-\d{1,2})?$', t) or None
    if m and 1 <= int(m.group(2)) <= 12: return (int(m.group(1)), int(m.group(2)))
    m = re.match(r'^(\d{1,2})[./](\d{4})$', t)
    if m and 1 <= int(m.group(1)) <= 12: return (int(m.group(2)), int(m.group(1)))
    return None

cols, skipped, seen = [], [], set()
for i, m in enumerate(h[5:]):
    ym = month_col(m)
    if not ym:
        if m.strip(): skipped.append(m.strip())
        continue  # notes, empty or helper columns are ignored
    if ym in seen:
        skipped.append(m.strip() + ' (duplicate month)'); continue
    seen.add(ym)
    cols.append((ym[0], ym[1], 5 + i))
cols.sort()
if skipped: print('Columns ignored (not a month):', ', '.join(skipped))
months = [f"{NAMES[mo-1]} {yr}" for yr, mo, _ in cols]

# Europarty membership per party and month, from the party master sheet (data/party_db.tsv, optional).
# A row counts from its "Europarty Start" up to (not including) the month of its "Europarty End"; if no dated row
# covers a month, the undated row (the latest version first) is used. Parties without a Europarty are "unaffiliated".
import os
EP_ALIAS = {'pfe': 'Patriots.eu', 'patriots': 'Patriots.eu', '': 'unaffiliated', 'none': 'unaffiliated'}
def ep_norm(v):
    v = re.split(r'[;|,]', v or '')[0].strip()
    return EP_ALIAS.get(v.lower(), v)
def ep_date(t, end=False):
    t = (t or '').strip()
    m = re.match(r'^(\d{4})$', t)
    if m: return (int(m.group(1)), 1)
    m = re.match(r'^(\d{1,2})-(\d{1,2})-(\d{4})$', t) or None
    if m: return (int(m.group(3)), int(m.group(2)))
    m = re.match(r'^(\d{1,2})-(\d{4})$', t)
    if m: return (int(m.group(2)), int(m.group(1)))
    m = re.match(r'^(\d{4})-(\d{1,2})(?:-\d{1,2})?$', t)
    if m: return (int(m.group(1)), int(m.group(2)))
    return None
EPDB = collections.defaultdict(list)
_ep_path = os.path.join(os.path.dirname(os.path.abspath(SRC)), 'party_db.tsv')
INFO_ROWS = {}  # id -> the party's latest row (for the party card)
if os.path.exists(_ep_path):
    _E = [l.rstrip('\r').split('\t') for l in open(_ep_path, encoding='utf-8').read().split('\n') if l.strip()]
    _eh = _E[0]; _ei = {c: _eh.index(c) for c in _eh}
    for r in _E[1:]:
        r += [''] * (len(_eh) - len(r)); g = lambda c: r[_ei[c]].strip() if c in _ei else ''
        pid = g('Europe Elects Entity ID')
        if pid and (g('Latest') == 'Yes' or pid not in INFO_ROWS): INFO_ROWS[pid] = {c: g(c) for c in _eh}
        EPDB[pid].append(dict(ep=ep_norm(g('Europarty Affiliation')), a=ep_date(g('Europarty Start')), b=ep_date(g('Europarty End')), latest=g('Latest') == 'Yes'))
def europarty(pid, ym):
    rows = EPDB.get(pid) or []
    # a row with only an end date counts from the start; a row with only a start date runs on
    dated = [x for x in rows if (x['a'] or x['b']) and (not x['a'] or x['a'] <= ym) and (not x['b'] or ym < x['b'])]
    if dated: return max(dated, key=lambda x: x['a'] or (0, 0))['ep']
    undated = [x for x in rows if not x['a'] and not x['b']]
    pick = next((x for x in undated if x['latest']), undated[0] if undated else None)
    return pick['ep'] if pick else 'unaffiliated'
ID_COL = h.index('Europe Elects Entity ID') if 'Europe Elects Entity ID' in h else None
ep_missing = set()

# one record per party and group (country + name + group). A party whose seats are split across
# two groups in the same month keeps both records, so no seats are lost; the party table merges them again.
parties = collections.OrderedDict()
for r in R:
    r += [''] * (len(h) - len(r))
    country, group = r[1].strip(), r[2].strip()
    name = r[3].strip() or re.sub(r'\s*\([^()]*\)\s*$', '', r[4].strip())
    if not country or not name:
        continue
    key = (country, name, group)
    p = parties.setdefault(key, dict(c=country, n=name, prev=[], s=[[group, 0] for _ in cols], id=''))
    if ID_COL is not None and r[ID_COL].strip() and not p['id']: p['id'] = r[ID_COL].strip()
    if r[0].strip() and r[0].strip() not in p['prev']: p['prev'].append(r[0].strip())
    for j, (_, _, ci) in enumerate(cols):
        v = r[ci].strip()
        if v:
            try: p['s'][j][1] += int(float(v))
            except ValueError: pass
data = [dict(c=p['c'], n=p['n'], prev=p['prev'], s=[[g, n] if n else 0 for g, n in p['s']], id=p['id']) for p in parties.values()]
if EPDB:  # e: the party's Europarty in each month it has seats
    for d, p in zip(data, parties.values()):
        if p['id'] and p['id'] not in EPDB: ep_missing.add(f"{p['id']} {p['n']}")
        d['e'] = [europarty(p['id'], (yr, mo)) if x else 0 for x, (yr, mo, _) in zip(d['s'], cols)]
    if ep_missing: print('Europarty: IDs not in the master sheet (shown as unaffiliated):', ', '.join(sorted(ep_missing)))
# Party card: a few fields of each projected party's latest row in the master sheet
def logo_url(v):
    v = (v or '').strip()
    m = re.match(r'^https?://([\w.-]+\.(?:wikipedia|wikimedia)\.org)/wiki/(?:[^#]*#/media/)?[^:/#]+:([^?#]+\.(?:svg|png|jpe?g|gif|webp))', v, re.I)
    if m:
        import urllib.parse
        return f"https://{m.group(1).replace('.m.', '.')}/wiki/Special:FilePath/{urllib.parse.quote(urllib.parse.unquote(m.group(2)).replace(' ', '_'))}?width=160"
    return v if re.match(r'^https?://\S+\.(?:svg|png|jpe?g|gif|webp)$', v, re.I) else ''
info = {}
for d in data:
    x = INFO_ROWS.get(d['id'])
    if not x or d['id'] in info: continue
    info[d['id']] = {k: v for k, v in dict(
        nat=x.get('Name (Native)', ''), en=x.get('Name (English)', ''), ab=x.get('Abbreviation', ''), logo=logo_url(x.get('Logo')),
        ideo=x.get('Ideological Orientation', ''), eu=x.get('EU Integration Position', '').strip(), since=x.get('Political Activity Started', ''),
        epg=x.get('European Parliament Group', ''), intl=x.get('International Party Federation', '').replace('*', '').strip(),
        minority=x.get('Legally Recognized Minority Party', '') == 'Yes', sep=x.get('Separatist', '') == 'Yes', st=x.get('Status', '')).items() if v}
M = json.load(open(MAP, encoding='utf-8'))
countries = sorted({p['c'] for p in data})
seats = {c: [sum(x[1] for p in data if p['c'] == c for x in [p['s'][j]] if x) for j in range(len(cols))] for c in countries}
issues = [(c, months[j], seats[c][j]) for c in countries for j in range(len(cols))
          if seats[c][j] != collections.Counter(seats[c]).most_common(1)[0][0]]

# EU-wide totals (rounded at EU level), one row per month
eutot = {}
if len(sys.argv) > 5:
    T = [l.rstrip('\r').split('\t') for l in open(sys.argv[5], encoding='utf-8').read().split('\n') if l.strip()]
    # find each group's column by its header text, so reordering columns in the sheet doesn't matter
    KEYS = [('ESN', 'ESN'), ('PfE', 'PfE'), ('ECR', 'ECR'), ('EPP', 'EPP'), ('RE', 'Renew'), ('NI', 'Non Inscrits'),
            ('unaffiliated', 'unaffiliated'), ('S&D', 'S&D'), ('G/EFA', 'Greens'), ('LEFT', 'Left')]
    cmap = {}
    for i, hd in enumerate(T[0]):
        for k, word in KEYS:
            if word.lower() in hd.lower() and 'EFDD' not in hd and k not in cmap.values():
                cmap[i] = k; break
    missing = [k for k, _ in KEYS if k not in cmap.values()]
    if missing: raise SystemExit("EU-wide seat sheet is missing columns for: " + ", ".join(missing))
    for r in T[1:]:
        mm = re.match(r'(\d{4})-(\d\d)-01$', r[0].strip())
        if not mm: continue
        vals = {k: int(r[i]) for i, k in cmap.items() if i < len(r) and r[i].strip()}
        if not vals: continue
        eutot[f"{NAMES[int(mm.group(2))-1]} {mm.group(1)}"] = vals
    eutot = {m: eutot[m] for m in months if m in eutot}
html = open(sys.argv[4], encoding='utf-8').read()
# Projection history (seats over time, lead, majority options, accuracy): loads the history sheets in the browser
import os
_hist = os.path.join(os.path.dirname(os.path.abspath(sys.argv[4])), 'history_section.html')
html = html.replace('__HISTORY__', open(_hist, encoding='utf-8').read() if os.path.exists(_hist) else '')
J = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
shapes = ''.join(
    f'<path class="{"cty" if s["n"] in countries else "bg"}" {"data-c=" + chr(34) + s["n"] + chr(34) if s["n"] in countries else ""} d="{s["d"]}"><title>{s["n"]}</title></path>'
    for s in sorted(M['shapes'], key=lambda s: -s['a']))
for k, v in {'__W__': str(M['W']), '__H__': str(M['H']), '__PATHS__': shapes, '__MONTHS__': J(months),
             '__DATA__': J(data), '__ANCHORS__': J({c: M['anchors'][c] for c in countries}),
             '__ISSUES__': J(issues), '__EUTOT__': J(eutot), '__INFO__': J(info)}.items():
    html = html.replace(k, v)
# a full standalone page for GitHub Pages, reporting its height to an embedding iframe
RESIZE = '<script>(function(){function s(){try{parent.postMessage({type:"party-timeline-height",height:document.documentElement.scrollHeight},"*")}catch(e){}}addEventListener("load",s);try{new ResizeObserver(s).observe(document.body)}catch(e){}})();</script>'
if not html.lstrip().lower().startswith('<!doctype'):
    i = html.index('<div class="wrap">')
    html = ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n<style>[hidden]{display:none!important}</style>\n'
            + html[:i] + '</head>\n<body>\n' + html[i:] + RESIZE + '\n</body>\n</html>\n')
if len(data) < 20 or len(months) < 2:
    raise SystemExit("Seat sheet looks wrong (too few parties or months); the live page was left unchanged.")
open(OUT, 'w', encoding='utf-8').write(html)
print(len(data), 'parties', len(countries), 'countries', months[0], '→', months[-1], 'issues:', issues)
