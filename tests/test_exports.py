"""导出视频、后台合并、保留清理与诊断包测试（含 HTTP 接口）。

运行：python -m unittest discover -s tests -v
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import server  # noqa: E402


def _ts(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M:%S").timestamp())


class ExportsTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.base = Path(self._td.name)
        self.root = self.base / "root"
        self.cache = self.base / "cache"
        (self.root / "客厅").mkdir(parents=True)
        (self.root / "卧室").mkdir(parents=True)
        self.cache.mkdir(parents=True)
        self.t1 = _ts("2026-01-01 23:59:30")
        self.t2 = _ts("2026-01-02 00:00:30")
        self.t3 = _ts("2026-01-02 00:01:30")
        self.c1 = self.root / "客厅" / f"1M0S_{self.t1}.mp4"
        self.c2 = self.root / "客厅" / f"1M0S_{self.t2}.mp4"
        self.c3 = self.root / "卧室" / f"1M0S_{self.t3}.mp4"
        for p in (self.c1, self.c2, self.c3):
            p.write_bytes(b"fake-mp4-clip" * 128)
        self._env = mock.patch.dict(
            os.environ, {"CAM_ALLOWED_ROOTS": str(self.root)}, clear=False)
        self._env.start()
        self.app = server.App(self.cache, 720, 15, 26, 0, root=self.root)
        self.em = self.app.exports
        handler = type("BoundHandler", (server.Handler,), {"app": self.app})
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self._wait_scan()

    def tearDown(self):
        try:
            self.app.maintenance.stop_scheduler()
        except Exception:
            pass
        try:
            self.em._stop.set()
            self.em._queue.put("__stop__")
        except Exception:
            pass
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass
        self._env.stop()
        self._td.cleanup()

    # -- 辅助 -------------------------------------------------------------
    def _req(self, method, path, body=None):
        data = None
        headers = {}
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def _json_req(self, method, path, body=None):
        code, headers, raw = self._req(method, path, body)
        return code, headers, json.loads(raw.decode("utf-8"))

    def _wait_scan(self, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            code, _, obj = self._json_req("GET", "/api/scan")
            self.assertEqual(code, 200)
            if not obj.get("scanning"):
                return obj
            time.sleep(0.05)
        self.fail("扫描超时未结束")

    def _make_done_record(self, camera="客厅", start="2026-01-01 23:59:00",
                          end="2026-01-02 00:02:00"):
        with mock.patch.object(server, "FFMPEG", "ffmpeg"), \
                mock.patch.object(self.em, "ensure_worker", lambda: None):
            rec = self.em.create(camera, start, end)
        path = self.em._file_path(rec)
        path.write_bytes(b"x" * 2048)
        now = int(time.time())
        self.em._update(
            rec["id"], status="done", progress=100, message="已完成", size=2048,
            finished_ts=now, expires_ts=now + 3 * 86400)
        return rec["id"], path

    # -- 创建校验 ---------------------------------------------------------
    def test_create_validation_and_cross_day_collect(self):
        with mock.patch.object(server, "FFMPEG", None):
            with self.assertRaises(RuntimeError):
                self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
        with mock.patch.object(server, "FFMPEG", "ffmpeg"):
            with self.assertRaises(ValueError):
                self.em.create("客厅", "2026-01-02 00:02:00", "2026-01-02 00:02:00")
            with self.assertRaises(ValueError):
                self.em.create("客厅", "2026-01-01 00:00:00", "2026-01-09 00:00:00")
            with self.assertRaises(ValueError):
                self.em.create("不存在", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
            with self.assertRaises(ValueError):
                self.em.create("客厅", "2025-12-30 00:00:00", "2025-12-30 01:00:00")
            self.app.scanning = True
            try:
                with self.assertRaises(RuntimeError):
                    self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
            finally:
                self.app.scanning = False
            self.app.maintenance.running = {"id": "job-1", "task": "compress"}
            try:
                with self.assertRaises(RuntimeError):
                    self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
            finally:
                self.app.maintenance.running = None
            with mock.patch.object(server, "FFMPEG", "ffmpeg"), \
                    mock.patch.object(self.em, "ensure_worker", lambda: None):
                raw = self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
                raw2 = self.em.create("", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
            self.assertEqual(raw["status"], "queued")
            self.assertEqual(raw["segments"], 2)
            self.assertEqual(raw["camera"], "客厅")
            self.assertIn("20260101-235900", raw["filename"])
            self.assertIn("20260102-000200", raw["filename"])
            segs_all = self.em._collect_segments("", raw["start_ts"] if "start_ts" in raw else _ts("2026-01-01 23:59:00"),
                                                 _ts("2026-01-02 00:02:00"))
            self.assertEqual(len(segs_all), 3)
            # 同一文件名冲突时追加短 id
            self.assertNotEqual(raw["filename"], raw2["filename"])
            state = self.em.state()
            self.assertEqual(state["config"]["keep_days"], 3)
            self.assertEqual(state["summary"]["active"], 2)
            self.assertEqual(len(state["records"]), 2)

    # -- 后台合并：无损优先 / 转码回退 / 失败 -----------------------------
    def test_run_job_prefers_lossless_then_transcode_fallback(self):
        def fake_copy(listfile, tmp):
            self.assertTrue(listfile.is_file())
            tmp.write_bytes(b"m" * 4096)
            return True, "", 0

        def fake_copy_fail(listfile, tmp):
            return False, "copy codec error", 1

        def fake_trans(rec_id, listfile, tmp, expect):
            tmp.write_bytes(b"t" * 4096)
            return True, ""

        with mock.patch.object(server, "FFMPEG", "ffmpeg"), \
                mock.patch.object(self.em, "ensure_worker", lambda: None), \
                mock.patch.object(server, "mp4_cache_valid", return_value=True):
            rec = self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
            with mock.patch.object(self.em, "_copy_concat", side_effect=fake_copy):
                self.em._run_job(rec["id"])
            done = next(r for r in self.em.records if r["id"] == rec["id"])
            self.assertEqual(done["status"], "done")
            self.assertEqual(done["progress"], 100)
            self.assertEqual(done["size"], 4096)
            self.assertGreater(done["expires_ts"], done["finished_ts"])
            self.assertEqual(done["expires_ts"] - done["finished_ts"], 3 * 86400)
            self.assertTrue(self.em._file_path(done).is_file())
            path, name = self.em.download_info(rec["id"])
            self.assertEqual(path, self.em._file_path(done))
            self.assertEqual(name, done["filename"])
            logs = "\n".join(self.app.logs.recent(100))
            self.assertIn("method=lossless", logs)
            # 无损失败 -> 转码合并
            rec2 = self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
            with mock.patch.object(self.em, "_copy_concat", side_effect=fake_copy_fail), \
                    mock.patch.object(self.em, "_transcode_concat", side_effect=fake_trans):
                self.em._run_job(rec2["id"])
            done2 = next(r for r in self.em.records if r["id"] == rec2["id"])
            self.assertEqual(done2["status"], "done")
            logs = "\n".join(self.app.logs.recent(200))
            self.assertIn("无损合并失败，改用转码合并", logs)
            self.assertIn("method=transcode", logs)
            # 全部失败 -> error 记录并记录 stderr 详情
            rec3 = self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
            with mock.patch.object(self.em, "_copy_concat", side_effect=fake_copy_fail), \
                    mock.patch.object(self.em, "_transcode_concat",
                                      return_value=(False, "mode=cpu rc=1 stderr=boom")):
                self.em._run_job(rec3["id"])
            err3 = next(r for r in self.em.records if r["id"] == rec3["id"])
            self.assertEqual(err3["status"], "error")
            self.assertIn("boom", err3["error"])
            self.assertFalse(self.em._file_path(err3).exists())
            self.assertIn("导出任务失败", "\n".join(self.app.logs.recent(300)))

    # -- 真实音轨兼容与转码结果保留 -----------------------------------------
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "需要 ffmpeg/ffprobe")
    def test_copy_concat_remuxes_pcm_alaw_audio_to_aac(self):
        """小米录像带 pcm_alaw 音轨：mp4 不能直接 copy，应保留视频无损并转 AAC。"""
        srcs = []
        for i in range(2):
            src = self.base / f"alaw-{i}.mov"
            subprocess.run([
                server.FFMPEG or "ffmpeg", "-hide_banner", "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=8000",
                "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-preset", "ultrafast", "-c:a", "pcm_alaw", "-f", "mov", str(src),
            ], check=True)
            srcs.append(src)
        listfile = self.base / "concat-alaw.txt"
        listfile.write_text("".join(f"file '{p.as_posix()}'\nduration 1\n" for p in srcs), encoding="utf-8")
        tmp = self.base / "out-alaw.mp4"
        ok, err, rc = self.em._copy_concat(listfile, tmp)
        self.assertTrue(ok, f"rc={rc} err={err}")
        self.assertTrue(tmp.is_file() and tmp.stat().st_size > 1024)
        probe = subprocess.run([
            server.FFPROBE or "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_name,codec_type", "-of", "csv=p=0", str(tmp),
        ], capture_output=True, text=True, check=True)
        codecs = {tuple(x.split(",")) for x in probe.stdout.strip().splitlines() if x}
        self.assertIn(("h264", "video"), codecs)
        self.assertIn(("aac", "audio"), codecs)
        logs = "\n".join(self.app.logs.recent(100))
        self.assertIn("视频无损复制+音频转 AAC", logs)

    def test_transcode_concat_keeps_output_on_success(self):
        """转码成功时不能把输出文件在 finally 里删掉（曾导致合并输出文件校验失败）。"""
        tmp = self.base / "out-transcode.mp4"
        listfile = self.base / "concat-trans.txt"
        listfile.write_text("", encoding="utf-8")
        seen = []

        class FakeProc:
            def __init__(self, cmd, **kwargs):
                seen.append(cmd)
                out = Path(cmd[-1])
                out.write_bytes(b"t" * 4096)
                self.stdout = iter(["out_time_us=1000000\n"])
                self.stderr = io.StringIO("")
                self.returncode = 0

            def wait(self, timeout=None):
                return 0

            def poll(self):
                return 0

            def kill(self):
                pass

        with mock.patch.object(server, "FFMPEG", "ffmpeg"), \
                mock.patch.object(self.em, "_event", lambda *a, **k: None), \
                mock.patch.object(server.subprocess, "Popen", side_effect=FakeProc), \
                mock.patch.object(server, "mp4_cache_valid", return_value=True):
            ok, err = self.em._transcode_concat("rid", listfile, tmp, 2.0)
        self.assertTrue(ok, err)
        self.assertTrue(tmp.is_file(), "转码成功后临时输出文件不应被删除")
        self.assertEqual(tmp.stat().st_size, 4096)
        self.assertTrue(seen and "-c:a" in seen[0])

    # -- 保留天数、到期清理、删除、重启恢复 --------------------------------
    def test_keep_days_cleanup_delete_and_recovery(self):
        rid, path = self._make_done_record()
        state = self.em.update_keep_days(2)
        self.assertEqual(state["config"]["keep_days"], 2)
        self.assertEqual(self.app.export_keep_days, 2)
        rec = next(r for r in self.em.records if r["id"] == rid)
        self.assertEqual(rec["expires_ts"], rec["finished_ts"] + 2 * 86400)
        self.assertEqual(server.load_config(self.cache)["export"]["keep_days"], 2)
        saved = server.ExportManager(self.app)
        self.assertEqual(saved.records[0]["expires_ts"], rec["expires_ts"])
        for bad in ("abc", 0, 31, -1):
            with self.assertRaises(ValueError):
                self.em.update_keep_days(bad)

        # 到期清理：到达 expires_ts 后文件被删除、记录标记过期
        expired = self.em.cleanup_expired(now=rec["expires_ts"] + 1)
        self.assertEqual(expired, 1)
        self.assertFalse(path.exists())
        rec = next(r for r in self.em.records if r["id"] == rid)
        self.assertEqual(rec["status"], "expired")
        self.assertEqual(rec["size"], 0)
        self.assertEqual(rec["message"], "已到期自动删除")
        with self.assertRaises(FileNotFoundError):
            self.em.download_info(rid)
        self.assertIn("已自动删除过期导出文件", "\n".join(self.app.logs.recent(100)))

        # 手动删除
        rid2, path2 = self._make_done_record()
        st = self.em.delete(rid2)
        self.assertFalse(path2.exists())
        rec2 = next(r for r in self.em.records if r["id"] == rid2)
        self.assertEqual(rec2["status"], "deleted")
        self.assertEqual(rec2["message"], "已手动删除")
        self.assertTrue(any(r["status"] == "deleted" for r in st["records"]))
        with self.assertRaises(FileNotFoundError):
            self.em.download_info(rid2)
        with self.assertRaises(KeyError):
            self.em.delete("no-such-id")

        # 运行中任务不能下载或删除
        with mock.patch.object(server, "FFMPEG", "ffmpeg"), \
                mock.patch.object(self.em, "ensure_worker", lambda: None):
            running = self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
        with self.assertRaises(RuntimeError):
            self.em.download_info(running["id"])
        with self.assertRaises(RuntimeError):
            self.em.delete(running["id"])

        # 服务重启恢复：queued/running 标记失败并清理临时文件
        part = self.em.dir / ".part-abc.mp4"
        part.write_bytes(b"tmp")
        with mock.patch.object(server, "FFMPEG", "ffmpeg"), \
                mock.patch.object(self.em, "ensure_worker", lambda: None):
            queued = self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
        self.em._update(queued["id"], status="running", progress=50)
        self.em._save_locked()
        restarted = server.ExportManager(self.app)
        rec3 = next(r for r in restarted.records if r["id"] == queued["id"])
        self.assertEqual(rec3["status"], "error")
        self.assertIn("服务重启", rec3["message"])
        self.assertFalse(part.exists())
        self.assertFalse((self.em.dir / ".part-abc.mp4").exists())

    # -- 诊断包：ffmpeg 硬件解码能力探测 ------------------------------------
    def test_probe_ffmpeg_hw_decoders_parses_hwaccels_and_decoders(self):
        outs = {
            "-hwaccels": (
                "Hardware acceleration methods:\n"
                "vaapi\n"
                "qsv\n"
                "cuda\n"
                "rkmpp\n"
            ),
            "-decoders": (
                "Decoders:\n"
                " V..... = Video\n"
                " ------ \n"
                " V....D h264                 H.264 / AVC\n"
                " V....D h264_rkmpp           Rockchip MPP H264 decoder\n"
                " V....D hevc_rkmpp           Rockchip MPP HEVC decoder\n"
                " V....D h264_v4l2m2m         V4L2 mem2mem H264 decoder\n"
                " V....D hevc_qsv             Intel QSV HEVC decoder\n"
                " A....D aac                  AAC decoder\n"
                " V....D hevc_cuvid           Nvidia CUVID HEVC decoder\n"
            ),
        }
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            key = cmd[2]
            return mock.Mock(returncode=0, stdout=outs[key], stderr="")

        with mock.patch.object(server.subprocess, "run", side_effect=fake_run):
            info = server.probe_ffmpeg_hw_decoders("ffmpeg-test")
        self.assertTrue(info["available"])
        self.assertEqual(info["error"], "")
        self.assertEqual(info["hwaccels"], ["vaapi", "qsv", "cuda", "rkmpp"])
        self.assertEqual(info["decoders"], [
            "h264_rkmpp", "hevc_rkmpp", "h264_v4l2m2m", "hevc_qsv", "hevc_cuvid"])
        self.assertEqual(calls[0], ["ffmpeg-test", "-hide_banner", "-hwaccels"])
        self.assertEqual(calls[1], ["ffmpeg-test", "-hide_banner", "-decoders"])

        with mock.patch.object(server.subprocess, "run", side_effect=OSError("boom")):
            info = server.probe_ffmpeg_hw_decoders("ffmpeg-bad")
        self.assertFalse(info["available"])
        self.assertEqual(info["hwaccels"], [])
        self.assertEqual(info["decoders"], [])
        self.assertIn("失败", info["error"])

        info = server.probe_ffmpeg_hw_decoders("")
        self.assertFalse(info["available"])
        self.assertIn("未找到 ffmpeg", info["error"])

    # -- 失败导出记录重试 ---------------------------------------------------
    def test_retry_failed_export_record(self):
        with mock.patch.object(server, "FFMPEG", "ffmpeg"), \
                mock.patch.object(self.em, "ensure_worker", lambda: None):
            bad = self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
        now = int(time.time())
        self.em._update(bad["id"], status="error", progress=100,
                        message="合并失败", error="合并输出文件校验失败",
                        finished_ts=now, started_ts=now - 5)
        put_calls = []
        with mock.patch.object(server, "FFMPEG", "ffmpeg"), \
                mock.patch.object(self.em, "ensure_worker", lambda: None), \
                mock.patch.object(self.em._queue, "put", side_effect=put_calls.append):
            code, _, res = self._json_req("POST", "/api/exports/retry", {"id": bad["id"]})
        self.assertEqual(code, 200, res)
        rec = next(r for r in res["state"]["records"] if r["id"] == bad["id"])
        self.assertEqual(rec["status"], "queued")
        self.assertEqual(rec["progress"], 0)
        self.assertEqual(rec["error"], "")
        self.assertEqual(rec["message"], "排队等待合并…")
        self.assertEqual(rec["retry_count"], 1)
        self.assertEqual(rec["filename"], bad["filename"])
        self.assertGreaterEqual(rec["segments"], 1)
        self.assertEqual(res["state"]["records"][0]["id"], bad["id"])
        self.assertEqual(put_calls, [bad["id"]])
        self.assertEqual(len([r for r in self.em.records if r["id"] == bad["id"]]), 1)

        # 非失败记录不能重试；不存在的记录返回 404
        done_id, _ = self._make_done_record()
        code, _, err = self._json_req("POST", "/api/exports/retry", {"id": done_id})
        self.assertEqual(code, 409, err)
        self.assertIn("只有失败", err["error"])
        code, _, err = self._json_req("POST", "/api/exports/retry", {"id": "nope"})
        self.assertEqual(code, 404, err)
        # 缺少可用片段时返回 400
        self.em._update(bad["id"], status="error", error="旧错误", finished_ts=now)
        with mock.patch.object(self.em, "_collect_segments", return_value=[]):
            code, _, err = self._json_req("POST", "/api/exports/retry", {"id": bad["id"]})
        self.assertEqual(code, 400, err)
        self.assertIn("没有可用录像片段", err["error"])

    # -- HTTP 接口全流程 + 诊断包 + 配置保留天数 ---------------------------
    def test_http_export_flow_diagnostics_and_config(self):
        def fake_copy(listfile, tmp):
            tmp.write_bytes(b"m" * 2048)
            return True, "", 0

        def fake_copy_fail(listfile, tmp):
            return False, "copy failed detail", 1

        with mock.patch.object(server, "FFMPEG", "ffmpeg"), \
                mock.patch.object(server, "mp4_cache_valid", return_value=True), \
                mock.patch.object(self.em, "_copy_concat", side_effect=fake_copy):
            code, _, res = self._json_req("POST", "/api/exports", {
                "camera": "客厅", "start": "2026-01-01 23:59:00",
                "end": "2026-01-02 00:02:00"})
            self.assertEqual(code, 200, res)
            self.assertTrue(res["ok"])
            rid = res["record"]["id"]
            end = time.time() + 15
            rec = None
            while time.time() < end:
                code, _, st = self._json_req("GET", "/api/exports")
                self.assertEqual(code, 200)
                rec = next(r for r in st["records"] if r["id"] == rid)
                if rec["status"] in ("done", "error"):
                    break
                time.sleep(0.05)
            self.assertIsNotNone(rec)
            self.assertEqual(rec["status"], "done", rec)
            self.assertTrue(rec["downloadable"])
            self.assertEqual(st["summary"]["done"], 1)
            code, headers, raw = self._req("GET", f"/api/exports/download?id={rid}")
            self.assertEqual(code, 200)
            self.assertEqual(len(raw), 2048)
            self.assertIn("attachment", headers.get("Content-Disposition", ""))
            self.assertIn("video/mp4", headers.get("Content-Type", ""))

            # 保留天数修改与错误校验
            code, _, cfg = self._json_req("POST", "/api/exports/config", {"keep_days": 5})
            self.assertEqual(code, 200)
            self.assertEqual(cfg["state"]["config"]["keep_days"], 5)
            self.assertEqual(self.app.export_keep_days, 5)
            rec = next(r for r in cfg["state"]["records"] if r["id"] == rid)
            self.assertEqual(rec["expires_ts"], rec["finished_ts"] + 5 * 86400)
            code, _, err = self._json_req("POST", "/api/exports/config", {"keep_days": 0})
            self.assertEqual(code, 400)
            self.assertIn("保留天数", err["error"])

            # 配置导出包含导出设置，导入可恢复保留天数
            code, _, exported = self._json_req("GET", "/api/config/export")
            self.assertEqual(code, 200)
            self.assertEqual(exported["config"]["export"]["keep_days"], 5)
            self.assertEqual(self.app.export_config()["config"]["export"]["keep_days"], 5)
            payload = {
                "app": "cam-viewer", "type": "config", "configVersion": 1,
                "config": {
                    "root": str(self.root), "encoder": "auto",
                    "linked_roots": [], "camera_bindings": [],
                    "maintenance": {"config": {}, "camera_configs": {}},
                    "export": {"keep_days": 4},
                },
            }
            code, _, res2 = self._json_req("POST", "/api/config/import", payload)
            self.assertEqual(code, 200, res2)
            self._wait_scan()
            self.assertEqual(self.app.export_keep_days, 4)
            self.assertEqual(server.load_config(self.cache)["export"]["keep_days"], 4)
            # 非法保留天数导入：给提示并使用默认 3
            payload["config"]["export"] = {"keep_days": 99}
            code, _, res3 = self._json_req("POST", "/api/config/import", payload)
            self.assertEqual(code, 200, res3)
            self.assertTrue(any("导出视频保留天数" in w for w in res3["warnings"]), res3["warnings"])
            self._wait_scan()
            self.assertEqual(self.app.export_keep_days, 3)

            # 删除导出文件
            code, _, res = self._json_req("POST", "/api/exports/delete", {"id": rid})
            self.assertEqual(code, 200, res)
            rec = next(r for r in res["state"]["records"] if r["id"] == rid)
            self.assertEqual(rec["status"], "deleted")
            self.assertFalse(self.em._file_path(rec).exists())

        # 停止第一个任务启动的后台线程，避免并发抢占下面的失败记录
        self.em._stop.set()
        self.em._queue.put("__stop__")
        if self.em._worker is not None:
            self.em._worker.join(timeout=5)
            self.em._worker = None
        # 准备一条失败记录，便于在诊断包中看到导出状态与错误详情
        with mock.patch.object(server, "FFMPEG", "ffmpeg"), \
                mock.patch.object(self.em, "ensure_worker", lambda: None):
            bad = self.em.create("客厅", "2026-01-01 23:59:00", "2026-01-02 00:02:00")
        with mock.patch.object(server, "mp4_cache_valid", return_value=True), \
                mock.patch.object(self.em, "_copy_concat", side_effect=fake_copy_fail), \
                mock.patch.object(self.em, "_transcode_concat",
                                  return_value=(False, "transcode boom detail")):
            self.em._run_job(bad["id"])

        # 日志新增详细记录：HTTP 400 也会写入
        code, _, _ = self._json_req("POST", "/api/exports", {
            "camera": "客厅", "start": "bad", "end": "worse"})
        self.assertEqual(code, 400)
        self.app.logs.error(f"诊断测试 path={self.root} password=my_password_123 token=my_token_456")
        code, headers, raw = self._req("GET", "/api/diagnostics/export")
        self.assertEqual(code, 200)
        self.assertIn("attachment", headers.get("Content-Disposition", ""))
        diag = json.loads(raw.decode("utf-8"))
        self.assertEqual(diag["type"], "diagnostics")
        self.assertEqual(diag["formatVersion"], 1)
        self.assertIn("runtime", diag)
        self.assertIn("ffmpeg", diag["runtime"])
        hwdec = diag["runtime"].get("ffmpeg_hw_decoders")
        self.assertIsInstance(hwdec, dict)
        self.assertIn("available", hwdec)
        self.assertIsInstance(hwdec["hwaccels"], list)
        self.assertIsInstance(hwdec["decoders"], list)
        enc_info = diag["runtime"]["encoder"]
        self.assertIn("decode", enc_info)
        self.assertIn("candidates", enc_info["decode"])
        self.assertIn("failed", enc_info["decode"])
        self.assertIn("config", diag)
        self.assertEqual(diag["config"]["root"], str(self.root))
        self.assertEqual(diag["config"]["export"]["keep_days"], 3)
        self.assertIn("export", diag)
        self.assertTrue(any(r["id"] == bad["id"] for r in diag["export"]["records"]))
        self.assertIn("maintenance", diag)
        self.assertIn("logs", diag)
        self.assertTrue(diag["logs"]["secretsRedactedOnly"])
        log_text = "\n".join(diag["logs"]["lines"])
        self.assertNotIn("my_password_123", log_text)
        self.assertNotIn("my_token_456", log_text)
        self.assertIn("/api/exports -> 400", log_text)
        self.assertIn("transcode boom detail", log_text)
        # 诊断包保留本地路径（用于排查），普通日志接口仍脱敏
        self.assertEqual(diag["config"]["root"], str(self.root))
        self.assertIn(str(self.root), log_text)
        self.assertEqual(os.path.normcase(str(diag["runtime"]["cache_dir"])),
                         os.path.normcase(str(self.cache)))
        code, _, plain = self._json_req("GET", "/api/logs?limit=500")
        self.assertEqual(code, 200)
        self.assertNotIn(str(self.root), "\n".join(plain["lines"]))

        # 旧实时导出接口已下线
        code, _, legacy = self._json_req("GET", "/api/export?date=2026-01-01&from=0&to=60")
        self.assertEqual(code, 410)
        self.assertIn("新的导出视频任务", legacy["error"])


if __name__ == "__main__":
    unittest.main()