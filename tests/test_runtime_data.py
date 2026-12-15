import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.runtime_data import (
    ANALYTICS_FILENAME,
    IMAGES_DIRNAME,
    STATE_FILENAME,
    analytics_path,
    ensure_runtime_data,
    images_dir,
    load_analytics,
    migrate_legacy_runtime_files,
    resolve_data_dir,
    save_analytics,
    state_path,
)


class ResolveDataDirTests(unittest.TestCase):
    def test_defaults_to_project_root(self):
        root = Path(tempfile.mkdtemp())
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GENPOST_DATA_DIR", None)
            os.environ.pop("RAILWAY_VOLUME_MOUNT_PATH", None)
            path = resolve_data_dir(project_root=root)
        self.assertEqual(path, root.resolve())
        self.assertTrue(path.is_dir())

    def test_genpost_data_dir_wins_over_railway(self):
        root = Path(tempfile.mkdtemp())
        chosen = Path(tempfile.mkdtemp()) / "data"
        railway = Path(tempfile.mkdtemp()) / "volume"
        with mock.patch.dict(
            os.environ,
            {
                "GENPOST_DATA_DIR": str(chosen),
                "RAILWAY_VOLUME_MOUNT_PATH": str(railway),
            },
        ):
            path = resolve_data_dir(project_root=root)
        self.assertEqual(path, chosen.resolve())
        self.assertTrue(path.is_dir())

    def test_honors_railway_volume_mount_path(self):
        root = Path(tempfile.mkdtemp())
        railway = Path(tempfile.mkdtemp()) / "volume"
        with mock.patch.dict(os.environ, {"RAILWAY_VOLUME_MOUNT_PATH": str(railway)}):
            os.environ.pop("GENPOST_DATA_DIR", None)
            path = resolve_data_dir(project_root=root)
        self.assertEqual(path, railway.resolve())

    def test_relative_data_dir_is_under_project_root(self):
        root = Path(tempfile.mkdtemp())
        with mock.patch.dict(os.environ, {"GENPOST_DATA_DIR": "runtime-data"}):
            os.environ.pop("RAILWAY_VOLUME_MOUNT_PATH", None)
            path = resolve_data_dir(project_root=root)
        self.assertEqual(path, (root / "runtime-data").resolve())


class MigrationTests(unittest.TestCase):
    def test_copies_legacy_files_when_data_dir_empty(self):
        root = Path(tempfile.mkdtemp())
        dest = Path(tempfile.mkdtemp()) / "volume"
        dest.mkdir()
        (root / STATE_FILENAME).write_text('{"1": {"stage": "await_context"}}', encoding="utf-8")
        (root / ANALYTICS_FILENAME).write_text(
            json.dumps({"events": [], "subscriptions": {"1": "2099-01-01T00:00:00+00:00"}}),
            encoding="utf-8",
        )
        images = root / IMAGES_DIRNAME
        images.mkdir()
        (images / "pic.png").write_bytes(b"png")

        copied = migrate_legacy_runtime_files(data_dir=dest, project_root=root)
        self.assertTrue(copied)
        self.assertTrue((dest / STATE_FILENAME).is_file())
        self.assertTrue((dest / ANALYTICS_FILENAME).is_file())
        self.assertTrue((dest / IMAGES_DIRNAME / "pic.png").is_file())

    def test_does_not_overwrite_existing_data_dir_files(self):
        root = Path(tempfile.mkdtemp())
        dest = Path(tempfile.mkdtemp()) / "volume"
        dest.mkdir()
        (root / STATE_FILENAME).write_text("legacy", encoding="utf-8")
        (dest / STATE_FILENAME).write_text("keep-me", encoding="utf-8")

        migrate_legacy_runtime_files(data_dir=dest, project_root=root)
        self.assertEqual((dest / STATE_FILENAME).read_text(encoding="utf-8"), "keep-me")

    def test_copies_app_copy_into_repo_root_when_missing(self):
        root = Path(tempfile.mkdtemp())
        app_dir = root / "app"
        app_dir.mkdir()
        (app_dir / STATE_FILENAME).write_text('{"2": {}}', encoding="utf-8")

        copied = migrate_legacy_runtime_files(data_dir=root, project_root=root)
        self.assertTrue(copied)
        self.assertEqual((root / STATE_FILENAME).read_text(encoding="utf-8"), '{"2": {}}')


class AnalyticsStoreTests(unittest.TestCase):
    def test_save_preserves_payment_events(self):
        data_dir = Path(tempfile.mkdtemp())
        path = data_dir / ANALYTICS_FILENAME
        save_analytics(
            {
                "events": [{"action": "usage"}],
                "subscriptions": {"42": "2099-01-01T00:00:00+00:00"},
                "payment_events": ["yookassa:pay_1"],
            },
            path=path,
        )
        loaded = load_analytics(path)
        self.assertEqual(loaded["payment_events"], ["yookassa:pay_1"])
        self.assertEqual(loaded["subscriptions"]["42"], "2099-01-01T00:00:00+00:00")
        self.assertEqual(loaded["events"][0]["action"], "usage")


class SharedPathTests(unittest.TestCase):
    def test_web_and_bot_helpers_point_to_same_files(self):
        data_dir = Path(tempfile.mkdtemp())
        with mock.patch.dict(os.environ, {"GENPOST_DATA_DIR": str(data_dir)}):
            os.environ.pop("RAILWAY_VOLUME_MOUNT_PATH", None)
            ensure_runtime_data()
            self.assertEqual(state_path(), data_dir.resolve() / STATE_FILENAME)
            self.assertEqual(analytics_path(), data_dir.resolve() / ANALYTICS_FILENAME)
            self.assertEqual(images_dir(), data_dir.resolve() / IMAGES_DIRNAME)

    def test_bot_save_does_not_drop_webhook_payment_events(self):
        data_dir = Path(tempfile.mkdtemp())
        with mock.patch.dict(os.environ, {"GENPOST_DATA_DIR": str(data_dir)}):
            os.environ.pop("RAILWAY_VOLUME_MOUNT_PATH", None)
            from app.main import _apply_paid_subscription

            _apply_paid_subscription(
                provider="yookassa",
                event_id="yookassa:test-1",
                chat_id="99",
                amount_rub=990,
                period_days=30,
            )
            # Bot usage event must keep payment_events written by the web app.
            analytics = load_analytics()
            analytics.setdefault("events", []).append({"action": "generate_post", "chat_id": "99"})
            save_analytics(analytics)
            again = load_analytics()
            self.assertIn("yookassa:test-1", again["payment_events"])
            self.assertIn("99", again["subscriptions"])
            self.assertTrue(any(event.get("action") == "generate_post" for event in again["events"]))


class ImageStoragePathTests(unittest.TestCase):
    def test_saves_and_loads_from_data_dir(self):
        data_dir = Path(tempfile.mkdtemp())
        with mock.patch.dict(os.environ, {"GENPOST_DATA_DIR": str(data_dir)}):
            os.environ.pop("RAILWAY_VOLUME_MOUNT_PATH", None)
            from app.image_storage import load_image_bytes, save_image_bytes

            ref = save_image_bytes(b"fake-png-bytes", suffix=".png")
            self.assertTrue(ref.startswith("local://generated_images/"))
            stored = data_dir / "generated_images"
            self.assertTrue(any(stored.glob("*.png")))
            self.assertEqual(load_image_bytes(ref), b"fake-png-bytes")


if __name__ == "__main__":
    unittest.main()
