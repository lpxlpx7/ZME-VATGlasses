# ZME VATGlasses data

VATGlasses data set for the Memphis ARTCC (ZME) on VATSIM, in the [dynamic data format](https://github.com/vatglasses-project/vatglasses-data/wiki/Dynamic-Data-Format). `data/zme` has the same path and file names as in [vatglasses-project/vatglasses-data](https://github.com/vatglasses-project/vatglasses-data).

## Contents

| Path | Content |
|---|---|
| `data/zme/airspace.json` | Airspace, groups, airports |
| `data/zme/positions.json` | Positions, generic callsigns |
| `data/zme/ownership/default.json` | Ownership order for airspace and airports |
| `index.html` | Local preview map of the three files above |
| `tools/build.py`, `tools/src` | Generator and its inputs |

## Sources

- Center split rules: ZME Enroute Standard Operating Procedures V1.3, as implemented in the ZME Airspace Explorer.
- BNA position airspace: Nashville ATCT/TRACON SOP, Appendices 1–4.
- M03 position airspace: Memphis TRACON SOP V3.0.2, Appendix 7-1.
- FSM position airspace: Fort Smith ATCT/Razorback TRACON SOP V1.2, Appendices 4–10.
- HSV position airspace: Huntsville ATCT/TRACON SOP V2.1, section 3-1 and Appendices. Coordinates are taken from the CRC video maps `HSV_NORTH` and `HSV_SOUTH`.
- LIT position airspace: Little Rock ATCT SOP V2.1, sections 5-1-1 and 5-2 and Appendices. Coordinates are taken from the CRC video maps `LIT_NORTH FLOW DC`, `LIT_SOUTH FLOW DC` and `LIT_RH SPLIT`.
- Center frequencies: CRC facility data for ZME, last updated 2026-12-24.

## Differences from upstream

Compared with `data/zme` at upstream commit `369aa6f`:

- Positions `14` (124.350) and `42` (125.850) are defined. Upstream lists them in `ownership/default.json` but not in `positions.json`.
- Ownership orders are rebuilt from the SOP split rules. Every Center position appears in every order, so any one Center position online alone covers all of ZME.
- BNA, M03, FSM, HSV and LIT are divided by position, altitude and runway configuration. `KBNA`, `KMEM`, `KFSM`, `KHSV` and `KLIT` have `runways`.
- `KHUA` follows `KHSV`. Upstream points it to itself.
- "Little Roack Approach" is corrected to "Little Rock Approach". NMM is "Meridian Approach", as in CRC.
- `KUTA` uses the prefix `UTA` instead of `UTM`.
- Center positions have different colours; upstream uses one colour for all of them.
- Center altitude limits fall midway between assigned altitudes (for example 154/155). Upstream uses 150/151. Between positions inside BNA, M03, FSM, HSV and LIT, the 500 ft above a layer belongs to that layer (for example 45/46).
- Lateral Center boundaries are unchanged.

## Known limits

- Tower airspace is not cut out of the TRACON airspace. The LIT pre-arranged coordination areas are not included.
- The HSV SOP gives Final Radar 4,000 ft and 4,500 ft VFR and states no floor. The data uses the surface as the floor.
- An ownership order is fixed per sector, so some combinations of online positions resolve differently from the SOP rules.
- `BNA_G_APP` and `BNA_W_APP` are both 120.600 in CRC. Only `BNA_W_APP` is defined as a position.
- Altitude limits differ from those in `data/zkc`, which leaves overlaps of a few hundred feet along the ZKC boundary.
- The data has not been tested on the VATGlasses site or its Beta site.

## Preview

```
python -m http.server
```

Open `http://localhost:8000`.

## Build

```
pip install "shapely>=2.1"
python tools/build.py <path to airspace-explorer>
```
