"""Select tool refreshes and shared local/Actions schedule slots."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import json
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo("Asia/Shanghai")

ETF_SCHEDULES = {"47 15 * * 1-5", "37 1 * * 2-6"}
PROFIT_SCHEDULES = {"17 1 * * 1-5", "17 8 * * 1-5"}
GOLD_SCHEDULE = "53 15 7-10,15 * *"
US_MACRO_SCHEDULE = "43 1 * * *"
CALENDAR_SCHEDULE = "33 0 * * *"

# GitHub Actions fallback schedules run 60 minutes after the local schedules.
ETF_ACTIONS_SCHEDULES = {"47 16 * * 1-5", "37 2 * * 2-6"}
PROFIT_ACTIONS_SCHEDULES = {"17 2 * * 1-5", "17 9 * * 1-5"}
GOLD_ACTIONS_SCHEDULE = "53 16 7-10,15 * *"
US_MACRO_ACTIONS_SCHEDULE = "43 2 * * *"
CALENDAR_ACTIONS_SCHEDULE = "33 1 * * *"

DEFAULT_MARKER_WINDOW_MINUTES = 240
CLOCK_SKEW_MINUTES = 5

MARKER_VARIABLES = {
    "public": "LOCAL_UPDATE_STATE",
    "sse": "LOCAL_SSE_UPDATE_STATE",
}

SNAPSHOT_RELEASES = {
    "public": "public-data-snapshot",
    "sse": "sse-history-snapshot",
}


@dataclass(frozen=True)
class ScheduleSlot:
    name: str
    group: str
    local_cron: str
    actions_cron: str
    on_calendar: str
    beijing_cron: str
    description: str


PUBLIC_SLOTS: tuple[ScheduleSlot, ...] = (
    ScheduleSlot(
        name="calendar",
        group="public",
        local_cron=CALENDAR_SCHEDULE,
        actions_cron=CALENDAR_ACTIONS_SCHEDULE,
        on_calendar="*-*-* 08:33:00 Asia/Shanghai",
        beijing_cron="33 8 * * *",
        description="Financial calendar daily refresh (08:33 Beijing; Actions fallback 09:33)",
    ),
    ScheduleSlot(
        name="profit_am",
        group="public",
        local_cron="17 1 * * 1-5",
        actions_cron="17 2 * * 1-5",
        on_calendar="Mon..Fri *-*-* 09:17:00 Asia/Shanghai",
        beijing_cron="17 9 * * 1-5",
        description="Company profit morning quotes and ETF catch-up (09:17 Mon-Fri Beijing; Actions fallback 10:17)",
    ),
    ScheduleSlot(
        name="etf_am",
        group="public",
        local_cron="37 1 * * 2-6",
        actions_cron="37 2 * * 2-6",
        on_calendar="Tue..Sat *-*-* 09:37:00 Asia/Shanghai",
        beijing_cron="37 9 * * 2-6",
        description="National Team ETF final units for T-1 (09:37 Tue-Sat Beijing; Actions fallback 10:37)",
    ),
    ScheduleSlot(
        name="us_macro",
        group="public",
        local_cron=US_MACRO_SCHEDULE,
        actions_cron=US_MACRO_ACTIONS_SCHEDULE,
        on_calendar="*-*-* 09:43:00 Asia/Shanghai",
        beijing_cron="43 9 * * *",
        description="US macro and Cleveland Fed nowcasts (09:43 daily Beijing; Actions fallback 10:43)",
    ),
    ScheduleSlot(
        name="profit_pm",
        group="public",
        local_cron="17 8 * * 1-5",
        actions_cron="17 9 * * 1-5",
        on_calendar="Mon..Fri *-*-* 16:17:00 Asia/Shanghai",
        beijing_cron="17 16 * * 1-5",
        description="Company profit afternoon quotes and ETF catch-up (16:17 Mon-Fri Beijing; Actions fallback 17:17)",
    ),
    ScheduleSlot(
        name="etf_pm",
        group="public",
        local_cron="47 15 * * 1-5",
        actions_cron="47 16 * * 1-5",
        on_calendar="Mon..Fri *-*-* 23:47:00 Asia/Shanghai",
        beijing_cron="47 23 * * 1-5",
        description="National Team ETF preliminary units for T (23:47 Mon-Fri Beijing; Actions fallback 00:47 next day)",
    ),
    ScheduleSlot(
        name="gold",
        group="public",
        local_cron=GOLD_SCHEDULE,
        actions_cron=GOLD_ACTIONS_SCHEDULE,
        on_calendar="*-*-07..10,15 23:53:00 Asia/Shanghai",
        beijing_cron="53 23 7-10,15 * *",
        description="PBoC gold reserves release/retries/revision check (23:53 on 7-10,15 Beijing; Actions fallback 00:53 next day)",
    ),
)

SSE_SLOTS: tuple[ScheduleSlot, ...] = (
    ScheduleSlot(
        name="sse_09",
        group="sse",
        local_cron="37 1 * * *",
        actions_cron="37 2 * * *",
        on_calendar="*-*-* 09:37:00 Asia/Shanghai",
        beijing_cron="37 9 * * *",
        description="Shipping indices morning check (09:37 daily Beijing; Actions fallback 10:37)",
    ),
    ScheduleSlot(
        name="sse_13",
        group="sse",
        local_cron="37 5 * * *",
        actions_cron="37 6 * * *",
        on_calendar="*-*-* 13:37:00 Asia/Shanghai",
        beijing_cron="37 13 * * *",
        description="Shipping indices early-afternoon check (13:37 daily Beijing; Actions fallback 14:37)",
    ),
    ScheduleSlot(
        name="sse_15",
        group="sse",
        local_cron="37 7 * * *",
        actions_cron="37 8 * * *",
        on_calendar="*-*-* 15:37:00 Asia/Shanghai",
        beijing_cron="37 15 * * *",
        description="Shipping indices afternoon release check (15:37 daily Beijing; Actions fallback 16:37)",
    ),
    ScheduleSlot(
        name="sse_17",
        group="sse",
        local_cron="37 9 * * *",
        actions_cron="37 10 * * *",
        on_calendar="*-*-* 17:37:00 Asia/Shanghai",
        beijing_cron="37 17 * * *",
        description="Shipping indices late-afternoon check (17:37 daily Beijing; Actions fallback 18:37)",
    ),
    ScheduleSlot(
        name="sse_20",
        group="sse",
        local_cron="37 12 * * *",
        actions_cron="37 13 * * *",
        on_calendar="*-*-* 20:37:00 Asia/Shanghai",
        beijing_cron="37 20 * * *",
        description="Shipping indices evening check (20:37 daily Beijing; Actions fallback 21:37)",
    ),
)

ALL_SLOTS: tuple[ScheduleSlot, ...] = PUBLIC_SLOTS + SSE_SLOTS
SLOTS_BY_NAME: dict[str, ScheduleSlot] = {slot.name: slot for slot in ALL_SLOTS}

REQUIRED_OUTPUTS = {
    "financial-calendar": ("events.csv", "earnings.json"),
    "cn-track-pboc-gold": ("kpi.csv", "monthly.csv", "annual.csv", "phases.csv"),
    "company-profit": ("history.json", "history.js", "cmoc-history.js", "cnooc-history.js", "catl-history.js", "company-profit.html", "market-status.csv"),
    "us-track-macro": ("monthly.csv", "nowcast.csv"),
    "global-track-wafer-fab": ("fabs.csv", "by_region.csv", "by_company.csv", "summary.csv"),
}


def slots_for_group(group: str) -> tuple[ScheduleSlot, ...]:
    if group == "public":
        return PUBLIC_SLOTS
    if group == "sse":
        return SSE_SLOTS
    raise ValueError(f"Unknown schedule group: {group}")


def resolve_slot(schedule_or_name: str, group: str | None = None) -> ScheduleSlot | None:
    """Resolve a slot by name, local UTC cron, or delayed Actions UTC cron."""
    key = (schedule_or_name or "").strip()
    if not key:
        return None
    candidates = slots_for_group(group) if group else ALL_SLOTS
    for slot in candidates:
        if key in (slot.name, slot.local_cron, slot.actions_cron):
            return slot
    return None


def parse_marker_state(raw: str) -> dict[str, str]:
    """Parse a JSON marker mapping {slot_name: iso_timestamp} safely."""
    text = (raw or "").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}


def marker_is_fresh(
    raw_state: str,
    slot_name: str,
    now: datetime | None = None,
    window_minutes: int = DEFAULT_MARKER_WINDOW_MINUTES,
) -> tuple[bool, str]:
    """Return whether a slot was completed locally within the freshness window."""
    state = parse_marker_state(raw_state)
    recorded = state.get(slot_name)
    if not recorded:
        return False, f"no local completion marker for slot '{slot_name}'"
    try:
        completed = datetime.fromisoformat(recorded)
    except ValueError:
        return False, f"invalid timestamp for slot '{slot_name}': {recorded!r}"
    if completed.tzinfo is None:
        return False, f"marker timestamp for slot '{slot_name}' has no timezone"
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    age = current - completed.astimezone(timezone.utc)
    if age < timedelta(minutes=-CLOCK_SKEW_MINUTES):
        return False, f"marker timestamp {recorded} is unexpectedly in the future"
    if age <= timedelta(minutes=window_minutes):
        minutes = max(0, int(age.total_seconds() // 60))
        return True, f"slot '{slot_name}' completed locally at {recorded} ({minutes}m ago)"
    hours = age.total_seconds() / 3600
    return False, f"marker for slot '{slot_name}' is stale ({recorded}, {hours:.1f}h ago)"


def prev_weekday(today: date) -> date:
    """Return the latest Monday-Friday date strictly before today."""
    delta = 3 if today.weekday() == 0 else 2 if today.weekday() == 6 else 1
    return today - timedelta(days=delta)


def due_for_refresh(tool, meta: dict, *, event: str, schedule: str, today: date,
                    refresh_scope: str = "all", live_asof: str | None = None) -> bool:
    """Selected manual refreshes, missing outputs, or live lag override normal schedules."""
    if not tool.update:
        return False
    asof = tool.asof(meta)
    manual = event == "workflow_dispatch"
    if (manual and refresh_scope in ("all", tool.slug)) or not asof or not all(
            (tool.data / name).exists() for name in REQUIRED_OUTPUTS.get(tool.slug, ())):
        return True
    if live_asof and asof < live_asof:
        # Local or previous runs published newer data than this cache; refresh to avoid regression.
        return True
    if tool.slug == "global-track-wafer-fab":
        # Curated local catalog builds deterministically offline in milliseconds; always rebuild so catalog edits ship cleanly.
        return True
    slot = resolve_slot(schedule, group="public")
    canonical = slot.local_cron if slot else schedule
    if tool.slug == "financial-calendar":
        # Failed runs also save their cache. Rebuild a mixed pair before the next export.
        earnings = json.loads((tool.data / "earnings.json").read_text(encoding="utf-8"))
        return earnings.get("as_of") != asof or (not manual and canonical == CALENDAR_SCHEDULE)
    if manual:
        return False
    if tool.slug == "company-profit":
        return canonical in PROFIT_SCHEDULES
    if tool.slug == "us-track-macro":
        return canonical == US_MACRO_SCHEDULE
    if tool.slug == "cn-track-pboc-gold":
        # The delayed Actions gold slot fires at 00:53 Beijing the next calendar day (16:53 UTC on 7-10,15);
        # map it back one day so the 7th/15th unconditional checks and 8-10th retries evaluate the logical slot day.
        logical_today = today - timedelta(days=1) if schedule == GOLD_ACTIONS_SCHEDULE else today
        target = (logical_today.replace(day=1) - timedelta(days=1)).isoformat()
        return canonical == GOLD_SCHEDULE and (logical_today.day in (7, 15) or asof < target)
    if tool.slug == "ashare-track-national-team-etf":
        # Catch up on weekday profit slots when ETF cron slots are delayed/dropped or SZSE lags Friday to Monday.
        return canonical in ETF_SCHEDULES or (canonical in PROFIT_SCHEDULES and asof < prev_weekday(today).isoformat())
    return canonical in ETF_SCHEDULES
