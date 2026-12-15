# invest-diy

**English** | [简体中文](docs/i18n/README.zh-CN.md)

A small toolbox of self-hosted market dashboards built entirely on public data. Each tool fetches data, computes indicators and serves a bilingual (English / Chinese) web page from a local server; public tools can also be exported as a static snapshot, while local tools are excluded from public exports.

Live snapshot: <https://invest-diy.surge.sh/>

> Everything here is an organisation of public information. It is not investment advice.

## Tools

| Tool | Visibility | What it does |
|---|---|---|
| [Financial Events Calendar](docs/tools/financial-calendar.md) | Public | Company earnings for the S&P 500, Nasdaq-100, Hang Seng Index and CSI 300, US jobs and inflation releases, FOMC meetings and oversight of NVIDIA and Jensen Huang for the current month and next three months, with one week per row and release times in Eastern and Beijing time. |
| [PE Valuation Calculator](docs/tools/pe-calculator.md) | Public | Models earnings growth and distributable profit ratios by stage, plus an independent long-run ratio and equity risk premium, to compare current PE across risk-free rates. Runs entirely in the browser, with annual calculations and CSV export. |
| [Option Portfolio P&L](docs/tools/option-payoff.md) | Public | Compare option portfolios across underlying prices and dates using manually entered legs, premiums and implied volatilities. All calculations run in the browser. |
| [Company Earnings Forecast](docs/tools/company-profit.md) | Public | Zijin Mining, CMOC and CNOOC Limited earnings scenarios with production guidance, editable prices and costs, sensitivity analysis and historical backtests. CMOC covers six metals and phosphate fertilizer. CATL scenarios use EV and storage battery sales and gross profit per Wh. |
| [A-Share National Team ETF Tracker](docs/tools/ashare-track-national-team-etf.md) | Public | Estimates daily net creations and redemptions of the broad-based ETFs held by China's "national team" (Central Huijin, China Securities Finance and others) from exchange-published unit counts, flags entry and exit waves, derives hard lower bounds on its selling from fund reports, and backtests a strategy that follows its estimated position one day later. |
| [China PBoC Gold Reserves Tracker](docs/tools/cn-track-pboc-gold.md) | Public | Tracks the People's Bank of China's official gold reserves month by month since 1977 (SAFE's monthly tables, with IMF data for the earlier history): holdings in tonnes and ounces, monthly additions, the buying streak and buying phases, and gold's value and share of official reserves. |
| [China Lithium Battery Production Schedule Tracker](docs/tools/cn-track-battery-schedule.md) | Local only | Tracks monthly production plans for mainland China and CATL, plus China power and energy-storage battery sales, installations (including commercial vehicles) and exports, with dated source links. |
| [Global Shipping Index Tracker](docs/tools/global-track-container-freight.md) | Local only ([why](docs/tools/global-track-container-freight.md#why-this-tool-is-not-published)) | Tracks all 24 SSE shipping index sections and their components, including container, bulk, tanker, schedule reliability, trade and crew data, with latest periods, units and source update status. |
| [Global Gold Tracker](docs/tools/global-track-gold.md) | Local only | Compares estimated global gold value with US federal debt, tracks monthly gold/oil and gold/silver ratios, charts annual gold demand by sector, and compares holdings and reserve ratios for 18 major economies. |
| [Global Copper Market Tracker](docs/tools/global-track-copper.md) | Local only | Compares COMEX, LME and SHFE copper prices, stocks and premiums; charts annual global supply and demand; maps copper mines with dated status, ownership and reported output. |
| [Global Wafer Fab Tracker](docs/tools/global-track-wafer-fab.md) | Public | Maps major global advanced-node 300mm wafer fabs across leading-edge logic (≤7nm), DRAM/HBM and 3D NAND with process nodes, lithography, wafer capacity basis, status and regional/manufacturer breakdowns. |
| [US Macroeconomic Tracker](docs/tools/us-track-macro.md) | Public | Tracks monthly CPI, final-demand PPI, PCE prices, unemployment, nonfarm payrolls and job gains, and the effective federal funds rate, with daily Cleveland Fed inflation nowcasts overlaid on CPI and PCE charts, independent chart ranges and CSV downloads. |

## Features

- **No framework, no build step**: a standard-library Python HTTP server and plain HTML / JavaScript pages
- **Fully local front end**: charts use a vendored copy of d3; pages load nothing from CDNs
- **Bilingual pages**: every page ships English and Chinese text and picks one from the browser language, with a switch in the top bar
- **Static export**: one command exports only explicitly public tools; local pages and data are excluded
- **Pluggable tools**: a tool is a Python sub-package with a metadata dict and a `web/` folder. The `HOME_TOOLS` list in `investdiy/server.py` sets the home page order

## Quick start

Requires Python 3.10+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/python3 -m investdiy.ashare_track_national_team_etf   # fetch data and compute (first run takes ~10 minutes)
.venv/bin/python3 -m investdiy.server                            # open http://localhost:8765/
```

## Project layout

```
invest-diy/
├── investdiy/
│   ├── server.py        local HTTP server
│   ├── registry.py      discovers tool sub-packages
│   ├── export.py        static export
│   ├── common/          shared Python helpers (HTTP, CSV, market data, fund reports)
│   ├── web/             home page and shared front-end assets
│   └── <tool>/          one sub-package per tool
└── docs/                detailed documentation
```

## Documentation

- [Architecture](docs/architecture.md): server, tool discovery, front-end kit, static export
- [Development guide](docs/development.md): setup, conventions, adding a tool, static export
- Tools: [Global Gold Tracker](docs/tools/global-track-gold.md), [A-Share National Team ETF Tracker](docs/tools/ashare-track-national-team-etf.md), [China PBoC Gold Reserves Tracker](docs/tools/cn-track-pboc-gold.md), [Global Shipping Index Tracker](docs/tools/global-track-container-freight.md), [Global Copper Market Tracker](docs/tools/global-track-copper.md), [Global Wafer Fab Tracker](docs/tools/global-track-wafer-fab.md), [PE Valuation Calculator](docs/tools/pe-calculator.md), [Option Portfolio P&L](docs/tools/option-payoff.md), [Company Earnings Forecast](docs/tools/company-profit.md)

## Contributing

Issues and pull requests are welcome. Please read the [development guide](docs/development.md) first; new pages must be bilingual and must not load third-party scripts from CDNs.

## Disclaimer

The data comes from public sources (stock exchanges, fund periodic reports, official statistics, market data providers) and may contain errors, omissions or delays. Attributions such as "national-team buying" are inferences from public data, not official confirmations. Nothing in this project is investment advice.

The repository contains no market data; each tool fetches it from the original providers when you run it. Check the providers' terms before redistributing fetched data.

## Third-party software

- [d3](https://d3js.org/) v7.9.0, vendored in `investdiy/web/static/vendor/`, ISC License (see `investdiy/web/static/vendor/LICENSE-d3.txt`)

## License

[MIT](LICENSE)
