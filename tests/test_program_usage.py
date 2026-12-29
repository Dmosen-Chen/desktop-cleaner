from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from desktop_tidy.services.program_usage import ProgramUsageStore


class ProgramUsageStoreTests(unittest.TestCase):
    def test_ranked_snapshot_supports_seven_and_thirty_day_windows(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            executable = root / "editor.exe"
            executable.write_bytes(b"exe")
            store = ProgramUsageStore(root / "program-usage.json")
            now = datetime(2026, 7, 30, 12, 0, tzinfo=timezone.utc)

            store.record_launch(executable, "Editor", now - timedelta(days=20))
            store.record_launch(executable, "Editor", now)

            self.assertEqual(store.ranked_snapshot(days=7, now=now)[0]["launch_count"], 1)
            self.assertEqual(store.ranked_snapshot(days=30, now=now)[0]["launch_count"], 2)

    def test_ranked_snapshot_merges_alias_paths_and_uses_latest_executable(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_path = root / "v1" / "editor.exe"
            new_path = root / "v2" / "editor.exe"
            old_path.parent.mkdir()
            new_path.parent.mkdir()
            old_path.write_bytes(b"exe")
            new_path.write_bytes(b"exe")
            store = ProgramUsageStore(root / "program-usage.json")
            now = datetime(2026, 7, 30, 12, 0, tzinfo=timezone.utc)

            store.record_launch(old_path, "Example Editor", now - timedelta(days=1))
            store.record_launch(new_path, "Example Editor", now)

            snapshot = store.ranked_snapshot(days=7, now=now)

            self.assertEqual(len(snapshot), 1)
            self.assertEqual(snapshot[0]["launch_count"], 2)
            self.assertEqual(snapshot[0]["path"], str(new_path.resolve()))
            self.assertEqual(snapshot[0]["merged_executables"], 2)

    def test_ranked_snapshot_filters_noise_and_respects_pin_and_exclusion(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            editor = root / "editor.exe"
            browser = root / "browser.exe"
            updater = root / "ProductUpdateAssistant.exe"
            for path in (editor, browser, updater):
                path.write_bytes(b"exe")
            store = ProgramUsageStore(root / "program-usage.json")
            now = datetime(2026, 7, 30, 12, 0, tzinfo=timezone.utc)
            for _index in range(3):
                store.record_launch(editor, "Editor", now)
            for _index in range(5):
                store.record_launch(browser, "Browser", now)
            for _index in range(9):
                store.record_launch(updater, "Product Update Assistant", now)

            snapshot = store.ranked_snapshot(
                days=7,
                now=now,
                pinned_paths=[str(editor)],
                excluded_paths=[str(browser)],
            )

            self.assertEqual([entry["name"] for entry in snapshot], ["Editor"])
            self.assertTrue(snapshot[0]["pinned"])

    def test_ranked_snapshot_counts_only_last_seven_days_and_breaks_ties_by_recency(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            alpha = root / "alpha.exe"
            beta = root / "beta.exe"
            old = root / "old.exe"
            for path in (alpha, beta, old):
                path.write_bytes(b"exe")
            store = ProgramUsageStore(root / "program-usage.json")
            now = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)

            store.record_launch(alpha, "Alpha", now - timedelta(days=6))
            store.record_launch(alpha, "Alpha", now - timedelta(hours=3))
            store.record_launch(alpha, "Alpha", now - timedelta(hours=2))
            store.record_launch(beta, "Beta", now - timedelta(days=1))
            store.record_launch(beta, "Beta", now - timedelta(hours=2))
            store.record_launch(beta, "Beta", now - timedelta(hours=1))
            store.record_launch(old, "Old", now - timedelta(days=7))

            self.assertEqual(
                store.ranked_snapshot(days=7, limit=8, now=now),
                [
                    {
                        "name": "Beta",
                        "path": str(beta.resolve()),
                        "kind": "file",
                        "source": "windows-usage",
                        "launch_count": 3,
                        "last_launched_at": (now - timedelta(hours=1)).isoformat(),
                    },
                    {
                        "name": "Alpha",
                        "path": str(alpha.resolve()),
                        "kind": "file",
                        "source": "windows-usage",
                        "launch_count": 3,
                        "last_launched_at": (now - timedelta(hours=2)).isoformat(),
                    },
                ],
            )

    def test_record_launch_rejects_non_executables_and_prunes_old_daily_counts(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            executable = root / "editor.exe"
            document = root / "notes.pdf"
            executable.write_bytes(b"exe")
            document.write_bytes(b"pdf")
            store_path = root / "program-usage.json"
            store = ProgramUsageStore(store_path, retention_days=14)
            now = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)

            self.assertTrue(
                store.record_launch(executable, "Editor", now - timedelta(days=20))
            )
            self.assertFalse(store.record_launch(document, "Notes", now))
            self.assertTrue(store.record_launch(executable, "Editor", now))

            payload = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["version"], 1)
            self.assertEqual(payload["programs"][0]["daily_counts"], {"2026-07-15": 1})

    def test_out_of_order_launch_does_not_move_last_launch_backwards(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            executable = root / "editor.exe"
            executable.write_bytes(b"exe")
            store = ProgramUsageStore(root / "program-usage.json")
            now = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)

            store.record_launch(executable, "Editor", now)
            store.record_launch(executable, "Editor", now - timedelta(days=1))

            snapshot = store.ranked_snapshot(now=now)
            self.assertEqual(snapshot[0]["launch_count"], 2)
            self.assertEqual(snapshot[0]["last_launched_at"], now.isoformat())

    def test_historical_reference_time_is_not_pruned_during_file_load(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            executable = root / "editor.exe"
            executable.write_bytes(b"exe")
            store = ProgramUsageStore(root / "program-usage.json")
            historical_now = datetime(2020, 1, 8, 12, 0, tzinfo=timezone.utc)

            store.record_launch(executable, "Editor", historical_now)

            self.assertEqual(
                store.ranked_snapshot(now=historical_now)[0]["launch_count"],
                1,
            )

    def test_corrupt_store_recovers_without_leaking_paths_to_logs_and_clear_removes_data(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            store_path = root / "program-usage.json"
            executable = root / "private-app.exe"
            executable.write_bytes(b"exe")
            store_path.write_text("{broken", encoding="utf-8")
            store = ProgramUsageStore(store_path)
            now = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)

            with self.assertLogs("desktop_cleaner", level="WARNING") as captured:
                self.assertEqual(store.ranked_snapshot(now=now), [])

            output = "\n".join(captured.output)
            self.assertNotIn(str(executable), output)
            self.assertTrue(store.record_launch(executable, "Private App", now))
            self.assertEqual(len(store.ranked_snapshot(now=now)), 1)

            store.clear()

            self.assertFalse(store_path.exists())
            self.assertEqual(store.ranked_snapshot(now=now), [])


if __name__ == "__main__":
    unittest.main()
