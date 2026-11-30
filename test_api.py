#!/usr/bin/env python3
"""Check the Sauna Open Data API.

    python3 test_api.py           validate openapi.json and every local JSON file against it
    python3 test_api.py --live    also GET every endpoint from GitHub Pages: HTTP 200, JSON,
                                  CORS header, same content as the local file

Needs: pip install openapi-spec-validator (brings jsonschema and referencing).
"""
import json, os, sys, urllib.request
from openapi_spec_validator import validate
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

HERE = os.path.dirname(os.path.abspath(__file__))
spec = json.load(open(os.path.join(HERE, 'openapi.json'), encoding='utf-8'))
validate(spec)
print('openapi.json: valid OpenAPI', spec['openapi'])

URI = 'urn:sauna-api:openapi'
reg = Registry().with_resource(URI, Resource(contents=spec, specification=DRAFT202012))


def validator(name):
    return Draft202012Validator({'$ref': f'{URI}#/components/schemas/{name}'}, registry=reg, format_checker=FormatChecker())


index = json.load(open(os.path.join(HERE, 'v1/index.json'), encoding='utf-8'))
files = {'/v1/index.json': 'Index', '/v1/woods.json': 'WoodsResponse', '/v1/heater-sizing.json': 'HeaterSizingResponse',
         '/v1/glossary.json': 'GlossaryResponse', '/v1/heritage.json': 'HeritageResponse'}
vol_enum = spec['paths']['/v1/heater-sizing/{volume_m3}.json']['get']['parameters'][0]['schema']['enum']
lang_enum = spec['paths']['/v1/glossary/{lang}.json']['get']['parameters'][0]['schema']['enum']
assert vol_enum == index['heater_volumes_m3']
assert lang_enum == [l['code'] for l in index['glossary_languages']]
for v in vol_enum:
    files[f'/v1/heater-sizing/{v}.json'] = 'HeaterVolumeResponse'
for c in lang_enum:
    files[f'/v1/glossary/{c}.json'] = 'GlossaryLanguageResponse'

on_disk = set()
for root, _, fs in os.walk(os.path.join(HERE, 'v1')):
    for f in fs:
        on_disk.add('/' + os.path.relpath(os.path.join(root, f), HERE))
assert on_disk == set(files), on_disk ^ set(files)
for p in spec['paths']:
    assert '{' in p or p in files, p

errors = 0
local = {}
for path, schema in sorted(files.items()):
    body = json.load(open(os.path.join(HERE, path.lstrip('/')), encoding='utf-8'))
    local[path] = body
    errs = list(validator(schema).iter_errors(body))
    if 'count' in body:
        if body['count'] != len(body['data']):
            errs.append('count != len(data)')
        if body['endpoint'] != path:
            errs.append('endpoint mismatch')
    for e in errs[:3]:
        print('FAIL', path, getattr(e, 'message', e))
    errors += len(errs)
# per-volume and per-language files together hold exactly the full tables
full_h = local['/v1/heater-sizing.json']['data']
key = lambda r: json.dumps(r, sort_keys=True)
assert sorted(map(key, sum((local[f'/v1/heater-sizing/{v}.json']['data'] for v in vol_enum), []))) == sorted(map(key, full_h))
full_g = local['/v1/glossary.json']['data']
assert sorted(json.dumps(t, sort_keys=True) for c in lang_enum for t in local[f'/v1/glossary/{c}.json']['data']) == \
    sorted(json.dumps(t, sort_keys=True) for t in full_g)
print(f'{len(files)} JSON files checked against the spec, errors: {errors}')

if '--live' in sys.argv:
    base = spec['servers'][0]['url']
    bad = 0
    urls = [(p, base + p) for p in sorted(files)] + [(None, base + '/openapi.json'), (None, base + '/')]
    for path, url in urls:
        req = urllib.request.Request(url, headers={'User-Agent': 'sauna-api-test/1.0', 'Origin': 'https://example.org'})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                code, ctype, cors, raw = r.status, r.headers.get('Content-Type', ''), r.headers.get('Access-Control-Allow-Origin'), r.read()
        except Exception as e:
            print('FAIL', url, e); bad += 1; continue
        ok = code == 200 and cors == '*'
        if url.endswith('.json'):
            try:
                live = json.loads(raw.decode('utf-8'))
            except ValueError:
                live = None
            ok = ok and 'json' in ctype and live is not None and (path is None or live == local[path])
        if not ok:
            bad += 1
            print('FAIL', url, code, ctype, cors)
    print(f'live: {len(urls)} URLs, failed: {bad}')
    errors += bad
sys.exit(1 if errors else 0)
