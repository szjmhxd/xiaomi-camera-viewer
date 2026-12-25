"""配置导入/导出/重置与脱敏日志测试（含 HTTP 接口）。

运行：python -m unittest discover -s tests -v
"""
import copy
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import server  # noqa: E402


class SettingsAndLogsTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.base = Path(self._td.name)
        self.root = self.base / "root"
        self.linked = self.base / "linked"
        self.dest = self.base / "dest"
        self.cache = self.base / "cache"
        for p in (self.root / "客厅", self.root / "卧室", self.linked / "阳台",
                  self.dest, self.cache):
            p.mkdir(parents=True, exist_ok=True)
        self.clip1 = self.root / "客厅" / "2M0S_1700000000.mp4"
        self.clip2 = self.root / "卧室" / "3M0S_1700000100.mp4"
        self.clip3 = self.linked / "阳台" / "2M0S_1700000200.mp4"
        self.clip1.write_bytes(b"a" * 2048)
        self.clip2.write_bytes(b"b" * 2048)
        self.clip3.write_bytes(b"c" * 2048)
        for p in (self.clip1, self.clip2, self.clip3):
            os.utime(p, (1700000000, 1700000000))
        self._env = mock.patch.dict(
            os.environ,
            {"CAM_ALLOWED_ROOTS": f"{self.root}{os.pathsep}{self.linked}{os.pathsep}{self.dest}"},
            clear=False,
        )
        self._env.start()
        self.app = server.App(self.cache, 720, 15, 26, 0, root=self.root)
        self.mt = self.app.maintenance
        handler = type("BoundHandler", (server.Handler,), {"app": self.app})
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.mt.stop_scheduler()
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass
        self._env.stop()
        self._td.cleanup()

    def _req(self, method: str, path: str, body=None):
        data = None
        headers = {}
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data,
            method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def _json_req(self, method: str, path: str, body=None):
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

    # -- 日志与脱敏 -------------------------------------------------------
    def test_logs_are_redacted_in_api_and_export(self):
        host = socket.gethostname()
        self.app.logs.info(
            f"打开录像目录: {self.root} camera=客厅 user alice@example.com "
            f"ip 192.168.31.88 mac AA:BB:CC:DD:EE:FF token=secret_token_999 "
            f"host={host} call /api/config/export?token=query_secret_888")
        code, _, obj = self._json_req("GET", "/api/logs?limit=100")
        self.assertEqual(code, 200)
        self.assertTrue(obj["redacted"])
        self.assertIn("脱敏", obj["notice"])
        text = "\n".join(obj["lines"])
        for secret in (str(self.root), "alice@example.com", "192.168.31.88",
                       "AA:BB:CC:DD:EE:FF", "secret_token_999", "query_secret_888",
                       host, "客厅"):
            self.assertNotIn(secret, text)
        self.assertIn("<本地路径>", text)
        self.assertIn("<IP>", text)
        self.assertIn("<MAC>", text)
        self.assertIn("<邮箱>", text)
        self.assertIn("<已脱敏>", text)
        self.assertIn("<摄像头>", text)
        self.assertIn("/api/config/export", text)

        code, headers, raw = self._req("GET", "/api/logs/export")
        self.assertEqual(code, 200)
        self.assertIn("attachment", headers.get("Content-Disposition", ""))
        exported = raw.decode("utf-8")
        self.assertIn("摄像头回放台日志（已脱敏）", exported)
        self.assertIn("脱敏说明", exported)
        for secret in (str(self.root), "alice@example.com", "192.168.31.88",
                       "AA:BB:CC:DD:EE:FF", "secret_token_999", "query_secret_888",
                       host, "客厅"):
            self.assertNotIn(secret, exported)

    def test_log_file_is_created_and_recent_lines_limited(self):
        for i in range(30):
            self.app.logs.info(f"第 {i} 条测试日志")
        self.assertTrue(self.app.logs.path.is_file())
        lines = self.app.logs.recent(5)
        self.assertEqual(len(lines), 5)
        self.assertIn("第 29 条测试日志", lines[-1])
        code, _, obj = self._json_req("GET", "/api/logs?limit=20")
        self.assertEqual(code, 200)
        self.assertLessEqual(len(obj["lines"]), 20)
        self.assertGreaterEqual(obj["count"], 20)
        self.assertGreater(obj["file_size"], 0)

    # -- 配置导出、重置、导入 --------------------------------------------
    def test_config_export_reset_import_via_http(self):
        self.app.link_root(self.linked, camera="阳台", wait=True)
        self.app.set_camera_bindings(
            [{"path": str(self.root / "客厅"), "camera": "客厅"}], wait=True)
        self.mt.update_config({
            "compress": {"enabled": True, "time": "02:30", "height": 480,
                         "crf": 29, "min_age_days": 4, "encoder": "auto"},
            "cleanup": {"keep_days": 12, "trash_days": 5},
            "migrate": {"enabled": True, "time": "03:15", "dest": str(self.dest),
                        "dir_template": "{camera}/{date_us}",
                        "name_template": "{date_us}_{time}", "merge": "hourly"},
        }, camera="客厅")
        self.mt.update_config({"cleanup": {"keep_days": 9}})
        self.mt.history = [{"id": "hist-keep"}]
        self.mt.compressed = {"some-file": {"saved": 123}}

        code, _, exported = self._json_req("GET", "/api/config/export")
        self.assertEqual(code, 200)
        self.assertEqual(exported.get("app"), "cam-viewer")
        self.assertEqual(exported.get("type"), "config")
        self.assertEqual(exported.get("configVersion"), 1)
        self.assertEqual(exported.get("appVersion"), server.VERSION)
        cfg = exported["config"]
        self.assertEqual(os.path.normcase(cfg["root"]), os.path.normcase(str(self.root)))
        self.assertEqual(len(cfg["linked_roots"]), 1)
        self.assertEqual(os.path.normcase(cfg["linked_roots"][0]["path"]),
                         os.path.normcase(str(self.linked)))
        self.assertEqual(cfg["camera_bindings"][0]["camera"], "客厅")
        self.assertEqual(cfg["encoder"], self.app.encoder.mode)
        self.assertNotIn("history", cfg["maintenance"])
        self.assertNotIn("compressed", cfg["maintenance"])
        self.check_exported_cam_cfg(cfg["maintenance"]["camera_configs"]["客厅"])

        # 重置需要确认，并保留历史、压缩统计与磁盘录像
        code, _, err = self._json_req("POST", "/api/config/reset", {})
        self.assertEqual(code, 400)
        self.assertIn("确认", err["error"])
        code, _, res = self._json_req("POST", "/api/config/reset", {"confirm": True})
        self.assertEqual(code, 200)
        self.assertTrue(res["ok"])
        self.assertIsNone(res["status"]["root"])
        self.assertEqual(res["status"]["linked_roots"], [])
        self.assertEqual(self.app.camera_bindings, [])
        self.assertEqual(self.mt.camera_configs, {})
        self.assertEqual(self.mt.config["compress"]["enabled"], False)
        self.assertEqual(self.mt.history, [{"id": "hist-keep"}])
        self.assertEqual(self.mt.compressed, {"some-file": {"saved": 123}})
        self.assertTrue(self.clip1.exists())
        self.assertTrue(self.clip3.exists())
        code, _, cfg_after_reset = self._json_req("GET", "/api/config")
        self.assertEqual(code, 200)
        self.assertIsNone(cfg_after_reset["root"])
        saved_cfg = server.load_config(self.cache)
        self.assertEqual(saved_cfg.get("encoder"), "auto")
        self.assertNotIn("root", saved_cfg)

        # 导入后恢复目录、活动目录、绑定与摄像头维护配置
        code, _, res = self._json_req("POST", "/api/config/import", exported)
        self.assertEqual(code, 200, res)
        self.assertTrue(res["ok"])
        self.assertEqual(res["warnings"], [])
        st = self._wait_scan()
        self.assertEqual(os.path.normcase(st["root"]), os.path.normcase(str(self.root)))
        self.assertEqual(len(st["linked_roots"]), 1)
        self.assertEqual(self.app.camera_bindings[0]["camera"], "客厅")
        self.assertEqual(self.app.camera_bindings[0]["path"], str(self.root / "客厅"))
        self.check_exported_cam_cfg(self.mt.config_for("客厅"))
        self.assertEqual(self.mt.config_for("客厅")["migrate"]["dest"], str(self.dest))
        self.assertEqual(self.mt.config_for("客厅")["migrate"]["merge"], "hourly")
        self.assertEqual(self.mt.config["cleanup"]["keep_days"], 9)
        self.assertEqual(self.mt.history, [{"id": "hist-keep"}])
        self.assertEqual(self.mt.compressed, {"some-file": {"saved": 123}})

    @staticmethod
    def check_exported_cam_cfg(cfg):
        assert cfg["compress"]["enabled"] is True
        assert cfg["compress"]["time"] == "02:30"
        assert cfg["compress"]["height"] == 480
        assert cfg["cleanup"]["keep_days"] == 12
        assert cfg["cleanup"]["trash_days"] == 5
        assert cfg["migrate"]["enabled"] is True
        assert cfg["migrate"]["dir_template"] == "{camera}/{date_us}"
        assert cfg["migrate"]["name_template"] == "{date_us}_{time}"

    def test_import_validation_errors_and_busy_state(self):
        bad_app = {"app": "other", "type": "config", "configVersion": 1, "config": {}}
        code, _, err = self._json_req("POST", "/api/config/import", bad_app)
        self.assertEqual(code, 400)
        self.assertIn("配置文件", err["error"])
        bad_ver = {"app": "cam-viewer", "type": "config", "configVersion": 2, "config": {}}
        code, _, err = self._json_req("POST", "/api/config/import", bad_ver)
        self.assertEqual(code, 400)
        self.assertIn("版本", err["error"])
        no_cfg = {"app": "cam-viewer", "type": "config", "configVersion": 1}
        code, _, err = self._json_req("POST", "/api/config/import", no_cfg)
        self.assertEqual(code, 400)
        bad_mt = {
            "app": "cam-viewer", "type": "config", "configVersion": 1,
            "config": {"root": str(self.root),
                       "maintenance": {"config": {"cleanup": {"keep_days": 0}}}},
        }
        code, _, err = self._json_req("POST", "/api/config/import", bad_mt)
        self.assertEqual(code, 400)
        self.assertIn("维护配置无效", err["error"])

        # 扫描/维护任务执行中禁止导入和重置
        self.app.scanning = True
        try:
            code, _, err = self._json_req("POST", "/api/config/import", bad_mt)
            self.assertEqual(code, 409)
            code, _, err = self._json_req("POST", "/api/config/reset", {"confirm": True})
            self.assertEqual(code, 409)
        finally:
            self.app.scanning = False
        self.mt.running = {"id": "job-x", "task": "compress"}
        try:
            code, _, err = self._json_req("POST", "/api/config/reset", {"confirm": True})
            self.assertEqual(code, 409)
        finally:
            self.mt.running = None

    def test_import_tolerates_missing_paths_and_unavailable_encoder(self):
        unavailable = {
            k: (False, "测试环境不可用")
            for k in server.ENCODER_HW_ORDER
        }
        self.app.encoder.availability.update(unavailable)
        missing_link = self.base / "missing-link"
        missing_bind = self.base / "missing-bind"
        missing_dest = self.base / "missing-dest"
        payload = {
            "app": "cam-viewer", "type": "config", "configVersion": 1,
            "config": {
                "root": str(self.root),
                "linked_roots": [
                    {"path": str(self.linked), "camera": "阳台", "archive": False},
                    {"path": str(missing_link), "camera": "不存在", "archive": False},
                ],
                "camera_bindings": [
                    {"path": str(self.root / "客厅"), "camera": "客厅"},
                    {"path": str(missing_bind), "camera": "不存在"},
                ],
                "encoder": "auto",
                "maintenance": {
                    "config": {
                        "compress": {"enabled": False, "encoder": "nvenc"},
                        "cleanup": {"keep_days": 15},
                        "migrate": {"enabled": False, "dest": str(missing_dest)},
                    },
                    "camera_configs": {
                        "客厅": {"compress": {"enabled": False, "encoder": "vaapi"}},
                    },
                },
            },
        }
        code, _, res = self._json_req("POST", "/api/config/import", payload)
        self.assertEqual(code, 200, res)
        self.assertTrue(res["ok"])
        warnings = "\n".join(res["warnings"])
        self.assertIn("活动目录", warnings)
        self.assertIn("文件夹", warnings)
        self.assertIn("NVENC", warnings)
        self.assertIn("VAAPI", warnings)
        self.assertIn("迁移目标目录不可用", warnings)
        self._wait_scan()
        self.assertEqual(len(self.app.linked_roots), 1)
        self.assertEqual(self.app.linked_roots[0]["camera"], "阳台")
        self.assertEqual(len(self.app.camera_bindings), 1)
        self.assertEqual(self.app.camera_bindings[0]["camera"], "客厅")
        self.assertEqual(self.mt.config["cleanup"]["keep_days"], 15)
        self.assertEqual(self.mt.config["compress"]["encoder"], "auto")
        self.assertEqual(self.mt.config["migrate"]["dest"], "")
        self.assertEqual(self.mt.config_for("客厅")["compress"]["encoder"], "auto")

    def test_link_root_after_reset_sets_first_root_then_links_more(self):
        code, _, res = self._json_req("POST", "/api/config/reset", {"confirm": True})
        self.assertEqual(code, 200)
        self.assertIsNone(res["status"]["root"])
        # 重置后直接「添加活动目录」：第一个目录应成为主录像目录并可正常扫描
        code, _, res = self._json_req("POST", "/api/roots/link", {"path": str(self.root)})
        self.assertEqual(code, 200, res)
        self.assertTrue(res["ok"])
        self.assertEqual(os.path.normcase(res["status"]["root"]),
                         os.path.normcase(str(self.root)))
        st = self._wait_scan()
        self.assertEqual(os.path.normcase(st["root"]), os.path.normcase(str(self.root)))
        self.assertEqual(st["stats"]["files"], 2)
        self.assertEqual(server.load_config(self.cache).get("root"), str(self.root))
        # 已有主目录后再添加目录，作为活动目录合并扫描
        code, _, res = self._json_req("POST", "/api/roots/link", {"path": str(self.linked)})
        self.assertEqual(code, 200, res)
        self.assertEqual(len(res["status"]["linked_roots"]), 1)
        st = self._wait_scan()
        self.assertEqual(st["stats"]["files"], 3)
        # 重置后未授权路径仍被拒绝，不会把错误目录设为主目录
        code, _, res = self._json_req("POST", "/api/config/reset", {"confirm": True})
        self.assertEqual(code, 200)
        with tempfile.TemporaryDirectory() as outside:
            code, _, err = self._json_req("POST", "/api/roots/link", {"path": outside})
            self.assertEqual(code, 403)
            self.assertIsNone(self.app.root)

    def test_import_clears_root_when_import_has_no_valid_root(self):
        payload = {
            "app": "cam-viewer", "type": "config", "configVersion": 1,
            "config": {
                "root": str(self.base / "not-exists"),
                "linked_roots": [{"path": str(self.linked), "camera": "阳台"}],
                "camera_bindings": [],
                "encoder": "auto",
                "maintenance": {},
            },
        }
        code, _, res = self._json_req("POST", "/api/config/import", payload)
        self.assertEqual(code, 200, res)
        self.assertIsNone(res["status"]["root"])
        self.assertFalse(res["scanning"])
        self.assertTrue(any("录像目录" in w for w in res["warnings"]))
        self.assertEqual(self.app.linked_roots, [
            {"path": str(self.linked), "camera": "阳台", "archive": False}
        ])


if __name__ == "__main__":
    unittest.main()