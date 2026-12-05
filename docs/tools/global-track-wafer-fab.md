# Global Wafer Fab Tracker

Public dashboard at `/global-track-wafer-fab/` mapping major global advanced-node 300mm semiconductor wafer fabs across leading-edge logic, advanced DRAM/HBM and 3D NAND. English and Chinese pages use the shared local assets and Natural Earth 110m map geometry (`investdiy/web/static/vendor/world-countries-110m.json`). This tool has `visibility: public` and is included in static public exports and the GitHub Actions `update.yml` publication workflow.

## Run

From the repository root, using the project virtual environment:

```bash
.venv/bin/python3 -m investdiy.global_track_wafer_fab
.venv/bin/python3 -m investdiy.server
# Open http://localhost:8765/global-track-wafer-fab/
```

To also query Wikipedia's `List of semiconductor fabrication plants` revision metadata for offline cross-checking (saved under `data/raw/wiki-fabs.json` without overwriting the validated catalog):

```bash
.venv/bin/python3 -m investdiy.global_track_wafer_fab --check-wiki
```

Restart an existing server after adding the tool or changing `TOOL` metadata. Re-running the updater atomically refreshes `data/out/*.csv`; a browser refresh loads the new files.

## Scope and definitions

This tracker covers **advanced-node 300mm wafer fabs only**, organized across four segments:

| Segment | Inclusion threshold | Covered manufacturers |
|---|---|---|
| `logic` | Leading-edge logic at `<= 7nm` class (7nm / N7 / Intel 7 through 3nm, 2nm / Intel 18A / SF2 and 1.4nm / A14 / Intel 14A) | TSMC, Samsung Foundry, Intel Foundry, Rapidus, SMIC |
| `dram` | Advanced 300mm DRAM and HBM (`1alpha` / `1beta` / `1gamma` EUV & DUV, HBM3/3E/4, CXMT G4/G5 DDR5/LPDDR5X) | SK hynix, Micron, CXMT (plus Samsung mixed campuses) |
| `nand` | Advanced 3D NAND (`>= 176` layers, centered on 200L–332L enterprise and client flash) | Samsung (Xi'an & Pyeongtaek), SK hynix / Solidigm, Micron (Singapore), Kioxia / SanDisk JV, YMTC |
| `mixed` | Mega-campuses running both advanced foundry logic and advanced memory lines on one site | Samsung Pyeongtaek (P1–P4, P5) and Samsung Hwaseong |

### Explicit exclusions

- **Mature and specialty logic/memory fabs**: UMC, GlobalFoundries, ESMC Dresden (12–28nm), TSMC Kumamoto Phase 1 (12–28nm; Phase 2 3nm is included), TSMC Fab 14 (12–65nm) and Fab 16 (16/28nm), Samsung Austin S2 (14–65nm), Micron Fab 6 Manassas (mature automotive/industrial DRAM), Hua Hong, Vanguard, Powerchip, STMicro, Infineon, Texas Instruments, Bosch and NXP.
- **Standalone packaging / OSAT plants**: CoWoS, SoIC and HBM back-end stacking/assembly plants are not front-end wafer fabs.
- **Cancelled projects**: Intel Magdeburg (Germany), officially cancelled in July 2025, is excluded from active map entries.
- **Smaller consumer-DRAM lines**: Smaller 10nm-class consumer DRAM fabs such as Nanya Technology are outside this major-fab catalog.

## Capacity disclosure policy

Most major memory and foundry groups (including Samsung Pyeongtaek/Hwaseong, Micron individual fabs, SK hynix Icheon/Cheongju M14/M15/M16 and Kioxia/SanDisk individual plants) disclose consolidated corporate wafer capacity rather than building-level WPM (300mm wafer starts per month) splits.

- Every fab carries an explicit `capacity_basis`:
  - `official_target`: officially announced or government-certified site target (for example, TSMC JASM Fab 23 Phase 2 certified 6,000 WPM, TSMC Fab 21 Phase 1 ~25,000 WPM, SK hynix M15X ~90,000 WPM design capacity).
  - `industry_estimate`: widely reported public industry/analyst estimate (for example, TSMC Fab 18, Intel Fab 34/52, Samsung Xi'an, SK hynix Wuxi/Dalian, YMTC Wuhan, CXMT Hefei/Beijing).
  - `undisclosed`: company does not publish a site-level split; `capacity_wpm` remains blank rather than being fabricated or plotted as zero.
- On the map, known capacities scale by square-root area; undisclosed sites render as a dashed `?` ring so missing disclosure is never mistaken for zero capacity.
- Regional and manufacturer breakdown charts count **tracked sites/campuses** rather than plotting misleading incomplete regional WPM sums, while tooltips surface the known WPM subtotal and disclosure coverage (`k / n` sites).

## Storage, validation and local overrides

Generated files under `investdiy/global_track_wafer_fab/data/` are git-ignored:

| File | Content |
|---|---|
| `data/out/fabs.csv` | Complete bilingual directory of tracked advanced-node wafer fabs, coordinates, nodes, lithography, capacity basis, notes and source URLs |
| `data/out/by_region.csv` | Aggregated site counts, EUV counts and known WPM subtotals by economy/region |
| `data/out/by_company.csv` | Aggregated site counts, status split, EUV counts and known WPM subtotals by manufacturer |
| `data/out/summary.csv` | Single-row overview and `as_of` review date used by the home page |
| `data/raw/wiki-fabs.json` | Optional Wikipedia revision metadata written by `--check-wiki` |
| `data/manual/fab-overrides.json` | Optional local JSON list overriding reviewed fields for existing fab IDs |

### Validation rules

`model.py` validates every record before atomically writing any CSV:
- Unique `id`, recognized `company` and `region`, valid finite coordinates (`-90..90`, `-180..180`).
- Valid `segment`, `status`, `lithography`, `wafer_mm == 300`, and `capacity_basis`.
- Strict consistency between `capacity_basis` and `capacity_wpm` (`undisclosed` requires `None`; otherwise integer WPM within `1,000..2,000,000`).
- Non-future ISO `as_of` date, nonempty bilingual fields, and valid HTTP(S) `sources`.

### Optional local overrides

Create `investdiy/global_track_wafer_fab/data/manual/fab-overrides.json` as a JSON list of `{ "id": "<fab-id>", "updates": { ... } }` objects. Every override must include `as_of` and `sources` and passes full schema validation before replacing any output CSV.

## Limitations

- Mega-campuses such as TSMC Fab 18 (Phases 1–8) and Samsung Pyeongtaek (P1–P4) contain multiple cleanrooms and dynamic process conversions and are represented at campus or major-phase granularity.
- WPM figures across logic, DRAM and 3D NAND are not directly interchangeable due to large differences in mask layers, EUV passes, wafer cost and die complexity.
- Timelines, node assignments and capex for under-construction, planned and delayed facilities remain subject to semiconductor cycles, subsidy disbursements and customer demand.
