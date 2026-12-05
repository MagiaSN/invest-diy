"""Build validated CSV datasets for the Global Wafer Fab Tracker.

Usage:
  .venv/bin/python3 -m investdiy.global_track_wafer_fab
  .venv/bin/python3 -m investdiy.global_track_wafer_fab --check-wiki
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from ..common import net
from .model import DATA_DIR, export_all

WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_TITLE = "List of semiconductor fabrication plants"


def fetch_wiki_snapshot(data_dir: Path) -> dict:
    """Fetch Wikipedia revision metadata for offline cross-checking (non-destructive)."""
    params = {
        "action": "query",
        "prop": "revisions",
        "titles": WIKI_TITLE,
        "rvprop": "ids|timestamp|comment",
        "rvlimit": "1",
        "format": "json",
        "formatversion": "2",
    }
    resp = net.get(WIKI_API, params=params, retries=2, timeout=20)
    payload = resp.json()
    pages = payload.get("query", {}).get("pages", [])
    if not pages or "revisions" not in pages[0]:
        raise ValueError("Unexpected Wikipedia API response")
    rev = pages[0]["revisions"][0]
    snapshot = {
        "title": WIKI_TITLE,
        "checked_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "revid": rev.get("revid"),
        "timestamp": rev.get("timestamp"),
        "comment": rev.get("comment", ""),
    }
    raw_dir = data_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    tmp = raw_dir / "wiki-fabs.tmp"
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(raw_dir / "wiki-fabs.json")
    return snapshot


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Global Wafer Fab Tracker datasets")
    ap.add_argument(
        "--check-wiki",
        action="store_true",
        help="Also query Wikipedia revision metadata for cross-checking and save under data/raw/",
    )
    args = ap.parse_args()

    summary = export_all(DATA_DIR)
    print(
        f"Exported {summary['total_fabs']} advanced wafer fabs "
        f"({summary['logic_fabs']} logic, {summary['dram_fabs']} DRAM/HBM, "
        f"{summary['nand_fabs']} 3D NAND, {summary['mixed_fabs']} mixed) "
        f"across {summary['regions_count']} regions and {summary['companies_count']} manufacturers "
        f"[as_of={summary['as_of']}].",
        flush=True,
    )
    print(
        f"Known WPM subtotal: {summary['known_capacity_wpm']:,} WPM across "
        f"{summary['known_capacity_count']} sites "
        f"({summary['undisclosed_capacity_count']} sites undisclosed).",
        flush=True,
    )

    if args.check_wiki:
        snap = fetch_wiki_snapshot(DATA_DIR)
        print(
            f"Wikipedia reference '{snap['title']}' latest revision: "
            f"{snap['revid']} ({snap['timestamp']}).",
            flush=True,
        )


if __name__ == "__main__":
    main()
