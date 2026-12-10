"""Shared routine-update runner for local-first execution and GitHub Actions fallback.

Supports both routine groups:
  - public: public tools (visibility == "public") + Surge publication + public fallback snapshot
  - sse:    encrypted shipping indices collection (global-track-container-freight)

Local runs execute at the primary schedule times and record a per-slot completion marker in a
GitHub repository variable. Delayed GitHub Actions runs check that marker first and skip when the
local run already succeeded; otherwise they restore the newest snapshot/cache, update, and publish.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import date, datetime, timezone
import fcntl
import json
import os
from pathlib import Path, PurePosixPath
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

from investdiy.export import DIST, build as export_build
from investdiy.registry import discover
from investdiy.server import tools_payload
from investdiy.common.update_schedule import (
    DEFAULT_MARKER_WINDOW_MINUTES,
    MARKER_VARIABLES,
    SHANGHAI,
    SNAPSHOT_RELEASES,
    due_for_refresh,
    marker_is_fresh,
    parse_marker_state,
    resolve_slot,
    slots_for_group,
)

ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = Path.home() / ".local/share/invest-diy"
CACHE_META_FILE = ROOT / "investdiy/common/data/.cache-meta.json"
DEFAULT_REPO = "MagiaSN/invest-diy"
DEFAULT_DOMAIN = "invest-diy.surge.sh"
DEFAULT_SURGE = "surge@0.44.5"
DEFAULT_MAX_STALE_DAYS = 10
PUBLIC_ARCHIVE_NAME = "public-data.tar.gz"
PUBLIC_META_NAME = "snapshot-meta.json"
SSE_ARCHIVE_NAME = "sse-history.tar.gz.gpg"
SSE_META_NAME = "sse-meta.json"
SSE_DATA_DIR = ROOT / "investdiy/global_track_container_freight/data"
DEFAULT_SSE_KEY_FILE = STATE_DIR / "sse-data-passphrase"
LOCAL_PUBLIC_STATE_FILE = STATE_DIR / "last-public-run.json"


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def beijing_now() -> datetime:
    return datetime.now(SHANGHAI).replace(microsecond=0)


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(timezone.utc)


def _append_step_summary(text: str) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as fh:
            fh.write(text.rstrip("\n") + "\n")


def _write_github_output(values: dict[str, str]) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with Path(output_path).open("a", encoding="utf-8") as fh:
            for key, value in values.items():
                fh.write(f"{key}={value}\n")


@contextmanager
def file_lock(lock_path: Path):
    """Serialize concurrent local routine runs in the same group."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _run_gh(args: list[str], *, check: bool = True, input_text: str | None = None) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["gh", *args],
        cwd=ROOT,
        input=input_text,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"gh {' '.join(args[:3])} failed (exit {result.returncode}): {detail}")
    return result


def fetch_live_asof(domain: str = DEFAULT_DOMAIN) -> dict[str, str]:
    """Read live tool dates from the hosted site; warn and return empty on error."""
    try:
        with urllib.request.urlopen(f"https://{domain}/api/tools.json", timeout=30) as response:
            return {t["slug"]: t.get("asof") or "" for t in json.load(response)}
    except Exception as exc:
        prefix = "::warning::" if os.environ.get("GITHUB_ACTIONS") == "true" else "Warning: "
        print(f"{prefix}cannot read live site https://{domain}/api/tools.json ({exc}); skipping live comparison", flush=True)
        return {}


def read_cache_meta(path: Path = CACHE_META_FILE) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def write_cache_meta(*, slot: str, source: str, path: Path = CACHE_META_FILE, created_at: datetime | None = None) -> dict:
    payload = {
        "created_at": (created_at or utc_now()).isoformat(),
        "slot": slot,
        "source": source,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def public_data_tools() -> dict:
    """Return explicitly public tools that have an update command."""
    tools = {}
    for slug, (tool, meta) in discover(public_only=True).items():
        if tool.visibility != "public":
            raise ValueError(f"Refusing non-public tool in public pipeline: {slug}")
        if tool.update:
            tools[slug] = (tool, meta)
    return tools


def pack_public_snapshot(archive_path: Path, meta_path: Path, *, slot: str, source: str, root: Path = ROOT) -> dict:
    """Pack only public tools' data directories into a tarball and metadata JSON."""
    tools = public_data_tools()
    tool_dates: dict[str, str] = {}
    with tarfile.open(archive_path, "w:gz") as archive:
        for slug, (tool, meta) in tools.items():
            tool_dates[slug] = tool.asof(meta)
            data_dir = tool.root / "data"
            if not data_dir.is_dir():
                continue
            for entry in sorted(data_dir.rglob("*")):
                if entry.is_symlink() or not entry.is_file() or entry.name.endswith(".tmp"):
                    continue
                arcname = entry.relative_to(root).as_posix()
                archive.add(entry, arcname=arcname, recursive=False)
    metadata = {
        "created_at": utc_now().isoformat(),
        "slot": slot,
        "source": source,
        "tools": tool_dates,
    }
    meta_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metadata


def unpack_public_snapshot(
    archive_path: Path,
    metadata: dict,
    *,
    root: Path = ROOT,
    only_newer_tools: bool = False,
) -> list[str]:
    """Safely extract public tool data directories from a validated snapshot tarball."""
    tools = public_data_tools()
    allowed_by_pkg: dict[str, tuple[str, object, dict]] = {}
    for slug, (tool, meta) in tools.items():
        allowed_by_pkg[tool.package] = (slug, tool, meta)

    selected_packages: set[str] = set()
    remote_tools = metadata.get("tools") if isinstance(metadata.get("tools"), dict) else {}
    for pkg, (slug, tool, meta) in allowed_by_pkg.items():
        if not only_newer_tools:
            selected_packages.add(pkg)
            continue
        remote_asof = str(remote_tools.get(slug) or "")
        local_asof = tool.asof(meta)
        if remote_asof and (not local_asof or remote_asof >= local_asof):
            selected_packages.add(pkg)

    if not selected_packages:
        return []

    members_by_pkg: dict[str, list[tuple[tarfile.TarInfo, PurePosixPath]]] = {pkg: [] for pkg in selected_packages}
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive.getmembers():
            rel = PurePosixPath(member.name.lstrip("./") if member.name.startswith("./") else member.name)
            if rel.is_absolute() or ".." in rel.parts or len(rel.parts) < 3:
                raise ValueError(f"Unsafe archive path in public snapshot: {member.name}")
            if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
                raise ValueError(f"Unsupported archive entry type in public snapshot: {member.name}")
            if rel.parts[0] != "investdiy" or rel.parts[2] != "data":
                raise ValueError(f"Unexpected path outside tool data directory: {member.name}")
            pkg = rel.parts[1]
            if pkg not in allowed_by_pkg:
                raise ValueError(f"Refusing non-public or unknown tool in public snapshot: {pkg}")
            if pkg in selected_packages and member.isfile():
                members_by_pkg[pkg].append((member, rel))

        restored_slugs: list[str] = []
        for pkg, entries in members_by_pkg.items():
            if not entries:
                continue
            slug, tool, _ = allowed_by_pkg[pkg]
            target_data = root / "investdiy" / pkg / "data"
            with tempfile.TemporaryDirectory(prefix=f".restore-{pkg}-", dir=tool.root) as tmp_dir:
                stage_root = Path(tmp_dir) / "data"
                stage_root.mkdir()
                for member, rel in entries:
                    dest = stage_root / Path(*rel.parts[3:])
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    extracted = archive.extractfile(member)
                    if extracted is None:
                        raise ValueError(f"Cannot read archive member: {member.name}")
                    dest.write_bytes(extracted.read())
                old_backup = Path(tmp_dir) / "previous_data"
                had_existing = target_data.exists()
                if had_existing:
                    shutil.move(str(target_data), str(old_backup))
                try:
                    shutil.move(str(stage_root), str(target_data))
                except Exception:
                    if had_existing and old_backup.exists() and not target_data.exists():
                        shutil.move(str(old_backup), str(target_data))
                    raise
            restored_slugs.append(slug)
    return sorted(restored_slugs)


def _upload_draft_release(repo: str, tag: str, title: str, notes: str, files: list[Path]) -> None:
    view = _run_gh(["release", "view", tag, "--repo", repo], check=False)
    str_files = [str(f) for f in files]
    if view.returncode == 0:
        _run_gh(["release", "upload", tag, *str_files, "--repo", repo, "--clobber"])
    else:
        _run_gh(["release", "create", tag, *str_files, "--repo", repo, "--draft", "--title", title, "--notes", notes])


def _download_draft_asset(repo: str, tag: str, pattern: str, dest_dir: Path) -> bool:
    result = _run_gh(
        ["release", "download", tag, "--repo", repo, "--pattern", pattern, "--dir", str(dest_dir), "--clobber"],
        check=False,
    )
    if result.returncode == 0:
        return True
    detail = (result.stderr or result.stdout or "").lower()
    if any(token in detail for token in ("release not found", "no assets", "not found", "could not find")):
        return False
    raise RuntimeError(f"Failed downloading {pattern} from {tag}: {(result.stderr or result.stdout).strip()}")


def upload_public_snapshot(*, repo: str, slot: str, source: str, root: Path = ROOT) -> dict:
    with tempfile.TemporaryDirectory(prefix="invest-diy-pub-snap-") as tmp:
        tmp_dir = Path(tmp)
        archive_path = tmp_dir / PUBLIC_ARCHIVE_NAME
        meta_path = tmp_dir / PUBLIC_META_NAME
        metadata = pack_public_snapshot(archive_path, meta_path, slot=slot, source=source, root=root)
        _upload_draft_release(
            repo,
            SNAPSHOT_RELEASES["public"],
            "Public data snapshot",
            "Automated fallback snapshot of public tool data directories (collaborators only).",
            [archive_path, meta_path],
        )
    print(f"[snapshot] uploaded public snapshot ({source}, slot={slot}, tools={len(metadata['tools'])})", flush=True)
    return metadata


def restore_public_snapshot(
    *,
    repo: str,
    mode: str,
    cache_meta_path: Path = CACHE_META_FILE,
    local_state_path: Path = LOCAL_PUBLIC_STATE_FILE,
    root: Path = ROOT,
) -> list[str]:
    """Restore public snapshot when newer than existing cache/local state."""
    tag = SNAPSHOT_RELEASES["public"]
    with tempfile.TemporaryDirectory(prefix="invest-diy-pub-restore-") as tmp:
        tmp_dir = Path(tmp)
        if not _download_draft_asset(repo, tag, PUBLIC_META_NAME, tmp_dir):
            print(f"[snapshot] no remote {tag} snapshot found; continuing with existing data", flush=True)
            return []
        metadata = json.loads((tmp_dir / PUBLIC_META_NAME).read_text(encoding="utf-8"))
        remote_ts = _parse_iso(metadata.get("created_at"))
        if remote_ts is None:
            print("[snapshot] remote metadata missing valid created_at; skipping restore", flush=True)
            return []

        if mode == "actions":
            cache_ts = _parse_iso(read_cache_meta(cache_meta_path).get("created_at"))
            if cache_ts is not None and cache_ts >= remote_ts:
                print(f"[snapshot] Actions cache ({cache_ts.isoformat()}) is at least as new as remote snapshot ({remote_ts.isoformat()}); keeping cache", flush=True)
                return []
            only_newer = False
        elif mode == "local":
            if metadata.get("source") != "actions":
                print(f"[snapshot] remote snapshot is from {metadata.get('source')}; keeping local data", flush=True)
                return []
            local_ts = _parse_iso(read_cache_meta(local_state_path).get("created_at"))
            if local_ts is not None and local_ts >= remote_ts:
                print(f"[snapshot] local data ({local_ts.isoformat()}) is newer than remote Actions snapshot ({remote_ts.isoformat()}); keeping local data", flush=True)
                return []
            only_newer = True
        else:
            raise ValueError(f"Unsupported restore mode: {mode}")

        if not _download_draft_asset(repo, tag, PUBLIC_ARCHIVE_NAME, tmp_dir):
            print(f"[snapshot] {PUBLIC_ARCHIVE_NAME} missing from {tag}; skipping restore", flush=True)
            return []
        restored = unpack_public_snapshot(
            tmp_dir / PUBLIC_ARCHIVE_NAME,
            metadata,
            root=root,
            only_newer_tools=only_newer,
        )
    print(f"[snapshot] restored public snapshot ({metadata.get('source')} {remote_ts.isoformat()}): {', '.join(restored) or 'none'}", flush=True)
    return restored


def run_public_updates(
    *,
    event: str,
    schedule: str,
    refresh_scope: str = "all",
    domain: str = DEFAULT_DOMAIN,
    check_live: bool = True,
    python_exe: str = sys.executable,
) -> list[str]:
    """Run all public tools due for the current event/schedule (including live-lag catch-up)."""
    today = datetime.now(SHANGHAI).date()
    live = fetch_live_asof(domain) if check_live else {}
    failed: list[str] = []
    updated: list[str] = []
    in_actions = os.environ.get("GITHUB_ACTIONS") == "true"
    for tool, meta in discover(public_only=True).values():
        if not tool.update:
            print(f"{tool.slug}: browser-only tool; no data update needed", flush=True)
            continue
        asof = tool.asof(meta)
        live_asof = live.get(tool.slug)
        due = due_for_refresh(
            tool,
            meta,
            event=event,
            schedule=schedule,
            today=today,
            refresh_scope=refresh_scope,
            live_asof=live_asof,
        )
        if not due:
            print(f"{tool.slug}: cached through {asof}; no fetch due", flush=True)
            continue
        cmd = [python_exe, *shlex.split(tool.update)[1:]]
        if in_actions:
            print(f"::group::{tool.slug}", flush=True)
        else:
            print(f"[update] running {tool.slug}: {' '.join(cmd)}", flush=True)
        proc = subprocess.run(cmd, cwd=ROOT)
        if in_actions:
            print("::endgroup::", flush=True)
        if proc.returncode != 0:
            failed.append(tool.slug)
        else:
            updated.append(tool.slug)
    if failed:
        raise RuntimeError(f"update failed: {', '.join(failed)}")
    return updated


def check_public_freshness(
    *,
    domain: str = DEFAULT_DOMAIN,
    max_stale_days: int = DEFAULT_MAX_STALE_DAYS,
    today: date | None = None,
) -> None:
    """Validate that public data exists, does not regress behind live, and is not stale."""
    check_day = today or datetime.now(SHANGHAI).date()
    tools = discover(public_only=True)
    new = {t["slug"]: t["asof"] for t in tools_payload(tools) if t["update"]}
    limit = {slug: int(meta.get("max_stale_days", max_stale_days)) for slug, (_, meta) in tools.items()}
    live = fetch_live_asof(domain)
    errors: list[str] = []
    summary = [
        "## Data freshness",
        "",
        "| Tool | Updated through | Live site | Maximum age (days) |",
        "|---|---|---|---|",
    ]
    for slug, asof in new.items():
        summary.append(f"| {slug} | {asof or 'missing'} | {live.get(slug) or 'unknown'} | {limit[slug]} |")
        print(f"{slug}: new {asof}, live {live.get(slug)}", flush=True)
        if not asof:
            errors.append(f"{slug} has no data")
        elif live.get(slug) and asof < live[slug]:
            errors.append(f"{slug} is older than the live site ({asof} < {live[slug]})")
        elif (check_day - date.fromisoformat(asof)).days > limit[slug]:
            errors.append(f"{slug} has not advanced since {asof}")
    if errors:
        summary.extend(["", "Validation failed:", *[f"- {error}" for error in errors]])
    _append_step_summary("\n".join(summary))
    if errors:
        raise RuntimeError("; ".join(errors))


def publish_to_surge(*, domain: str = DEFAULT_DOMAIN, surge_pkg: str = DEFAULT_SURGE, dist: Path = DIST) -> None:
    """Export public static site and publish to Surge."""
    export_build(dist)
    cmd = ["npx", "--yes", surge_pkg, str(dist), domain]
    print("[publish]", " ".join(cmd), flush=True)
    proc = subprocess.run(cmd, cwd=ROOT)
    if proc.returncode != 0:
        raise RuntimeError(f"surge publish failed (exit code {proc.returncode}); check `npx --yes {surge_pkg} whoami`")
    print(f"[publish] done: https://{domain}/", flush=True)


def _read_sse_passphrase(key_file: Path | None) -> bytes:
    env_val = os.environ.get("SSE_DATA_PASSPHRASE", "")
    if env_val:
        return env_val.encode("utf-8")
    if key_file is not None and key_file.expanduser().is_file():
        key = key_file.expanduser().read_bytes().strip()
        if key:
            return key
    raise RuntimeError("Missing SSE passphrase; set SSE_DATA_PASSPHRASE or configure ~/.local/share/invest-diy/sse-data-passphrase.")


def encrypt_sse_directory(data_dir: Path, output_gpg: Path, passphrase: bytes) -> None:
    """Pack and GPG-AES256-encrypt shipping history without exposing passphrase or values."""
    observations = data_dir / "observations.csv"
    if not observations.is_file() or observations.stat().st_size == 0:
        raise RuntimeError(f"Refusing to encrypt missing or empty shipping observations: {observations}")
    old_umask = os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix="invest-diy-sse-enc-") as tmp:
            tmp_dir = Path(tmp)
            tar_path = tmp_dir / "sse-history.tar.gz"
            gpg_home = tmp_dir / "gnupg"
            gpg_home.mkdir(mode=0o700)
            with tarfile.open(tar_path, "w:gz") as archive:
                for entry in sorted(data_dir.rglob("*")):
                    if entry.is_symlink() or not entry.is_file() or entry.name.endswith(".tmp"):
                        continue
                    archive.add(entry, arcname=entry.relative_to(data_dir).as_posix(), recursive=False)
            proc = subprocess.run(
                [
                    "gpg", "--homedir", str(gpg_home), "--batch", "--yes",
                    "--pinentry-mode", "loopback", "--passphrase-fd", "0",
                    "--symmetric", "--cipher-algo", "AES256",
                    "--output", str(output_gpg), str(tar_path),
                ],
                input=passphrase,
                capture_output=True,
                timeout=180,
            )
            if proc.returncode != 0:
                raise RuntimeError("GPG encryption failed for shipping history.")
    finally:
        os.umask(old_umask)


def decrypt_sse_directory(encrypted_gpg: Path, data_dir: Path, passphrase: bytes) -> None:
    """Decrypt and safely extract shipping history tarball into data_dir."""
    old_umask = os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix="invest-diy-sse-dec-") as tmp:
            tmp_dir = Path(tmp)
            tar_path = tmp_dir / "sse-history.tar.gz"
            gpg_home = tmp_dir / "gnupg"
            gpg_home.mkdir(mode=0o700)
            proc = subprocess.run(
                [
                    "gpg", "--homedir", str(gpg_home), "--batch", "--yes",
                    "--pinentry-mode", "loopback", "--passphrase-fd", "0",
                    "--output", str(tar_path), "--decrypt", str(encrypted_gpg),
                ],
                input=passphrase,
                capture_output=True,
                timeout=180,
            )
            if proc.returncode != 0:
                raise RuntimeError("GPG decryption failed for shipping history.")
            with tarfile.open(tar_path, "r:gz") as archive:
                members = archive.getmembers()
                for member in members:
                    rel = PurePosixPath(member.name.lstrip("./") if member.name.startswith("./") else member.name)
                    if rel.is_absolute() or ".." in rel.parts or not rel.parts:
                        raise ValueError(f"Unsafe archive path in shipping snapshot: {member.name}")
                    if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
                        raise ValueError(f"Unsupported archive entry in shipping snapshot: {member.name}")
                data_dir.mkdir(parents=True, exist_ok=True)
                for member in members:
                    if not member.isfile():
                        continue
                    rel = PurePosixPath(member.name.lstrip("./") if member.name.startswith("./") else member.name)
                    dest = data_dir / Path(*rel.parts)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    extracted = archive.extractfile(member)
                    if extracted is None:
                        raise ValueError(f"Cannot read archive member: {member.name}")
                    dest.write_bytes(extracted.read())
    finally:
        os.umask(old_umask)


def upload_sse_snapshot(*, repo: str, slot: str, source: str, key_file: Path | None = DEFAULT_SSE_KEY_FILE, data_dir: Path = SSE_DATA_DIR) -> dict:
    """Encrypt shipping history and upload it to the collaborator-only draft release."""
    passphrase = _read_sse_passphrase(key_file)
    with tempfile.TemporaryDirectory(prefix="invest-diy-sse-snap-") as tmp:
        tmp_dir = Path(tmp)
        encrypted = tmp_dir / SSE_ARCHIVE_NAME
        meta_path = tmp_dir / SSE_META_NAME
        encrypt_sse_directory(data_dir, encrypted, passphrase)
        # Metadata stores timing/slot only, never index values.
        metadata = {"created_at": utc_now().isoformat(), "slot": slot, "source": source}
        meta_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        _upload_draft_release(
            repo,
            SNAPSHOT_RELEASES["sse"],
            "Encrypted shipping history snapshot",
            "AES-256 GPG-encrypted fallback snapshot for shipping indices (collaborators only).",
            [encrypted, meta_path],
        )
    print(f"[snapshot] uploaded encrypted shipping snapshot ({source}, slot={slot})", flush=True)
    return metadata


def restore_sse_snapshot_if_newer(
    *,
    repo: str,
    existing_created_at: str | None,
    key_file: Path | None = None,
    data_dir: Path = SSE_DATA_DIR,
) -> bool:
    """Download and decrypt the draft release shipping snapshot if newer than existing_created_at."""
    tag = SNAPSHOT_RELEASES["sse"]
    with tempfile.TemporaryDirectory(prefix="invest-diy-sse-restore-") as tmp:
        tmp_dir = Path(tmp)
        if not _download_draft_asset(repo, tag, SSE_META_NAME, tmp_dir):
            return False
        metadata = json.loads((tmp_dir / SSE_META_NAME).read_text(encoding="utf-8"))
        remote_ts = _parse_iso(metadata.get("created_at"))
        existing_ts = _parse_iso(existing_created_at)
        if remote_ts is None:
            return False
        if existing_ts is not None and existing_ts >= remote_ts:
            print(f"[snapshot] artifact history ({existing_ts.isoformat()}) is newer than {tag} ({remote_ts.isoformat()}); keeping artifact", flush=True)
            return False
        if not _download_draft_asset(repo, tag, SSE_ARCHIVE_NAME, tmp_dir):
            return False
        passphrase = _read_sse_passphrase(key_file)
        if data_dir.exists():
            shutil.rmtree(data_dir)
        decrypt_sse_directory(tmp_dir / SSE_ARCHIVE_NAME, data_dir, passphrase)
        print(f"[snapshot] restored encrypted shipping snapshot ({metadata.get('source')} {remote_ts.isoformat()})", flush=True)
        return True


def _read_repo_variable(repo: str, variable: str) -> str:
    """Read a GitHub Actions repository variable via REST API (compatible with older gh versions)."""
    result = _run_gh(["api", f"repos/{repo}/actions/variables/{variable}"], check=False)
    if result.returncode == 0:
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Invalid JSON from GitHub variable API for {variable}: {exc}") from exc
        return str(payload.get("value") or "") if isinstance(payload, dict) else ""
    detail = (result.stderr or result.stdout or "").lower()
    if "404" in detail or "not found" in detail:
        return ""
    raise RuntimeError(f"Failed reading GitHub variable {variable}: {(result.stderr or result.stdout).strip()}")


def update_marker(*, group: str, repo: str, slot_name: str, completed_at: datetime | None = None) -> dict[str, str]:
    """Record a completed local slot in the repository variable for that group."""
    slot = resolve_slot(slot_name, group=group)
    if slot is None:
        raise ValueError(f"Unknown slot {slot_name!r} for group {group!r}")
    variable = MARKER_VARIABLES[group]
    state = parse_marker_state(_read_repo_variable(repo, variable))
    valid_names = {s.name for s in slots_for_group(group)}
    state = {k: v for k, v in state.items() if k in valid_names}
    stamp = (completed_at or beijing_now()).astimezone(SHANGHAI).isoformat(timespec="seconds")
    state[slot.name] = stamp
    body = json.dumps(state, separators=(",", ":"), sort_keys=True)
    _run_gh(["variable", "set", variable, "--repo", repo, "--body", body])
    print(f"[marker] set {variable}[{slot.name}] = {stamp}", flush=True)
    return state


def run_check_marker(*, group: str, event: str, schedule: str, state_json: str, window_minutes: int) -> int:
    """Decide whether a GitHub Actions workflow run should execute or skip."""
    slot = resolve_slot(schedule, group=group)
    slot_name = slot.name if slot else ""
    if event != "schedule":
        reason = f"Trigger is '{event}'; always running."
        _write_github_output({"should_run": "true", "slot": slot_name or "manual"})
        _append_step_summary(f"## Routine gate ({group})\n\n- Action: **run** ({reason})")
        print(f"[gate] run: {reason}", flush=True)
        return 0
    if slot is None:
        reason = f"Unrecognized schedule '{schedule}'; running defensively."
        _write_github_output({"should_run": "true", "slot": "unknown"})
        _append_step_summary(f"## Routine gate ({group})\n\n- Action: **run** ({reason})")
        print(f"[gate] run: {reason}", flush=True)
        return 0
    fresh, detail = marker_is_fresh(state_json, slot.name, window_minutes=window_minutes)
    if fresh:
        _write_github_output({"should_run": "false", "slot": slot.name})
        _append_step_summary(f"## Routine gate ({group})\n\n- Action: **skip** ({detail})")
        print(f"[gate] skip: {detail}", flush=True)
        return 0
    _write_github_output({"should_run": "true", "slot": slot.name})
    _append_step_summary(f"## Routine gate ({group})\n\n- Action: **run** ({detail})")
    print(f"[gate] run: {detail}", flush=True)
    return 0


def run_local_public(
    *,
    slot_name: str,
    repo: str,
    domain: str,
    surge_pkg: str,
    max_stale_days: int,
    publish: bool = True,
    snapshot: bool = True,
    mark: bool = True,
    refresh_scope: str = "all",
    event: str = "schedule",
) -> int:
    slot = resolve_slot(slot_name, group="public") if slot_name else None
    if event == "schedule" and slot is None:
        raise ValueError(f"Unknown public schedule slot: {slot_name!r}")
    lock_file = STATE_DIR / "locks" / "public.lock"
    with file_lock(lock_file):
        # Absorb newer Actions fallback snapshots if the local machine was offline.
        if snapshot:
            try:
                restore_public_snapshot(repo=repo, mode="local")
            except Exception as exc:
                print(f"Warning: could not check remote public snapshot ({exc}); continuing locally", flush=True)
        schedule_key = slot.local_cron if slot else ""
        run_public_updates(event=event, schedule=schedule_key, refresh_scope=refresh_scope, domain=domain, check_live=True)
        check_public_freshness(domain=domain, max_stale_days=max_stale_days)
        if publish:
            publish_to_surge(domain=domain, surge_pkg=surge_pkg)
        write_cache_meta(slot=slot.name if slot else "manual", source="local", path=LOCAL_PUBLIC_STATE_FILE)
        if snapshot:
            upload_public_snapshot(repo=repo, slot=slot.name if slot else "manual", source="local")
        if mark and slot is not None:
            update_marker(group="public", repo=repo, slot_name=slot.name)
    return 0


def run_local_sse(
    *,
    slot_name: str,
    repo: str,
    key_file: Path,
    snapshot: bool = True,
    mark: bool = True,
) -> int:
    from investdiy.global_track_container_freight import collect as sse_collect
    from investdiy.global_track_container_freight import sync as sse_sync

    slot = resolve_slot(slot_name, group="sse")
    if slot is None:
        raise ValueError(f"Unknown SSE schedule slot: {slot_name!r}")
    lock_file = STATE_DIR / "locks" / "sse.lock"
    with file_lock(lock_file):
        # Merge any newer encrypted artifact produced by GitHub Actions while this host was offline.
        if key_file.expanduser().is_file():
            try:
                sse_sync.sync(repo, None, key_file, STATE_DIR / "backups")
            except RuntimeError as exc:
                print(f"Warning: could not pre-sync Actions SSE artifact ({exc}); continuing locally", flush=True)
        rc = sse_collect.main()
        # Preserve partial progress in the encrypted snapshot even if one source failed validation,
        # but only set the completion marker when validation fully succeeded (rc == 0).
        if snapshot and (SSE_DATA_DIR / "observations.csv").is_file() and (SSE_DATA_DIR / "observations.csv").stat().st_size > 0:
            upload_sse_snapshot(repo=repo, slot=slot.name, source="local", key_file=key_file)
        if rc != 0:
            return rc
        if mark:
            update_marker(group="sse", repo=repo, slot_name=slot.name)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Shared routine update runner for local and GitHub Actions.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_gate = sub.add_parser("check-marker", help="Check whether Actions should run or skip a scheduled slot")
    p_gate.add_argument("--group", choices=("public", "sse"), required=True)
    p_gate.add_argument("--event", required=True)
    p_gate.add_argument("--schedule", default="")
    p_gate.add_argument("--state-json", default="")
    p_gate.add_argument("--window-minutes", type=int, default=DEFAULT_MARKER_WINDOW_MINUTES)

    p_upd = sub.add_parser("update-public", help="Run public tools due for the current slot")
    p_upd.add_argument("--event", default="schedule")
    p_upd.add_argument("--schedule", default="")
    p_upd.add_argument("--refresh-scope", default="all")
    p_upd.add_argument("--domain", default=DEFAULT_DOMAIN)
    p_upd.add_argument("--no-check-live", action="store_true")

    p_fresh = sub.add_parser("check-freshness", help="Verify public tool dates against live site and age limits")
    p_fresh.add_argument("--domain", default=DEFAULT_DOMAIN)
    p_fresh.add_argument("--max-stale-days", type=int, default=DEFAULT_MAX_STALE_DAYS)

    p_cmeta = sub.add_parser("write-cache-meta", help="Stamp Actions cache freshness metadata")
    p_cmeta.add_argument("--slot", default="manual")
    p_cmeta.add_argument("--source", default="actions")

    p_sup = sub.add_parser("snapshot-upload", help="Upload fallback snapshot to a collaborator-only draft release")
    p_sup.add_argument("--group", choices=("public", "sse"), required=True)
    p_sup.add_argument("--repo", default=DEFAULT_REPO)
    p_sup.add_argument("--slot", default="manual")
    p_sup.add_argument("--source", choices=("local", "actions"), required=True)
    p_sup.add_argument("--key-file", type=Path, default=DEFAULT_SSE_KEY_FILE)

    p_sres = sub.add_parser("snapshot-restore", help="Restore fallback snapshot when newer than existing cache/state")
    p_sres.add_argument("--group", choices=("public", "sse"), required=True)
    p_sres.add_argument("--repo", default=DEFAULT_REPO)
    p_sres.add_argument("--mode", choices=("actions", "local"), default="actions")
    p_sres.add_argument("--existing-created-at", default="")
    p_sres.add_argument("--key-file", type=Path, default=None)

    p_mark = sub.add_parser("mark-local", help="Update the GitHub repository variable marker for a completed slot")
    p_mark.add_argument("--group", choices=("public", "sse"), required=True)
    p_mark.add_argument("--repo", default=DEFAULT_REPO)
    p_mark.add_argument("--slot", required=True)

    p_local = sub.add_parser("run-local", help="Run a local scheduled slot, publish/encrypt, sync snapshot, and set marker")
    p_local.add_argument("--group", choices=("public", "sse"), required=True)
    p_local.add_argument("--slot", required=True)
    p_local.add_argument("--repo", default=DEFAULT_REPO)
    p_local.add_argument("--domain", default=DEFAULT_DOMAIN)
    p_local.add_argument("--surge", default=DEFAULT_SURGE)
    p_local.add_argument("--max-stale-days", type=int, default=DEFAULT_MAX_STALE_DAYS)
    p_local.add_argument("--key-file", type=Path, default=DEFAULT_SSE_KEY_FILE)
    p_local.add_argument("--no-publish", action="store_true")
    p_local.add_argument("--no-snapshot", action="store_true")
    p_local.add_argument("--no-mark", action="store_true")
    p_local.add_argument("--refresh-scope", default="all")
    p_local.add_argument("--manual", action="store_true", help="Treat as manual workflow_dispatch refresh")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "check-marker":
            return run_check_marker(
                group=args.group,
                event=args.event,
                schedule=args.schedule,
                state_json=args.state_json,
                window_minutes=args.window_minutes,
            )
        if args.command == "update-public":
            run_public_updates(
                event=args.event,
                schedule=args.schedule,
                refresh_scope=args.refresh_scope,
                domain=args.domain,
                check_live=not args.no_check_live,
            )
            return 0
        if args.command == "check-freshness":
            check_public_freshness(domain=args.domain, max_stale_days=args.max_stale_days)
            return 0
        if args.command == "write-cache-meta":
            write_cache_meta(slot=args.slot, source=args.source)
            return 0
        if args.command == "snapshot-upload":
            if args.group == "public":
                upload_public_snapshot(repo=args.repo, slot=args.slot, source=args.source)
            else:
                upload_sse_snapshot(repo=args.repo, slot=args.slot, source=args.source, key_file=args.key_file)
            return 0
        if args.command == "snapshot-restore":
            if args.group == "public":
                restore_public_snapshot(repo=args.repo, mode=args.mode)
            else:
                restored = restore_sse_snapshot_if_newer(
                    repo=args.repo,
                    existing_created_at=args.existing_created_at or None,
                    key_file=args.key_file,
                )
                _write_github_output({"restored": "true" if restored else "false"})
            return 0
        if args.command == "mark-local":
            update_marker(group=args.group, repo=args.repo, slot_name=args.slot)
            return 0
        if args.command == "run-local":
            if args.group == "public":
                return run_local_public(
                    slot_name=args.slot,
                    repo=args.repo,
                    domain=args.domain,
                    surge_pkg=args.surge,
                    max_stale_days=args.max_stale_days,
                    publish=not args.no_publish,
                    snapshot=not args.no_snapshot,
                    mark=not args.no_mark,
                    refresh_scope=args.refresh_scope,
                    event="workflow_dispatch" if args.manual else "schedule",
                )
            return run_local_sse(
                slot_name=args.slot,
                repo=args.repo,
                key_file=args.key_file,
                snapshot=not args.no_snapshot,
                mark=not args.no_mark,
            )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
