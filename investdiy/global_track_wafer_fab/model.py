"""Validation, aggregation and atomic CSV export for the global wafer fab tracker."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
import json
import math
from pathlib import Path
from urllib.parse import urlparse

from ..common.csvio import atomic_csv
from .catalog import (
    CAPACITY_BASES,
    COMPANIES,
    FABS,
    LITHOGRAPHIES,
    REGIONS,
    SEGMENTS,
    STATUSES,
)

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
OUT_DIR = DATA_DIR / "out"

FAB_FIELDS = [
    "id",
    "company",
    "company_en",
    "company_zh",
    "name_en",
    "name_zh",
    "region",
    "region_en",
    "region_zh",
    "city_en",
    "city_zh",
    "latitude",
    "longitude",
    "segment",
    "status",
    "leading_node",
    "nodes_en",
    "nodes_zh",
    "lithography",
    "wafer_mm",
    "capacity_wpm",
    "capacity_basis",
    "capacity_note_en",
    "capacity_note_zh",
    "start_year",
    "investment_usd_bn",
    "products_en",
    "products_zh",
    "note_en",
    "note_zh",
    "sources",
    "as_of",
]

REGION_FIELDS = [
    "region",
    "region_en",
    "region_zh",
    "total_fabs",
    "operating_ramping",
    "construction_planned",
    "logic_fabs",
    "dram_fabs",
    "nand_fabs",
    "mixed_fabs",
    "euv_fabs",
    "known_capacity_wpm",
    "known_capacity_count",
    "as_of",
]

COMPANY_FIELDS = [
    "company",
    "company_en",
    "company_zh",
    "hq",
    "total_fabs",
    "operating_ramping",
    "construction_planned",
    "logic_fabs",
    "dram_fabs",
    "nand_fabs",
    "mixed_fabs",
    "euv_fabs",
    "known_capacity_wpm",
    "known_capacity_count",
    "as_of",
]

SUMMARY_FIELDS = [
    "as_of",
    "total_fabs",
    "logic_fabs",
    "dram_fabs",
    "nand_fabs",
    "mixed_fabs",
    "operating_fabs",
    "ramping_fabs",
    "construction_fabs",
    "planned_fabs",
    "delayed_fabs",
    "euv_fabs",
    "high_na_euv_fabs",
    "regions_count",
    "companies_count",
    "known_capacity_wpm",
    "known_capacity_count",
    "undisclosed_capacity_count",
]


def _valid_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _check_nonempty_str(row: dict, key: str) -> str:
    val = row.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"Missing or empty '{key}' for fab {row.get('id')!r}")
    return val.strip()


def validate_fab(row: dict, *, today: date | None = None) -> dict:
    """Validate one fab record and return a normalized dict ready for export."""
    today = today or date.today()
    ident = _check_nonempty_str(row, "id")
    company = _check_nonempty_str(row, "company")
    if company not in COMPANIES:
        raise ValueError(f"Unknown company {company!r} for fab {ident}")
    region = _check_nonempty_str(row, "region")
    if region not in REGIONS:
        raise ValueError(f"Unknown region {region!r} for fab {ident}")

    lat, lon = row.get("latitude"), row.get("longitude")
    if (
        isinstance(lat, bool)
        or isinstance(lon, bool)
        or not isinstance(lat, (int, float))
        or not isinstance(lon, (int, float))
        or not math.isfinite(lat)
        or not math.isfinite(lon)
        or not (-90 <= lat <= 90 and -180 <= lon <= 180)
    ):
        raise ValueError(f"Invalid coordinates ({lat!r}, {lon!r}) for fab {ident}")

    segment = row.get("segment")
    if segment not in SEGMENTS:
        raise ValueError(f"Invalid segment {segment!r} for fab {ident}")
    status = row.get("status")
    if status not in STATUSES:
        raise ValueError(f"Invalid status {status!r} for fab {ident}")
    litho = row.get("lithography")
    if litho not in LITHOGRAPHIES:
        raise ValueError(f"Invalid lithography {litho!r} for fab {ident}")

    wafer_mm = row.get("wafer_mm")
    if isinstance(wafer_mm, bool) or wafer_mm != 300:
        raise ValueError(f"Advanced-node tracker requires 300mm wafers; got {wafer_mm!r} for {ident}")

    basis = row.get("capacity_basis")
    if basis not in CAPACITY_BASES:
        raise ValueError(f"Invalid capacity_basis {basis!r} for fab {ident}")
    cap = row.get("capacity_wpm")
    if basis == "undisclosed":
        if cap is not None:
            raise ValueError(f"Undisclosed capacity must be None for fab {ident}")
    else:
        if isinstance(cap, bool) or not isinstance(cap, int) or not (1000 <= cap <= 2_000_000):
            raise ValueError(f"Invalid capacity_wpm {cap!r} for fab {ident}")

    start_year = row.get("start_year")
    if start_year is not None:
        if isinstance(start_year, bool) or not isinstance(start_year, int) or not (1985 <= start_year <= 2045):
            raise ValueError(f"Invalid start_year {start_year!r} for fab {ident}")

    inv = row.get("investment_usd_bn")
    if inv is not None:
        if isinstance(inv, bool) or not isinstance(inv, (int, float)) or not math.isfinite(inv) or not (0 < inv <= 1000):
            raise ValueError(f"Invalid investment_usd_bn {inv!r} for fab {ident}")

    as_of_str = _check_nonempty_str(row, "as_of")
    as_of_date = date.fromisoformat(as_of_str)
    if as_of_date > today:
        raise ValueError(f"Future as_of date {as_of_str} for fab {ident}")

    sources = row.get("sources")
    if not isinstance(sources, list) or not sources or not all(_valid_url(u) for u in sources):
        raise ValueError(f"Invalid sources for fab {ident}")

    for field in (
        "name_en",
        "name_zh",
        "city_en",
        "city_zh",
        "leading_node",
        "nodes_en",
        "nodes_zh",
        "capacity_note_en",
        "capacity_note_zh",
        "products_en",
        "products_zh",
        "note_en",
        "note_zh",
    ):
        _check_nonempty_str(row, field)

    comp_meta = COMPANIES[company]
    reg_meta = REGIONS[region]
    return {
        "id": ident,
        "company": company,
        "company_en": comp_meta["name_en"],
        "company_zh": comp_meta["name_zh"],
        "name_en": row["name_en"].strip(),
        "name_zh": row["name_zh"].strip(),
        "region": region,
        "region_en": reg_meta["name_en"],
        "region_zh": reg_meta["name_zh"],
        "city_en": row["city_en"].strip(),
        "city_zh": row["city_zh"].strip(),
        "latitude": round(float(lat), 4),
        "longitude": round(float(lon), 4),
        "segment": segment,
        "status": status,
        "leading_node": row["leading_node"].strip(),
        "nodes_en": row["nodes_en"].strip(),
        "nodes_zh": row["nodes_zh"].strip(),
        "lithography": litho,
        "wafer_mm": wafer_mm,
        "capacity_wpm": cap if cap is not None else "",
        "capacity_basis": basis,
        "capacity_note_en": row["capacity_note_en"].strip(),
        "capacity_note_zh": row["capacity_note_zh"].strip(),
        "start_year": start_year if start_year is not None else "",
        "investment_usd_bn": round(float(inv), 2) if inv is not None else "",
        "products_en": row["products_en"].strip(),
        "products_zh": row["products_zh"].strip(),
        "note_en": row["note_en"].strip(),
        "note_zh": row["note_zh"].strip(),
        "sources": json.dumps(sources, ensure_ascii=False),
        "as_of": as_of_str,
    }


def apply_overrides(fabs: list[dict], overrides_path: Path, *, today: date | None = None) -> list[dict]:
    """Apply validated local overrides from data/manual/fab-overrides.json if present."""
    if not overrides_path.exists():
        return [dict(item) for item in fabs]

    raw = json.loads(overrides_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("fab-overrides.json must be a JSON list")

    by_id = {f["id"]: dict(f) for f in fabs}
    allowed_fields = {
        "status",
        "leading_node",
        "nodes_en",
        "nodes_zh",
        "lithography",
        "capacity_wpm",
        "capacity_basis",
        "capacity_note_en",
        "capacity_note_zh",
        "start_year",
        "investment_usd_bn",
        "products_en",
        "products_zh",
        "note_en",
        "note_zh",
        "sources",
        "as_of",
    }
    seen: set[str] = set()
    for entry in raw:
        if not isinstance(entry, dict) or "id" not in entry or "updates" not in entry:
            raise ValueError("Each override entry must contain 'id' and 'updates'")
        ident = entry["id"]
        if ident not in by_id or ident in seen:
            raise ValueError(f"Unknown or duplicate override fab id: {ident!r}")
        seen.add(ident)
        updates = entry["updates"]
        if not isinstance(updates, dict) or not updates or set(updates) - allowed_fields:
            raise ValueError(f"Unsupported override fields for fab {ident!r}")
        if "as_of" not in updates or "sources" not in updates:
            raise ValueError(f"Override for {ident!r} must include 'as_of' and 'sources'")
        candidate = dict(by_id[ident])
        candidate.update(updates)
        # Validate before committing any changes.
        validate_fab(candidate, today=today)
        by_id[ident] = candidate
    return list(by_id.values())


def build_datasets(
    raw_fabs: list[dict] | None = None,
    *,
    overrides_path: Path | None = None,
    today: date | None = None,
) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """Validate fabs and return (fabs_rows, region_rows, company_rows, summary_rows)."""
    source_fabs = list(FABS if raw_fabs is None else raw_fabs)
    if overrides_path is not None:
        source_fabs = apply_overrides(source_fabs, overrides_path, today=today)

    seen: set[str] = set()
    validated: list[dict] = []
    for item in source_fabs:
        row = validate_fab(item, today=today)
        if row["id"] in seen:
            raise ValueError(f"Duplicate fab id: {row['id']}")
        seen.add(row["id"])
        validated.append(row)

    if not validated:
        raise ValueError("Wafer fab catalog cannot be empty")

    validated.sort(key=lambda r: (r["company"], r["region"], r["id"]))
    overall_as_of = max(r["as_of"] for r in validated)

    # Aggregate by region
    reg_groups: dict[str, list[dict]] = defaultdict(list)
    for r in validated:
        reg_groups[r["region"]].append(r)

    region_rows: list[dict] = []
    for code, items in reg_groups.items():
        seg_c = Counter(i["segment"] for i in items)
        known_caps = [i["capacity_wpm"] for i in items if isinstance(i["capacity_wpm"], int)]
        region_rows.append(
            {
                "region": code,
                "region_en": REGIONS[code]["name_en"],
                "region_zh": REGIONS[code]["name_zh"],
                "total_fabs": len(items),
                "operating_ramping": sum(i["status"] in {"operating", "ramping"} for i in items),
                "construction_planned": sum(i["status"] in {"construction", "planned", "delayed"} for i in items),
                "logic_fabs": seg_c["logic"],
                "dram_fabs": seg_c["dram"],
                "nand_fabs": seg_c["nand"],
                "mixed_fabs": seg_c["mixed"],
                "euv_fabs": sum(i["lithography"] in {"euv", "high_na_euv"} for i in items),
                "known_capacity_wpm": sum(known_caps) if known_caps else "",
                "known_capacity_count": len(known_caps),
                "as_of": max(i["as_of"] for i in items),
            }
        )
    region_rows.sort(key=lambda r: (-r["total_fabs"], r["region_en"]))

    # Aggregate by company
    comp_groups: dict[str, list[dict]] = defaultdict(list)
    for r in validated:
        comp_groups[r["company"]].append(r)

    company_rows: list[dict] = []
    for comp, items in comp_groups.items():
        seg_c = Counter(i["segment"] for i in items)
        known_caps = [i["capacity_wpm"] for i in items if isinstance(i["capacity_wpm"], int)]
        company_rows.append(
            {
                "company": comp,
                "company_en": COMPANIES[comp]["name_en"],
                "company_zh": COMPANIES[comp]["name_zh"],
                "hq": COMPANIES[comp]["hq"],
                "total_fabs": len(items),
                "operating_ramping": sum(i["status"] in {"operating", "ramping"} for i in items),
                "construction_planned": sum(i["status"] in {"construction", "planned", "delayed"} for i in items),
                "logic_fabs": seg_c["logic"],
                "dram_fabs": seg_c["dram"],
                "nand_fabs": seg_c["nand"],
                "mixed_fabs": seg_c["mixed"],
                "euv_fabs": sum(i["lithography"] in {"euv", "high_na_euv"} for i in items),
                "known_capacity_wpm": sum(known_caps) if known_caps else "",
                "known_capacity_count": len(known_caps),
                "as_of": max(i["as_of"] for i in items),
            }
        )
    company_rows.sort(key=lambda r: (-r["total_fabs"], r["company_en"]))

    # Summary
    seg_all = Counter(r["segment"] for r in validated)
    status_all = Counter(r["status"] for r in validated)
    known_all = [r["capacity_wpm"] for r in validated if isinstance(r["capacity_wpm"], int)]
    summary_rows = [
        {
            "as_of": overall_as_of,
            "total_fabs": len(validated),
            "logic_fabs": seg_all["logic"],
            "dram_fabs": seg_all["dram"],
            "nand_fabs": seg_all["nand"],
            "mixed_fabs": seg_all["mixed"],
            "operating_fabs": status_all["operating"],
            "ramping_fabs": status_all["ramping"],
            "construction_fabs": status_all["construction"],
            "planned_fabs": status_all["planned"],
            "delayed_fabs": status_all["delayed"],
            "euv_fabs": sum(r["lithography"] in {"euv", "high_na_euv"} for r in validated),
            "high_na_euv_fabs": sum(r["lithography"] == "high_na_euv" for r in validated),
            "regions_count": len(reg_groups),
            "companies_count": len(comp_groups),
            "known_capacity_wpm": sum(known_all),
            "known_capacity_count": len(known_all),
            "undisclosed_capacity_count": len(validated) - len(known_all),
        }
    ]

    return validated, region_rows, company_rows, summary_rows


def export_all(data_dir: Path = DATA_DIR) -> dict:
    """Validate and atomically write all dashboard CSV outputs."""
    out_dir = data_dir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    overrides_path = data_dir / "manual" / "fab-overrides.json"
    fabs_rows, region_rows, company_rows, summary_rows = build_datasets(
        overrides_path=overrides_path
    )
    atomic_csv(out_dir / "fabs.csv", fabs_rows, FAB_FIELDS)
    atomic_csv(out_dir / "by_region.csv", region_rows, REGION_FIELDS)
    atomic_csv(out_dir / "by_company.csv", company_rows, COMPANY_FIELDS)
    atomic_csv(out_dir / "summary.csv", summary_rows, SUMMARY_FIELDS)
    return summary_rows[0]
