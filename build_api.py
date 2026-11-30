#!/usr/bin/env python3
"""Build the Sauna Open Data API: static JSON files, openapi.json, index.html and README.md.

Every value comes from four DIVELUX datasets (CC BY 4.0). Nothing is typed in by hand here:
records come from each dataset's JSON file, field descriptions from its README data dictionary
(or, for the heater table, from the `columns` block of its JSON file), name, version and abstract
from its CITATION.cff.

    python3 build_api.py [path-to-folder-with-the-dataset-repos]

The folder must hold clones of github.com/divelux/sauna-woods, sauna-heater-sizing-table,
sauna-glossary and unesco-bathing-heritage. Default: the parent folder of this script.
"""
import html, json, os, re, shutil, sys
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..'))

API_NAME = 'Sauna Open Data API'
API_VERSION = '1.0.0'
RELEASED = '2026-11-30'
BASE = 'https://divelux.github.io/sauna-api'
REPO = 'https://github.com/divelux/sauna-api'
HUB = 'https://diveluxsaunahat.com/pages/sauna-tools'
LICENSE = {'id': 'CC-BY-4.0', 'url': 'https://creativecommons.org/licenses/by/4.0/'}


def load(*p):
    with open(os.path.join(SRC, *p), encoding='utf-8') as f:
        return json.load(f)


def cff(repo):
    with open(os.path.join(SRC, repo, 'CITATION.cff'), encoding='utf-8') as f:
        c = yaml.safe_load(f)
    return {'title': c['title'], 'version': str(c['version']), 'released': str(c['date-released']),
            'abstract': ' '.join(c['abstract'].split())}


def readme_fields(repo):
    """Column tables under '## Data dictionary': list of {name: description} dicts, one per table."""
    text = open(os.path.join(SRC, repo, 'README.md'), encoding='utf-8').read()
    sec = text.split('## Data dictionary', 1)[1]
    sec = re.split(r'\n## ', sec, 1)[0]
    tables, cur = [], None
    for line in sec.splitlines():
        if line.startswith('| Column |'):
            cur = {}
            tables.append(cur)
            continue
        if cur is None or not line.startswith('| `'):
            if cur is not None and not line.startswith('|'):
                cur = None
            continue
        cells = [c.strip() for c in line.strip().strip('|').split(' | ')]
        names = re.findall(r'`([^`]+)`', cells[0])
        desc = cells[2].replace('`', '')
        desc = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', desc)
        for n in names:
            cur[n] = desc
    return tables


SETS = {
    'woods': {'repo': 'sauna-woods'},
    'heater': {'repo': 'sauna-heater-sizing-table'},
    'glossary': {'repo': 'sauna-glossary'},
    'heritage': {'repo': 'unesco-bathing-heritage'},
}
for k, s in SETS.items():
    s.update(cff(s['repo']))
    s['source'] = 'https://github.com/divelux/' + s['repo']

woods = load('sauna-woods', 'sauna_woods.json')
heater_doc = load('sauna-heater-sizing-table', 'sauna_heater_sizing.json')
heater = heater_doc['rows']
glossary = load('sauna-glossary', 'sauna_glossary.json')
heritage = load('unesco-bathing-heritage', 'unesco_bathing_heritage.json')
points = load('unesco-bathing-heritage', 'unesco_bathing_heritage_points.json')

F_WOODS = readme_fields('sauna-woods')[0]
F_GLOSS = readme_fields('sauna-glossary')[0]
_ht = readme_fields('unesco-bathing-heritage')
F_HERIT, F_POINT = _ht[0], _ht[1]
F_HEATER = {c['name']: c['description'] for c in heater_doc['columns']}
HEATER_CAUTION = heater_doc['caution']

# sanity: every record key has a description and vice versa
for name, rows, fields in (('woods', woods, F_WOODS), ('heater', heater, F_HEATER), ('glossary', glossary, F_GLOSS),
                           ('heritage', heritage, F_HERIT), ('points', points, F_POINT)):
    keys = list(rows[0].keys())
    assert all(list(r.keys()) == keys for r in rows), name + ': rows differ in keys'
    assert set(keys) == set(fields), f'{name}: fields {set(keys) ^ set(fields)}'

VOLUMES = sorted({r['room_volume_m3'] for r in heater})
assert VOLUMES == list(range(3, 31)), VOLUMES
LANGS = {}
for t in glossary:
    LANGS.setdefault(t['language_code'], t['language'])
    assert LANGS[t['language_code']] == t['language']
LANG_CODES = sorted(LANGS)


def dataset_block(key):
    s = SETS[key]
    return {'name': s['title'], 'version': s['version'], 'released': s['released'], 'description': s['abstract'],
            'license': LICENSE['id'], 'license_url': LICENSE['url'],
            'attribution': f'"{s["title"]}" by DIVELUX, CC BY 4.0, {HUB}', 'source': s['source']}


def envelope(path, key, fields, data, **extra):
    e = {'api': API_NAME, 'api_version': API_VERSION, 'endpoint': path, 'url': BASE + path,
         'documentation': BASE + '/', 'dataset': dataset_block(key)}
    e.update(extra)
    e['fields'] = {k: fields[k] for k in data[0]} if data else fields
    e['count'] = len(data)
    e['data'] = data
    return e


OUT = {}  # path -> object


def put(path, obj):
    OUT[path] = obj


put('/v1/woods.json', envelope('/v1/woods.json', 'woods', F_WOODS, woods))
put('/v1/heater-sizing.json', envelope('/v1/heater-sizing.json', 'heater', F_HEATER, heater, caution=HEATER_CAUTION,
                                       volumes_m3=VOLUMES))
for v in VOLUMES:
    rows = [r for r in heater if r['room_volume_m3'] == v]
    p = f'/v1/heater-sizing/{v}.json'
    put(p, envelope(p, 'heater', F_HEATER, rows, caution=HEATER_CAUTION, volume_m3=v,
                    volume_cuft=rows[0]['room_volume_cuft']))
lang_list = [{'code': c, 'name': LANGS[c], 'count': sum(1 for t in glossary if t['language_code'] == c),
              'url': f'{BASE}/v1/glossary/{c}.json'} for c in LANG_CODES]
put('/v1/glossary.json', envelope('/v1/glossary.json', 'glossary', F_GLOSS, glossary, languages=lang_list))
for c in LANG_CODES:
    rows = [t for t in glossary if t['language_code'] == c]
    p = f'/v1/glossary/{c}.json'
    put(p, envelope(p, 'glossary', F_GLOSS, rows, language={'code': c, 'name': LANGS[c]}))
put('/v1/heritage.json', envelope('/v1/heritage.json', 'heritage', F_HERIT, heritage,
                                  point_fields=F_POINT, points=points))

ENDPOINTS = [
    ('/v1/index.json', 'List of endpoints, datasets, room volumes and language codes.', None),
    ('/v1/woods.json', SETS['woods']['title'] + ': ' + f'{len(woods)} woods used to build saunas, with density, resin, scent and the source page for every value.', 'woods'),
    ('/v1/heater-sizing.json', SETS['heater']['title'] + ': ' + f'{len(heater)} rows of electric heater power (kW) for rooms of 3 to 30 m³.', 'heater'),
    ('/v1/heater-sizing/{volume_m3}.json', f'The {len(heater) // len(VOLUMES)} heater rows for one room volume, {VOLUMES[0]} to {VOLUMES[-1]} m³ in whole numbers.', 'heater'),
    ('/v1/glossary.json', SETS['glossary']['title'] + ': ' + f'{len(glossary)} sauna and bathhouse terms in {len(LANG_CODES)} languages.', 'glossary'),
    ('/v1/glossary/{lang}.json', 'Glossary terms in one language, by language code (for example fi, ru, ja).', 'glossary'),
    ('/v1/heritage.json', SETS['heritage']['title'] + ': ' + f'{len(heritage)} UNESCO inscriptions linked to bathing, with coordinates, and {len(points)} map points.', 'heritage'),
]
put('/v1/index.json', {
    'api': API_NAME, 'api_version': API_VERSION, 'released': RELEASED, 'url': BASE + '/v1/index.json',
    'documentation': BASE + '/', 'openapi': BASE + '/openapi.json', 'source': REPO,
    'license': LICENSE['id'], 'license_url': LICENSE['url'], 'publisher': 'DIVELUX', 'publisher_url': HUB,
    'endpoints': [{'path': p, 'url': BASE + p, 'description': d} for p, d, _ in ENDPOINTS],
    'datasets': [dataset_block(k) for k in SETS],
    'heater_volumes_m3': VOLUMES,
    'glossary_languages': lang_list,
})

# ---------------------------------------------------------------- OpenAPI 3.1

def jtype(vals):
    ts = set()
    for v in vals:
        if v is None: ts.add('null')
        elif isinstance(v, bool): ts.add('boolean')
        elif isinstance(v, int): ts.add('integer')
        elif isinstance(v, float): ts.add('number')
        elif isinstance(v, str): ts.add('string')
        else: raise TypeError(v)
    if {'integer', 'number'} <= ts: ts.discard('integer')
    order = ['string', 'integer', 'number', 'boolean', 'null']
    ts = [t for t in order if t in ts]
    return ts[0] if len(ts) == 1 else ts


def row_schema(rows, fields, title, enums=(), required_all=True):
    props = {}
    for k in rows[0]:
        vals = [r[k] for r in rows]
        sch = {'type': jtype(vals), 'description': fields[k]}
        if k in enums:
            sch['enum'] = sorted({v for v in vals if v is not None}) + ([None] if None in vals else [])
        if all(isinstance(v, str) and v.startswith('https://') for v in vals if v is not None) and any(vals):
            sch['format'] = 'uri'
        props[k] = sch
    return {'type': 'object', 'title': title, 'required': list(rows[0]), 'additionalProperties': False,
            'properties': props}


S = {
    'Wood': row_schema(woods, F_WOODS, 'Wood', enums=('wood_type', 'used_for_benches', 'used_for_walls_ceiling', 'used_for_exterior', 'resin')),
    'HeaterRow': row_schema(heater, F_HEATER, 'Heater sizing row', enums=('uninsulated_area_m2',)),
    'GlossaryTerm': row_schema(glossary, F_GLOSS, 'Glossary term', enums=('category', 'language_code')),
    'HeritageRecord': row_schema(heritage, F_HERIT, 'UNESCO inscription', enums=('list', 'bathing_type', 'connection_strength', 'evidence')),
    'HeritagePoint': row_schema(points, F_POINT, 'Map point'),
}
S['Dataset'] = {'type': 'object', 'description': 'The dataset an endpoint serves: name, version, license and where it comes from.',
                'required': ['name', 'version', 'released', 'description', 'license', 'license_url', 'attribution', 'source'],
                'properties': {'name': {'type': 'string'}, 'version': {'type': 'string'},
                               'released': {'type': 'string', 'format': 'date'}, 'description': {'type': 'string'},
                               'license': {'type': 'string', 'const': 'CC-BY-4.0'},
                               'license_url': {'type': 'string', 'format': 'uri'},
                               'attribution': {'type': 'string', 'description': 'Credit line to use when you publish the data.'},
                               'source': {'type': 'string', 'format': 'uri', 'description': 'Repository of the dataset.'}}}
S['Envelope'] = {'type': 'object', 'description': 'Fields every data endpoint returns around its records.',
                 'required': ['api', 'api_version', 'endpoint', 'url', 'documentation', 'dataset', 'fields', 'count', 'data'],
                 'properties': {'api': {'type': 'string', 'const': API_NAME}, 'api_version': {'type': 'string'},
                                'endpoint': {'type': 'string'}, 'url': {'type': 'string', 'format': 'uri'},
                                'documentation': {'type': 'string', 'format': 'uri'},
                                'dataset': {'$ref': '#/components/schemas/Dataset'},
                                'fields': {'type': 'object', 'description': 'Field name to description, for the records in data.',
                                           'additionalProperties': {'type': 'string'}},
                                'count': {'type': 'integer', 'minimum': 0, 'description': 'Number of records in data.'},
                                'data': {'type': 'array'}}}


def resp(item, extra_props=None, extra_req=()):
    sch = {'allOf': [{'$ref': '#/components/schemas/Envelope'},
                     {'type': 'object', 'properties': {'data': {'type': 'array', 'items': {'$ref': f'#/components/schemas/{item}'}}}}]}
    if extra_props:
        sch['allOf'][1]['properties'].update(extra_props)
        sch['allOf'][1]['required'] = list(extra_req)
    return sch


LangRef = {'type': 'object', 'required': ['code', 'name'], 'properties': {'code': {'type': 'string'}, 'name': {'type': 'string'}}}
S['LanguageCount'] = {'type': 'object', 'required': ['code', 'name', 'count', 'url'],
                      'properties': {'code': {'type': 'string'}, 'name': {'type': 'string'},
                                     'count': {'type': 'integer', 'minimum': 1}, 'url': {'type': 'string', 'format': 'uri'}}}
S['WoodsResponse'] = resp('Wood')
S['HeaterSizingResponse'] = resp('HeaterRow', {'caution': {'type': 'string'}, 'volumes_m3': {'type': 'array', 'items': {'type': 'integer'}}},
                                 ('caution', 'volumes_m3'))
S['HeaterVolumeResponse'] = resp('HeaterRow', {'caution': {'type': 'string'}, 'volume_m3': {'type': 'integer'},
                                               'volume_cuft': {'type': 'integer'}}, ('caution', 'volume_m3', 'volume_cuft'))
S['GlossaryResponse'] = resp('GlossaryTerm', {'languages': {'type': 'array', 'items': {'$ref': '#/components/schemas/LanguageCount'}}},
                             ('languages',))
S['GlossaryLanguageResponse'] = resp('GlossaryTerm', {'language': LangRef}, ('language',))
S['HeritageResponse'] = resp('HeritageRecord', {'point_fields': {'type': 'object', 'additionalProperties': {'type': 'string'}},
                                                'points': {'type': 'array', 'items': {'$ref': '#/components/schemas/HeritagePoint'}}},
                             ('point_fields', 'points'))
S['Index'] = {'type': 'object',
              'required': ['api', 'api_version', 'released', 'url', 'documentation', 'openapi', 'source', 'license',
                           'license_url', 'publisher', 'publisher_url', 'endpoints', 'datasets', 'heater_volumes_m3', 'glossary_languages'],
              'properties': {'api': {'type': 'string'}, 'api_version': {'type': 'string'}, 'released': {'type': 'string', 'format': 'date'},
                             'url': {'type': 'string', 'format': 'uri'}, 'documentation': {'type': 'string', 'format': 'uri'},
                             'openapi': {'type': 'string', 'format': 'uri'}, 'source': {'type': 'string', 'format': 'uri'},
                             'license': {'type': 'string'}, 'license_url': {'type': 'string', 'format': 'uri'},
                             'publisher': {'type': 'string'}, 'publisher_url': {'type': 'string', 'format': 'uri'},
                             'endpoints': {'type': 'array', 'items': {'type': 'object', 'required': ['path', 'url', 'description'],
                                                                      'properties': {'path': {'type': 'string'}, 'url': {'type': 'string'},
                                                                                     'description': {'type': 'string'}}}},
                             'datasets': {'type': 'array', 'items': {'$ref': '#/components/schemas/Dataset'}},
                             'heater_volumes_m3': {'type': 'array', 'items': {'type': 'integer'}},
                             'glossary_languages': {'type': 'array', 'items': {'$ref': '#/components/schemas/LanguageCount'}}}}

NOTFOUND = {'description': 'No such file. GitHub Pages answers with its HTML 404 page.'}


def op(op_id, summary, desc, schema, tag, params=None, example_path=None):
    o = {'operationId': op_id, 'summary': summary, 'description': desc, 'tags': [tag],
         'responses': {'200': {'description': 'OK', 'content': {'application/json': {'schema': {'$ref': f'#/components/schemas/{schema}'}}}}}}
    if params:
        o['parameters'] = params
        o['responses']['404'] = NOTFOUND
    return {'get': o}


PATHS = {
    '/v1/index.json': op('getIndex', 'API index', 'Endpoints, datasets with versions, the room volumes and the language codes you can ask for.', 'Index', 'index'),
    '/v1/woods.json': op('getWoods', 'Sauna woods', SETS['woods']['abstract'], 'WoodsResponse', 'woods'),
    '/v1/heater-sizing.json': op('getHeaterSizing', 'Heater sizing table (all rows)', SETS['heater']['abstract'] + ' ' + HEATER_CAUTION, 'HeaterSizingResponse', 'heater-sizing'),
    '/v1/heater-sizing/{volume_m3}.json': op('getHeaterSizingByVolume', 'Heater sizing for one room volume',
        'The rows for one room volume: 0 to 4 m² of uninsulated area, with and without bare log walls. ' + HEATER_CAUTION,
        'HeaterVolumeResponse', 'heater-sizing',
        params=[{'name': 'volume_m3', 'in': 'path', 'required': True,
                 'description': f'Room volume in m³ (length x width x height inside), a whole number from {VOLUMES[0]} to {VOLUMES[-1]}. Round up between steps.',
                 'schema': {'type': 'integer', 'enum': VOLUMES}, 'example': 12}]),
    '/v1/glossary.json': op('getGlossary', 'Sauna glossary (all languages)', SETS['glossary']['abstract'], 'GlossaryResponse', 'glossary'),
    '/v1/glossary/{lang}.json': op('getGlossaryByLanguage', 'Sauna glossary in one language',
        'Terms in one language. ' + F_GLOSS['language_code'], 'GlossaryLanguageResponse', 'glossary',
        params=[{'name': 'lang', 'in': 'path', 'required': True, 'description': F_GLOSS['language_code'],
                 'schema': {'type': 'string', 'enum': LANG_CODES}, 'example': 'fi'}]),
    '/v1/heritage.json': op('getHeritage', 'UNESCO bathing heritage', SETS['heritage']['abstract'], 'HeritageResponse', 'heritage'),
}
SPEC = {
    'openapi': '3.1.0',
    'info': {'title': API_NAME, 'version': API_VERSION,
             'summary': 'Free, read-only JSON API with open sauna data: woods, heater sizing, a multilingual glossary and UNESCO bathing heritage.',
             'description': ('Static JSON files served by GitHub Pages: no key, no sign-up, GET only, CORS open. '
                             'Data under CC BY 4.0 (credit "DIVELUX" with a link to ' + HUB + '). '
                             'Not affiliated with or endorsed by UNESCO, Harvia or HUUM.'),
             'license': {'name': 'CC BY 4.0 (data)', 'identifier': 'CC-BY-4.0'},
             'contact': {'name': 'DIVELUX', 'url': HUB}},
    'externalDocs': {'description': 'Documentation', 'url': BASE + '/'},
    'servers': [{'url': BASE, 'description': 'GitHub Pages'}],
    'tags': [{'name': 'index'}, {'name': 'woods', 'description': SETS['woods']['title']},
             {'name': 'heater-sizing', 'description': SETS['heater']['title']},
             {'name': 'glossary', 'description': SETS['glossary']['title']},
             {'name': 'heritage', 'description': SETS['heritage']['title']}],
    'paths': PATHS,
    'components': {'schemas': S},
}

# ---------------------------------------------------------------- write files

if os.path.isdir(os.path.join(HERE, 'v1')):
    shutil.rmtree(os.path.join(HERE, 'v1'))


def write_json(rel, obj):
    p = os.path.join(HERE, rel.lstrip('/'))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')


for path, obj in OUT.items():
    write_json(path, obj)
write_json('openapi.json', SPEC)

# ---------------------------------------------------------------- docs page
E = html.escape


def field_table(fields, schema):
    rows = []
    for k, d in fields.items():
        t = schema['properties'][k]['type']
        t = ' or '.join(t) if isinstance(t, list) else t
        rows.append(f'<tr><td><code>{E(k)}</code></td><td>{E(t)}</td><td>{E(d)}</td></tr>')
    return ('<div class="a-scroll"><table><thead><tr><th scope="col">Field</th><th scope="col">Type</th>'
            '<th scope="col">Description</th></tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>')


def ds_section(key, sid, paths, fields, schema, extra=''):
    s = SETS[key]
    links = ' '.join(f'<a class="a-path" href="{E(p.lstrip("/"))}"><code>GET {E(p)}</code></a>' for p in paths)
    return (f'<section class="a-band" id="{sid}" aria-labelledby="{sid}-h"><div class="a-wrap">'
            f'<h2 id="{sid}-h">{E(s["title"])} <span class="a-ver">v{E(s["version"])}</span></h2>'
            f'<p class="a-lede2">{E(s["abstract"])}</p><p class="a-paths">{links}</p>{extra}'
            f'<p class="a-src">Source dataset: <a href="{E(s["source"])}">{E(s["source"].replace("https://", ""))}</a> '
            f'(released {E(s["released"])}).</p>'
            f'<details><summary>Fields ({len(fields)})</summary>{field_table(fields, schema)}</details>'
            '</div></section>')


ep_rows = ''.join(
    f'<tr><td><code>{E(p)}</code></td><td>{E(d)}</td><td>'
    + (f'<a href="{E(p.lstrip("/"))}">open</a>' if '{' not in p else
       f'<a href="{E(p.lstrip("/").replace("{volume_m3}", "12").replace("{lang}", "fi"))}">example</a>')
    + '</td></tr>' for p, d, _ in ENDPOINTS)
vol_links = ' '.join(f'<a href="v1/heater-sizing/{v}.json">{v}</a>' for v in VOLUMES)
lang_links = ' '.join(f'<a href="v1/glossary/{c}.json" title="{E(LANGS[c])}">{E(c)}</a>' for c in LANG_CODES)
try_opts = ''.join(f'<option value="{E(p)}">{E(p)}</option>' for p in
                   ['v1/index.json', 'v1/woods.json', 'v1/heater-sizing/12.json', 'v1/heater-sizing.json',
                    'v1/glossary/fi.json', 'v1/glossary.json', 'v1/heritage.json'])
changelog = open(os.path.join(HERE, 'CHANGELOG.md'), encoding='utf-8').read()
cl_items = ''
for m in re.finditer(r'^## (\S+) — (\S+)\n(.*?)(?=^## |\Z)', changelog, re.S | re.M):
    lis = ''.join(f'<li>{E(x[2:].strip())}</li>' for x in m.group(3).strip().splitlines() if x.startswith('- '))
    cl_items += f'<li><b>{E(m.group(1))}</b> ({E(m.group(2))})<ul>{lis}</ul></li>'

CURL = f'''curl -s {BASE}/v1/heater-sizing/12.json

# bench woods only (needs jq)
curl -s {BASE}/v1/woods.json | jq -r '.data[] | select(.used_for_benches == "yes") | .wood'

# every Finnish term with its meaning
curl -s {BASE}/v1/glossary/fi.json | jq -r '.data[] | "\\(.term): \\(.meaning_en)"\''''
FETCH = f'''const res = await fetch("{BASE}/v1/heater-sizing/12.json");
const body = await res.json();
// rows for a 12 m³ room with no glass or stone, normal walls
const row = body.data.find(r => r.uninsulated_area_m2 === 0 && !r.log_walls);
console.log(row.kw_low, row.kw_high); // kW range'''
PY = f'''import json, urllib.request

url = "{BASE}/v1/heritage.json"
body = json.load(urllib.request.urlopen(url))
for r in body["data"]:
    if r["bathing_type"] == "sauna":
        print(r["name"], r["year_inscribed"], r["lat"], r["lon"])'''

total_files = len(OUT)
page = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{API_NAME}: free JSON API for sauna woods, heater sizing, glossary and UNESCO heritage</title>
<meta name="description" content="Free, read-only JSON API with open sauna data: {len(woods)} sauna woods, heater kW for rooms of 3 to 30 m³, {len(glossary)} sauna terms in {len(LANG_CODES)} languages, {len(heritage)} UNESCO bathing heritage sites with coordinates. No key, CORS open, OpenAPI 3.1, CC BY 4.0.">
<link rel="canonical" href="{BASE}/">
<link rel="icon" type="image/png" href="assets/favicon.png">
<link rel="service-desc" type="application/openapi+json" href="openapi.json">
<meta property="og:title" content="{API_NAME}">
<meta property="og:description" content="Open sauna data as a static JSON API: woods, heater sizing, glossary, UNESCO bathing heritage. No key, CORS open, CC BY 4.0.">
<meta property="og:type" content="website">
<meta property="og:url" content="{BASE}/">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,700&family=Inter:wght@400;600&display=swap">
<style>
:root{{--paper:#f6f3ee;--card:#fffdf9;--ink:#1c110b;--ink2:#4a3a30;--muted:#66564b;--line:#d9cfc1;--wood:#2a1b13;--wood2:#7a4e2d;--rest:#e9dfd0;--ember:#f0762e;--spruce:#1d5c45;--r:6px;
--display:"Bricolage Grotesque","Avenir Next","Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif;--text:Inter,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}}
*,*::before,*::after{{box-sizing:border-box}}
html{{-webkit-text-size-adjust:100%}}
body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 var(--text);overflow-wrap:break-word}}
a{{color:var(--spruce);text-underline-offset:3px;text-decoration-thickness:1px}}
a:hover{{text-decoration-thickness:2px}}
:focus-visible{{outline:2px solid var(--ink);outline-offset:2px;border-radius:2px}}
code,pre{{font-family:var(--mono)}}
code{{font-size:.9em}}
.a-skip{{position:absolute;left:-9999px;top:0;background:var(--ink);color:#fff;padding:10px 14px;z-index:5}}
.a-skip:focus{{left:12px;top:12px}}
.a-wrap{{width:100%;max-width:1120px;margin:0 auto;padding:0 20px}}
.a-head{{background:var(--wood);color:#f6efe6;padding:48px 0 44px;border-bottom:4px solid var(--wood2)}}
.a-kicker{{margin:0 0 10px;font-size:14px;font-weight:600;color:#d8c3ad}}
.a-kicker span{{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--ember);margin-right:8px;vertical-align:1px}}
h1{{font-family:var(--display);font-weight:700;font-size:clamp(34px,4vw + 18px,58px);line-height:1.04;letter-spacing:-.02em;margin:0 0 14px}}
.a-lede{{max-width:64ch;margin:0;font-size:18px;color:#ecdfd1}}
.a-base{{margin:24px 0 0;display:flex;flex-wrap:wrap;gap:10px;align-items:center}}
.a-base code{{display:inline-block;background:#1a100b;color:#fff;border:1px solid #5a3d29;border-radius:var(--r);padding:10px 14px;font-size:15px;max-width:100%;overflow-x:auto}}
.a-facts{{display:flex;flex-wrap:wrap;gap:8px 22px;margin:22px 0 0;padding:0;list-style:none;font-size:15px;color:#d8c3ad}}
.a-facts b{{color:#fff;font-weight:600}}
.a-head a{{color:#fff}}
.a-btn{{display:inline-flex;align-items:center;min-height:44px;padding:10px 16px;border-radius:var(--r);border:1px solid #d8c3ad;color:#fff;text-decoration:none;font-weight:600}}
.a-btn--main{{background:var(--ember);border-color:var(--ember);color:#1c110b!important}}
h2{{font-family:var(--display);font-weight:700;font-size:clamp(22px,1.4vw + 16px,30px);line-height:1.15;letter-spacing:-.01em;margin:0 0 12px}}
h3{{font-size:16px;margin:22px 0 8px}}
.a-band{{padding:44px 0;border-top:1px solid var(--line)}}
.a-band p{{margin:0 0 12px;max-width:72ch;color:var(--ink2)}}
.a-band ul{{color:var(--ink2);padding-left:20px;max-width:72ch}}
.a-band li{{margin:0 0 6px}}
.a-ver{{font-family:var(--text);font-size:14px;font-weight:600;color:var(--muted);background:var(--rest);border-radius:var(--r);padding:2px 8px;vertical-align:middle}}
.a-scroll{{overflow-x:auto;margin:10px 0 0;border:1px solid var(--line);border-radius:var(--r);background:var(--card)}}
table{{width:100%;border-collapse:collapse;font-size:15px}}
th{{background:var(--rest);text-align:left;font-size:13px;font-weight:600;color:var(--ink2);padding:10px 14px}}
td{{vertical-align:top;padding:10px 14px;border-top:1px solid #e8e0d4}}
td:first-child{{white-space:nowrap}}
pre{{margin:10px 0 0;background:#1a100b;color:#f3e9dd;border-radius:var(--r);padding:16px;overflow-x:auto;font-size:14px;line-height:1.5}}
.a-two{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:28px}}
.a-paths{{display:flex;flex-wrap:wrap;gap:8px}}
.a-path{{display:inline-block;background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:6px 10px;text-decoration:none;color:var(--ink)}}
.a-path:hover{{border-color:var(--ink)}}
.a-src{{font-size:15px}}
.a-grid{{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 0;padding:0}}
.a-grid a{{display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;padding:0 10px;border:1px solid var(--line);border-radius:var(--r);background:var(--card);text-decoration:none;font-family:var(--mono);font-size:14px;color:var(--ink)}}
.a-grid a:hover{{border-color:var(--ink)}}
details{{margin:14px 0 0}}
summary{{cursor:pointer;font-weight:600;min-height:44px;display:flex;align-items:center}}
.a-try{{display:flex;flex-wrap:wrap;gap:10px;align-items:end}}
.a-try label{{display:block;font-size:13px;font-weight:600;color:var(--ink2);margin-bottom:4px}}
.a-try select{{min-height:44px;font:inherit;font-family:var(--mono);font-size:14px;background:#fff;color:var(--ink);border:1px solid #bfb1a0;border-radius:var(--r);padding:8px 12px;max-width:100%}}
.a-try button{{min-height:44px;font:inherit;font-weight:600;background:var(--ink);color:#fff;border:0;border-radius:var(--r);padding:10px 18px;cursor:pointer}}
#a-out{{max-height:420px}}
.a-status{{font-size:14px;color:var(--muted);margin:8px 0 0}}
.a-foot{{background:var(--wood);color:#d8c3ad;padding:32px 0;font-size:15px}}
.a-foot a{{color:#fff}}
.a-foot p{{margin:0 0 8px}}
@media (max-width:820px){{.a-two{{grid-template-columns:minmax(0,1fr)}}}}
@media (prefers-reduced-motion:reduce){{*{{scroll-behavior:auto!important}}}}
</style>
</head>
<body>
<a class="a-skip" href="#main">Skip to content</a>
<header class="a-head"><div class="a-wrap">
<p class="a-kicker"><span aria-hidden="true"></span>Open data · JSON · OpenAPI 3.1 · v{API_VERSION}</p>
<h1>{API_NAME}</h1>
<p class="a-lede">A free, read-only JSON API with open sauna data: woods used to build saunas, electric heater sizing by room volume, a multilingual sauna glossary and UNESCO bathing heritage with coordinates. Plain static files: no key, no sign-up, CORS open.</p>
<p class="a-base"><code>{BASE}/v1/</code> <a class="a-btn a-btn--main" href="openapi.json">openapi.json</a> <a class="a-btn" href="{REPO}">Source on GitHub</a></p>
<ul class="a-facts">
<li><b>{len(woods)}</b> woods</li><li><b>{len(heater)}</b> heater rows, {VOLUMES[0]}–{VOLUMES[-1]} m³</li><li><b>{len(glossary)}</b> terms in <b>{len(LANG_CODES)}</b> languages</li><li><b>{len(heritage)}</b> UNESCO inscriptions, {len(points)} map points</li><li>Data: <a href="{LICENSE['url']}">CC BY 4.0</a></li>
</ul>
</div></header>
<main id="main">
<section class="a-band" aria-labelledby="start-h"><div class="a-wrap">
<h2 id="start-h">Quick start</h2>
<p>Every endpoint is a file you can GET from any language, a browser or a spreadsheet. Responses are UTF-8 JSON. Each data endpoint wraps its records the same way: <code>dataset</code> (name, version, license, credit line, source), <code>fields</code> (what each field means), <code>count</code> and <code>data</code> (the records).</p>
<div class="a-two">
<div><h3>curl</h3><pre><code>{E(CURL)}</code></pre></div>
<div><h3>JavaScript (browser or Node 18+)</h3><pre><code>{E(FETCH)}</code></pre>
<h3>Python</h3><pre><code>{E(PY)}</code></pre></div>
</div>
</div></section>
<section class="a-band" aria-labelledby="ep-h"><div class="a-wrap">
<h2 id="ep-h">Endpoints</h2>
<p>All paths are relative to <code>{BASE}</code>. GET only. {total_files} JSON files in total.</p>
<div class="a-scroll"><table><thead><tr><th scope="col">Path</th><th scope="col">What it returns</th><th scope="col">Try</th></tr></thead><tbody>{ep_rows}</tbody></table></div>
<h3 id="vol">Room volumes for <code>/v1/heater-sizing/{{volume_m3}}.json</code></h3>
<p>Whole cubic meters from {VOLUMES[0]} to {VOLUMES[-1]}. For a room between two steps, round up.</p>
<p class="a-grid">{vol_links}</p>
<h3 id="lang">Language codes for <code>/v1/glossary/{{lang}}.json</code></h3>
<p>{E(F_GLOSS['language_code'])}</p>
<p class="a-grid">{lang_links}</p>
</div></section>
<section class="a-band" aria-labelledby="try-h"><div class="a-wrap">
<h2 id="try-h">Try it</h2>
<form class="a-try" id="a-try"><div><label for="a-ep">Endpoint</label><select id="a-ep">{try_opts}</select></div><button type="submit">Send GET</button></form>
<p class="a-status" id="a-status" role="status" aria-live="polite"></p>
<pre id="a-out" tabindex="0" aria-label="Response"><code>Pick an endpoint and press Send GET.</code></pre>
</div></section>
{ds_section('woods', 'woods', ['/v1/woods.json'], F_WOODS, S['Wood'])}
{ds_section('heater', 'heater', ['/v1/heater-sizing.json', '/v1/heater-sizing/12.json'], F_HEATER, S['HeaterRow'], f'<p><b>Caution.</b> {E(HEATER_CAUTION)}</p>')}
{ds_section('glossary', 'glossary', ['/v1/glossary.json', '/v1/glossary/fi.json'], F_GLOSS, S['GlossaryTerm'])}
{ds_section('heritage', 'heritage', ['/v1/heritage.json'], F_HERIT, S['HeritageRecord'], '<p>The response also has <code>points</code>: one or more map points per inscription, described in <code>point_fields</code>.</p>')}
<section class="a-band" aria-labelledby="use-h"><div class="a-wrap">
<h2 id="use-h">Using the API</h2>
<ul>
<li><b>CORS.</b> GitHub Pages sends <code>Access-Control-Allow-Origin: *</code>, so you can call every endpoint straight from a web page.</li>
<li><b>No key, no limits set by us.</b> The files are served by GitHub Pages under GitHub's usual terms. If you call the API often, cache the response; the data changes only with a new version.</li>
<li><b>Errors.</b> An unknown path, volume or language code returns HTTP 404 (GitHub's HTML page, not JSON).</li>
<li><b>Versions.</b> <code>/v1/</code> stays backward compatible: fields may be added, never renamed or removed. A breaking change would get <code>/v2/</code>. Each response carries <code>api_version</code> and the dataset's own <code>version</code>.</li>
<li><b>Machine-readable spec.</b> <a href="openapi.json">openapi.json</a> (OpenAPI 3.1) describes every path, parameter and field. Import it into Postman, Insomnia or a code generator.</li>
<li><b>Offline.</b> The source datasets, with CSV files and validation scripts, are on GitHub (links in each section above).</li>
</ul>
</div></section>
<section class="a-band" aria-labelledby="lic-h"><div class="a-wrap">
<h2 id="lic-h">License and credit</h2>
<p>The data is released under <a href="{LICENSE['url']}">CC BY 4.0</a>: use it, change it and build on it, also commercially, as long as you credit DIVELUX. Each response carries a ready credit line in <code>dataset.attribution</code>. The build script in the repository is MIT-licensed.</p>
<p>The heritage data is not affiliated with or endorsed by UNESCO. Heater figures follow Harvia's and HUUM's published sizing rules and are not endorsed by them; check any heater against its maker's manual and a licensed electrician.</p>
</div></section>
<section class="a-band" aria-labelledby="cl-h"><div class="a-wrap">
<h2 id="cl-h">Changelog</h2>
<ul>{cl_items}</ul>
</div></section>
</main>
<footer class="a-foot"><div class="a-wrap">
<p><a href="{HUB}">Made by DIVELUX</a>, a small family brand in Irvine, California that makes handmade wool sauna hats.</p>
<p>API v{API_VERSION}, released {RELEASED}. Source: <a href="{REPO}">github.com/divelux/sauna-api</a>.</p>
</div></footer>
<script>
(function(){{var f=document.getElementById('a-try'),s=document.getElementById('a-ep'),o=document.getElementById('a-out'),st=document.getElementById('a-status');
f.addEventListener('submit',function(e){{e.preventDefault();var p=s.value,t0=performance.now();st.textContent='Loading '+p+' …';
fetch(p).then(function(r){{if(!r.ok)throw new Error('HTTP '+r.status);return r.text().then(function(x){{return [r,x]}})}}).then(function(a){{var txt=a[1],j=JSON.parse(txt),out=JSON.stringify(j,null,2);
st.textContent='HTTP '+a[0].status+' · '+(txt.length/1024).toFixed(1)+' KB · '+(j.count!==undefined?j.count+' records · ':'')+Math.round(performance.now()-t0)+' ms';
o.firstChild.textContent=out.length>20000?out.slice(0,20000)+'\\n… (cut at 20,000 characters; open the URL for the full file)':out;}}).catch(function(err){{st.textContent='Error: '+err.message;}});}});}})();
</script>
</body>
</html>
'''
open(os.path.join(HERE, 'index.html'), 'w', encoding='utf-8').write(page)

# ---------------------------------------------------------------- README
md_ep = '\n'.join(f'| `{p}` | {d} |' for p, d, _ in ENDPOINTS)
md_ds = '\n'.join(f'| {SETS[k]["title"]} | {SETS[k]["version"]} | [{SETS[k]["repo"]}]({SETS[k]["source"]}) |' for k in SETS)
readme = f'''# {API_NAME}

A free, read-only JSON API with open sauna data, served as static files from GitHub Pages: no key, no sign-up, GET only, CORS open (`Access-Control-Allow-Origin: *`).

- Documentation: {BASE}/
- OpenAPI 3.1: {BASE}/openapi.json
- Base URL: `{BASE}/v1/`
- Version: {API_VERSION} ({RELEASED}), see [CHANGELOG.md](CHANGELOG.md)

## Endpoints

| Path | Returns |
|---|---|
{md_ep}

Room volumes: whole m³ from {VOLUMES[0]} to {VOLUMES[-1]}. Language codes: {', '.join(LANG_CODES)}.

Each data endpoint returns `api`, `api_version`, `endpoint`, `url`, `documentation`, `dataset` (name, version, license, credit line, source), `fields` (field descriptions), `count` and `data` (the records).

```sh
curl -s {BASE}/v1/heater-sizing/12.json
curl -s {BASE}/v1/woods.json | jq -r '.data[] | select(.used_for_benches == "yes") | .wood'
```

## Data

| Dataset | Version | Source |
|---|---|---|
{md_ds}

Every record comes unchanged from these datasets. `build_api.py` reads their JSON files, README data dictionaries and CITATION.cff files and writes `v1/`, `openapi.json`, `index.html` and this README; `test_api.py` validates the spec and checks every file against it (`--live` checks the deployed copy).

```sh
python3 build_api.py /path/to/folder/with/the/four/dataset/repos
python3 test_api.py          # offline
python3 test_api.py --live   # after deploy
```

## License

Data: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([LICENSE](LICENSE)). Credit "DIVELUX" with a link to {HUB}. Build and test scripts: MIT ([LICENSE-CODE](LICENSE-CODE)).

Not affiliated with or endorsed by UNESCO, Harvia or HUUM. Heater figures are a rule of thumb: check any heater against its maker's manual and a licensed electrician.

Made by [DIVELUX]({HUB}), a small family brand in Irvine, California that makes handmade wool sauna hats.
'''
open(os.path.join(HERE, 'README.md'), 'w', encoding='utf-8').write(readme)
print(f'built {total_files} JSON files + openapi.json, index.html, README.md from {SRC}')
