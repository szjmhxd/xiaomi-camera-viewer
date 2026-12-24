"""录像维护测试：定时压缩、清理回收、目录迁移 / 回滚与调度开关。

运行：python -m unittest discover -s tests -v
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import server  # noqa: E402


class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.base = Path(self._td.name)
        self.root = self.base / "root"
        self.dest = self.base / "dest"
        self.cache = self.base / "cache"
        for p in (self.root / "客厅", self.root / "卧室", self.dest, self.cache):
            p.mkdir(parents=True, exist_ok=True)
        self.old1 = self.root / "客厅" / "2M0S_1700000000.mp4"
        self.old2 = self.root / "卧室" / "3M0S_1700000100.mp4"
        now = int(time.time())
        self.recent = self.root / "客厅" / f"2M0S_{now - 3600}.mp4"
        self.old1.write_bytes(b"a" * 4096)
        self.old2.write_bytes(b"b" * 5000)
        self.recent.write_bytes(b"c" * 2048)
        self._env = mock.patch.dict(
            os.environ,
            {"CAM_ALLOWED_ROOTS": f"{self.root}{os.pathsep}{self.dest}"},
            clear=False,
        )
        self._env.start()
        self.app = server.App(self.cache, 720, 15, 26, 0, root=self.root)
        self.mt = self.app.maintenance

    def tearDown(self):
        self.mt.stop_scheduler()
        self._env.stop()
        self._td.cleanup()

    def wait_idle(self, timeout=20):
        end = time.time() + timeout
        while self.mt.running is not None and time.time() < end:
            time.sleep(0.03)
        self.assertIsNone(self.mt.running, "维护任务超时未结束")

    def test_defaults_off_and_config_validation(self):
        st = self.mt.api_state()
        for task in ("compress", "cleanup", "migrate"):
            self.assertFalse(st["config"][task]["enabled"])
        self.mt.update_config({
            "compress": {"time": "02:30", "height": 720, "crf": 26, "min_age_days": 5},
            "cleanup": {"keep_days": 14, "trash_days": 3},
        })
        saved = server.Maintenance(self.app)
        self.assertEqual(saved.config["compress"]["time"], "02:30")
        self.assertEqual(saved.config["compress"]["height"], 720)
        self.assertEqual(saved.config["cleanup"]["keep_days"], 14)
        self.assertFalse(saved.config["cleanup"]["enabled"])
        with self.assertRaises(ValueError):
            self.mt.update_config({"cleanup": {"time": "25:99"}})
        with self.assertRaises(ValueError):
            self.mt.update_config({"cleanup": {"keep_days": 0}})
        with self.assertRaises(ValueError):
            self.mt.update_config({"migrate": {"dest": str(self.root / "inside")}})

    def test_cleanup_preview_run_restore_and_recycle_skipped(self):
        self.mt.update_config({"cleanup": {"keep_days": 30, "trash_days": 7}})
        plan = self.mt.preview("cleanup")
        self.assertEqual(plan["summary"]["files"], 2)
        self.assertEqual(plan["summary"]["bytes"], 9096)
        with self.assertRaises(ValueError):
            self.mt.start_run("cleanup", "not-a-plan")
        self.mt.start_run("cleanup", plan["id"])
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertFalse(self.old1.exists())
        self.assertFalse(self.old2.exists())
        self.assertTrue(self.recent.exists())
        self.assertEqual(self.app.index.stats()["files"], 1)
        st = self.mt.api_state()
        self.assertEqual(len(st["trash"]["batches"]), 1)
        batch = st["trash"]["batches"][0]["id"]
        self.assertTrue((self.root / server.RECYCLE_DIR / batch / "manifest.json").is_file())
        # 回收目录里的文件不会被扫描进时间轴
        self.assertEqual(self.mt.preview("cleanup")["summary"]["files"], 0)

        job = self.mt.restore_batch(batch)
        self.assertEqual(job["task"], "restore")
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertTrue(self.old1.exists())
        self.assertTrue(self.old2.exists())
        self.assertEqual(self.app.index.stats()["files"], 3)
        self.assertEqual(self.mt.api_state()["trash"]["batches"], [])

    def test_expired_recycle_is_purged_after_retention(self):
        self.mt.update_config({"cleanup": {"keep_days": 30, "trash_days": 1}})
        plan = self.mt.preview("cleanup")
        self.mt.start_run("cleanup", plan["id"])
        self.wait_idle()
        batch_dir = next((self.root / server.RECYCLE_DIR).iterdir())
        manifest = server.json.loads((batch_dir / "manifest.json").read_text("utf-8"))
        manifest["created"] = int(time.time()) - 2 * 86400
        (batch_dir / "manifest.json").write_text(server.json.dumps(manifest), "utf-8")
        purged = self.mt.purge_expired_trash()
        self.assertEqual(purged["files"], 2)
        self.assertFalse(batch_dir.exists())
        self.assertEqual(self.mt.api_state()["trash"]["files"], 0)

    def test_migration_moves_switches_root_and_rolls_back(self):
        self.mt.update_config({"migrate": {"dest": str(self.dest)}})
        plan = self.mt.preview("migrate")
        self.assertEqual(plan["summary"]["files"], 3)
        self.assertEqual(plan["summary"]["conflicts"], 0)
        self.mt.start_run("migrate", plan["id"])
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertEqual(Path(self.app.root), self.dest)
        self.assertEqual(self.app.index.stats()["files"], 3)
        self.assertEqual(list(self.root.rglob("*.mp4")), [])
        old1_dst = self.dest / "客厅" / "2023-11-15" / self.old1.name
        self.assertTrue(old1_dst.is_file())
        self.assertEqual(old1_dst.read_bytes(), b"a" * 4096)
        st = self.mt.api_state()
        rec = st["migrations"][0]
        self.assertTrue(rec["can_rollback"])
        self.mt.rollback_migration(rec["id"])
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertEqual(Path(self.app.root), self.root)
        self.assertTrue(self.old1.exists())
        self.assertTrue(self.old2.exists())
        self.assertTrue(self.recent.exists())
        self.assertEqual(list(self.dest.rglob("*.mp4")), [])
        self.assertEqual(self.mt.api_state()["migrations"][0]["status"], "rolled_back")

    def test_migration_conflict_blocks_execution(self):
        self.mt.update_config({"migrate": {"dest": str(self.dest)}})
        conflict = self.dest / "客厅" / "2023-11-15" / self.old1.name
        conflict.parent.mkdir(parents=True)
        conflict.write_bytes(b"existing")
        plan = self.mt.preview("migrate")
        self.assertEqual(plan["summary"]["conflicts"], 1)
        with self.assertRaises(RuntimeError):
            self.mt.start_run("migrate", plan["id"])
        self.assertEqual(self.app.index.stats()["files"], 3)
        self.assertTrue(self.old1.exists())

    def test_migration_rejects_nested_destination(self):
        with self.assertRaises(ValueError):
            self.mt.update_config({"migrate": {"dest": str(self.root / "客厅")}})
        # 即使绕过配置写入，预览也必须拒绝嵌套目录
        self.mt.config["migrate"]["dest"] = str(self.root / "客厅")
        with self.assertRaises(ValueError):
            self.mt.preview("migrate")

    def test_scheduler_runs_once_per_day_after_time(self):
        self.mt.update_config({"cleanup": {"enabled": True, "time": "03:00"}})
        due = datetime(2026, 12, 24, 3, 5).timestamp()
        early = datetime(2026, 12, 24, 2, 55).timestamp()
        self.assertIsNone(self.mt.tick(early))
        self.assertEqual(self.mt.tick(due), "cleanup")
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertFalse(self.mt.history[0]["manual"])
        # 同一天再次 tick 不应重复执行
        self.assertIsNone(self.mt.tick(due + 60))
        self.assertTrue(self.recent.exists())

    def test_stopped_toggle_does_not_run_when_disabled(self):
        due = datetime(2026, 12, 24, 5, 0).timestamp()
        self.mt.update_config({"cleanup": {"enabled": False, "time": "03:00"}})
        self.assertIsNone(self.mt.tick(due))
        self.assertEqual(self.mt.history, [])

    def test_migration_failure_auto_rolls_back(self):
        self.mt.update_config({"migrate": {"dest": str(self.dest)}})
        plan = self.mt.preview("migrate")
        orig = server._copy_verified
        calls = {"n": 0}

        def flaky(src, dst, cancel_event=None, on_bytes=None):
            if cancel_event is not None:
                calls["n"] += 1
                if calls["n"] == 2:
                    raise RuntimeError("模拟复制失败")
            return orig(src, dst, cancel_event, on_bytes)

        with mock.patch.object(server, "_copy_verified", side_effect=flaky):
            self.mt.start_run("migrate", plan["id"])
            self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "failed")
        self.assertIn("模拟复制失败", self.mt.history[0]["error"])
        self.assertEqual(Path(self.app.root), self.root)
        self.assertEqual(self.old1.read_bytes(), b"a" * 4096)
        self.assertEqual(self.old2.read_bytes(), b"b" * 5000)
        self.assertTrue(self.recent.exists())
        self.assertEqual(list(self.dest.rglob("*.mp4")), [])
        self.assertEqual(self.mt.api_state()["migrations"][0]["status"], "rolled_back")
        self.assertEqual(self.app.index.stats()["files"], 3)

    def test_migration_cancel_auto_rolls_back(self):
        self.mt.update_config({"migrate": {"dest": str(self.dest)}})
        plan = self.mt.preview("migrate")
        orig = server._copy_verified

        def cancel_after_first(src, dst, cancel_event=None, on_bytes=None):
            r = orig(src, dst, cancel_event, on_bytes)
            if cancel_event is not None:
                self.mt.cancel()
            return r

        with mock.patch.object(server, "_copy_verified", side_effect=cancel_after_first):
            self.mt.start_run("migrate", plan["id"])
            self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "cancelled")
        self.assertEqual(Path(self.app.root), self.root)
        self.assertEqual(self.old1.read_bytes(), b"a" * 4096)
        self.assertEqual(self.old2.read_bytes(), b"b" * 5000)
        self.assertTrue(self.recent.exists())
        self.assertEqual(list(self.dest.rglob("*.mp4")), [])
        self.assertEqual(self.mt.api_state()["migrations"][0]["status"], "rolled_back")
        self.assertEqual(self.app.index.stats()["files"], 3)

    @unittest.skipUnless(server.FFMPEG, "需要 ffmpeg 才能测试压缩")
    def test_compress_preview_run_and_skip_second_time(self):
        video = self.root / "客厅" / "2M0S_1700000000.mp4"
        self.old1.unlink(missing_ok=True)
        subprocess.run([
            server.FFMPEG, "-hide_banner", "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=25:duration=2",
            "-c:v", "libx264", "-preset", "ultrafast", "-b:v", "6M",
            "-pix_fmt", "yuv420p", str(video),
        ], check=True)
        old_size = video.stat().st_size
        old_mtime = video.stat().st_mtime_ns
        self.mt.update_config({"compress": {
            "min_age_days": 1, "min_mb": 1, "height": 360, "crf": 30, "fps": 15,
        }})
        plan = self.mt.preview("compress")
        names = [i["name"] for i in plan["items"]]
        self.assertEqual(names, [video.name])
        self.mt.start_run("compress", plan["id"])
        self.wait_idle()
        hist = self.mt.history[0]
        self.assertEqual(hist["status"], "done")
        self.assertEqual(hist["summary"]["compressed"], 1)
        self.assertTrue(server.mp4_cache_valid(video))
        self.assertLess(video.stat().st_size, old_size)
        self.assertEqual(video.name, "2M0S_1700000000.mp4")
        self.assertEqual(video.stat().st_mtime_ns, old_mtime)
        # 已压缩记录生效：再次预览不会重复处理
        self.assertEqual(self.mt.preview("compress")["summary"]["files"], 0)
        self.assertEqual(self.app.index.stats()["files"], 3)


if __name__ == "__main__":
    unittest.main()