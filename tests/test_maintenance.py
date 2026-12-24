"""录像维护测试：定时压缩、清理回收、目录迁移 / 回滚与调度开关。

运行：python -m unittest discover -s tests -v
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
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
        # 模拟真实录像的写入时间：旧录像 mtime 随录像时间，最近一小时的录像也已有 1 小时未改动
        os.utime(self.old1, (1700000000, 1700000000))
        os.utime(self.old2, (1700000100, 1700000100))
        os.utime(self.recent, (now - 3600, now - 3600))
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
        # 原目录保持为活动目录，目标目录作为归档目录关联进来
        self.assertEqual(Path(self.app.root), self.root)
        linked = [x["path"] for x in self.app.status()["linked_roots"]]
        self.assertEqual(linked, [str(self.dest)])
        self.assertEqual(self.app.index.stats()["files"], 3)
        self.assertEqual(list(self.root.rglob("*.mp4")), [])
        old1_dst = self.dest / "客厅" / "2023-11-15" / self.old1.name
        self.assertTrue(old1_dst.is_file())
        self.assertEqual(old1_dst.read_bytes(), b"a" * 4096)
        # 摄像头继续往原目录写的新文件，能和归档目录里的旧文件合并到同一摄像头时间轴
        (self.root / "客厅").mkdir(parents=True, exist_ok=True)
        live_new = self.root / "客厅" / f"2M0S_{int(time.time()) - 600}.mp4"
        live_new.write_bytes(b"n" * 2048)
        os.utime(live_new, (time.time() - 600, time.time() - 600))
        self.app.set_root(self.root, wait=True)
        cams = self.app.index.stats()["cameras"]
        self.assertIn("客厅", cams)
        day_segments = self.app.index.day_segments("2023-11-15")
        self.assertEqual(len([s for s in day_segments if s.cam == "客厅"]), 1)
        st = self.mt.api_state()
        rec = st["migrations"][0]
        self.assertTrue(rec["can_rollback"])
        self.mt.rollback_migration(rec["id"])
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertEqual(Path(self.app.root), self.root)
        self.assertEqual(self.app.status()["linked_roots"], [])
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
        # 用明天验证定时：今天开启时若已过设定时间，不应被当天补跑立刻执行
        day = datetime.now().date() + timedelta(days=1)
        due = datetime(day.year, day.month, day.day, 3, 5).timestamp()
        early = datetime(day.year, day.month, day.day, 2, 55).timestamp()
        self.assertIsNone(self.mt.tick(early))
        self.assertEqual(self.mt.tick(due), "cleanup")
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertFalse(self.mt.history[0]["manual"])
        # 同一天再次 tick 不应重复执行
        self.assertIsNone(self.mt.tick(due + 60))
        self.assertTrue(self.recent.exists())

    def test_enabling_after_scheduled_time_skips_today(self):
        now = datetime.now()
        early = (now - timedelta(minutes=1)).strftime("%H:%M")
        if early == "00:00":  # 刚过零点时避免跨日歧义
            self.skipTest("零点附近跳过")
        self.mt.update_config({"cleanup": {"enabled": True, "time": early}})
        self.assertEqual(self.mt.last_scheduled.get("cleanup"), now.strftime("%Y-%m-%d"))
        self.assertIsNone(self.mt.tick(now.timestamp() + 30))
        self.assertIsNone(self.mt.running)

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

    def test_cleanup_delete_mode_removes_without_trash(self):
        self.mt.update_config({"cleanup": {"keep_days": 30, "mode": "delete"}})
        plan = self.mt.preview("cleanup")
        self.assertEqual(plan["summary"]["mode"], "delete")
        self.assertEqual(plan["summary"]["files"], 2)
        self.mt.start_run("cleanup", plan["id"])
        self.wait_idle()
        hist = self.mt.history[0]
        self.assertEqual(hist["status"], "done")
        self.assertEqual(hist["summary"]["deleted"], 2)
        self.assertEqual(hist["summary"]["moved"], 0)
        self.assertEqual(hist["summary"]["freed"], 9096)
        self.assertFalse(self.old1.exists())
        self.assertFalse(self.old2.exists())
        self.assertTrue(self.recent.exists())
        self.assertEqual(self.mt.api_state()["trash"]["batches"], [])
        self.assertEqual(self.app.index.stats()["files"], 1)

    def test_cleanup_capacity_limit_removes_oldest_until_under_limit(self):
        big = self.root / "客厅" / "2M0S_1600000000.mp4"
        with open(big, "wb") as f:
            f.truncate(12 * 1024 * 1024)      # 稀疏文件，仅占逻辑大小
        os.utime(big, (1600000000, 1600000000))
        self.app.set_root(self.root, wait=True)
        # 保留天数设得很大（年龄规则不选中任何文件），仅靠容量上限触发
        self.mt.update_config({"cleanup": {"keep_days": 3650, "max_gb": 0.01, "mode": "delete"}})
        plan = self.mt.preview("cleanup")
        s = plan["summary"]
        self.assertEqual(s["files"], 1)
        self.assertEqual(s["age_files"], 0)
        self.assertEqual(s["size_files"], 1)
        self.assertEqual(s["bytes"], 12 * 1024 * 1024)
        self.assertLessEqual(s["remaining_bytes"], s["max_gb"] * 1024 ** 3)
        self.assertEqual([i["name"] for i in plan["items"]], [big.name])
        self.mt.start_run("cleanup", plan["id"])
        self.wait_idle()
        self.assertFalse(big.exists())
        self.assertTrue(self.old1.exists())
        self.assertTrue(self.recent.exists())

    def test_linked_root_merges_camera_timeline_and_overrides_camera(self):
        archive = self.dest / "客厅" / "2023-11-15"
        archive.mkdir(parents=True)
        old = archive / "2M0S_1700000200.mp4"
        old.write_bytes(b"x" * 2048)
        os.utime(old, (1700000200, 1700000200))
        before = len(self.app.index.day_segments("2023-11-15"))
        root_cam_count = len([s for s in self.app.index.day_segments("2023-11-15") if s.cam == "客厅"])
        self.app.link_root(self.dest, wait=True)
        segs = [s for s in self.app.index.day_segments("2023-11-15") if s.cam == "客厅"]
        # 主目录已有的“客厅”片段 + 关联目录里的“客厅”片段合并到同一条摄像头时间轴
        self.assertEqual(len(segs), root_cam_count + 1)
        self.assertEqual(len(self.app.index.day_segments("2023-11-15")), before + 1)
        self.assertIn(str(self.dest), [x["path"] for x in self.app.status()["linked_roots"]])
        self.app.link_root(self.dest, camera="书房", wait=True)
        segs = self.app.index.day_segments("2023-11-15")
        self.assertTrue(any(s.cam == "书房" and s.path == str(old) for s in segs))
        self.assertEqual(len([s for s in segs if s.cam == "客厅"]), root_cam_count)
        self.app.unlink_root(self.dest, wait=True)
        self.assertEqual(self.app.status()["linked_roots"], [])
        self.assertEqual(len(self.app.index.day_segments("2023-11-15")), before)

    def test_link_root_rejects_nested_or_unwritable_folder(self):
        with self.assertRaises(ValueError):
            self.app.link_root(self.root / "客厅", wait=True)
        other = self.base / "readonly"
        other.mkdir()
        old_env = os.environ.get("CAM_ALLOWED_ROOTS", "")
        os.environ["CAM_ALLOWED_ROOTS"] = old_env + os.pathsep + str(other)
        try:
            with mock.patch.object(server, "dir_writable", return_value=False):
                with self.assertRaises(PermissionError):
                    self.app.link_root(other, wait=True)
            with mock.patch.object(server, "dir_writable", return_value=False):
                with self.assertRaises(ValueError):
                    self.mt.update_config({"migrate": {"dest": str(other)}})
        finally:
            os.environ["CAM_ALLOWED_ROOTS"] = old_env

    def test_migration_can_repeat_into_already_linked_archive(self):
        self.mt.update_config({"migrate": {"dest": str(self.dest)}})
        plan = self.mt.preview("migrate")
        self.mt.start_run("migrate", plan["id"])
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        # 摄像头继续往活动目录写入新录像（迁移后空的摄像头目录可能已被清理）
        (self.root / "客厅").mkdir(parents=True, exist_ok=True)
        newer = self.root / "客厅" / "2M0S_1700000300.mp4"
        newer.write_bytes(b"d" * 3072)
        os.utime(newer, (1700000300, 1700000300))
        self.app.set_root(self.root, wait=True)
        # 第二次迁移应继续归档到同一个已关联的目标目录，而不是被“已关联”拦截
        plan2 = self.mt.preview("migrate")
        self.assertEqual(plan2["summary"]["files"], 1)
        self.assertEqual(plan2["summary"]["conflicts"], 0)
        self.mt.start_run("migrate", plan2["id"])
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertEqual(len(self.app.status()["linked_roots"]), 1)
        self.assertTrue((self.dest / "客厅" / "2023-11-15" / newer.name).is_file())
        self.assertEqual(self.app.index.stats()["files"], 4)
        # 回滚第二次迁移只把新文件搬回活动目录，不应解除已有的归档关联
        run2 = self.mt.api_state()["migrations"][0]["id"]
        self.mt.rollback_migration(run2)
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertTrue(newer.is_file())
        self.assertEqual(len(self.app.status()["linked_roots"]), 1)
        self.assertEqual(self.app.index.stats()["files"], 4)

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
        past = 1700000000
        os.utime(video, (past, past))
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