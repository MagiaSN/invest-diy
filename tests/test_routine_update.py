"""Tests for local-first routine updates, marker gating, fallback snapshots, and Linux scheduler units."""

from __future__ import annotations

from datetime import date, datetime, timezone
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from investdiy.common import local_scheduler, routine_update
from investdiy.common.update_schedule import (
    GOLD_ACTIONS_SCHEDULE,
    PUBLIC_SLOTS,
    SHANGHAI,
    SSE_SLOTS,
    due_for_refresh,
    marker_is_fresh,
    resolve_slot,
)

ROOT = Path(__file__).resolve().parents[1]


def _extract_workflow_crons(workflow_path: Path) -> set[str]:
    text = workflow_path.read_text(encoding="utf-8")
    return set(re.findall(r'-\s+cron:\s+"([^"]+)"', text))


class WorkflowAndScheduleTests(unittest.TestCase):
    def test_workflow_crons_match_schedule_definitions(self):
        update_crons = _extract_workflow_crons(ROOT / ".github/workflows/update.yml")
        sse_crons = _extract_workflow_crons(ROOT / ".github/workflows/sse-update.yml")
        self.assertEqual(update_crons, {slot.actions_cron for slot in PUBLIC_SLOTS})
        self.assertEqual(sse_crons, {slot.actions_cron for slot in SSE_SLOTS})

    def test_resolve_slot_handles_name_local_and_actions_crons(self):
        for slot in PUBLIC_SLOTS + SSE_SLOTS:
            self.assertEqual(resolve_slot(slot.name, group=slot.group), slot)
            self.assertEqual(resolve_slot(slot.local_cron, group=slot.group), slot)
            self.assertEqual(resolve_slot(slot.actions_cron, group=slot.group), slot)

    def test_delayed_gold_slot_handles_midnight_rollover_in_beijing_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            for name in ("kpi.csv", "monthly.csv", "annual.csv", "phases.csv"):
                (data / name).touch()
            tool = SimpleNamespace(slug="cn-track-pboc-gold", data=data, update="python -m gold", asof=lambda _: "2026-10-31")
            # 16:53 UTC on Nov 7 = 00:53 Beijing on Nov 8 (logical day 7 -> mandatory run).
            self.assertTrue(due_for_refresh(tool, {}, event="schedule", schedule=GOLD_ACTIONS_SCHEDULE, today=date(2026, 11, 8)))
            # 16:53 UTC on Nov 8 = 00:53 Beijing on Nov 9 (logical day 8 -> skip when Oct is already cached).
            self.assertFalse(due_for_refresh(tool, {}, event="schedule", schedule=GOLD_ACTIONS_SCHEDULE, today=date(2026, 11, 9)))
            # 16:53 UTC on Nov 15 = 00:53 Beijing on Nov 16 (logical day 15 -> revision check always runs).
            self.assertTrue(due_for_refresh(tool, {}, event="schedule", schedule=GOLD_ACTIONS_SCHEDULE, today=date(2026, 11, 16)))

    def test_live_lag_forces_refresh_on_fallback_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            for name in ("history.json", "history.js", "cmoc-history.js", "cnooc-history.js",
                         "catl-history.js", "company-profit.html", "market-status.csv"):
                (data / name).touch()
            tool = SimpleNamespace(slug="company-profit", data=data, update="python -m cp", asof=lambda _: "2026-11-17")
            # Normally company-profit does not refresh on the ETF slot, but live lag forces a catch-up.
            self.assertFalse(due_for_refresh(tool, {}, event="schedule", schedule="37 2 * * 2-6", today=date(2026, 11, 19), live_asof="2026-11-17"))
            self.assertTrue(due_for_refresh(tool, {}, event="schedule", schedule="37 2 * * 2-6", today=date(2026, 11, 19), live_asof="2026-11-18"))


class MarkerGateTests(unittest.TestCase):
    def test_fresh_marker_skips_across_midnight_and_stale_marker_runs(self):
        state = json.dumps({"etf_pm": "2026-12-08T23:50:10+08:00"})
        # 00:55 next day Beijing = 65 minutes later -> fresh (skip).
        now = datetime(2026, 12, 9, 0, 55, tzinfo=SHANGHAI)
        fresh, _ = marker_is_fresh(state, "etf_pm", now=now, window_minutes=240)
        self.assertTrue(fresh)
        # Other slot must not be skipped.
        fresh_other, _ = marker_is_fresh(state, "gold", now=now, window_minutes=240)
        self.assertFalse(fresh_other)
        # 5 hours later -> stale (run).
        later = datetime(2026, 12, 9, 4, 55, tzinfo=SHANGHAI)
        fresh_later, _ = marker_is_fresh(state, "etf_pm", now=later, window_minutes=240)
        self.assertFalse(fresh_later)

    def test_invalid_or_naive_marker_never_skips(self):
        now = datetime(2026, 12, 8, 10, 0, tzinfo=SHANGHAI)
        for raw in ("", "not-json", "[]", '{"calendar":"2026-12-08T08:35:00"}', '{"calendar":"2026-12-08T12:00:00+08:00"}'):
            fresh, _ = marker_is_fresh(raw, "calendar", now=now)
            self.assertFalse(fresh)

    def test_check_marker_writes_github_outputs_and_allows_manual_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "output.txt"
            summary_file = Path(tmp) / "summary.md"
            stamp = datetime.now(SHANGHAI).replace(microsecond=0).isoformat()
            state = json.dumps({"calendar": stamp})
            env = {"GITHUB_OUTPUT": str(out_file), "GITHUB_STEP_SUMMARY": str(summary_file)}
            with patch.dict(os.environ, env):
                rc = routine_update.run_check_marker(
                    group="public", event="schedule", schedule="33 1 * * *", state_json=state, window_minutes=240
                )
            self.assertEqual(rc, 0)
            self.assertIn("should_run=false", out_file.read_text())
            self.assertIn("slot=calendar", out_file.read_text())

            out_file.write_text("")
            with patch.dict(os.environ, env):
                rc = routine_update.run_check_marker(
                    group="public", event="workflow_dispatch", schedule="", state_json=state, window_minutes=240
                )
            self.assertEqual(rc, 0)
            self.assertIn("should_run=true", out_file.read_text())

    def test_update_marker_merges_existing_slots_via_api_and_refuses_non_404_errors(self):
        existing = {"name": "LOCAL_UPDATE_STATE", "value": json.dumps({"calendar": "2026-12-09T08:34:28+08:00"})}
        calls = []

        def fake_gh(args, *, check=True, input_text=None):
            calls.append(args)
            if args[:2] == ["api", "repos/o/r/actions/variables/LOCAL_UPDATE_STATE"]:
                return subprocess.CompletedProcess(args, 0, json.dumps(existing), "")
            return subprocess.CompletedProcess(args, 0, "", "")

        t = datetime(2026, 12, 9, 9, 20, 52, tzinfo=SHANGHAI)
        with patch.object(routine_update, "_run_gh", side_effect=fake_gh):
            merged = routine_update.update_marker(group="public", repo="o/r", slot_name="profit_am", completed_at=t)
        self.assertEqual(merged, {
            "calendar": "2026-12-09T08:34:28+08:00",
            "profit_am": "2026-12-09T09:20:52+08:00",
        })
        self.assertEqual(calls[0], ["api", "repos/o/r/actions/variables/LOCAL_UPDATE_STATE"])
        self.assertEqual(calls[1][:5], ["variable", "set", "LOCAL_UPDATE_STATE", "--repo", "o/r"])
        self.assertIn("calendar", calls[1][-1])
        self.assertIn("profit_am", calls[1][-1])

        def fake_gh_error(args, *, check=True, input_text=None):
            return subprocess.CompletedProcess(args, 1, "", "HTTP 500 internal server error")

        with patch.object(routine_update, "_run_gh", side_effect=fake_gh_error):
            with self.assertRaisesRegex(RuntimeError, "Failed reading GitHub variable"):
                routine_update.update_marker(group="public", repo="o/r", slot_name="profit_am", completed_at=t)


class SnapshotSecurityTests(unittest.TestCase):
    def _make_fake_tree(self, root: Path):
        pub_root = root / "investdiy/pub_tool"
        loc_root = root / "investdiy/loc_tool"
        for pkg_root, val in ((pub_root, "2026-12-08"), (loc_root, "2026-12-08")):
            (pkg_root / "data/out").mkdir(parents=True)
            (pkg_root / "data/out/kpi.csv").write_text(f"as_of,v\n{val},1\n")
            (pkg_root / "data/raw.csv").write_text("k,v\na,1\n")
            (pkg_root / "data/ignore.tmp").write_text("temp")

        def make_tool(slug, pkg, tool_root, visibility):
            return SimpleNamespace(
                slug=slug,
                package=pkg,
                root=tool_root,
                visibility=visibility,
                update="python -m tool",
                data=tool_root / "data/out",
                asof=lambda m, r=tool_root: (r / "data/out/kpi.csv").read_text().splitlines()[1].split(",")[0]
                if (r / "data/out/kpi.csv").exists() else "",
            )

        pub = make_tool("pub-tool", "pub_tool", pub_root, "public")
        loc = make_tool("loc-tool", "loc_tool", loc_root, "local")
        return {"pub-tool": (pub, {"asof_file": "data/out/kpi.csv"})}, loc

    def test_public_snapshot_excludes_local_tools_and_tmp_and_unpacks_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            public_tools, _ = self._make_fake_tree(root)
            archive = root / "public-data.tar.gz"
            meta_file = root / "snapshot-meta.json"
            with patch.object(routine_update, "discover", return_value=public_tools):
                meta = routine_update.pack_public_snapshot(archive, meta_file, slot="calendar", source="local", root=root)
                with tarfile.open(archive, "r:gz") as tar:
                    names = tar.getnames()
                self.assertIn("investdiy/pub_tool/data/out/kpi.csv", names)
                self.assertIn("investdiy/pub_tool/data/raw.csv", names)
                self.assertFalse(any("loc_tool" in n for n in names))
                self.assertFalse(any(n.endswith(".tmp") for n in names))

                # Overwrite local pub_tool with older date and verify restore replaces it.
                (root / "investdiy/pub_tool/data/out/kpi.csv").write_text("as_of,v\n2026-12-01,0\n")
                restored = routine_update.unpack_public_snapshot(archive, meta, root=root, only_newer_tools=True)
                self.assertEqual(restored, ["pub-tool"])
                self.assertIn("2026-12-08", (root / "investdiy/pub_tool/data/out/kpi.csv").read_text())

                # When local is already newer, only_newer_tools skips overwrite.
                (root / "investdiy/pub_tool/data/out/kpi.csv").write_text("as_of,v\n2026-12-09,2\n")
                skipped = routine_update.unpack_public_snapshot(archive, meta, root=root, only_newer_tools=True)
                self.assertEqual(skipped, [])
                self.assertIn("2026-12-09", (root / "investdiy/pub_tool/data/out/kpi.csv").read_text())

    def test_public_snapshot_rejects_local_package_or_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            public_tools, _ = self._make_fake_tree(root)
            bad_tar = root / "bad.tar.gz"
            with tarfile.open(bad_tar, "w:gz") as tar:
                info = tarfile.TarInfo("investdiy/loc_tool/data/out/kpi.csv")
                payload = b"as_of\n2026-12-08\n"
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))
            with patch.object(routine_update, "discover", return_value=public_tools):
                with self.assertRaisesRegex(ValueError, "non-public"):
                    routine_update.unpack_public_snapshot(bad_tar, {}, root=root)

    @unittest.skipUnless(shutil.which("gpg"), "gpg not installed")
    def test_sse_encrypted_snapshot_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            dst = Path(tmp) / "dst"
            src.mkdir()
            (src / "observations.csv").write_text("index,series,date,value\nccfi,composite,2026-12-05,1200\n")
            (src / "status.csv").write_text("index,status\nccfi,ok\n")
            gpg_file = Path(tmp) / "sse-history.tar.gz.gpg"
            routine_update.encrypt_sse_directory(src, gpg_file, b"unit-test-passphrase")
            self.assertNotIn(b"1200", gpg_file.read_bytes())
            routine_update.decrypt_sse_directory(gpg_file, dst, b"unit-test-passphrase")
            self.assertEqual((dst / "observations.csv").read_text(), (src / "observations.csv").read_text())


class LocalSchedulerTests(unittest.TestCase):
    def test_systemd_units_are_pure_linux_and_non_persistent(self):
        units = local_scheduler.render_systemd_units(
            ["public", "sse"],
            root=Path("/srv/invest-diy"),
            python_exe="/srv/invest-diy/.venv/bin/python3",
            repo="MagiaSN/invest-diy",
            runtime_path="/opt/node/bin:/usr/bin:/bin",
        )
        self.assertIn("invest-diy-public@.service", units)
        self.assertIn("invest-diy-sse@.service", units)
        self.assertEqual(sum(1 for k in units if k.endswith(".timer")), len(PUBLIC_SLOTS) + len(SSE_SLOTS))
        for name, content in units.items():
            if name.endswith(".timer"):
                self.assertIn("Persistent=false", content)
                self.assertIn("Asia/Shanghai", content)
            else:
                self.assertIn('Environment="PATH=/opt/node/bin:/usr/bin:/bin"', content)
                self.assertIn("EnvironmentFile=-%h/.local/share/invest-diy/env", content)

    @unittest.skipUnless(shutil.which("systemd-analyze"), "systemd-analyze not installed")
    def test_all_on_calendar_expressions_validate(self):
        for slot in PUBLIC_SLOTS + SSE_SLOTS:
            proc = subprocess.run(["systemd-analyze", "calendar", slot.on_calendar], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"Invalid OnCalendar for {slot.name}: {proc.stderr}")

    def test_crontab_merge_preserves_other_entries_and_removes_cleanly(self):
        existing = "0 3 * * * /usr/local/bin/backup.sh\n"
        block = local_scheduler.render_cron_block(
            ["public"],
            root=Path("/srv/invest-diy"),
            python_exe="/srv/invest-diy/.venv/bin/python3",
            repo="MagiaSN/invest-diy",
            runtime_path="/usr/bin:/bin",
            log_dir=Path("/tmp/logs"),
        )
        merged = local_scheduler.merge_crontab(existing, block)
        self.assertIn("/usr/local/bin/backup.sh", merged)
        self.assertIn("CRON_TZ=Asia/Shanghai", merged)
        self.assertIn("--group public --slot calendar", merged)
        cleaned = local_scheduler.merge_crontab(merged, None)
        self.assertEqual(cleaned, existing)


if __name__ == "__main__":
    unittest.main()
