"""Calendar-aligned monthly calculations; missing observations stay missing."""

from __future__ import annotations

import calendar
import csv
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
import io
import json
import math
from pathlib import Path

HEADLINE_SERIES = {
    "CPIAUCSL": "cpi_sa",
    "CPIAUCNS": "cpi_nsa",
    "PPIFIS": "ppi_sa",
    "PPIFID": "ppi_nsa",
    "PCEPI": "pce",
    "UNRATE": "unemployment",
    "PAYEMS": "payrolls_k",
    "FEDFUNDS": "fed_funds",
}
DERIVED = ["cpi_yoy", "cpi_mom", "ppi_yoy", "ppi_mom", "pce_yoy", "pce_mom",
           "payrolls_change_k", "unemployment_change_pp", "fed_funds_change_pp"]
LEGACY_FIELDS = ["month", *HEADLINE_SERIES.values(), *DERIVED, "as_of", "fetched_at"]
VARIANTS = json.loads((Path(__file__).parent / "web" / "variants.json").read_text(encoding="utf-8"))
SERIES = HEADLINE_SERIES.copy()
PROVIDERS = {}
INDEX_PAIRS = {
    "cpi": ("CPIAUCSL", "CPIAUCNS"),
    "ppi": ("PPIFIS", "PPIFID"),
    "pce": ("PCEPI", "PCEPI"),
}
RATE_SERIES = set()
variant_fields = []
for family, variants in VARIANTS.items():
    for key, spec in variants.items():
        prefix = f"{family}_{key}"
        for mode in ("index", "nsa", "yoy", "annualized_mom"):
            if mode in spec:
                sid = spec[mode]
                SERIES[sid] = f"{prefix}_{mode}"
                PROVIDERS[sid] = spec.get("provider", "fred")
                variant_fields.append(SERIES[sid])
        if "index" in spec:
            INDEX_PAIRS[prefix] = (spec["index"], spec.get("nsa", spec["index"]))
            variant_fields.append(f"{prefix}_yoy")
        else:
            RATE_SERIES.update((spec["yoy"], spec["annualized_mom"]))
        variant_fields.append(f"{prefix}_mom")
FIELDS = [*LEGACY_FIELDS, *variant_fields]

NOWCAST_MEASURES = {
    "cpi": "cpi",
    "core cpi": "cpi_core",
    "pce": "pce",
    "core pce": "pce_core",
}
NOWCAST_VALUE_FIELDS = [
    "cpi_yoy", "cpi_mom", "cpi_core_yoy", "cpi_core_mom",
    "pce_yoy", "pce_mom", "pce_core_yoy", "pce_core_mom",
]
NOWCAST_FIELDS = ["month", *NOWCAST_VALUE_FIELDS, "updated", "as_of", "fetched_at"]


def observation_value(raw, series_id):
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError(f"{series_id}: non-finite observation {raw}")
    if series_id in RATE_SERIES:
        if value <= -100:
            raise ValueError(f"{series_id}: invalid price change {raw}")
    elif value < 0 or (value == 0 and series_id not in ("UNRATE", "FEDFUNDS")):
        raise ValueError(f"{series_id}: invalid value {raw}")
    return value


def offset(month: str, n: int) -> str:
    year, m = map(int, month.split("-"))
    year, m = divmod(year * 12 + m - 1 + n, 12)
    return f"{year:04d}-{m + 1:02d}"


def parse_series(text: str, series_id: str, today: date | None = None) -> dict[str, float]:
    """Accept FRED's current and legacy date headers, with strict monthly units."""
    today = today or date.today()
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    headers = reader.fieldnames or []
    date_key = next((k for k in ("observation_date", "DATE") if k in headers), None)
    if not date_key or series_id not in headers:
        raise ValueError(f"{series_id}: unexpected CSV headers")
    result = {}
    seen = set()
    for row in reader:
        d = date.fromisoformat(row[date_key])
        if d.day != 1 or d in seen:
            raise ValueError(f"{series_id}: non-monthly or duplicate date {d}")
        seen.add(d)
        raw = row[series_id]
        if raw in ("", "."):
            continue
        value = observation_value(raw, series_id)
        # Only completed observation months are displayed, including FEDFUNDS.
        if d < today.replace(day=1):
            result[d.strftime("%Y-%m")] = value
    if not result:
        raise ValueError(f"{series_id}: no completed monthly observations")
    return result


def build_monthly(series: dict, fetched_at: str, start: str = "1990-01") -> list[dict]:
    legacy = series.keys() == HEADLINE_SERIES.keys()
    if (not legacy and series.keys() != SERIES.keys()) or not all(series.values()):
        raise ValueError("Incomplete macroeconomic snapshot")
    latest = max(max(values) for values in series.values())
    common_latest = min(max(values) for values in series.values())
    year, month = map(int, common_latest.split("-"))
    as_of = date(year, month, calendar.monthrange(year, month)[1]).isoformat()

    def change(sid, m, lag, percent=True):
        current, previous = series[sid].get(m), series[sid].get(offset(m, -lag))
        if current is None or previous is None or (percent and previous == 0):
            return None
        return round((current / previous - 1) * 100 if percent else current - previous, 6)

    source_fields = HEADLINE_SERIES if legacy else SERIES
    rows = []
    m = max(start, min(min(values) for values in series.values()))
    while m <= latest:
        row = {"month": m, "as_of": as_of, "fetched_at": fetched_at}
        row.update({field: series[sid].get(m) for sid, field in source_fields.items()})
        for name, (sa, yoy) in INDEX_PAIRS.items():
            if sa not in series:
                continue
            row[f"{name}_yoy"] = change(yoy, m, 12)
            row[f"{name}_mom"] = change(sa, m, 1)
        if not legacy:
            annualized = row["pce_trimmed_annualized_mom"]
            row["pce_trimmed_mom"] = (
                None if annualized is None else round(100 * math.expm1(math.log1p(annualized / 100) / 12), 6)
            )
        row["payrolls_change_k"] = change("PAYEMS", m, 1, False)
        row["unemployment_change_pp"] = change("UNRATE", m, 1, False)
        row["fed_funds_change_pp"] = change("FEDFUNDS", m, 1, False)
        rows.append(row)
        m = offset(m, 1)
    if not rows:
        raise ValueError("No observations in the display period")
    return list(reversed(rows))


class _NowcastTableParser(HTMLParser):
    """Extract caption, header and tbody rows from HTML tables."""

    def __init__(self):
        super().__init__()
        self.tables: list[dict] = []
        self._table: dict | None = None
        self._section: str | None = None
        self._in_caption = False
        self._caption_parts: list[str] = []
        self._row: list[str] | None = None
        self._cell_parts: list[str] | None = None
        self._cell_is_header = False

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "table":
            self._table = {"caption": "", "headers": [], "rows": []}
            self._section = None
        elif self._table is None:
            return
        elif tag == "caption":
            self._in_caption = True
            self._caption_parts = []
        elif tag in ("thead", "tbody", "tfoot"):
            self._section = tag
        elif tag == "tr":
            self._row = []
        elif tag in ("th", "td") and self._row is not None:
            self._cell_parts = []
            self._cell_is_header = tag == "th"

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self._table is None:
            return
        if tag == "caption" and self._in_caption:
            self._table["caption"] = " ".join("".join(self._caption_parts).split())
            self._in_caption = False
        elif tag in ("th", "td") and self._cell_parts is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell_parts).split()))
            self._cell_parts = None
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                if self._section == "thead" or (self._section is None and not self._table["headers"] and self._cell_is_header):
                    if not self._table["headers"]:
                        self._table["headers"] = self._row
                elif self._section != "tfoot":
                    self._table["rows"].append(self._row)
            self._row = None
        elif tag in ("thead", "tbody", "tfoot"):
            self._section = None
        elif tag == "table":
            self.tables.append(self._table)
            self._table = None

    def handle_data(self, data):
        if self._in_caption:
            self._caption_parts.append(data)
        elif self._cell_parts is not None:
            self._cell_parts.append(data)


def parse_nowcast_month(raw: str) -> str:
    text = " ".join(raw.split())
    for fmt in ("%B %Y", "%b %Y", "%Y-%m"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m")
        except ValueError:
            continue
    raise ValueError(f"Invalid Cleveland Fed nowcast month: {raw!r}")


def parse_nowcast_updated(raw: str, today: date | None = None) -> str:
    text = " ".join(raw.split())
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    parts = text.split("/")
    if len(parts) == 2 and all(part.isdigit() for part in parts):
        month, day = int(parts[0]), int(parts[1])
        ref = today or date.today()
        candidates = []
        for year in (ref.year - 1, ref.year, ref.year + 1):
            try:
                candidates.append(date(year, month, day))
            except ValueError:
                continue
        if candidates:
            past_or_today = [d for d in candidates if d <= ref + timedelta(days=1)]
            chosen = max(past_or_today) if past_or_today else min(candidates, key=lambda d: abs((d - ref).days))
            return chosen.isoformat()
    raise ValueError(f"Invalid Cleveland Fed nowcast update date: {raw!r}")


def parse_nowcast_value(raw: str, field: str) -> float | None:
    text = " ".join(raw.split()).rstrip("%").strip()
    if text in ("", "-", "—", "–", ".", "N/A", "n/a"):
        return None
    value = float(text)
    if not math.isfinite(value) or value <= -100:
        raise ValueError(f"{field}: invalid nowcast value {raw!r}")
    return 0.0 if value == 0 else value


def parse_nowcast(html: str, today: date | None = None) -> dict:
    """Parse monthly MoM and YoY inflation nowcast tables from the Cleveland Fed page."""
    parser = _NowcastTableParser()
    parser.feed(html)
    parser.close()
    tables: dict[str, dict] = {}
    for table in parser.tables:
        caption = table["caption"].lower()
        if "month-over-month" in caption:
            mode = "mom"
        elif "year-over-year" in caption:
            mode = "yoy"
        else:
            continue
        if mode in tables:
            raise ValueError(f"Duplicate Cleveland Fed nowcast {mode} table")
        tables[mode] = table
    if set(tables) != {"mom", "yoy"}:
        raise ValueError("Missing Cleveland Fed monthly MoM or YoY nowcast table")

    months: dict[str, dict] = {}
    for mode, table in tables.items():
        headers = {name.lower(): idx for idx, name in enumerate(table["headers"])}
        required = {"month", "updated", *NOWCAST_MEASURES}
        if not required.issubset(headers):
            raise ValueError(f"Unexpected Cleveland Fed {mode} table headers: {table['headers']}")
        seen = set()
        for row in table["rows"]:
            if len(row) <= max(headers[k] for k in required):
                raise ValueError(f"Truncated Cleveland Fed {mode} row: {row}")
            month = parse_nowcast_month(row[headers["month"]])
            if month in seen:
                raise ValueError(f"Duplicate Cleveland Fed {mode} month: {month}")
            seen.add(month)
            updated = parse_nowcast_updated(row[headers["updated"]], today=today)
            entry = months.setdefault(month, {"updated": updated})
            if updated > entry["updated"]:
                entry["updated"] = updated
            for col_name, prefix in NOWCAST_MEASURES.items():
                field = f"{prefix}_{mode}"
                entry[field] = parse_nowcast_value(row[headers[col_name]], field)

    if not months or not any(entry.get(f) is not None for entry in months.values() for f in NOWCAST_VALUE_FIELDS):
        raise ValueError("No Cleveland Fed inflation nowcast observations found")
    as_of = max(entry["updated"] for entry in months.values())
    return {"as_of": as_of, "months": months}


def build_nowcast(nowcast: dict, fetched_at: str) -> list[dict]:
    """Format parsed Cleveland Fed nowcast data into newest-first CSV rows."""
    months = nowcast.get("months") or {}
    as_of = nowcast.get("as_of")
    if not months or not as_of:
        raise ValueError("Incomplete Cleveland Fed inflation nowcast snapshot")
    date.fromisoformat(as_of)
    rows = []
    for month in sorted(months, reverse=True):
        entry = months[month]
        row = {
            "month": month,
            **{field: entry.get(field) for field in NOWCAST_VALUE_FIELDS},
            "updated": entry["updated"],
            "as_of": as_of,
            "fetched_at": fetched_at,
        }
        rows.append(row)
    if not any(row[field] is not None for row in rows for field in NOWCAST_VALUE_FIELDS):
        raise ValueError("No Cleveland Fed inflation nowcast observations in snapshot")
    return rows
