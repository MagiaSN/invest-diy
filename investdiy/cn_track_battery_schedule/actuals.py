"""Collect monthly China power and energy-storage battery actuals (sales, installations, exports)."""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from ..common import csvio, net
from .sources import (
    CABIA_SALES_REPORTS,
    CNESA_BASE,
    CNESA_FEED,
    CNESA_INSTALL_REPORTS,
    CNEVPOST_POSTS,
    CV_INSTALL_REPORTS,
    Report,
)

ACTUALS_OUTPUT = Path(__file__).parent / "data/out/actuals.csv"
ACTUALS_FIELDS = ["month", "series", "gwh", "gw", "lfp_gwh", "ncm_gwh", "qualifier", "as_of", "source", "url"]
ACTUAL_SERIES = (
    "power_sales",
    "power_install",
    "power_install_cv",
    "power_export",
    "storage_sales",
    "storage_install",
    "storage_export",
)
MIN_MONTH = "2025-01"
NUMBER = r"(\d+(?:\.\d+)?)"
MONTH_NAMES = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def actual_row(month, series, gwh, as_of, source, url, *, gw="", lfp_gwh="", ncm_gwh="", qualifier="reported"):
    return dict(month=month, series=series, gwh=str(gwh), gw=str(gw), lfp_gwh=str(lfp_gwh), ncm_gwh=str(ncm_gwh),
                qualifier=qualifier, as_of=as_of, source=source, url=url)


def strip_html(html: str, *, collapse_space: bool = False) -> str:
    cleaned = re.sub(r"<style[^>]*>.*?</style>", " ", html, flags=re.S | re.I)
    cleaned = re.sub(r"<script[^>]*>.*?</script>", " ", cleaned, flags=re.S | re.I)
    text = unescape(re.sub(r"<[^>]+>", " ", cleaned))
    return re.sub(r"\s+", "" if collapse_space else " ", text).strip()


def fetch_html(url: str) -> str:
    response = net.get(url)
    charset = re.search(rb'charset=["\']?([\w-]+)', response.content[:5000], re.I)
    encoding = charset[1].decode() if charset else (response.apparent_encoding or "utf-8")
    return response.content.decode(encoding, errors="replace")


def _parse_table(table_html: str) -> list[list[str]]:
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", table_html, re.S | re.I):
        cells = [strip_html(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S | re.I)]
        if cells:
            rows.append(cells)
    return rows


def _parse_year_grid(rows: list[list[str]]) -> dict[str, str]:
    """Parse a Month x Year grid table (e.g. Month | 2024 | 2025 | 2026) into {YYYY-MM: value}."""
    if not rows:
        return {}
    header = rows[0]
    year_cols = [(idx, col.strip()) for idx, col in enumerate(header) if re.fullmatch(r"20\d\d", col.strip())]
    out: dict[str, str] = {}
    for row in rows[1:]:
        if not row:
            continue
        m_num = MONTH_NAMES.get(row[0].strip().lower())
        if not m_num:
            continue
        for idx, year in year_cols:
            if idx < len(row):
                val = row[idx].strip()
                if re.fullmatch(r"\d+(?:\.\d+)?", val):
                    ym = f"{year}-{m_num:02d}"
                    if ym >= MIN_MONTH:
                        out[ym] = val
    return out


def _parse_chemistry_table(rows: list[list[str]]) -> dict[str, tuple[str, str]]:
    """Parse a Month | Ternary (GWh) | LFP (GWh) table into {YYYY-MM: (lfp, ncm)}."""
    if not rows:
        return {}
    header = [c.lower() for c in rows[0]]
    try:
        ncm_idx = next(i for i, c in enumerate(header) if "ternary" in c)
        lfp_idx = next(i for i, c in enumerate(header) if "lfp" in c)
    except StopIteration:
        return {}
    out: dict[str, tuple[str, str]] = {}
    for row in rows[1:]:
        if len(row) <= max(ncm_idx, lfp_idx):
            continue
        m = re.fullmatch(r"([A-Za-z]+)\s+(20\d\d)", row[0].strip())
        if not m:
            continue
        m_num = MONTH_NAMES.get(m[1].lower())
        if not m_num:
            continue
        ym = f"{m[2]}-{m_num:02d}"
        if ym < MIN_MONTH:
            continue
        lfp, ncm = row[lfp_idx].strip(), row[ncm_idx].strip()
        if re.fullmatch(r"\d+(?:\.\d+)?", lfp) and re.fullmatch(r"\d+(?:\.\d+)?", ncm):
            out[ym] = (lfp, ncm)
    return out


def _classify_cnevpost_table(context: str, header: list[str]) -> str | None:
    ctx = context.lower()
    is_chem = any("ternary" in c.lower() for c in header) and any("lfp" in c.lower() for c in header)
    is_grid = any(re.fullmatch(r"20\d\d", c.strip()) for c in header)
    if not is_chem and not is_grid:
        return None
    if "power battery installations" in ctx:
        return "power_install_chem" if is_chem else "power_install"
    if "energy storage battery exports" in ctx and "power battery" not in ctx:
        return "storage_export" if is_grid else None
    if "power battery exports" in ctx and "energy storage" not in ctx:
        return "power_export_chem" if is_chem else "power_export"
    if "power battery and energy storage battery exports" in ctx:
        return "combined_export" if is_grid else None
    return None


def cnevpost_table_rows(html: str, published: str, url: str) -> list[dict]:
    """Extract monthly CABIA installation and export tables embedded in a CnEVPost CABIA post."""
    found: dict[str, list[list[str]]] = {}
    prev_end = 0
    for match in re.finditer(r"<table[^>]*>(.*?)</table>", html, re.S | re.I):
        table_rows = _parse_table(match.group(1))
        before = html[max(prev_end, match.start() - 4000):match.start()]
        prev_end = match.end()
        if not table_rows:
            continue
        # Look at caption and the ld+json Dataset name / heading since the previous table.
        caption = re.search(r"<caption[^>]*>(.*?)</caption>", match.group(1), re.S | re.I)
        ds_names = re.findall(r'"name"\s*:\s*"([^"]+)"', before)
        context = " ".join([
            strip_html(caption.group(1)) if caption else "",
            ds_names[-1] if ds_names else strip_html(before[-600:]),
        ])
        kind = _classify_cnevpost_table(context, table_rows[0])
        if kind and kind not in found:
            found[kind] = table_rows

    required = ("power_install", "power_export", "storage_export")
    missing = [k for k in required if k not in found]
    if missing:
        raise ValueError(f"Missing CABIA tables {missing} in {url}")

    inst_totals = _parse_year_grid(found["power_install"])
    inst_chem = _parse_chemistry_table(found.get("power_install_chem", []))
    exp_power = _parse_year_grid(found["power_export"])
    exp_chem = _parse_chemistry_table(found.get("power_export_chem", []))
    exp_storage = _parse_year_grid(found["storage_export"])
    exp_combined = _parse_year_grid(found.get("combined_export", []))

    if not inst_totals or not exp_power or not exp_storage:
        raise ValueError(f"Empty CABIA tables in {url}")

    rows: list[dict] = []
    for ym, total in sorted(inst_totals.items()):
        lfp, ncm = inst_chem.get(ym, ("", ""))
        if lfp and ncm:
            if Decimal(lfp) + Decimal(ncm) > Decimal(total) + Decimal("0.5"):
                raise ValueError(f"Installations chemistry exceeds total for {ym} in {url}")
        rows.append(actual_row(ym, "power_install", total, published, "cabia_cnevpost", url,
                               lfp_gwh=lfp, ncm_gwh=ncm))

    for ym, total in sorted(exp_power.items()):
        lfp, ncm = exp_chem.get(ym, ("", ""))
        if lfp and ncm:
            if Decimal(lfp) + Decimal(ncm) > Decimal(total) + Decimal("0.5"):
                raise ValueError(f"Power export chemistry exceeds total for {ym} in {url}")
        rows.append(actual_row(ym, "power_export", total, published, "cabia_cnevpost", url,
                               lfp_gwh=lfp, ncm_gwh=ncm))

    for ym, total in sorted(exp_storage.items()):
        if ym in exp_power and ym in exp_combined:
            diff = abs(Decimal(exp_power[ym]) + Decimal(total) - Decimal(exp_combined[ym]))
            if diff > Decimal("0.3"):
                raise ValueError(f"Export split does not match combined total for {ym} in {url}")
        rows.append(actual_row(ym, "storage_export", total, published, "cabia_cnevpost", url))

    return rows


def cnevpost_sales_rows(month: str, html: str, published: str, url: str) -> list[dict]:
    """Extract monthly CABIA power and energy-storage sales from a CnEVPost post's prose."""
    paras = [strip_html(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", html, re.S | re.I)]
    sales_paras = [
        p for p in paras
        if "sales" in p.lower() and "gwh" in p.lower()
        and not any(skip in p.lower() for skip in ("cumulative", "first ", "jan-", "january-", "export"))
    ]
    text = " ".join(sales_paras)
    if not text:
        return []
    combined_m = re.search(
        r"(?:combined|total)?\s*sales of (?:power|EV|the 2 battery categories)(?:[^.]|\.\d){0,90}?" + NUMBER + r"\s*GWh",
        text, re.I,
    )
    power_m = re.search(r"\b(?:power|EV) battery sales\b(?:[^.]|\.\d){0,80}?" + NUMBER + r"\s*GWh", text, re.I)
    storage_m = re.search(r"\benergy[- ]storage battery sales\b(?:[^.]|\.\d){0,80}?" + NUMBER + r"\s*GWh", text, re.I)
    if not (power_m and storage_m):
        return []
    power_val, storage_val = power_m[1], storage_m[1]
    if combined_m:
        diff = abs(Decimal(power_val) + Decimal(storage_val) - Decimal(combined_m[1]))
        if diff > Decimal("0.2"):
            raise ValueError(f"Sales split does not add up for {month} in {url}")
    return [
        actual_row(month, "power_sales", power_val, published, "cabia_cnevpost", url),
        actual_row(month, "storage_sales", storage_val, published, "cabia_cnevpost", url),
    ]


def cabia_sales_rows(report: Report, body: str) -> list[dict]:
    """Extract monthly CABIA power and energy-storage (other) battery sales from Chinese releases."""
    _, month = map(int, report.month.split("-"))
    pattern = (
        rf"(?<!\d[-—–~～]){month}月，?我国动力和(?:其他|储能)电池销量为{NUMBER}GWh"
        rf"[^。；]*[。；]其中，?动力电池销量为{NUMBER}GWh"
        rf"[^；;。]*[；;](?:其他|储能)电池销量为{NUMBER}GWh"
    )
    match = re.search(pattern, body, re.I)
    if not match:
        raise ValueError(f"CABIA monthly sales missing for {report.month} in {report.url}")
    combined, power_val, storage_val = match.groups()
    if abs(Decimal(power_val) + Decimal(storage_val) - Decimal(combined)) > Decimal("0.2"):
        raise ValueError(f"CABIA sales split does not add up for {report.month} in {report.url}")
    return [
        actual_row(report.month, "power_sales", power_val, report.published, report.source, report.url),
        actual_row(report.month, "storage_sales", storage_val, report.published, report.source, report.url),
    ]


def cnesa_install_rows(report: Report, body: str) -> list[dict]:
    """Extract CNESA monthly newly-commissioned domestic new energy storage capacity (GW and GWh)."""
    year, month = map(int, report.month.split("-"))
    pattern = (
        rf"不完全统计(?:[^。；]{{0,50}}?)"
        rf"(?:{year}年)?(?<!\d[-—–~～]){month}月，?国内新增投运新型储能"
        rf"(?:（[^）]+）)?项目(?:装机规模共计)?{NUMBER}GW/{NUMBER}GWh"
    )
    match = re.search(pattern, body, re.I)
    if not match:
        raise ValueError(f"CNESA monthly storage installation missing for {report.month} in {report.url}")
    gw, gwh = match.groups()
    gw_d, gwh_d = Decimal(gw), Decimal(gwh)
    if gw_d <= 0 or gwh_d <= 0 or not (Decimal("0.5") <= gwh_d / gw_d <= Decimal("8.0")):
        raise ValueError(f"Implausible CNESA storage duration ({gw}GW/{gwh}GWh) in {report.url}")
    return [actual_row(report.month, "storage_install", gwh, report.published, report.source, report.url, gw=gw)]


def cv_install_rows(report: Report, body: str) -> list[dict]:
    """Extract CABIA monthly domestic commercial-vehicle power battery installations."""
    year, month = map(int, report.month.split("-"))
    pattern = (
        rf"(?:{year}年)?(?<!\d[-—–~～]){month}月，?(?:国内)?(?:新能源)?商用车"
        rf"(?:动力)?电池(?:国内)?装车量(?:（[^）]+）)?(?:合计)?(达|约|近)?{NUMBER}GWh"
    )
    match = re.search(pattern, body, re.I)
    if not match:
        raise ValueError(f"Commercial vehicle battery installation missing for {report.month} in {report.url}")
    prefix, gwh = match.groups()
    qualifier = "approx" if prefix in ("约", "近") else "reported"
    return [actual_row(report.month, "power_install_cv", gwh, report.published, report.source, report.url,
                       qualifier=qualifier)]


def _cnevpost_post_month(title: str, published: str) -> str | None:
    """Determine the CABIA data month (YYYY-MM) for a CnEVPost monthly installations post."""
    m = re.search(
        r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
        r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b",
        title, re.I,
    )
    if not m:
        return None
    m_num = MONTH_NAMES[m[1].lower()]
    pub_year, pub_month = map(int, published[:7].split("-"))
    year = pub_year - 1 if m_num > pub_month else pub_year
    return f"{year}-{m_num:02d}"


def recent_cnevpost_posts() -> list[dict]:
    """Fetch recent CnEVPost monthly CABIA installation/export/sales posts via WP REST API."""
    matched: dict[str, dict] = {}
    for page in (1, 2, 3):
        posts = net.get(CNEVPOST_POSTS, params={
            "search": "China battery installations",
            "per_page": 30,
            "page": page,
            "_fields": "date,link,title,content",
        }).json()
        if not posts:
            break
        for p in posts:
            published = p["date"][:10]
            if published < "2026-04-01":
                continue
            title = strip_html(p["title"]["rendered"])
            html = p["content"]["rendered"]
            if "CABIA" not in html or "installations" not in title.lower():
                continue
            if "market share" in title.lower() or "top battery" in title.lower():
                continue
            ym = _cnevpost_post_month(title, published)
            if not ym or ym < "2026-03":
                continue
            if ym not in matched or published >= matched[ym]["published"]:
                matched[ym] = dict(month=ym, published=published, url=p["link"], html=html)
        if len(posts) < 30 or posts[-1]["date"][:10] < "2026-04-01":
            break
    if not matched:
        raise ValueError("No recent CnEVPost CABIA monthly posts found")
    return sorted(matched.values(), key=lambda x: x["month"])


def recent_cnesa_reports(known_urls: set[str]) -> list[Report]:
    """Check CNESA's column 58 feed for newer monthly installation reports."""
    reports: list[Report] = []
    seen = set(known_urls)
    for page in (1, 2):
        html = fetch_html(f"{CNESA_FEED}?column_id=58&page={page}")
        for href, title in re.findall(r'<a[^>]+href="(/information/detail/\?[^"]+)"[^>]*title="([^"]+)"', html):
            url = CNESA_BASE + href
            if url in seen:
                continue
            if not re.search(r"(1[0-2]|[1-9])月", title):
                continue
            if not any(k in title for k in ("装机", "新型储能项目", "并网", "储能新增")):
                continue
            if any(bad in title for bad in ("用户侧", "招标", "中标", "备案", "电价", "美国", "欧洲", "印度", "沙特", "德国", "韩国", "全球")):
                continue
            seen.add(url)
            detail_html = fetch_html(url)
            body = strip_html(detail_html, collapse_space=True)
            pub_dates = re.findall(r"202[5-9]-[01]\d-[0-3]\d", detail_html)
            if not pub_dates:
                continue
            published = pub_dates[0]
            pub_year, pub_month = map(int, published[:7].split("-"))
            m = re.search(
                r"不完全统计(?:[^。；]{0,50}?)(?:(202[5-9])年)?(?<!\d[-—–~～])(1[0-2]|[1-9])月，?国内新增投运新型储能"
                r"(?:（[^）]+）)?项目(?:装机规模共计)?" + NUMBER + r"GW/" + NUMBER + r"GWh",
                body, re.I,
            )
            if not m:
                continue
            m_num = int(m[2])
            year = int(m[1]) if m[1] else (pub_year - 1 if m_num > pub_month else pub_year)
            ym = f"{year}-{m_num:02d}"
            if ym >= MIN_MONTH:
                reports.append(Report(ym, published, "cnesa", url))
    return reports


def _fetch_report(item: tuple[str, Report]) -> list[dict]:
    kind, report = item
    body = strip_html(fetch_html(report.url), collapse_space=True)
    if kind == "cabia_sales":
        return cabia_sales_rows(report, body)
    if kind == "cnesa":
        return cnesa_install_rows(report, body)
    if kind == "cv":
        return cv_install_rows(report, body)
    raise ValueError(f"Unknown actuals report kind: {kind}")


def collect_actuals() -> list[dict]:
    """Fetch and validate all monthly power & storage battery actuals and write actuals.csv."""
    hosts = {
        urlsplit(CNEVPOST_POSTS).hostname,
        urlsplit(CNESA_BASE).hostname,
        *(urlsplit(r.url).hostname for r in (*CABIA_SALES_REPORTS, *CNESA_INSTALL_REPORTS, *CV_INSTALL_REPORTS)),
    }
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(net.ensure_resolvable, sorted(h for h in hosts if h)))

    history: dict[tuple[str, str], dict] = {}
    for row in csvio.read_rows(ACTUALS_OUTPUT):
        history[row["series"], row["month"]] = row

    def merge(new_rows: list[dict]) -> None:
        for row in new_rows:
            key = row["series"], row["month"]
            if key not in history or row["as_of"] >= history[key]["as_of"]:
                history[key] = row

    # 1. CnEVPost live CABIA monthly posts (tables from the latest post + sales prose from 2026-03+ posts).
    cnev_posts = recent_cnevpost_posts()
    latest_post = cnev_posts[-1]
    merge(cnevpost_table_rows(latest_post["html"], latest_post["published"], latest_post["url"]))
    for post in cnev_posts:
        merge(cnevpost_sales_rows(post["month"], post["html"], post["published"], post["url"]))

    # 2. Archived Chinese CABIA sales (2025-01..2026-02), CNESA storage installations, and CV installations.
    known_cnesa = {r.url for r in CNESA_INSTALL_REPORTS}
    cnesa_all = (*CNESA_INSTALL_REPORTS, *recent_cnesa_reports(known_cnesa))
    tasks = [
        *(("cabia_sales", r) for r in CABIA_SALES_REPORTS),
        *(("cnesa", r) for r in cnesa_all),
        *(("cv", r) for r in CV_INSTALL_REPORTS),
    ]
    with ThreadPoolExecutor(max_workers=5) as pool:
        for rows in pool.map(_fetch_report, tasks):
            merge(rows)

    rows = sorted(history.values(), key=lambda r: (r["month"], r["series"]), reverse=True)
    ACTUALS_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=ACTUALS_OUTPUT.parent) as stage:
        snapshot = Path(stage) / ACTUALS_OUTPUT.name
        csvio.write_rows(snapshot, rows, ACTUALS_FIELDS)
        snapshot.replace(ACTUALS_OUTPUT)

    for series in ACTUAL_SERIES:
        months = sorted({r["month"] for r in rows if r["series"] == series})
        if months:
            print(f"{series}: {len(months)} reported months, {months[0]} to {months[-1]}")
        else:
            print(f"{series}: 0 reported months")
    return rows
