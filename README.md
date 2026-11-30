# Sauna Open Data API

A free, read-only JSON API with open sauna data, served as static files from GitHub Pages: no key, no sign-up, GET only, CORS open (`Access-Control-Allow-Origin: *`).

- Documentation: https://divelux.github.io/sauna-api/
- OpenAPI 3.1: https://divelux.github.io/sauna-api/openapi.json
- Base URL: `https://divelux.github.io/sauna-api/v1/`
- Version: 1.0.0 (2026-11-30), see [CHANGELOG.md](CHANGELOG.md)

## Endpoints

| Path | Returns |
|---|---|
| `/v1/index.json` | List of endpoints, datasets, room volumes and language codes. |
| `/v1/woods.json` | Sauna Woods: 15 woods used to build saunas, with density, resin, scent and the source page for every value. |
| `/v1/heater-sizing.json` | Sauna Heater Size Table: 280 rows of electric heater power (kW) for rooms of 3 to 30 m³. |
| `/v1/heater-sizing/{volume_m3}.json` | The 10 heater rows for one room volume, 3 to 30 m³ in whole numbers. |
| `/v1/glossary.json` | Sauna Glossary: 145 sauna and bathhouse terms in 25 languages. |
| `/v1/glossary/{lang}.json` | Glossary terms in one language, by language code (for example fi, ru, ja). |
| `/v1/heritage.json` | UNESCO Bathing Heritage: 33 UNESCO inscriptions linked to bathing, with coordinates, and 47 map points. |

Room volumes: whole m³ from 3 to 30. Language codes: ar, da, de, es, et, fi, fr, ga, is, it, ja, ka, ko, la, lkt, lt, lv, nah, nl, no, ru, sv, tr, uk, vro.

Each data endpoint returns `api`, `api_version`, `endpoint`, `url`, `documentation`, `dataset` (name, version, license, credit line, source), `fields` (field descriptions), `count` and `data` (the records).

```sh
curl -s https://divelux.github.io/sauna-api/v1/heater-sizing/12.json
curl -s https://divelux.github.io/sauna-api/v1/woods.json | jq -r '.data[] | select(.used_for_benches == "yes") | .wood'
```

## Data

| Dataset | Version | Source |
|---|---|---|
| Sauna Woods | 1.0 | [sauna-woods](https://github.com/divelux/sauna-woods) |
| Sauna Heater Size Table | 1.0 | [sauna-heater-sizing-table](https://github.com/divelux/sauna-heater-sizing-table) |
| Sauna Glossary | 1.0 | [sauna-glossary](https://github.com/divelux/sauna-glossary) |
| UNESCO Bathing Heritage | 1.1 | [unesco-bathing-heritage](https://github.com/divelux/unesco-bathing-heritage) |

Every record comes unchanged from these datasets. `build_api.py` reads their JSON files, README data dictionaries and CITATION.cff files and writes `v1/`, `openapi.json`, `index.html` and this README; `test_api.py` validates the spec and checks every file against it (`--live` checks the deployed copy).

```sh
python3 build_api.py /path/to/folder/with/the/four/dataset/repos
python3 test_api.py          # offline
python3 test_api.py --live   # after deploy
```

## License

Data: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([LICENSE](LICENSE)). Credit "DIVELUX" with a link to https://diveluxsaunahat.com/pages/sauna-tools. Build and test scripts: MIT ([LICENSE-CODE](LICENSE-CODE)).

Not affiliated with or endorsed by UNESCO, Harvia or HUUM. Heater figures are a rule of thumb: check any heater against its maker's manual and a licensed electrician.

Made by [DIVELUX](https://diveluxsaunahat.com/pages/sauna-tools), a small family brand in Irvine, California that makes handmade wool sauna hats.
