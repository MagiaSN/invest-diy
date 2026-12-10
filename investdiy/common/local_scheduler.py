"""Pure-Linux local scheduler installer (systemd --user timers with cron fallback).

Compatible with standard Linux hosts and WSL2 without any Windows dependency.

Examples:
  .venv/bin/python3 -m investdiy.common.local_scheduler install
  .venv/bin/python3 -m investdiy.common.local_scheduler status
  .venv/bin/python3 -m investdiy.common.local_scheduler uninstall
  .venv/bin/python3 -m investdiy.common.local_scheduler install --backend cron
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

from investdiy.common.routine_update import DEFAULT_REPO, ROOT, STATE_DIR
from investdiy.common.update_schedule import ScheduleSlot, slots_for_group

SYSTEMD_USER_DIR = Path.home() / ".config/systemd/user"
CRON_BEGIN = "# BEGIN invest-diy-routine-update"
CRON_END = "# END invest-diy-routine-update"
UNIT_PREFIX = "invest-diy-"


def build_runtime_path() -> str:
    """Capture executable directories needed by unattended systemd/cron runs (nvm, gh, gpg, venv)."""
    dirs: list[str] = []

    def add_dir(path: str | Path | None) -> None:
        if not path:
            return
        d = str(Path(path).parent if Path(path).is_file() else Path(path))
        if d and d not in dirs:
            dirs.append(d)

    add_dir(sys.executable)
    for binary in ("npx", "node", "gh", "gpg"):
        found = shutil.which(binary)
        if found:
            add_dir(found)
    for entry in os.environ.get("PATH", "").split(":"):
        # Skip Windows mount paths inside WSL to keep PATH clean and pure Linux.
        if entry and not entry.startswith("/mnt/") and entry not in dirs:
            dirs.append(entry)
    for fallback in ("/usr/local/bin", "/usr/bin", "/bin"):
        if fallback not in dirs:
            dirs.append(fallback)
    return ":".join(dirs)


def detect_backend(requested: str = "auto") -> str:
    """Choose systemd user timers when active, otherwise fall back to cron."""
    if requested != "auto":
        return requested
    if shutil.which("systemctl"):
        proc = subprocess.run(
            ["systemctl", "--user", "is-system-running"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        state = (proc.stdout or "").strip()
        if proc.returncode == 0 or state in {"running", "degraded"}:
            return "systemd"
    if shutil.which("crontab"):
        return "cron"
    raise RuntimeError("Neither an active systemd --user session nor crontab is available.")


def _selected_slots(groups: list[str]) -> list[ScheduleSlot]:
    slots: list[ScheduleSlot] = []
    for group in groups:
        slots.extend(slots_for_group(group))
    return slots


def render_systemd_service(group: str, *, root: Path, python_exe: str, repo: str, runtime_path: str) -> str:
    exec_cmd = " ".join([
        shlex.quote(python_exe),
        "-m", "investdiy.common.routine_update", "run-local",
        "--group", group,
        "--slot", "%i",
        "--repo", shlex.quote(repo),
    ])
    return (
        "[Unit]\n"
        f"Description=invest-diy routine update ({group}: %i)\n"
        "After=network-online.target\n"
        "Wants=network-online.target\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"WorkingDirectory={root}\n"
        f'Environment="PATH={runtime_path}"\n'
        "EnvironmentFile=-%h/.local/share/invest-diy/env\n"
        f"ExecStart={exec_cmd}\n"
        "StandardOutput=journal\n"
        "StandardError=journal\n"
    )


def render_systemd_timer(slot: ScheduleSlot) -> str:
    return (
        "[Unit]\n"
        f"Description={slot.description}\n"
        "\n"
        "[Timer]\n"
        f"OnCalendar={slot.on_calendar}\n"
        "Persistent=false\n"
        "AccuracySec=1min\n"
        f"Unit={UNIT_PREFIX}{slot.group}@{slot.name}.service\n"
        "\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )


def render_systemd_units(
    groups: list[str],
    *,
    root: Path = ROOT,
    python_exe: str = sys.executable,
    repo: str = DEFAULT_REPO,
    runtime_path: str | None = None,
) -> dict[str, str]:
    path_env = runtime_path or build_runtime_path()
    units: dict[str, str] = {}
    for group in groups:
        units[f"{UNIT_PREFIX}{group}@.service"] = render_systemd_service(
            group, root=root, python_exe=python_exe, repo=repo, runtime_path=path_env
        )
    for slot in _selected_slots(groups):
        units[f"{UNIT_PREFIX}{slot.group}-{slot.name}.timer"] = render_systemd_timer(slot)
    return units


def render_cron_block(
    groups: list[str],
    *,
    root: Path = ROOT,
    python_exe: str = sys.executable,
    repo: str = DEFAULT_REPO,
    runtime_path: str | None = None,
    log_dir: Path | None = None,
) -> str:
    path_env = runtime_path or build_runtime_path()
    logs = log_dir or (STATE_DIR / "logs")
    lines = [
        CRON_BEGIN,
        "CRON_TZ=Asia/Shanghai",
        f"PATH={path_env}",
    ]
    env_file = STATE_DIR / "env"
    for slot in _selected_slots(groups):
        log_file = logs / f"{slot.group}-{slot.name}.log"
        cmd = (
            f"cd {shlex.quote(str(root))} && "
            f"[ -f {shlex.quote(str(env_file))} ] && set -a && . {shlex.quote(str(env_file))} && set +a; "
            f"{shlex.quote(python_exe)} -m investdiy.common.routine_update run-local "
            f"--group {slot.group} --slot {slot.name} --repo {shlex.quote(repo)} "
            f">> {shlex.quote(str(log_file))} 2>&1"
        )
        lines.append(f"# {slot.description}")
        lines.append(f"{slot.beijing_cron} {cmd}")
    lines.append(CRON_END)
    return "\n".join(lines) + "\n"


def merge_crontab(existing: str, block: str | None) -> str:
    """Insert, replace, or remove the delimited invest-diy crontab block."""
    kept: list[str] = []
    inside = False
    for line in existing.splitlines():
        if line.strip() == CRON_BEGIN:
            inside = True
            continue
        if line.strip() == CRON_END:
            inside = False
            continue
        if not inside:
            kept.append(line)
    while kept and not kept[-1].strip():
        kept.pop()
    if block:
        if kept:
            kept.append("")
        kept.append(block.rstrip("\n"))
    return ("\n".join(kept) + "\n") if kept else ""


def _systemctl_user(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=30)
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"systemctl --user {' '.join(args)} failed: {detail}")
    return proc


def install_systemd(
    groups: list[str],
    *,
    unit_dir: Path = SYSTEMD_USER_DIR,
    root: Path = ROOT,
    python_exe: str = sys.executable,
    repo: str = DEFAULT_REPO,
    dry_run: bool = False,
) -> list[str]:
    units = render_systemd_units(groups, root=root, python_exe=python_exe, repo=repo)
    timers = sorted(name for name in units if name.endswith(".timer"))
    if dry_run:
        for name, content in units.items():
            print(f"--- {unit_dir / name} ---\n{content}")
        return timers

    unit_dir.mkdir(parents=True, exist_ok=True)
    # Remove stale units from previous installs if groups changed.
    existing = {p.name for p in unit_dir.glob(f"{UNIT_PREFIX}*") if p.name.startswith((f"{UNIT_PREFIX}public", f"{UNIT_PREFIX}sse"))}
    stale_timers = sorted(name for name in existing - set(units) if name.endswith(".timer"))
    if stale_timers:
        _systemctl_user("disable", "--now", *stale_timers, check=False)
    for name in existing - set(units):
        (unit_dir / name).unlink(missing_ok=True)

    for name, content in units.items():
        (unit_dir / name).write_text(content, encoding="utf-8")

    _systemctl_user("daemon-reload")
    _systemctl_user("enable", "--now", *timers)
    print(f"Installed and started {len(timers)} systemd --user timers in {unit_dir}:")
    for timer in timers:
        print(f"  - {timer}")
    return timers


def uninstall_systemd(*, unit_dir: Path = SYSTEMD_USER_DIR) -> list[str]:
    removed: list[str] = []
    if not unit_dir.is_dir():
        print("No systemd user units directory found.")
        return removed
    matches = sorted(
        p for p in unit_dir.glob(f"{UNIT_PREFIX}*")
        if p.name.startswith((f"{UNIT_PREFIX}public", f"{UNIT_PREFIX}sse"))
    )
    timers = [p.name for p in matches if p.name.endswith(".timer")]
    if timers:
        _systemctl_user("disable", "--now", *timers, check=False)
    for path in matches:
        path.unlink(missing_ok=True)
        removed.append(path.name)
    if removed:
        _systemctl_user("daemon-reload", check=False)
    print(f"Removed {len(removed)} systemd --user unit files.")
    return removed


def status_systemd() -> int:
    proc = _systemctl_user("list-timers", f"{UNIT_PREFIX}*", "--all", check=False)
    sys.stdout.write(proc.stdout)
    if proc.stderr:
        sys.stderr.write(proc.stderr)
    return proc.returncode


def _read_crontab() -> str:
    proc = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=15)
    if proc.returncode != 0:
        if "no crontab" in (proc.stderr or "").lower():
            return ""
        raise RuntimeError(f"crontab -l failed: {(proc.stderr or proc.stdout).strip()}")
    return proc.stdout


def _write_crontab(content: str) -> None:
    if not content.strip():
        subprocess.run(["crontab", "-r"], capture_output=True, text=True, timeout=15)
        return
    proc = subprocess.run(["crontab", "-"], input=content, capture_output=True, text=True, timeout=15)
    if proc.returncode != 0:
        raise RuntimeError(f"crontab install failed: {(proc.stderr or proc.stdout).strip()}")


def install_cron(
    groups: list[str],
    *,
    root: Path = ROOT,
    python_exe: str = sys.executable,
    repo: str = DEFAULT_REPO,
    dry_run: bool = False,
) -> None:
    log_dir = STATE_DIR / "logs"
    block = render_cron_block(groups, root=root, python_exe=python_exe, repo=repo, log_dir=log_dir)
    if dry_run:
        print(block)
        return
    log_dir.mkdir(parents=True, exist_ok=True)
    updated = merge_crontab(_read_crontab(), block)
    _write_crontab(updated)
    print(f"Installed {len(_selected_slots(groups))} crontab entries (logs: {log_dir}).")


def uninstall_cron() -> None:
    updated = merge_crontab(_read_crontab(), None)
    _write_crontab(updated)
    print("Removed invest-diy crontab entries.")


def status_cron() -> int:
    existing = _read_crontab()
    inside = False
    lines: list[str] = []
    for line in existing.splitlines():
        if line.strip() == CRON_BEGIN:
            inside = True
        if inside:
            lines.append(line)
        if line.strip() == CRON_END:
            inside = False
    if lines:
        print("\n".join(lines))
    else:
        print("No invest-diy entries installed in crontab.")
    return 0


def parse_groups(raw: str) -> list[str]:
    groups = [g.strip() for g in raw.split(",") if g.strip()]
    invalid = [g for g in groups if g not in ("public", "sse")]
    if invalid or not groups:
        raise ValueError(f"Invalid --groups value: {raw!r}; choose from public, sse")
    return list(dict.fromkeys(groups))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Install or inspect pure-Linux routine update timers.")
    parser.add_argument("action", choices=("install", "status", "uninstall"))
    parser.add_argument("--backend", choices=("auto", "systemd", "cron"), default="auto")
    parser.add_argument("--groups", default="public,sse", help="Comma-separated groups to schedule (default: public,sse)")
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--dry-run", action="store_true", help="Print generated units/crontab without installing")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        groups = parse_groups(args.groups)
        backend = detect_backend(args.backend)
        if args.action == "install":
            if backend == "systemd":
                install_systemd(groups, repo=args.repo, dry_run=args.dry_run)
            else:
                install_cron(groups, repo=args.repo, dry_run=args.dry_run)
            return 0
        if args.action == "uninstall":
            if backend == "systemd":
                uninstall_systemd()
            else:
                uninstall_cron()
            return 0
        if backend == "systemd":
            return status_systemd()
        return status_cron()
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
