# Development guide

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python3 -m investdiy.server            # http://localhost:8765/
.venv/bin/python3 -m investdiy.server --port 9000 --host 0.0.0.0
```

Run every command from the repository root; the Python package is `investdiy`. Pass `--host 0.0.0.0` to reach the server from other devices on the network.

Restart the server after changing `investdiy/server.py`, `investdiy/registry.py`, any `TOOL` dict, or after adding a tool. Pages and data files are read on every request, so a browser refresh is enough for those. See [Architecture](architecture.md) for how the pieces fit together.

## Conventions

- **One tool, one sub-package** under `investdiy/`. Do not add other top-level directories for tools.
- **Shared code goes in shared places**: logic used by two or more tools belongs in `investdiy/common/` (Python) or `investdiy/web/static/` (front end), not copied between tools.
- **No CDNs**: pages load only local files. Third-party libraries are vendored under `investdiy/web/static/vendor/` with a version number in the file name.
- **Bilingual pages**: every page, including new ones, must work in English and Chinese (see [Bilingual pages](architecture.md#bilingual-pages)).
- **Disclaimer in one place**: `site.js` adds the disclaimer to every footer, so pages do not repeat it. A page's "About" section describes what the page does, where the data comes from, how it is computed and its limitations.
- **Charts**: each time-series chart has its own range picker; ranges are not stored in the URL.
- **Data is not committed**: `investdiy/*/data/` and `investdiy/dist/` are git-ignored and can be rebuilt with each tool's update command.
- **English first**: code comments and documentation are written in English. Translations of reader-facing documents go in `docs/i18n/` (for example `docs/i18n/README.zh-CN.md`).

### Naming trackers

Tools that fetch data on a schedule and show trends and signals are named "market + track + topic":

| Field | Rule | Example |
|---|---|---|
| `title` (Chinese) | `<market><topic>数据跟踪` | A股国家队宽基ETF数据跟踪 |
| `title_en` | `<Market> <Topic> Tracker` | A-Share National Team ETF Tracker |
| `kind` / `kind_en` | `数据跟踪` / `Tracker` | |
| package | `<market>_track_<topic>` | `ashare_track_national_team_etf` |
| `slug` | package name with hyphens | `ashare-track-national-team-etf` |

Market codes: `ashare` (China A-shares), `cn` (China, outside the stock market: macro and official data such as the central bank's reserves), `hk` (Hong Kong), `us` (United States), `kr` (Korea), `global` (cross-market). Starting with the market keeps tools of the same market together; `_track_` leaves room for other kinds of tools.

## Adding a tool

1. Create `investdiy/<package>/__init__.py` with a `TOOL` dict:

   ```python
   TOOL = {
       "slug": "ashare-track-xxx",             # URL segment; not api / static / common / web
       "visibility": "local",                # local (default) or public; only public tools are exported
       "title": "A股xxx数据跟踪",
       "description": "一句话说明",
       "kind": "数据跟踪",
       "title_en": "A-Share xxx Tracker",
       "description_en": "One-line description",
       "kind_en": "Tracker",
       "update": "python -m investdiy.<package>",
       "asof_file": "data/out/xxx.csv",        # optional: first row's as_of column, shown as "data as of"
       "max_stale_days": 45,                   # optional: days before the scheduled update fails on stale data (default 10; for monthly data)
   }
   ```

2. Add `__main__.py` so that `python -m investdiy.<package>` fetches and recomputes everything, writing page data to `data/out/`.
3. Add `web/index.html` with the shared assets in the order listed in [Architecture](architecture.md#front-end-kit), plus `web/strings.js` (dictionary) and `web/app.js` (page code). Read data with relative paths, e.g. `kit.csv('data/xxx.csv')`.
4. Reuse shared helpers with relative imports: `from ..common import net, market, fund_reports`.
5. Choose `visibility`: use `"local"` for local access only, or explicitly set `"public"` to include the tool in static exports and the Surge update/publish workflow. Missing visibility defaults to local; unknown values fail discovery. Insert the tool's slug at the desired position in the `HOME_TOOLS` list in `investdiy/server.py`, then restart the server.
6. Document the tool in `docs/tools/<slug>.md` (method, data sources, validation, limitations) and add it to the tools table in `README.md`.

Further pages of the same tool sit next to `index.html` (for example `web/backtest.html`, served at `/<slug>/backtest.html`).

## Checking changes

- `curl -s -o /dev/null -w "%{http_code}" http://localhost:8765/api/tools.json` should print `200`.
- Open the page in both languages and at a narrow width (about 400px); tables may scroll horizontally, the page itself should not.
- `node --check <file>.js` catches syntax errors in page scripts; a broken dictionary file stops the whole page from translating.

## Data update SOP

When the user asks to update data, follow this four-stage order:

1. **Pull the latest available GitHub Actions data to local** (including separate collection workflows).
2. **Run local data updates** for tools not covered by Actions (plus any tool explicitly requested or rebuilt after local code changes).
3. **Sync the latest public updates to GitHub** (push unpushed code commits if needed and refresh Actions via `update.yml`, without committing git-ignored data or leaking local-only tools).
4. **Publish the public site** (`invest-diy.surge.sh`) — **if the user did not explicitly ask to publish, ask them before publishing**.

Apply all four stages unless the user specifies a narrower scope (for example, "pull Actions data only" or "update local tools only"). If the user already confirmed publication, Step 3 and Step 4 can be combined into a single `update.yml` run with `publish=true`.

### Prerequisites and coverage

Read `.github/workflows/` and the tools returned by `investdiy.registry.discover()` before deciding which tools need Actions sync versus local fetching. Coverage depends on the workflow's actual collection logic, not just a tool's `visibility`: a local tool can have a dedicated workflow. Use the repository's default branch unless the user specifies another branch. Run commands from the repository root using `.venv/bin/python3`; GitHub Actions downloads and workflow dispatches require authenticated `gh` with repository/Actions access.

Current coverage:

| Tool | Visibility | Routine refresh source | Synced to `update.yml` / Surge? |
|---|---|---|---|
| `ashare-track-national-team-etf` | `public` | `update.yml` → `site` artifact | Yes |
| `cn-track-pboc-gold` | `public` | `update.yml` → `site` artifact | Yes |
| `company-profit` | `public` | `update.yml` → `site` artifact (metal prices and FX snapshot) | Yes |
| `us-track-macro` | `public` | `update.yml` → `site` artifact (monthly US macro + daily Cleveland Fed nowcasts) | Yes |
| `financial-calendar` | `public` | `update.yml` → `site` artifact (daily macro schedules and constituent earnings) | Yes |
| `global-track-wafer-fab` | `public` | `update.yml` → `site` artifact (curated advanced-node wafer fab catalog) | Yes |
| `pe-calculator` | `public` | Browser-only; no data update needed | Page only |
| `option-payoff` | `public` | Browser-only; no data update needed | Page only |
| `global-track-container-freight` | `local` | `sse-update.yml` → `sse-history-encrypted` artifact via the sync command | **No** (separate encrypted workflow only) |
| `cn-track-battery-schedule` | `local` | Local update command (TD market estimates and reviewed CATL reports) | No |
| `global-track-gold` | `local` | Local update command; no Actions coverage | No |
| `global-track-copper` | `local` | Local update command; no Actions coverage | No |

### 1. Pull GitHub Actions data to local

**Public tools:** select the newest retained `site` artifact from a completed `update.yml` run on the default branch. The existing helper checks the workflow, repository, branch and artifact expiry. For example, inspect the selected run with:

```bash
.venv/bin/python3 - <<'PY'
from investdiy.common.github_actions import latest_artifact
artifact = latest_artifact("MagiaSN/invest-diy", "update.yml", "site")
print("Run ID:", artifact["workflow_run"]["id"])
print("Run URL:", artifact["run_url"])
print("Conclusion:", artifact["run_conclusion"])
PY
```

Download that run's artifact into a new staging directory, substituting the printed run ID:

```bash
refresh_stage=$(mktemp -d /tmp/invest-diy-refresh.XXXXXX)
gh run download RUN_ID --repo MagiaSN/invest-diy --name site --dir "$refresh_stage"
```

Inspect the staged `api/tools.json` and each requested tool's `<slug>/data/` files. Confirm required CSVs, headers and data dates against the local tool before installing anything. Back up the existing `investdiy/<package>/data/out/` outside the data directory, then copy the validated `<slug>/data/` snapshot into that tool's `data/out/`. Preserve newer local data and local-only history; if dates or coverage regress, keep the local copy and report the discrepancy. Keep each tool's outputs consistent rather than mixing files from different snapshots. Do not copy artifact pages or scripts over source files, or replace raw data/cache directories: `site` contains dashboard outputs, not the complete Actions cache.

The `site` artifact is currently retained for seven days. A failed publication job can still leave valid exported data; check the update/export jobs and artifact contents instead of rejecting a run solely because publication failed. Record the run URL and imported data dates. `git pull` does not retrieve these ignored data files.

**Shipping:** use the existing importer, which downloads, decrypts, merges local history and rebuilds outputs:

```bash
.venv/bin/python3 -m investdiy.global_track_container_freight.sync
```

This requires `gpg` and the local key file `~/.local/share/invest-diy/sse-data-passphrase`; never print the key or put it on the command line. See [shipping synchronization](tools/global-track-container-freight.md#pull-actions-data-to-the-local-dashboard) for overrides, backup behavior and validation. The importer can retain successful source updates from a partially failed collection run; report those failures along with source dates/status.

Missing/expired artifacts, authentication failures or a missing decryption key are synchronization failures, not evidence that a tool lacks Actions coverage. Preserve existing data, continue with independent tools, and report the failure. Do not silently fall back to a full local fetch for an Actions-covered tool; follow an explicit user request for such a fallback.

### 2. Run local data updates

After attempting the Actions imports, run the `TOOL["update"]` command for each uncovered tool in scope, replacing its Python executable with `.venv/bin/python3` and preserving any arguments. Run each requested local update independently even if another fails:

```bash
.venv/bin/python3 -m investdiy.cn_track_battery_schedule
.venv/bin/python3 -m investdiy.global_track_gold
.venv/bin/python3 -m investdiy.global_track_copper
```

Skip tools without an update command (`pe-calculator` and `option-payoff`). Do not refetch Actions-covered tools (`ashare-track-national-team-etf`, `cn-track-pboc-gold`, `company-profit`, `us-track-macro`, `financial-calendar`, `global-track-container-freight`) merely because their imported data uses a different release cadence, unless the user explicitly asks to refresh them locally or local code/source changes require a local rebuild. Recheck the uncovered list whenever workflows or tools change.

### 3. Sync updates to GitHub

Data directories (`investdiy/*/data/` and `investdiy/dist/`) are git-ignored and **must never be committed**. Local-only tools (`visibility: local`, including `global-track-container-freight`, `cn-track-battery-schedule`, `global-track-gold` and `global-track-copper`) **must never enter `update.yml`, public exports or plaintext seed archives**; shipping's cloud history is managed exclusively by `sse-update.yml`.

1. **Push unpushed code changes (if any):** inspect `git status --short` and `git log origin/<branch>..HEAD --oneline`. Confirm no data files or backups are staged, then push commits on the default branch (`git push origin main`) so GitHub Actions runs the latest code.
2. **Refresh public tools on GitHub Actions (default path):** dispatch `update.yml` on the default branch with the narrowest applicable `refresh_scope` (`financial-calendar`, `company-profit`, `us-track-macro`, `ashare-track-national-team-etf`, `global-track-wafer-fab`, or `all`) and `seed=false`. Set `-f publish=true` if Step 4 is already explicitly approved, or `-f publish=false` when waiting for publication confirmation:

   ```bash
   gh workflow run update.yml --repo MagiaSN/invest-diy --ref main -f refresh_scope=SCOPE -f publish=false
   ```

   This preserves Actions' complete raw cache for untouched public tools, updates the requested public tool(s) in the cloud, saves the new cache and uploads a fresh `site` artifact.
3. **Avoid blind `seed=true`:** `seed=true` replaces the entire Actions cache with `seed.tar.gz`. Because Step 1 only imports `data/out/` from `site`, local raw caches (`data/*.csv` / `data/raw/`) for public tools can be older than Actions' own cache. Use `seed=true` only to bootstrap after cache eviction or when every included public tool's complete raw + output cache has been verified locally—and pack **only public tool data directories**, never `visibility: local` tools (especially `global_track_container_freight`). Delete the temporary `seed-data` draft release once the run saves its cache.
4. **Watch the workflow run** (`gh run watch RUN_ID --repo MagiaSN/invest-diy --exit-status`) and verify that `update` succeeded and passed the data freshness check. If no public code or public data changed since the latest Actions run, skip dispatching `update.yml` and report that Actions is already current.

### 4. Publish the site (ask unless explicitly requested)

Before publishing to `https://invest-diy.surge.sh/`:

- **If the user did not explicitly request publication**, stop after confirming the updated data/workflow status and **ask the user** whether to publish (and by which path):
  1. Trigger `update.yml` with `-f publish=true` (recommended when syncing through Actions; can be combined with Step 3 when publication is already requested).
  2. Skip publishing (leave `publish=false` / local only).
  3. Run `.venv/bin/python3 local/publish.py` directly from local public `data/out/` (only if the user explicitly wants to publish locally without running Actions).
- **If the user explicitly requested publication**, proceed directly via `update.yml` with `-f publish=true` (combined with Step 3 when applicable) or `local/publish.py` if specified, wait for `publish` to finish, and verify the live site (`https://invest-diy.surge.sh/api/tools.json` and the updated tool's public data files).

### 5. Verify and report

Inspect each updated tool's output dates and source status; a zero exit code alone does not prove every source refreshed successfully. Distinguish the last check time from the actual observation period, and report retained older data or partial failures. Start the local server if needed and verify that `curl -s -o /dev/null -w "%{http_code}" http://localhost:8765/api/tools.json` prints `200`. Data-only changes need a page refresh, not a server restart.

Report:
- Which tools were imported from Actions (with run links),
- Which were updated locally and which needed no update,
- Whether code/data were synced to GitHub Actions (with run links) and whether the live site was published (or is awaiting confirmation),
- Any failures, partial updates or stale sources.

Keep downloaded data and backups out of git; inspect `git status --short` before finishing.

## Static export

Only tools with `TOOL["visibility"] = "public"` are exported as static files for Surge or another static host. The local server continues to serve both public and local tools:

```bash
.venv/bin/python3 -m investdiy.export                 # export to investdiy/dist/
.venv/bin/python3 -m investdiy.export --out ../site   # export elsewhere (an empty folder or a previous export)
cd investdiy/dist && python3 -m http.server           # preview
```

- The snapshot is static: run each public tool's update command first, then export.
- The export includes public tools' pages, scripts and `data/out/` CSV files only. Local tools are also absent from `/api/tools.json`; direct URLs to their pages or data cannot resolve in the export.
- Rebuilding clears the previous export, including tools newly marked local. Source directories and local data are retained. The maintainer's `local/publish.py` uses this same filtered exporter.
- A visibility change affects the hosted site only after the next deployment. Merely exporting does not change an existing Surge deployment.

## Scheduled updates

Only tools explicitly marked `visibility: public` enter the public export and publication workflow. Missing visibility defaults to local. ETF, China PBoC gold reserves, US macroeconomic data, the financial calendar, the global wafer fab tracker, the PE calculator, the option portfolio calculator and company-profit are public; global gold, copper, China lithium battery schedules and the SSE shipping tracker are local. Browser-only tools without an update command skip data refresh and freshness checks. The shipping tracker's [separate collection workflow](tools/global-track-container-freight.md#publication-times-and-scheduled-collection) saves encrypted history and never publishes pages to Surge.

### Local-first execution with GitHub Actions fallback

Routine updates for both `update.yml` (public tools + Surge) and `sse-update.yml` (encrypted shipping indices) run **local-first at the primary Beijing times**, with **GitHub Actions scheduled 60 minutes later as an automatic fallback**:

1. **Local primary run** (`.venv/bin/python3 -m investdiy.common.routine_update run-local --group public|sse --slot <slot>`):
   - Public slots absorb any newer fallback snapshot produced while the host was offline, run tools due for that slot (plus any tool missing outputs or lagging the live site), verify data freshness against `invest-diy.surge.sh/api/tools.json`, export and publish to Surge, upload a collaborator-only fallback snapshot (`public-data-snapshot` draft release, strictly `visibility: public` tools only), and record the slot's Beijing completion timestamp in the GitHub repository variable `LOCAL_UPDATE_STATE`.
   - Shipping (`sse`) slots merge any newer Actions encrypted artifact via `sync`, run `collect`, upload an AES-256 GPG-encrypted fallback snapshot (`sse-history-snapshot` draft release), and — only when every source validates cleanly — record the slot in `LOCAL_SSE_UPDATE_STATE`.
   - If any local step fails or the host is offline, no marker is written so GitHub Actions takes over 60 minutes later.
2. **GitHub Actions fallback** (`.github/workflows/update.yml` and `.github/workflows/sse-update.yml`):
   - A lightweight `check` job runs first. For `schedule` triggers, if `LOCAL_UPDATE_STATE` / `LOCAL_SSE_UPDATE_STATE` shows the matching slot completed locally within the last 4 hours, `update`/`publish` (or `collect`) are skipped. Manual `workflow_dispatch` runs always execute.
   - When Actions runs as fallback, it compares its cached history against the collaborator-only draft release snapshot and restores whichever is newer, preventing 7-day Actions cache eviction and cross-slot `asof < live` regressions.

### Pure-Linux local scheduler setup

Schedule management is pure Linux (compatible with Linux servers/desktops and WSL2 without Windows dependencies). It uses `systemd --user` timers by default (with `Persistent=false` so missed slots while powered off are left to GitHub Actions) and falls back to `crontab` (`CRON_TZ=Asia/Shanghai`) when systemd is unavailable:

```bash
.venv/bin/python3 -m investdiy.common.local_scheduler install              # auto-detect systemd or cron
.venv/bin/python3 -m investdiy.common.local_scheduler status               # inspect next trigger times
.venv/bin/python3 -m investdiy.common.local_scheduler uninstall            # remove installed timers/crontab block
.venv/bin/python3 -m investdiy.common.local_scheduler install --backend cron
```

Prerequisites on the local host: authenticated `gh` (`gh auth status`), logged-in Surge CLI (`npx --yes surge@0.44.5 whoami`), and `~/.local/share/invest-diy/sse-data-passphrase` for encrypted shipping snapshots. Optional environment variables (such as proxy settings or `SSE_COOKIE`) can be placed in `~/.local/share/invest-diy/env` (chmod `600`, outside git). On WSL2 without Windows Task Scheduler, `systemd --user` timers fire while the WSL instance is active; when WSL or the host is stopped, GitHub Actions automatically handles the delayed fallback runs.

### Schedule slots (Beijing time)

All slot definitions live in `investdiy/common/update_schedule.py` and are shared by the local scheduler and GitHub Actions:

- **Financial calendar** (`calendar`): local **08:33** daily (Actions fallback **09:33**, `33 1 * * *` UTC). Collects US economic release/meeting dates and company earnings. Other slots reuse the cached pair or rebuild if missing or mismatched.
- **Company profit** (`profit_am`, `profit_pm`): local **09:17** and **16:17** Monday–Friday (Actions fallback **10:17** and **17:17**, `17 2 * * 1-5` and `17 9 * * 1-5` UTC). Refreshes all four metal quotes and FX and catches up ETF if cached data lags the previous weekday. Historical baseline bootstraps from a checksum-pinned public release asset.
- **ETF** (`etf_am`, `etf_pm`): local **09:37** Tuesday–Saturday for final units of T-1 and **23:47** Monday–Friday for preliminary units of day T (Actions fallback **10:37** Tue–Sat `37 2 * * 2-6` UTC and **00:47** Tue–Sat `47 16 * * 1-5` UTC).
- **US macro** (`us_macro`): local **09:43** daily (Actions fallback **10:43**, `43 2 * * *` UTC). Refreshes FRED/BLS/BEA series and daily Cleveland Fed inflation nowcasts.
- **PBoC gold** (`gold`): local **23:53** on the 7th–10th and 15th (Actions fallback **00:53** on the 8th–11th and 16th, `53 16 7-10,15 * *` UTC, evaluated against the logical prior Beijing day). Always runs on logical day 7 and revision day 15; retries on logical days 8–10 only while the prior month is missing.
- **Shipping indices** (`sse_09`, `sse_13`, `sse_15`, `sse_17`, `sse_20`): local **09:37 / 13:37 / 15:37 / 17:37 / 20:37** daily (Actions fallback **10:37 / 14:37 / 16:37 / 18:37 / 21:37**, `37 2,6,8,10,13 * * *` UTC as five individual cron triggers).
- **Manual and bootstrap**: "Run workflow" defaults to refreshing all public data tools; choose `ashare-track-national-team-etf`, `company-profit`, `us-track-macro`, `financial-calendar` or `global-track-wafer-fab` as the refresh scope to refresh only the selected tool while reusing other tools’ valid cached outputs. Publication can be disabled independently. Missing data is rebuilt on any run, including after cache eviction.

- **Secrets**: create an environment named `Publish` under Settings → Environments and add two environment secrets: `SURGE_LOGIN` (the surge account email) and `SURGE_TOKEN` (printed by `npx --yes surge@0.44.5 token`).
- **Data between runs**: `investdiy/*/data/` is never committed. Actions keeps `investdiy/*/data/` in the Actions cache and additionally synchronizes with the collaborator-only `public-data-snapshot` draft release (public tools only) so long streaks of local-only runs never cause a 7-day cache eviction or stale fallback. Shipping uses encrypted artifacts (`sse-history-encrypted`) and the encrypted `sse-history-snapshot` draft release. Local data folders still need independent backups.
- **Seeding from local data**: to manually seed Actions after an emergency reset, pack **only public tools' verified complete raw + output data directories** (never `investdiy/*/data` as a wildcard, which would include `visibility: local` tools such as plaintext SSE shipping data, and never overwrite fresher Actions raw caches with stale local raw files), upload to a draft release (`seed-data`), run `update.yml` with "seed" checked, then delete the release:

  ```bash
  tar czf seed.tar.gz --exclude='*.tmp' \
    investdiy/ashare_track_national_team_etf/data \
    investdiy/cn_track_pboc_gold/data \
    investdiy/company_profit/data \
    investdiy/financial_calendar/data \
    investdiy/us_track_macro/data
  gh release create seed-data seed.tar.gz --draft --title seed-data --notes "Seed data for the update workflow"
  gh workflow run update.yml -f seed=true
  gh release delete seed-data --yes        # after the run has saved the cache
  ```
- **Run summary**: the Actions summary records whether the gate ran or skipped (with the local completion timestamp) and lists every tool's updated date, live date and maximum allowed age.
- **Safety checks**: neither local nor Actions publishes if a tool's "data as of" date is older than the live site's, and both fail when a tool's data has not advanced for more than 10 days (or the tool's `max_stale_days`, such as 45 for monthly data). GitHub emails the repository owner when a fallback run fails.
- **Inactivity**: GitHub disables scheduled workflows in public repositories after 60 days without commits; re-enable them from the Actions tab.
