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


def default_migrated_path(dest, camera, start_ts):
    """默认模板 {camera}/{date_us}/{date_us}_{time}.mp4 的目标路径（本地时间）。"""
    dt = datetime.fromtimestamp(int(start_ts))
    return Path(dest) / camera / dt.strftime("%Y_%m_%d") / (dt.strftime("%Y_%m_%d_%H_%M_%S") + ".mp4")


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
        old1_dst = default_migrated_path(self.dest, "客厅", 1700000000)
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
        self.assertEqual(list(self.dest.rglob("sources.json")), [])
        self.assertEqual(self.mt.api_state()["migrations"][0]["status"], "rolled_back")

    def test_hourly_merge_failure_rolls_back_and_cleans_sources_json(self):
        self.recent.unlink()
        # 客厅：第一组单片段、上午 0 点；第二组同小时两个片段，模拟合并失败。
        live = self.root / "客厅"
        extra1 = live / "2M0S_1700003600.mp4"
        extra2 = live / "2M0S_1700003660.mp4"
        extra1.write_bytes(b"d" * 2048)
        extra2.write_bytes(b"e" * 2048)
        os.utime(extra1, (1700003600, 1700003600))
        os.utime(extra2, (1700003660, 1700003660))
        self.app.set_root(self.root, wait=True)
        self.mt.update_config({"migrate": {
            "dest": str(self.dest), "merge": "hourly",
            "dir_template": "{camera}/{date_us}", "name_template": "{date_us}_{time}",
        }}, camera="客厅")
        with mock.patch.object(server, "FFMPEG", "ffmpeg"):
            plan = self.mt.preview("migrate", camera="客厅")
            self.assertEqual(plan["summary"]["outputs"], 2)
            with mock.patch.object(self.mt, "_run_ffmpeg_merge", return_value=False):
                self.mt.start_run("migrate", plan["id"])
                self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "failed")
        self.assertIn("按小时合并失败", self.mt.history[0]["error"])
        # 单片段分支写入的 sources.json 也必须随回滚删除，目标目录不留空壳清单
        self.assertEqual(list(self.dest.rglob("*.mp4")), [])
        self.assertEqual(list(self.dest.rglob("sources.json")), [])
        self.assertEqual(self.old1.read_bytes(), b"a" * 4096)
        self.assertEqual(extra1.read_bytes(), b"d" * 2048)
        self.assertEqual(extra2.read_bytes(), b"e" * 2048)
        self.assertEqual(self.mt.api_state()["migrations"][0]["status"], "rolled_back")

    def test_hourly_merge_rejects_truncated_concat_and_reencodes(self):
        if not server.FFMPEG:
            self.skipTest("需要 ffmpeg")
        self.recent.unlink()
        live = self.root / "客厅"
        c1 = live / "2M0S_1700003600.mp4"
        c2 = live / "2M0S_1700003660.mp4"
        for c in (c1, c2):
            subprocess.run([
                server.FFMPEG, "-hide_banner", "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=15:duration=1.2",
                "-c:v", "libx264", "-preset", "ultrafast", "-b:v", "2M",
                "-pix_fmt", "yuv420p", str(c),
            ], check=True)
        os.utime(c1, (1700003600, 1700003600))
        os.utime(c2, (1700003660, 1700003660))
        self.old1.unlink()
        self.app.set_root(self.root, wait=True)
        self.mt.update_config({"migrate": {
            "dest": str(self.dest), "merge": "hourly",
            "dir_template": "{camera}/{date_us}", "name_template": "{date_us}_{time}",
        }}, camera="客厅")
        plan = self.mt.preview("migrate", camera="客厅")
        real = self.mt._run_ffmpeg_merge
        calls = []

        def fake_merge(cmd, tmp):
            calls.append(cmd)
            if len(calls) == 1:
                # 模拟 -c copy 只写出了第一个片段（时长不足）却返回成功
                tmp.write_bytes(c1.read_bytes())
                return True
            return real(cmd, tmp)

        with mock.patch.object(self.mt, "_run_ffmpeg_merge", side_effect=fake_merge):
            self.mt.start_run("migrate", plan["id"])
            self.wait_idle()
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.mt.history[0]["status"], "done", self.mt.history[0].get("error"))
        outs = list(self.dest.rglob("*.mp4"))
        self.assertEqual(len(outs), 1)
        self.assertGreater(self.app.encoder.probe_duration(str(outs[0])) or 0, 2.0)
        self.assertFalse(c1.exists())
        self.assertFalse(c2.exists())

    def test_link_root_restores_linked_roots_when_rescan_raises(self):
        before = [dict(e) for e in self.app.linked_roots]
        with mock.patch.object(self.app, "set_root", side_effect=RuntimeError("正在扫描上一个目录，请稍候")):
            with self.assertRaises(RuntimeError):
                self.app.link_root(self.dest, camera="客厅", archive=True)
        self.assertEqual(self.app.linked_roots, before)
        saved = server.load_config(self.cache)
        self.assertEqual(saved.get("linked_roots", []), before)

    def test_migration_conflict_blocks_execution(self):
        self.mt.update_config({"migrate": {"dest": str(self.dest)}})
        conflict = default_migrated_path(self.dest, "客厅", 1700000000)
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
        self.assertEqual(list(self.dest.rglob("sources.json")), [])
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

    def test_link_root_allows_nested_and_migration_rejects_bad_dest(self):
        # 允许把查看目录里的某个摄像头文件夹再单独添加为活动目录；扫描时不能重复计入
        before_files = self.app.index.stats()["files"]
        self.app.link_root(self.root / "客厅", wait=True)
        self.assertEqual(self.app.index.stats()["files"], before_files)
        self.app.unlink_root(self.root / "客厅", wait=True)
        self.assertEqual(self.app.index.stats()["files"], before_files)
        # 只读目录可以作为查看用的活动目录，但不能作为迁移目标
        other = self.base / "readonly"
        other.mkdir()
        old_env = os.environ.get("CAM_ALLOWED_ROOTS", "")
        os.environ["CAM_ALLOWED_ROOTS"] = old_env + os.pathsep + str(other)
        try:
            with mock.patch.object(server, "dir_writable", return_value=False):
                self.app.link_root(other, wait=True)
                self.app.unlink_root(other, wait=True)
            with mock.patch.object(server, "dir_writable", return_value=False):
                with self.assertRaises(ValueError):
                    self.mt.update_config({"migrate": {"dest": str(other)}})
        finally:
            os.environ["CAM_ALLOWED_ROOTS"] = old_env

    def test_migration_allows_sibling_destination_inside_view_root(self):
        # 查看目录 /root 下有摄像头文件夹 客厅、卧室；目标 /root/北辰 与它们同级，不算嵌套
        dest = self.root / "北辰"
        dest.mkdir()
        self.mt.update_config({"migrate": {"dest": str(dest)}}, camera="客厅")
        plan = self.mt.preview("migrate", camera="客厅")
        self.assertEqual(plan["summary"]["files"], 2)
        self.assertEqual(plan["summary"]["conflicts"], 0)
        self.mt.start_run("migrate", plan["id"])
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        # 目标目录作为归档目录关联，并固定归属到当前摄像头（不会多出“北辰”这个摄像头）
        segs = self.app.index.day_segments("2023-11-15")
        liv = [s for s in segs if s.cam == "客厅"]
        self.assertEqual(len(liv), 1)
        self.assertIn("北辰", liv[0].path)
        self.assertFalse(any(s.cam == "北辰" for s in segs))
        # 卧室里的文件不受影响
        self.assertTrue(self.old2.exists())
        self.assertEqual(self.app.index.stats()["files"], 3)
        st = self.mt.api_state()
        rec = st["migrations"][0]
        self.assertTrue(rec["can_rollback"])
        self.mt.rollback_migration(rec["id"])
        self.wait_idle()
        self.assertTrue(self.old1.exists())
        self.assertTrue(self.recent.exists())
        self.assertEqual(self.app.index.stats()["files"], 3)

    def test_migration_can_source_multiple_active_roots(self):
        active2 = self.base / "active2"
        (active2 / "客厅").mkdir(parents=True)
        extra = active2 / "客厅" / "2M0S_1700000200.mp4"
        extra.write_bytes(b"e" * 2048)
        os.utime(extra, (1700000200, 1700000200))
        old_env = os.environ.get("CAM_ALLOWED_ROOTS", "")
        os.environ["CAM_ALLOWED_ROOTS"] = old_env + os.pathsep + str(active2)
        try:
            self.app.link_root(active2, wait=True)
            self.mt.update_config({"migrate": {"dest": str(self.dest)}}, camera="客厅")
            plan = self.mt.preview("migrate", camera="客厅")
            self.assertEqual(plan["summary"]["files"], 3)
            self.mt.start_run("migrate", plan["id"])
            self.wait_idle()
            self.assertEqual(self.mt.history[0]["status"], "done")
            self.assertFalse(extra.exists())
            self.assertEqual(len(self.app.status()["linked_roots"]), 2)
            # 迁移生成的归档目录再次预览不会重复搬走归档文件
            plan2 = self.mt.preview("migrate", camera="客厅")
            self.assertEqual(plan2["summary"]["files"], 0)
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
        self.assertTrue(default_migrated_path(self.dest, "客厅", 1700000300).is_file())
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

    def test_per_camera_config_preview_cleanup_and_scheduler(self):
        # 只给「客厅」开启清理，保留 30 天；两台摄像头的配置、预览、回收站互不影响
        st = self.mt.update_config({"cleanup": {"enabled": True, "time": "03:00", "keep_days": 30}},
                                   camera="客厅")
        self.assertEqual(st["camera"], "客厅")
        self.assertTrue(self.mt.config_for("客厅")["cleanup"]["enabled"])
        self.assertFalse(self.mt.config_for("卧室")["cleanup"]["enabled"])
        p_living = self.mt.preview("cleanup", camera="客厅")
        p_bed = self.mt.preview("cleanup", camera="卧室")
        self.assertEqual(p_living["camera"], "客厅")
        self.assertEqual(p_living["summary"]["files"], 1)
        self.assertEqual(p_living["summary"]["bytes"], 4096)
        self.assertEqual([i["cam"] for i in p_living["items"]], ["客厅"])
        self.assertEqual(p_bed["summary"]["files"], 1)
        self.assertEqual(p_bed["summary"]["bytes"], 5000)

        self.mt.start_run("cleanup", p_living["id"])
        self.wait_idle()
        h = self.mt.history[0]
        self.assertEqual(h["status"], "done")
        self.assertEqual(h["camera"], "客厅")
        self.assertFalse(self.old1.exists())
        self.assertTrue(self.old2.exists())
        st_living = self.mt.api_state(camera="客厅")
        st_bed = self.mt.api_state(camera="卧室")
        self.assertEqual(st_living["trash"]["files"], 1)
        self.assertEqual(st_living["trash"]["camera"], "客厅")
        self.assertEqual(st_bed["trash"]["files"], 0)
        self.assertEqual(st_bed["history"], [])
        batch = st_living["trash"]["batches"][0]
        manifest = server.json.loads((self.root / server.RECYCLE_DIR / batch["id"] / "manifest.json")
                                     .read_text("utf-8"))
        self.assertEqual(manifest.get("camera"), "客厅")
        # 恢复该批次后文件回到原处
        self.mt.restore_batch(batch["id"])
        self.wait_idle()
        self.assertTrue(self.old1.exists())
        self.assertEqual(self.mt.api_state(camera="客厅")["trash"]["files"], 0)

        # 按摄像头配置持久化，重建 Maintenance 后仍各自独立
        saved = server.Maintenance(self.app)
        self.assertTrue(saved.config_for("客厅")["cleanup"]["enabled"])
        self.assertFalse(saved.config_for("卧室")["cleanup"]["enabled"])
        self.assertIn("客厅", saved.camera_configs)

        # 定时调度：只有「客厅」到点，触发后也只清理客厅的旧录像
        self.mt.last_scheduled = {}
        tomorrow = datetime.now().date() + timedelta(days=1)
        due = datetime(tomorrow.year, tomorrow.month, tomorrow.day, 3, 5).timestamp()
        self.assertEqual(self.mt.tick(due), "cleanup")
        self.wait_idle()
        self.assertFalse(self.old1.exists())
        self.assertTrue(self.old2.exists())
        h0 = self.mt.history[0]
        self.assertEqual(h0["camera"], "客厅")
        self.assertFalse(h0["manual"])
        # 同一天再次调度不会重复执行；卧室没有开启，不会被清理
        self.assertIsNone(self.mt.tick(due + 120))
        self.assertTrue(self.old2.exists())

    @unittest.skipUnless(server.FFMPEG, "需要 ffmpeg 才能测试压缩")
    def test_compress_estimate_encoder_choice_and_scoped_run(self):
        video = self.root / "客厅" / "2M0S_1700000000.mp4"
        self.old1.unlink(missing_ok=True)
        subprocess.run([
            server.FFMPEG, "-hide_banner", "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=25:duration=2",
            "-c:v", "libx264", "-preset", "ultrafast", "-b:v", "6M",
            "-pix_fmt", "yuv420p", str(video),
        ], check=True)
        past = 1700000000
        os.utime(video, (past, past))
        self.mt.update_config({"compress": {
            "min_age_days": 1, "min_mb": 1, "height": 360, "crf": 30, "fps": 15,
            "encoder": "cpu",
        }}, camera="客厅")
        plan = self.mt.preview("compress", camera="客厅")
        self.assertEqual(plan["camera"], "客厅")
        self.assertEqual(self.mt.preview("compress", camera="卧室")["summary"]["files"], 0)
        s = plan["summary"]
        self.assertEqual(s["files"], 1)
        self.assertEqual(s["encoder"], "cpu")
        self.assertIn("CPU", s["encoder_label"])
        self.assertGreater(s["probed"], 0)
        self.assertTrue(1 <= s["est_after_bytes"] <= s["bytes"])
        self.assertGreater(s["est_saved_bytes"], 0)
        self.assertGreater(s["est_saved_pct"], 0)
        self.assertLess(s["est_after_pct"], 100)
        it = plan["items"][0]
        for k in ("width", "height", "vcodec", "dur", "probed", "est_after", "est_saved", "est_ratio"):
            self.assertIn(k, it)
        self.assertEqual((it["width"], it["height"]), (1280, 720))
        self.assertEqual(it["vcodec"], "h264")

        # 编码器选择：auto 优先可用硬件；显式选不可用硬件时回退 CPU 并给出说明
        fake_avail = {"vaapi": (True, ""), "qsv": (False, "测试不可用"), "nvenc": (False, "测试不可用")}
        with mock.patch.object(self.app.encoder, "availability", fake_avail):
            self.assertEqual(self.mt._resolve_compress_encoder("auto"), ("vaapi", ""))
            self.assertEqual(self.mt._resolve_compress_encoder("cpu"), ("cpu", ""))
            mode, note = self.mt._resolve_compress_encoder("nvenc")
            self.assertEqual(mode, "cpu")
            self.assertIn("已改用 CPU", note)

        # 手动执行只压缩当前摄像头，历史带 camera 与 encoder
        self.mt.start_run("compress", plan["id"])
        self.wait_idle()
        h = self.mt.history[0]
        self.assertEqual(h["status"], "done")
        self.assertEqual(h["camera"], "客厅")
        self.assertEqual(h["summary"]["compressed"], 1)
        self.assertEqual(h["summary"].get("encoder"), "cpu")
        self.assertEqual(self.mt.preview("compress", camera="客厅")["summary"]["files"], 0)
        # 卧室的录像没有被动过
        self.assertTrue(self.old2.exists())

    def test_copy_verified_aborts_when_source_changes(self):
        src = self.base / "src.mp4"
        tmp = self.base / "tmp.part"
        src.write_bytes(b"x" * 8192)
        fired = {"done": False}

        def alter(_copied):
            if not fired["done"]:
                fired["done"] = True
                src.write_bytes(b"y" * 8192)
                os.utime(src, (1700000005, 1700000005))

        with self.assertRaises(RuntimeError) as cm:
            server._copy_verified(src, tmp, on_bytes=alter)
        self.assertIn("源文件发生变化", str(cm.exception))
        self.assertFalse(tmp.exists())
        self.assertEqual(src.read_bytes()[:1], b"y")
        self.assertEqual(src.stat().st_size, 8192)
        # 源文件稳定时能正常复制并保留 mtime
        os.utime(src, (1700000000, 1700000000))
        server._copy_verified(src, tmp)
        self.assertEqual(tmp.read_bytes(), b"y" * 8192)
        self.assertEqual(tmp.stat().st_mtime_ns, src.stat().st_mtime_ns)
        self.assertEqual(len(server._sha256_file(src)), 64)

    @unittest.skipUnless(server.FFMPEG, "需要 ffmpeg 才能测试按小时合并迁移")
    def test_migrate_custom_templates_and_hourly_merge(self):
        self.recent.unlink(missing_ok=True)
        live = self.root / "客厅"
        live.mkdir(parents=True, exist_ok=True)
        clip1 = live / "2M0S_1700000000.mp4"
        clip2 = live / "2M0S_1700000060.mp4"
        for c in (clip1, clip2):
            subprocess.run([
                server.FFMPEG, "-hide_banner", "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=15:duration=1.5",
                "-c:v", "libx264", "-preset", "ultrafast", "-b:v", "2M",
                "-pix_fmt", "yuv420p", str(c),
            ], check=True)
        os.utime(clip1, (1700000000, 1700000000))
        os.utime(clip2, (1700000060, 1700000060))
        self.app.set_root(self.root, wait=True)

        # 先验证自定义目录/文件名模板（不合并）
        self.mt.update_config({"migrate": {
            "dest": str(self.dest), "merge": "none",
            "dir_template": "归档/{camera}/{date_us}",
            "name_template": "{orig}_{hour}{minute}",
        }}, camera="客厅")
        p1 = self.mt.preview("migrate", camera="客厅")
        self.assertEqual(p1["camera"], "客厅")
        self.assertEqual(p1["summary"]["files"], 2)
        self.assertEqual(p1["summary"]["outputs"], 2)
        self.assertEqual(p1["summary"]["merge"], "none")
        rels = sorted(i["dest_rel"] for i in p1["items"])
        self.assertEqual(rels, [
            f"归档/客厅/{datetime.fromtimestamp(1700000000).strftime('%Y_%m_%d')}/2M0S_1700000000_{datetime.fromtimestamp(1700000000).strftime('%H%M')}.mp4",
            f"归档/客厅/{datetime.fromtimestamp(1700000060).strftime('%Y_%m_%d')}/2M0S_1700000060_{datetime.fromtimestamp(1700000060).strftime('%H%M')}.mp4",
        ])
        # 旧版默认模板的归档文件也能继续按小时合并（按摄像头过滤，卧室只处理自己的录像）
        self.mt.update_config({"migrate": {"dest": str(self.dest)}}, camera="卧室")
        p_bed = self.mt.preview("migrate", camera="卧室")
        self.assertEqual(p_bed["summary"]["files"], 1)
        self.assertEqual([i["cam"] for i in p_bed["items"]], ["卧室"])

        # 按小时合并：两个 1.5s 片段合并为一个文件，文件名按小时起点
        self.mt.update_config({"migrate": {
            "dest": str(self.dest), "merge": "hourly",
            "dir_template": "{camera}/{date_us}",
            "name_template": "{camera}_{date_us}_{time}",
        }}, camera="客厅")
        plan = self.mt.preview("migrate", camera="客厅")
        s = plan["summary"]
        self.assertEqual(s["files"], 2)
        self.assertEqual(s["outputs"], 1)
        self.assertEqual(s["conflicts"], 0)
        self.assertEqual(s["merge"], "hourly")
        dt = datetime.fromtimestamp(1700000000)
        out = (self.dest / "客厅" / dt.strftime("%Y_%m_%d")
               / f"客厅_{dt.strftime('%Y_%m_%d')}_{dt.strftime('%H')}_00_00.mp4")
        exp_rel = out.relative_to(self.dest).as_posix()
        self.assertEqual({i["dest_rel"] for i in plan["items"]}, {exp_rel})

        self.mt.start_run("migrate", plan["id"])
        self.wait_idle()
        h = self.mt.history[0]
        self.assertEqual(h["status"], "done", h.get("error"))
        self.assertEqual(h["camera"], "客厅")
        self.assertEqual(h["summary"]["outputs"], 1)
        self.assertEqual(h["summary"]["merge"], "hourly")
        self.assertTrue(out.is_file())
        self.assertTrue(server.mp4_cache_valid(out))
        self.assertFalse(clip1.exists())
        self.assertFalse(clip2.exists())
        self.assertTrue(self.old2.exists())  # 卧室的录像不受客厅迁移影响
        meta = server.json.loads((out.parent / "sources.json").read_text("utf-8"))
        self.assertEqual(len(meta), 1)
        self.assertEqual(meta[0]["name"], out.name)
        self.assertEqual(meta[0]["start"], 1700000000)
        self.assertGreater(meta[0]["dur"], 2.0)
        # 自定义文件名 + sources.json 让归档文件仍能在客厅时间轴上回放
        segs = self.app.index.day_segments(dt.strftime("%Y-%m-%d"), camera="客厅")
        self.assertEqual(len(segs), 1)
        self.assertTrue(segs[0].path.endswith(out.name))
        self.assertGreater(segs[0].dur, 2.0)
        rec = self.mt.api_state(camera="客厅")["migrations"][0]
        self.assertEqual(rec["camera"], "客厅")
        self.assertTrue(rec["can_rollback"])
        # 回滚把合并后的整段文件恢复到原目录
        self.mt.rollback_migration(rec["id"])
        self.wait_idle()
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertTrue((live / out.name).is_file())
        self.assertFalse(out.exists())
        self.assertFalse((out.parent / "sources.json").exists())

    @unittest.skipUnless(server.FFMPEG, "需要 ffmpeg 才能测试合并冲突防护")
    def test_migrate_merge_aborts_if_source_changes_during_merge(self):
        self.recent.unlink(missing_ok=True)
        live = self.root / "客厅"
        live.mkdir(parents=True, exist_ok=True)
        clip1 = live / "2M0S_1700000000.mp4"
        clip2 = live / "2M0S_1700000060.mp4"
        for c in (clip1, clip2):
            subprocess.run([
                server.FFMPEG, "-hide_banner", "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=15:duration=1",
                "-c:v", "libx264", "-preset", "ultrafast", "-b:v", "2M",
                "-pix_fmt", "yuv420p", str(c),
            ], check=True)
        os.utime(clip1, (1700000000, 1700000000))
        os.utime(clip2, (1700000060, 1700000060))
        self.app.set_root(self.root, wait=True)
        self.mt.update_config({"migrate": {
            "dest": str(self.dest), "merge": "hourly",
            "dir_template": "{camera}/{date_us}", "name_template": "{date_us}_{time}",
        }}, camera="客厅")
        plan = self.mt.preview("migrate", camera="客厅")
        self.assertEqual(plan["summary"]["outputs"], 1)
        real = self.mt._run_ffmpeg_merge

        def merge_then_touch(cmd, tmp):
            ok = real(cmd, tmp)
            if ok:
                os.utime(clip2, (1700000065, 1700000065))  # 模拟合并期间源文件被追加/改写
            return ok

        with mock.patch.object(self.mt, "_run_ffmpeg_merge", side_effect=merge_then_touch):
            self.mt.start_run("migrate", plan["id"])
            self.wait_idle()
        h = self.mt.history[0]
        self.assertEqual(h["status"], "failed")
        self.assertIn("合并期间源文件发生变化", h.get("error") or "")
        self.assertTrue(clip1.exists())
        self.assertTrue(clip2.exists())
        self.assertEqual(list(self.dest.rglob("*.mp4")), [])
        self.assertEqual(list(self.dest.rglob("*.part")), [])
        mrec = self.mt.api_state(camera="客厅")["migrations"][0]
        self.assertEqual(mrec["status"], "rolled_back")
        self.assertIn("合并期间源文件发生变化", mrec.get("error") or "")


class CameraFoldersAndRulesTest(unittest.TestCase):
    """目录与摄像头设置、回收站容量规则、新建子文件夹与网关提示。"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.base = Path(self._td.name)
        self.root = self.base / "root"
        self.dest = self.base / "dest"
        self.cache = self.base / "cache"
        for name in ("xiaomi", "摄像01", "关联测试"):
            (self.root / name).mkdir(parents=True, exist_ok=True)
        self.dest.mkdir(parents=True, exist_ok=True)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.now = int(time.time())
        self._write_clip(self.root / "xiaomi", "2M0S_1700000000.mp4", 1500)
        self._write_clip(self.root / "摄像01", "2M0S_1700000100.mp4", 2000)
        self._write_clip(self.root / "关联测试", "2M0S_1700000200.mp4", 3000)
        self._env = mock.patch.dict(
            os.environ,
            {"CAM_ALLOWED_ROOTS": f"{self.root}{os.pathsep}{self.dest}"},
            clear=False,
        )
        self._env.start()
        self.app = server.App(self.cache, 720, 15, 26, 0, root=self.root)
        self.app.set_root(self.root, wait=True)
        self.mt = self.app.maintenance

    def tearDown(self):
        self.mt.stop_scheduler()
        self._env.stop()
        self._td.cleanup()

    @staticmethod
    def _write_clip(folder: Path, name: str, size: int):
        p = folder / name
        p.write_bytes(b"x" * size)
        ts = 1700000000
        os.utime(p, (ts, ts))

    def _fake_handler(self, body=None):
        h = object.__new__(server.Handler)
        h.app = self.app
        out = {}
        def capture(obj, status=200):
            out.update(status=status, body=obj)
            return None
        h._json = capture
        h._err = lambda code, msg: capture({"error": msg}, status=code)
        h._read_json_body = lambda limit=None: body if body is not None else {}
        return h, out

    def test_camera_sources_and_manual_bindings_merge_folders(self):
        src = self.app.camera_sources()
        folders = {f["folder"]: f for f in src["folders"]}
        self.assertEqual(set(folders), {"xiaomi", "摄像01", "关联测试"})
        self.assertEqual(folders["关联测试"]["camera"], "关联测试")
        self.assertFalse(folders["关联测试"]["bound"])
        # 把「关联测试」归入「摄像01」，把「xiaomi」确认成默认摄像头名
        self.app.set_camera_bindings([
            {"path": str(self.root / "关联测试"), "camera": "摄像01"},
            {"path": str(self.root / "xiaomi"), "camera": "xiaomi"},
        ])
        src2 = self.app.camera_sources()
        folders2 = {f["folder"]: f for f in src2["folders"]}
        self.assertEqual(folders2["关联测试"]["camera"], "摄像01")
        self.assertEqual(folders2["关联测试"]["bound"], "摄像01")
        self.assertNotIn("关联测试", src2["cameras"])
        self.assertEqual(src2["cameras"], ["xiaomi", "摄像01"])
        seg_cams = sorted(s.cam for s in self.app.index.segs)
        self.assertEqual(seg_cams, ["xiaomi", "摄像01", "摄像01"])
        # 配置持久化，重建 App 后仍生效
        saved = server.load_config(self.cache)
        self.assertEqual(len(saved["camera_bindings"]), 2)
        app2 = server.App(self.cache, 720, 15, 26, 0, root=self.root)
        self.assertEqual(sorted(app2.camera_sources()["cameras"]), ["xiaomi", "摄像01"])
        # 不在授权目录内或不在扫描根下的目录不能绑定
        outside = self.base / "outside"
        outside.mkdir()
        with self.assertRaises(PermissionError):
            self.app.set_camera_bindings([{"path": str(outside), "camera": "x"}])
        with self.assertRaises(ValueError):
            self.app.set_camera_bindings([{"path": str(self.root / "不存在"), "camera": "x"}])

    def test_single_camera_root_with_date_buckets_is_one_camera(self):
        cam_root = self.root / "b88880054a3f"
        for bucket, ts in (("2026120622", 1700000000), ("2026120623", 1700003600)):
            folder = cam_root / bucket
            folder.mkdir(parents=True, exist_ok=True)
            self._write_clip(folder, f"2M0S_{ts}.mp4", 1800)
        self.app.set_root(cam_root, wait=True)
        self.assertEqual(sorted({s.cam for s in self.app.index.segs}), ["b88880054a3f"])
        src = self.app.camera_sources()
        self.assertEqual(len(src["folders"]), 1)
        f = src["folders"][0]
        self.assertEqual(f["path"], str(cam_root))
        self.assertEqual(f["folder"], "")
        self.assertEqual(f["detected"], "b88880054a3f")
        self.assertEqual(f["camera"], "b88880054a3f")
        self.assertTrue(f["single_camera_root"])
        self.assertEqual(src["cameras"], ["b88880054a3f"])
        # 整个摄像头目录可以手工改名为「前门」，所有日期分桶一起归入这个摄像头
        self.app.set_camera_bindings([{"path": str(cam_root), "camera": "前门"}], wait=True)
        self.assertEqual(sorted({s.cam for s in self.app.index.segs}), ["前门"])
        # 关联归档目录后，同名摄像头文件夹自动合并到同一条时间轴
        arch = self.dest / "前门" / "2026_12_25"
        arch.mkdir(parents=True, exist_ok=True)
        self._write_clip(arch, "2M0S_1700007200.mp4", 1800)
        self.app.link_root(self.dest, camera="", wait=True)
        self.assertEqual(sorted(s.cam for s in self.app.index.segs), ["前门", "前门", "前门"])
        folders = {x["path"]: x for x in self.app.camera_sources()["folders"]}
        self.assertEqual(folders[str(self.dest / "前门")]["camera"], "前门")

    def test_direct_mp4_root_uses_folder_name(self):
        direct = self.root / "客厅一"
        direct.mkdir()
        self._write_clip(direct, "2M0S_1700000000.mp4", 1600)
        self.app.set_root(direct, wait=True)
        src = self.app.camera_sources()
        self.assertEqual(src["cameras"], ["客厅一"])
        self.assertEqual(src["folders"][0]["detected"], "客厅一")
        self.assertEqual(src["folders"][0]["folder"], "")

    def test_trash_capacity_rule_removes_oldest_batches(self):
        rdir = self.root / server.RECYCLE_DIR
        def make_batch(name, created, size):
            d = rdir / name
            (d / "f").mkdir(parents=True)
            (d / "f" / "a.mp4").write_bytes(b"z" * 64)
            (d / "manifest.json").write_text(server.json.dumps({
                "id": name, "created": created, "status": "done",
                "ops": [{"rel": "xiaomi/a.mp4", "trash_rel": "f/a.mp4", "size": size}],
            }), "utf-8")
            return d
        mb = 1024 * 1024
        now = int(time.time())
        oldest = make_batch("20260101-000001", now - 3 * 86400, 8 * mb)
        middle = make_batch("20260102-000002", now - 2 * 86400, 8 * mb)
        newest = make_batch("20260103-000003", now - 1 * 86400, 8 * mb)
        # 仅超容量（保留天数未超）：上限 20MB，删除最旧一批后（剩 16MB）低于上限即停
        limit_gb = (20 * mb) / (1024 ** 3)
        chosen = self.mt._select_trash_purge(self.root, days=30, max_gb=limit_gb)
        self.assertEqual([b["id"] for b in chosen], ["20260101-000001"])
        res = self.mt._purge_expired_trash(self.root, days=30, max_gb=limit_gb)
        self.assertEqual(res["files"], 1)
        self.assertFalse(oldest.exists())
        self.assertTrue(middle.exists() and newest.exists())
        # 超天数：保留天数 2 天，仅超过 2 天的 middle 被清除（newest 未超）
        res2 = self.mt._purge_expired_trash(self.root, days=2, max_gb=0)
        self.assertEqual(res2["files"], 1)
        self.assertFalse(middle.exists())
        self.assertTrue(newest.exists())
        # 预览汇总包含回收站容量与待清除批次：新放一批 20MB 旧批次不会被保留
        make_batch("20260103-000004", now + 1, 20 * mb)
        self.mt.update_config({"cleanup": {"keep_days": 30, "trash_days": 2, "trash_max_gb": 0}})
        cl = self.mt.preview("cleanup")
        self.assertIn("trash_max_gb", cl["summary"])
        self.assertEqual(cl["summary"]["trash_purge"]["batches"], 0)
        self.mt.update_config({"cleanup": {"trash_days": 30, "trash_max_gb": 0.02}})
        cl2 = self.mt.preview("cleanup")
        self.assertEqual(cl2["summary"]["trash_purge"]["batches"], 1)
        self.assertEqual(cl2["summary"]["trash_purge"]["files"], 1)
        # 只清理回收站也允许手动执行（新录像不满足天数与容量规则）
        self.mt.start_run("cleanup", cl2["id"])
        end = time.time() + 20
        while self.mt.running is not None and time.time() < end:
            time.sleep(0.03)
        self.assertIsNone(self.mt.running)
        self.assertEqual(self.mt.history[0]["status"], "done")
        self.assertFalse(newest.exists())
        self.assertTrue((rdir / "20260103-000004").exists())
        self.assertEqual(self.mt.api_state()["trash"]["max_gb"], 0.02)
        with self.assertRaises(ValueError):
            self.mt.update_config({"cleanup": {"trash_max_gb": -1}})

    def test_fs_mkdir_creates_folder_and_validates(self):
        h, out = self._fake_handler({"path": str(self.dest), "name": "摄像头归档"})
        h._api_fs_mkdir()
        self.assertEqual(out["status"], 200)
        new_dir = self.dest / "摄像头归档"
        self.assertTrue(new_dir.is_dir())
        self.assertEqual(out["body"]["path"], str(new_dir))
        # 重名拒绝
        h, out = self._fake_handler({"path": str(self.dest), "name": "摄像头归档"})
        h._api_fs_mkdir()
        self.assertEqual(out["status"], 400)
        # 非法名称拒绝
        for bad in ("", ".", "..", ".hidden", "a/b", "a\\b", "a:b", 'a"b'):
            h, out = self._fake_handler({"path": str(self.dest), "name": bad})
            h._api_fs_mkdir()
            self.assertEqual(out["status"], 400, f"应拒绝非法名称 {bad!r}")
        # 授权目录外拒绝
        outside = self.base / "outside"
        outside.mkdir()
        h, out = self._fake_handler({"path": str(outside), "name": "x"})
        h._api_fs_mkdir()
        self.assertEqual(out["status"], 403)
        self.assertFalse((outside / "x").exists())
        # 无写权限拒绝
        with mock.patch.object(server, "dir_writable", return_value=False):
            h, out = self._fake_handler({"path": str(self.dest), "name": "只读目录"})
            h._api_fs_mkdir()
        self.assertEqual(out["status"], 403)
        self.assertFalse((self.dest / "只读目录").exists())

    def test_config_reports_gateway_without_localhost_tip(self):
        class FakeUnixServer:
            pass
        with mock.patch.object(server, "ThreadingUnixHTTPServer", FakeUnixServer):
            h, out = self._fake_handler()
            h.server = FakeUnixServer()
            h._api_config({})
        self.assertEqual(out["status"], 200)
        cfg = out["body"]
        self.assertTrue(cfg["gateway"])
        self.assertFalse(cfg["local_only"])
        self.assertEqual(cfg["lan"], [])
        # 普通局域网监听：不是网关模式，也不提示仅本机可访问
        class FakeLanServer:
            server_address = ("0.0.0.0", 8765)
        h2, out2 = self._fake_handler()
        h2.server = FakeLanServer()
        h2._api_config({})
        cfg2 = out2["body"]
        self.assertFalse(cfg2["gateway"])
        self.assertFalse(cfg2["local_only"])
        # 显式只监听 127.0.0.1：local_only 为真
        class FakeLocalServer:
            server_address = ("127.0.0.1", 8765)
        h3, out3 = self._fake_handler()
        h3.server = FakeLocalServer()
        h3._api_config({})
        self.assertFalse(out3["body"]["gateway"])
        self.assertTrue(out3["body"]["local_only"])


if __name__ == "__main__":
    unittest.main()