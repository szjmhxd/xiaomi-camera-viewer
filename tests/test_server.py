"""服务端单元测试：授权目录解析/收口、文件夹浏览过滤、硬件解码参数与回退。

运行：python -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import server  # noqa: E402


class AllowedPathsTest(unittest.TestCase):
    def test_split_multiple_formats(self):
        self.assertEqual(
            server.split_allowed_paths('"/vol1/a";"/vol2/b"\n/vol3/c'),
            ["/vol1/a", "/vol2/b", "/vol3/c"],
        )
        self.assertEqual(
            server.split_allowed_paths('["/vol1/a", "/vol2/b", ""]'),
            ["/vol1/a", "/vol2/b"],
        )
        self.assertEqual(server.split_allowed_paths("  "), [])
        self.assertEqual(
            server.split_allowed_paths("/vol1/a, /vol2/b; /vol3/c"),
            ["/vol1/a", "/vol2/b", "/vol3/c"],
        )

    def test_split_json_array_keeps_special_paths(self):
        # 原生 fnOS 模式下授权目录是真实宿主路径，JSON 数组里每项保持完整，不按逗号 / 冒号拆
        self.assertEqual(
            server.split_allowed_paths('["/vol4/1000/摄像头,旧", "/vol2/a:b"]'),
            ["/vol4/1000/摄像头,旧", "/vol2/a:b"],
        )

    def test_which_prefers_cam_ffmpeg_env(self):
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
            fake.write_text("", encoding="utf-8")
            with mock.patch.dict(os.environ, {"CAM_FFMPEG": str(fake)}, clear=False):
                self.assertEqual(server.which("ffmpeg"), str(fake))

    def test_labels_json_and_lines(self):
        self.assertEqual(
            server.root_labels(),
            {},
        )
        with mock.patch.dict(os.environ, {"CAM_ROOT_LABELS": json.dumps({"/videos": "共享目录"})}):
            self.assertEqual(server.root_labels(), {"/videos": "共享目录"})
        with mock.patch.dict(os.environ, {"CAM_ROOT_LABELS": "/videos=共享目录\n/nas/0|录像"}):
            self.assertEqual(server.root_labels(), {"/videos": "共享目录", "/nas/0": "录像"})

    def test_volume_label(self):
        self.assertEqual(server.volume_label("/vol1"), "存储空间1")
        self.assertEqual(server.volume_label("/vol12/"), "存储空间12")
        self.assertEqual(server.volume_label("/videos"), "/videos")

    def test_drives_and_path_allowed(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            a, b, c = base / "a", base / "b", base / "c"
            for p in (a, b, c):
                p.mkdir()
            (a / "sub").mkdir()
            env = {
                "CAM_ALLOWED_ROOTS": f"{a};{b}",
                "CAM_ROOT_LABELS": json.dumps({str(a): "录像A"}),
            }
            with mock.patch.dict(os.environ, env, clear=False):
                roots = server.configured_roots()
                self.assertEqual(roots, [str(a), str(b)])
                drives = server.list_drives()
                self.assertEqual([d["path"] for d in drives], [str(a), str(b)])
                self.assertEqual(drives[0]["name"], "录像A")
                self.assertTrue(drives[1]["name"])
                self.assertTrue(server.path_allowed(a / "sub"))
                self.assertTrue(server.path_allowed(str(a)))
                self.assertFalse(server.path_allowed(c))
                # .. 穿越回授权根之外必须被拒绝
                self.assertFalse(server.path_allowed(a / ".." / "c"))
                # 上传目录作为内部目录额外放行，但不显示在磁盘列表
                cache = base / "cache"
                upload = cache / "uploads" / "batch1"
                upload.mkdir(parents=True)
                self.assertTrue(server.path_allowed(upload, cache_dir=cache))
                self.assertTrue(server.is_upload_root(upload, cache))
                self.assertNotIn(str(upload), [d["path"] for d in drives])

    def test_no_roots_means_unrestricted(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {"CAM_ALLOWED_ROOTS": ""}, clear=False):
                self.assertEqual(server.configured_roots(), [])
                self.assertTrue(server.path_allowed(Path(td) / "anything"))


class SubdirListTest(unittest.TestCase):
    def test_filters_system_dirs_and_sorts_video_first(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            (base / "2026010101").mkdir()
            (base / "2026010101" / "20M13S_1.mp4").write_bytes(b"x" * 16)
            (base / "2026010102").mkdir()
            (base / "2026010102" / "readme.txt").write_text("x", encoding="utf-8")
            for name in (".hidden", "@eaDir", "lost+found"):
                (base / name).mkdir()
            items = server.list_subdirs(base)
            self.assertEqual([i["name"] for i in items], ["2026010101", "2026010102"])
            self.assertTrue(items[0]["video"])
            self.assertFalse(items[1]["video"])
            self.assertGreater(items[0]["mtime"], 0)


class EncoderDecodeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.enc = server.Encoder(Path(self.tmp.name), mode="cpu")
        self.enc.active = "vaapi"
        self.enc.device = "/dev/dri/renderD128"
        self.enc.hwdecode = True

    def tearDown(self):
        self.tmp.cleanup()

    def _index(self, cmd, *needles):
        return [cmd.index(n) for n in needles]

    def test_vaapi_hw_decode_args_before_input(self):
        cmd = self.enc._cmd("in.mp4", 1.0, 5.0)
        hw_i, in_i = self._index(cmd, "-hwaccel", "-i")
        self.assertLess(hw_i, in_i)
        self.assertEqual(cmd[hw_i + 1], "vaapi")
        self.assertIn("-hwaccel_device", cmd)
        self.assertIn("/dev/dri/renderD128", cmd)
        self.assertIn("h264_vaapi", cmd)
        self.assertEqual(self.enc.hw_attempts(), [True, False])

    def test_software_decode_and_disabled(self):
        cmd = self.enc._cmd("in.mp4", None, None, hw=False)
        self.assertNotIn("-hwaccel", cmd)
        self.enc.hwdecode = False
        self.assertNotIn("-hwaccel", self.enc._cmd("in.mp4", None, None))
        self.assertEqual(self.enc.hw_attempts(), [False])

    def test_qsv_and_nvenc_decode_args(self):
        self.enc.active = "qsv"
        self.assertEqual(self.enc.decode_args(), ["-hwaccel", "qsv"])
        self.enc.active = "nvenc"
        self.assertEqual(self.enc.decode_args(), ["-hwaccel", "cuda"])
        self.enc.active = "cpu"
        self.assertEqual(self.enc.decode_args(), [])
        self.assertEqual(self.enc.hw_attempts(), [False])

    def test_info_reports_hwdecode(self):
        info = self.enc.info()
        self.assertTrue(info["hwdecode"])
        self.assertTrue(info["hwdecodeEnabled"])
        self.enc.hwdecode = False
        self.assertFalse(self.enc.info()["hwdecode"])

    def test_cli_flags(self):
        p = server.build_parser()
        self.assertIsNone(p.parse_args([]).hwdecode)
        self.assertFalse(p.parse_args(["--no-hwdecode"]).hwdecode)
        self.assertTrue(p.parse_args(["--hwdecode"]).hwdecode)


class AppRestrictionTest(unittest.TestCase):
    def test_set_root_rejects_unauthorized_and_status_filters(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            allowed = base / "allowed"
            other = base / "other"
            cache = base / "cache"
            allowed.mkdir()
            other.mkdir()
            cache.mkdir()
            with mock.patch.dict(os.environ, {"CAM_ALLOWED_ROOTS": str(allowed)}, clear=False):
                app = server.App(cache, 720, 15, 26, 1, encoder_mode="cpu")
                with self.assertRaises(PermissionError):
                    app.set_root(other, wait=True)
                res = app.set_root(allowed, wait=True)
                self.assertEqual(Path(res["root"]), allowed)
                self.assertFalse(res["scanning"])
                self.assertEqual(Path(app.status()["root"]), allowed)
                app.recent = [str(allowed), str(other)]
                self.assertEqual(app.status()["recent"], [str(allowed)])


class CacheValidationTest(unittest.TestCase):
    @staticmethod
    def _box(typ: bytes, payload: bytes) -> bytes:
        return (len(payload) + 8).to_bytes(4, "big") + typ + payload

    def test_accepts_complete_faststart_mp4(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "ok.mp4"
            data = (self._box(b"ftyp", b"isom" + b"\0" * 16)
                    + self._box(b"moov", b"\0" * 64)
                    + self._box(b"mdat", b"\0" * 5000))
            p.write_bytes(data)
            self.assertTrue(server.mp4_cache_valid(p))

    def test_rejects_missing_moov_and_truncated_mdat(self):
        with tempfile.TemporaryDirectory() as td:
            no_moov = Path(td) / "no_moov.mp4"
            no_moov.write_bytes(self._box(b"ftyp", b"isom" + b"\0" * 16)
                                + self._box(b"mdat", b"\0" * 5000))
            self.assertFalse(server.mp4_cache_valid(no_moov))
            truncated = Path(td) / "truncated.mp4"
            truncated.write_bytes(self._box(b"ftyp", b"isom" + b"\0" * 16)
                                  + self._box(b"moov", b"\0" * 64)
                                  + (9000).to_bytes(4, "big") + b"mdat" + b"\0" * 100)
            self.assertFalse(server.mp4_cache_valid(truncated))
            self.assertFalse(server.mp4_cache_valid(Path(td) / "missing.mp4"))


class StreamChunkTest(unittest.TestCase):
    def test_read_chunk_uses_nonblocking_read1(self):
        class Pipe:
            def __init__(self):
                self.calls = []

            def read1(self, n):
                self.calls.append(n)
                return b"head"

            def read(self, n):  # pragma: no cover - 调用到就说明又退回阻塞读取
                raise AssertionError("不能用 read(n)，会等缓冲区凑满")

        pipe = Pipe()
        self.assertEqual(server.Encoder.read_chunk(pipe, 16384), b"head")
        self.assertEqual(pipe.calls, [16384])

    def test_open_stream_returns_partial_first_chunk(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        enc = server.Encoder(Path(tmp.name), mode="cpu")
        enc.active = "cpu"
        enc.hwdecode = False

        class Pipe:
            def __init__(self):
                self.done = False

            def read1(self, n):
                if self.done:
                    return b""
                self.done = True
                return b"fmp4-header"

            def read(self, n):  # pragma: no cover
                raise AssertionError("open_stream 必须用 read1 探测首块")

        class Proc:
            def __init__(self):
                self.stdout = Pipe()
                self.killed = False

            def poll(self):
                return None

            def kill(self):
                self.killed = True

            def wait(self, timeout=None):
                return 0

        proc = Proc()
        with mock.patch.object(enc, "stream", return_value=proc):
            got, first, used_hw = enc.open_stream("in.mp4", 0.0, 5.0, height=360)
        self.assertIs(got, proc)
        self.assertEqual(first, b"fmp4-header")
        self.assertFalse(used_hw)
        self.assertFalse(proc.killed)


if __name__ == "__main__":
    unittest.main()