#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Xiaomi Camera Viewer
====================

把摄像头导出的碎片录像（每分钟一个 mp4；已实测小米摄像头，其他品牌目录结构与
命名规则相同理论上同样适用）整合成一台可按时间轴回放的监控台：选日期、拖时间轴、跨片段连播。

    python server.py --root "J:/xiaomi_camera_videos"

依赖：Python 3.9+ 与系统 ffmpeg / ffprobe，其余零依赖。

为什么要在服务端转码
--------------------
米家这批录像用 HEVC(H.265) + G.711 a-law 音频，Chrome/Edge 默认两项都解不了。
服务端用 x264 实时转成 H.264 + AAC 再喂给浏览器，同时把转好的片段缓存到
本地磁盘，第二次播放即可直接 Range 读取、精确拖动。

缓存为什么不放在录像目录
------------------------
录像通常放在 NAS 或写满的存储卡上，既慢又可能没有剩余空间。
默认写入用户本地缓存目录，并带容量上限（LRU 淘汰）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import queue
import re
import shutil
import socket
import socketserver
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import uuid
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "2.2.4"


def base_path() -> str:
    """统一网关子路径前缀（如 /app/cam-viewer）；独立运行时为空。"""
    raw = os.environ.get("CAM_BASE_PATH", "").strip()
    if not raw or raw == "/":
        return ""
    return "/" + raw.strip("/")


def strip_base_path(path: str) -> str:
    base = base_path()
    if base and (path == base or path.startswith(base + "/")):
        return path[len(base):] or "/"
    return path


if hasattr(socketserver, "UnixStreamServer"):
    class ThreadingUnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        """通过 Unix Socket 接入飞牛统一网关，不监听任何网络端口。"""
        daemon_threads = True
        allow_reuse_address = True
        server_name = "localhost"
        server_port = 0
else:  # Windows 本地开发没有 AF_UNIX，服务仍可用 TCP 方式运行
    ThreadingUnixHTTPServer = None

# 米家 SD 卡文件名：<当天小时>H? 实际为 <分钟内分钟>M<秒>S_<unix 起始时间戳>.mp4
NAME_RE = re.compile(r"^(\d{1,3})M(\d{1,2})S_(\d{9,11})\.mp4$", re.I)

if getattr(sys, "frozen", False):
    # PyInstaller onefile：web 资源随包解压到 _MEIPASS
    WEB_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent)) / "web"
else:
    WEB_DIR = Path(__file__).resolve().parent / "web"
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


# --------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------

FFMPEG_CANDIDATES = (
    "/usr/trim/lib/mediasrv/ffmpeg",
    "/usr/trim/bin/ffmpeg",
    "/usr/bin/ffmpeg",
    "/usr/local/bin/ffmpeg",
    "/opt/ffmpeg/bin/ffmpeg",
)
FFPROBE_CANDIDATES = (
    "/usr/trim/lib/mediasrv/ffprobe",
    "/usr/trim/bin/ffprobe",
    "/usr/bin/ffprobe",
    "/usr/local/bin/ffprobe",
    "/opt/ffmpeg/bin/ffprobe",
)


def _executable_file(path) -> bool:
    try:
        p = Path(path)
        return p.is_file() and (os.name == "nt" or os.access(p, os.X_OK))
    except OSError:
        return False


def which(name: str) -> str | None:
    # 显式指定 ffmpeg / ffprobe（飞牛 fnOS 原生运行、或自定义安装位置）
    env_keys = {
        "ffmpeg": ("CAM_FFMPEG", "PM_FFMPEG"),
        "ffprobe": ("CAM_FFPROBE", "PM_FFPROBE"),
    }.get(name, ())
    for key in env_keys:
        configured = os.environ.get(key, "").strip()
        if configured and _executable_file(configured):
            return configured
    if name == "ffprobe":
        ffmpeg_env = (os.environ.get("CAM_FFMPEG") or os.environ.get("PM_FFMPEG") or "").strip()
        if ffmpeg_env:
            sibling = Path(ffmpeg_env).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
            if _executable_file(sibling):
                return str(sibling)
    p = shutil.which(name)
    if p:
        return p
    if os.name == "nt":
        for cand in (f"{name}.exe", f"{name}.bat", f"{name}.cmd"):
            p = shutil.which(cand)
            if p:
                return p
    # 飞牛 fnOS：影视服务内置 ffmpeg，通常不在 PATH；原生 fpk 运行时直接复用
    candidates = FFMPEG_CANDIDATES if name == "ffmpeg" else FFPROBE_CANDIDATES
    for cand in candidates:
        if _executable_file(cand):
            return cand
    # ffprobe 不在同目录 / PATH 时，再试着找 ffmpeg 同目录的 ffprobe
    if name == "ffprobe":
        ffmpeg_path = which("ffmpeg")
        if ffmpeg_path:
            sibling = Path(ffmpeg_path).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
            if _executable_file(sibling):
                return str(sibling)
    # 打包成 exe 后：允许把 ffmpeg.exe / ffprobe.exe 放在程序同目录
    if getattr(sys, "frozen", False):
        for cand in (f"{name}.exe", name):
            p = Path(sys.executable).resolve().parent / cand
            if p.is_file():
                return str(p)
    return None


FFMPEG = which("ffmpeg")
FFPROBE = which("ffprobe")


# ---- 授权目录（fnOS「可访问文件」授权 / 容器内挂载收口）----

def split_allowed_paths(raw: str) -> list[str]:
    """解析授权目录：兼容冒号 / 分号 / 逗号 / 换行分隔与 JSON 数组格式。"""
    text = (raw or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                out: list[str] = []
                for item in parsed:
                    # JSON 数组里每一项就是完整路径，不再按逗号 / 分号拆分
                    if isinstance(item, str) and item.strip():
                        out.append(item.strip())
                return out
        except ValueError:
            pass
    # Windows 上冒号要保留给盘符（C:\...），其余分隔符照常拆分
    pattern = r"[\r\n;,]+" if os.name == "nt" else r"[\r\n,;:]+"
    items: list[str] = []
    for part in re.split(pattern, text):
        cleaned = part.strip().strip("[]\"'").strip()
        if cleaned:
            items.append(cleaned)
    return items


def _norm_real(path) -> str:
    text = os.path.expanduser(str(path))
    try:
        return os.path.normcase(os.path.realpath(text))
    except OSError:
        return os.path.normcase(os.path.abspath(text))


def _path_under(target, root) -> bool:
    t, r = _norm_real(target), _norm_real(root)
    if t == r:
        return True
    return t.startswith(r.rstrip(os.sep) + os.sep)


def configured_roots() -> list[str]:
    """CAM_ALLOWED_ROOTS 指定的可访问根目录；空表示不限制（本机/普通 Docker）。

    每次调用重新读取环境变量，测试或运行期修改后立即生效。
    """
    raw = os.environ.get("CAM_ALLOWED_ROOTS", "").strip()
    if not raw:
        return []
    roots: list[str] = []
    for item in split_allowed_paths(raw):
        if not os.path.isabs(item):
            continue
        try:
            if not os.path.isdir(item):
                continue
        except OSError:
            continue
        norm = os.path.normpath(item)
        if norm not in roots:
            roots.append(norm)
    return roots


def root_labels() -> dict[str, str]:
    """CAM_ROOT_LABELS：JSON 对象或 `路径=名称` 行，给授权目录起展示名。"""
    raw = os.environ.get("CAM_ROOT_LABELS", "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if str(v).strip()}
    except ValueError:
        pass
    out: dict[str, str] = {}
    for line in raw.splitlines():
        for sep in ("=", "|", "\t"):
            if sep in line:
                k, v = line.split(sep, 1)
                if k.strip() and v.strip():
                    out[k.strip()] = v.strip()
                break
    return out


def path_allowed(path, cache_dir=None, include_uploads: bool = True) -> bool:
    """授权目录配置存在时，只允许授权根及其子目录；内部上传目录额外放行。"""
    roots = configured_roots()
    if not roots:
        return True
    if any(_path_under(path, root) for root in roots):
        return True
    if include_uploads and cache_dir is not None:
        upload_root = Path(cache_dir) / "uploads"
        if _path_under(path, upload_root):
            return True
    return False


def is_upload_root(path, cache_dir) -> bool:
    if cache_dir is None:
        return False
    upload_root = Path(cache_dir) / "uploads"
    return _path_under(path, upload_root)


def volume_label(path: str) -> str:
    """Linux /volN 挂载点显示成「存储空间N」，与 fnOS 文件管理器一致。"""
    m = re.fullmatch(r"/vol(\d+)/?", str(path or ""))
    return f"存储空间{m.group(1)}" if m else str(path or "")


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def dir_writable(path) -> bool:
    """实际尝试创建并删除一个隐藏探针文件，确认应用对该目录有读写权限。"""
    p = Path(path)
    try:
        if not p.is_dir():
            return False
        probe = p / f".cam-viewer-write-test-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        with open(probe, "wb") as f:
            f.write(b"ok")
        try:
            probe.unlink()
        except OSError:
            return False
        return True
    except OSError:
        return False


def _safe_camera_name(text) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(text or "")).strip(" .")[:80]


_DATE_BUCKET_RE = re.compile(
    r"^(?:\d{8}(?:\d{2}){0,2}|\d{4}[-_.]\d{2}[-_.]\d{2}(?:[-_. ]?\d{2}(?:[-_.:]?\d{2})?)?)$"
)
_SCAN_SKIP_DIRS = (".git", "node_modules", "#recycle", "@eaDir", ".cam-viewer-recycle", ".cam-viewer-tmp")


def _looks_like_date_bucket(name: str) -> bool:
    """判断一级子文件夹名是不是日期/小时分桶（如 2026120622、2026_12_06）。"""
    return bool(_DATE_BUCKET_RE.match(str(name or "").strip()))


def _is_single_camera_root(root) -> bool:
    """扫描根目录本身就是一个摄像头目录时返回 True。

    常见两种情况：根目录里直接放着 mp4；或者根目录下几乎全是日期/小时分桶
    （如 b88880054a3f/2026120622/xxx.mp4）。这时根目录整体算作一个摄像头，
    不能把每个日期文件夹都误当成独立摄像头。
    """
    try:
        entries = list(os.scandir(root))
    except OSError:
        return False
    dirs: list[str] = []
    for e in entries:
        try:
            if e.is_file(follow_symlinks=False):
                if e.name.lower().endswith(".mp4"):
                    return True
            elif e.is_dir(follow_symlinks=False):
                if e.name in _SCAN_SKIP_DIRS or e.name.startswith("."):
                    continue
                dirs.append(e.name)
        except OSError:
            continue
    if not dirs:
        return False
    date_n = sum(1 for n in dirs if _looks_like_date_bucket(n))
    return date_n > 0 and (date_n == len(dirs) or (date_n >= 3 and date_n / len(dirs) >= 0.8))


def _root_camera_name(root_str: str) -> str:
    name = os.path.basename(os.path.normpath(str(root_str or "")))
    return _safe_camera_name(name) or "default"


def _safe_new_folder_name(text) -> str:
    name = str(text or "").strip()
    if not name:
        raise ValueError("请填写新文件夹名称")
    if name in (".", "..") or name.startswith("."):
        raise ValueError("文件夹名称不能以 . 开头")
    if re.search(r'[<>:"/\\|?*\x00-\x1f]', name):
        raise ValueError('文件夹名称不能包含 \\ / : * ? " < > | 等字符')
    if len(name) > 80:
        raise ValueError("文件夹名称不能超过 80 个字符")
    return name


def local_now_info() -> dict:
    """服务进程当前本地时间与时区，用于让用户确认定时任务按哪个时区执行。"""
    now = datetime.now().astimezone()
    off = now.utcoffset()
    total_min = int(off.total_seconds() // 60) if off is not None else 0
    sign = "+" if total_min >= 0 else "-"
    total_min = abs(total_min)
    tz_offset = f"UTC{sign}{total_min // 60:02d}:{total_min % 60:02d}"
    tz_name = os.environ.get("TZ") or time.tzname[time.localtime().tm_isdst] or tz_offset
    return {
        "epoch": int(time.time()),
        "text": now.strftime("%Y-%m-%d %H:%M:%S"),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M"),
        "tz": tz_offset,
        "tz_name": tz_name,
    }


def default_cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME")
    if base:
        return Path(base) / "XiaomiCamViewer" / "cache"
    return Path.home() / ".cache" / "xiaomi-camera-viewer"


def free_bytes(path: Path) -> int:
    """目标目录可能还不存在，向上找到最近的已存在父目录再问。"""
    p = Path(path)
    for _ in range(32):
        if p.exists():
            break
        if p.parent == p:
            return -1
        p = p.parent
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return -1


def lan_addresses(port: int) -> list[str]:
    """本机在局域网里可能被访问到的地址。

    Windows 上会混进 WSL / Hyper-V / VMware 的虚拟网卡，它们的特征是私网地址
    且末位为 .1，直接过滤掉；剩下的把默认出口网卡排最前。
    """
    ips: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and ip != "0.0.0.0":
                ips.add(ip)
    except OSError:
        pass

    primary = None
    for probe in ("223.5.5.5", "8.8.8.8"):     # 兜底：取默认出口网卡的地址
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.settimeout(0.3)
            sock.connect((probe, 53))
            primary = sock.getsockname()[0]
            ips.add(primary)
            break
        except OSError:
            continue
        finally:
            sock.close()

    def private(ip: str) -> bool:
        return (ip.startswith("192.168.") or ip.startswith("10.")
                or (ip.startswith("172.") and 16 <= int(ip.split(".")[1] or 0) <= 31))

    def bogus(ip: str) -> bool:
        # 198.18.0.0/15 是 Clash 之类 TUN 代理的假地址，169.254 是链路本地，都对端连不上
        return (ip.startswith("198.18.") or ip.startswith("198.19.")
                or ip.startswith("169.254."))

    ips = {ip for ip in ips if not bogus(ip)}
    if primary and bogus(primary):
        primary = None

    real = {ip for ip in ips if not (private(ip) and ip.endswith(".1"))}
    if real:
        ips = real

    def rank(ip: str) -> tuple:
        if ip == primary:
            return (0, ip)
        if ip.startswith("192.168."):
            return (1, ip)
        if ip.startswith("10."):
            return (2, ip)
        if ip.startswith("172."):
            return (4, ip)
        return (3, ip)                          # 100.x 这类 Tailscale / 其他虚拟网卡

    return [f"http://{ip}:{port}/" for ip in sorted(ips, key=rank)]


def load_sources(dirpath: str) -> dict:
    """上传目录里的 sources.json：文件名 -> (起始秒, 时长)。

    手机上传的文件没有米家的 `<分>M<秒>S_<时间戳>` 命名，靠 mtime 排不出顺序，
    上传结束时按真实时长顺序写一份时间表，扫描时优先用它。
    """
    try:
        data = json.loads((Path(dirpath) / "sources.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, list):
        return {}
    out: dict[str, tuple[int, float]] = {}
    for item in data:
        try:
            out[str(item["name"])] = (int(item["start"]), float(item.get("dur") or 60.0))
        except (KeyError, TypeError, ValueError):
            continue
    return out


# ---- 配置文件：记住上次打开的文件夹 ----

def load_config(cache_dir: Path) -> dict:
    try:
        return json.loads((cache_dir / "config.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def save_config(cache_dir: Path, data: dict) -> None:
    try:
        (cache_dir / "config.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    except OSError:
        pass


EXPORT_KEEP_DAYS_DEFAULT = 3
EXPORT_KEEP_DAYS_MIN = 1
EXPORT_KEEP_DAYS_MAX = 30
EXPORT_MAX_RANGE_DAYS = 7
EXPORT_MAX_SEGMENTS = 5000
EXPORT_RECORD_LIMIT = 80


def norm_export_keep_days(raw, default: int = EXPORT_KEEP_DAYS_DEFAULT) -> int:
    """把导出文件保留天数规范化到 1~30 天；非法值回退默认值。"""
    try:
        n = int(float(raw))
    except (TypeError, ValueError):
        return int(default)
    if n < EXPORT_KEEP_DAYS_MIN or n > EXPORT_KEEP_DAYS_MAX:
        return int(default)
    return n


# ---- 应用日志：本地轮转保存，界面查看与导出前统一脱敏 ----

LOG_DIR_NAME = "logs"
LOG_FILE_NAME = "cam-viewer.log"
LOG_MAX_BYTES = 2 * 1024 * 1024
LOG_BACKUPS = 3
LOG_MEMORY_LINES = 1500
LOG_EXPORT_MAX_BYTES = 2 * 1024 * 1024
LOG_EXPORT_MAX_LINES = 5000
LOG_REDACT_NOTICE = (
    "日志在界面查看和普通日志导出时都会自动脱敏：隐藏目录路径、用户名、主机名、"
    "IP/MAC、邮箱、摄像头名称与令牌等敏感信息；如需分析问题，请导出包含配置和"
    "原始日志的诊断包（仅隐藏令牌、密码等密钥字段）。"
)
DIAG_LOG_NOTICE = (
    "诊断包包含完整配置、运行环境与原始日志，仅隐藏令牌、密码等密钥字段；"
    "仍含本地路径、摄像头名称、IP 等信息，请勿公开发布。"
)


class LogStore:
    """轻量本地日志：内存保留最近记录，同时写入可按大小轮转的文件。

    日志文件位于缓存目录的 logs/ 下；读取与导出都经过 redact_log_text，
    因此界面和下载到的日志不会包含原始路径、IP、摄像头名称等隐私信息。
    """

    def __init__(self, cache_dir: Path):
        self.dir = Path(cache_dir) / LOG_DIR_NAME
        self.path = self.dir / LOG_FILE_NAME
        self._lock = threading.Lock()
        self._ring: deque[str] = deque(maxlen=LOG_MEMORY_LINES)
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    @staticmethod
    def _stamp() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def _rotate_if_needed(self) -> None:
        try:
            size = self.path.stat().st_size
        except OSError:
            return
        if size < LOG_MAX_BYTES:
            return
        try:
            oldest = self.dir / f"{LOG_FILE_NAME}.{LOG_BACKUPS}"
            oldest.unlink(missing_ok=True)
            for i in range(LOG_BACKUPS - 1, 0, -1):
                src = self.dir / f"{LOG_FILE_NAME}.{i}"
                dst = self.dir / f"{LOG_FILE_NAME}.{i + 1}"
                if src.exists():
                    os.replace(src, dst)
            if self.path.exists():
                os.replace(self.path, self.dir / f"{LOG_FILE_NAME}.1")
        except OSError:
            pass
        try:
            self.path.touch(exist_ok=True)
        except OSError:
            pass

    def log(self, level: str, message) -> str:
        level = str(level or "INFO").upper()
        stamp = self._stamp()
        raw = str(message).replace("\r\n", "\n").replace("\r", "\n")
        parts = raw.split("\n") or [""]
        lines = [f"[{stamp}] [{level}] {part}" for part in parts]
        with self._lock:
            for line in lines:
                self._ring.append(line)
                try:
                    self.dir.mkdir(parents=True, exist_ok=True)
                    self._rotate_if_needed()
                    with open(self.path, "a", encoding="utf-8") as fp:
                        fp.write(line + "\n")
                except OSError:
                    pass
        return "\n".join(lines)

    def info(self, message) -> str:
        return self.log("INFO", message)

    def warn(self, message) -> str:
        return self.log("WARN", message)

    def error(self, message) -> str:
        return self.log("ERROR", message)

    def _tail(self, max_lines: int, max_bytes: int) -> list[str]:
        max_lines = max(1, int(max_lines))
        max_bytes = max(1024, int(max_bytes))
        with self._lock:
            fallback = list(self._ring)[-max_lines:]
        try:
            with open(self.path, "rb") as fp:
                fp.seek(0, os.SEEK_END)
                size = fp.tell()
                start = max(0, size - max_bytes)
                fp.seek(start)
                data = fp.read()
            text = data.decode("utf-8", "replace")
            if start > 0:
                nl = text.find("\n")
                if nl >= 0:
                    text = text[nl + 1:]
            lines = [ln for ln in text.splitlines() if ln.strip()]
            if lines:
                return lines[-max_lines:]
        except OSError:
            pass
        return fallback

    def recent(self, limit: int = 200) -> list[str]:
        return self._tail(limit, LOG_EXPORT_MAX_BYTES)

    def export_lines(self) -> list[str]:
        return self._tail(LOG_EXPORT_MAX_LINES, LOG_EXPORT_MAX_BYTES)

    def file_size(self) -> int:
        try:
            return self.path.stat().st_size
        except OSError:
            return 0


def _log_redaction_context(app=None) -> dict:
    """收集当前实例相关的敏感字面量，供日志脱敏使用。"""
    paths: list[str] = []
    cameras: list[str] = []
    hosts: list[str] = []

    def add_path(raw):
        if not raw:
            return
        try:
            text = str(raw).strip()
            norm = os.path.normpath(text)
        except Exception:
            return
        for v in (text, norm):
            if len(v) >= 3 and v not in paths:
                paths.append(v)
                escaped = json.dumps(v)[1:-1]
                if escaped not in paths:
                    paths.append(escaped)

    def add_cam(raw):
        name = str(raw or "").strip()
        if len(name) < 2:
            return
        if name.isdigit():
            return
        if name in ("摄像头", "目录", "主机", "用户", "路径", "已脱敏", "日志", "录像",
                    "camera", "cam", "default", "main"):
            return
        if name not in cameras:
            cameras.append(name)

    try:
        for p in configured_roots():
            add_path(p)
    except Exception:
        pass
    if app is not None:
        try:
            add_path(app.root)
            add_path(app.cache_dir)
            for entry in getattr(app, "recent", []) or []:
                add_path(entry)
            for entry in getattr(app, "linked_roots", []) or []:
                add_path(entry.get("path") if isinstance(entry, dict) else entry)
                if isinstance(entry, dict):
                    add_cam(entry.get("camera"))
            for entry in getattr(app, "camera_bindings", []) or []:
                if isinstance(entry, dict):
                    add_path(entry.get("path"))
                    add_cam(entry.get("camera"))
            idx = getattr(app, "index", None)
            if idx is not None:
                try:
                    with idx.lock:
                        for seg in idx.segs:
                            add_cam(getattr(seg, "cam", ""))
                            add_path(getattr(seg, "root", ""))
                except Exception:
                    pass
            mt = getattr(app, "maintenance", None)
            if mt is not None:
                try:
                    with mt.lock:
                        for cam in (mt.camera_configs or {}):
                            add_cam(cam)
                        for cfg in [mt.config, *(mt.camera_configs or {}).values()]:
                            dest = ((cfg or {}).get("migrate") or {}).get("dest")
                            add_path(dest)
                except Exception:
                    pass
        except Exception:
            pass
    try:
        host = socket.gethostname().strip()
        if len(host) >= 3 and host.lower() not in ("localhost", "localhost.localdomain"):
            hosts.append(host)
    except Exception:
        pass
    paths = sorted(set(paths), key=len, reverse=True)
    cameras = sorted(set(cameras), key=len, reverse=True)
    hosts = sorted(set(hosts), key=len, reverse=True)
    return {"paths": paths, "cameras": cameras, "hosts": hosts}


_IPV4_RE = re.compile(
    r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}"
    r"(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"
)
_MAC_RE = re.compile(r"(?<![0-9A-Fa-f:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_WIN_PATH_RE = re.compile(r'(?<![A-Za-z0-9])[A-Za-z]:\\[^\s"\'<>，。；）)\]}]+')
_WIN_ESCAPED_PATH_RE = re.compile(
    r'(?<![A-Za-z0-9])[A-Za-z]:\\\\(?:[^"\\\s]|\\[^"\\\s])*')
_POSIX_PATH_RE = re.compile(
    r'(?<![A-Za-z0-9:/])/(?!(?:api|static|assets)(?:/|$|\?|"|[\'<>）)\]]))'
    r'[^\s"\'<>，。；）)\]}]+'
)


def redact_log_text(text: str, app=None) -> str:
    """对日志文本做脱敏。规则保守可靠，保证导出的日志可安全发给他人排查。"""
    s = str(text or "")
    if not s:
        return ""
    ctx = _log_redaction_context(app)
    for lit in ctx["paths"]:
        s = s.replace(lit, "<本地路径>")
    for host in ctx["hosts"]:
        s = s.replace(host, "<主机>")
    # 用户目录、UNC 主机名
    s = re.sub(r'(?i)([A-Za-z]:\\Users\\)[^\\\s"\'<>]+', r'\1<用户>', s)
    s = re.sub(r'(/(?:home|Users)/)[^/\s"\'<>]+', r'\1<用户>', s)
    s = re.sub(r'\\\\[^\\\s"\'<>]+\\', r'\\\\<主机>\\', s)
    # 其余常见数据盘/用户目录绝对路径（保留 /api/、/static/ 等接口路径用于排错）
    s = _WIN_ESCAPED_PATH_RE.sub("<本地路径>", s)
    s = _WIN_PATH_RE.sub("<本地路径>", s)
    s = _POSIX_PATH_RE.sub("<本地路径>", s)
    # 结构化摄像头字段与常见中文写法
    s = re.sub(r'("camera"\s*:\s*")[^"]*(")', r'\1<摄像头>\2', s)
    s = re.sub(r'(?i)\bcamera=([^\s,;，]+)', 'camera=<摄像头>', s)
    s = re.sub(r'摄像头「[^」]*」', '摄像头「<摄像头>」', s)
    for cam in ctx["cameras"]:
        s = s.replace(cam, "<摄像头>")
    # 网络与账号隐私
    s = _MAC_RE.sub("<MAC>", s)
    s = _IPV4_RE.sub("<IP>", s)
    s = _EMAIL_RE.sub("<邮箱>", s)
    # 令牌、密码与 URL 查询参数值
    s = re.sub(r'(?i)(authorization\s*[:=]\s*(?:bearer|basic)\s+)[^\s,;]+', r'\1<已脱敏>', s)
    s = re.sub(r'(?i)\bbearer\s+[A-Za-z0-9._~+/-]+=*', 'Bearer <已脱敏>', s)
    s = re.sub(
        r'(?i)(["\']?(?:password|passwd|pwd|token|secret|api[_-]?key|cookie|session)["\']?'
        r'\s*[:=]\s*["\']?)([^\s,;&"\'<>]+)',
        r'\1<已脱敏>', s)
    s = re.sub(r'([?&][A-Za-z0-9_.-]+)=([^&\s"\'<>]+)', r'\1=<已脱敏>', s)
    return s


def redact_log_secrets(text: str) -> str:
    """仅隐藏令牌、密码、Cookie 等密钥字段，保留路径/摄像头/IP 供本地排障。"""
    s = str(text or "")
    if not s:
        return ""
    s = re.sub(r'(?i)(authorization\s*[:=]\s*(?:bearer|basic)\s+)[^\s,;]+', r'\1<已脱敏>', s)
    s = re.sub(r'(?i)\bbearer\s+[A-Za-z0-9._~+/-]+=*', 'Bearer <已脱敏>', s)
    s = re.sub(
        r'(?i)(["\']?(?:password|passwd|pwd|token|secret|api[_-]?key|cookie|session)["\']?'
        r'\s*[:=]\s*["\']?)([^\s,;&"\'<>]+)',
        r'\1<已脱敏>', s)
    s = re.sub(r'([?&][A-Za-z0-9_.-]+)=([^&\s"\'<>]+)', r'\1=<已脱敏>', s)
    return s


def build_log_export(app) -> tuple[str, str]:
    now = datetime.now()
    lines = app.logs.export_lines()
    redacted = redact_log_text("\n".join(lines), app).splitlines()
    header = [
        "摄像头回放台日志（已脱敏）",
        f"版本: {VERSION}",
        f"导出时间: {now.strftime('%Y-%m-%d %H:%M:%S')}",
        f"系统: {platform.system()} {platform.release()} / Python {sys.version_info.major}.{sys.version_info.minor}",
        f"脱敏说明: {LOG_REDACT_NOTICE}",
        "-" * 60,
    ]
    body = header + redacted[-LOG_EXPORT_MAX_LINES:]
    filename = f"cam-viewer-logs-{now.strftime('%Y%m%d-%H%M%S')}.txt"
    return "\n".join(body) + "\n", filename


# ffmpeg 中常见的硬件解码器命名后缀（Rockchip RKMPP、V4L2 M2M、NVIDIA、Intel 等）
HW_DECODER_SUFFIX_RE = re.compile(
    r"(?:_rkmpp|_v4l2m2m|_cuvid|_qsv|_vaapi|_vdpau|_mediacodec|_videotoolbox|"
    r"_dxva2|_d3d11va|_d3d12va|_amf|_mmal|_omx|_vulkan)$", re.I)
HW_DECODER_LINE_RE = re.compile(r"^\s*V[.A-Z]{5}\s+(\S+)(?:\s|$)")


def probe_ffmpeg_hw_decoders(ffmpeg: str | None = None, timeout: float = 6.0) -> dict:
    """探测当前 ffmpeg 编译内置的硬件解码能力（用于诊断包，不改变运行时解码路径）。

    返回 -hwaccels 支持的加速方式（如 vaapi / qsv / rkmpp）和 -decoders 中带硬件后缀的解码器
    （如 h264_rkmpp / h264_v4l2m2m）。这里只反映 ffmpeg 本身支持什么，设备与驱动是否真正可用
    还需结合运行环境判断。
    """
    exe = FFMPEG if ffmpeg is None else ffmpeg
    result = {"available": False, "hwaccels": [], "decoders": [], "error": ""}
    if not exe:
        result["error"] = "未找到 ffmpeg"
        return result

    def run(args: list[str]):
        return subprocess.run(
            [exe, "-hide_banner", *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW, timeout=timeout)

    errors = []
    try:
        r = run(["-hwaccels"])
        if r.returncode == 0:
            lines = (r.stdout or "").splitlines()
            started = False
            for line in lines:
                s = line.strip()
                if "Hardware acceleration methods" in s:
                    started = True
                    continue
                if not started or not s:
                    continue
                if re.fullmatch(r"[A-Za-z0-9_+-]+", s) and s not in result["hwaccels"]:
                    result["hwaccels"].append(s)
        else:
            errors.append(f"ffmpeg -hwaccels 退出码 {r.returncode}")
    except (OSError, subprocess.SubprocessError) as exc:
        errors.append(f"-hwaccels 执行失败：{type(exc).__name__}")

    try:
        r = run(["-decoders"])
        if r.returncode == 0:
            in_list = False
            for line in (r.stdout or "").splitlines():
                if line.strip() == "------":
                    in_list = True
                    continue
                if not in_list:
                    continue
                m = HW_DECODER_LINE_RE.match(line)
                if not m:
                    continue
                name = m.group(1)
                if HW_DECODER_SUFFIX_RE.search(name) and name not in result["decoders"]:
                    result["decoders"].append(name)
        else:
            errors.append(f"ffmpeg -decoders 退出码 {r.returncode}")
    except (OSError, subprocess.SubprocessError) as exc:
        errors.append(f"-decoders 执行失败：{type(exc).__name__}")

    result["available"] = bool(result["hwaccels"] or result["decoders"])
    if errors and not result["available"]:
        result["error"] = "；".join(errors)
    return result


def build_diagnostics_export(app) -> tuple[dict, str]:
    """生成可直接分析问题的诊断包：完整配置 + 运行环境 + 原始日志（仅隐藏密钥）。"""
    now = datetime.now()
    raw_lines = app.logs.export_lines()
    log_text = redact_log_secrets("\n".join(raw_lines))
    cfg_payload = app.export_config()
    runtime = {
        "version": VERSION,
        "os": f"{platform.system()} {platform.release()}",
        "platform": platform.platform(),
        "python": platform.python_version(),
        "ffmpeg": FFMPEG,
        "ffprobe": FFPROBE,
        "ffmpeg_hw_decoders": probe_ffmpeg_hw_decoders(FFMPEG),
        "cache_dir": str(app.cache_dir),
        "export_dir": str(getattr(getattr(app, "exports", None), "dir", "")),
        "free_bytes_cache": free_bytes(Path(app.cache_dir)),
        "free_bytes_export": free_bytes(Path(getattr(getattr(app, "exports", None), "dir", app.cache_dir))),
        "timezone": list(time.tzname),
        "now": local_now_info(),
        "encoder": app.encoder.info(),
        "cache": app.encoder.cache_stats(),
        "hwdecode": bool(getattr(app.encoder, "hwdecode", False)),
        "root": str(app.root) if app.root else None,
        "root_allowed": bool(app.root_allowed()) if hasattr(app, "root_allowed") else False,
        "scanning": bool(app.scanning),
        "scan_error": str(app.scan_error or ""),
        "recent_roots": list(app.recent or []),
        "linked_roots": list(getattr(app, "linked_roots", []) or []),
        "camera_bindings": list(getattr(app, "camera_bindings", []) or []),
    }
    try:
        stats = app.index.stats() if (app.root_allowed() and app.index) else None
    except Exception:
        stats = None
    exports_state = None
    try:
        if getattr(app, "exports", None) is not None:
            exports_state = app.exports.state(cleanup=False)
    except Exception as exc:
        exports_state = {"error": f"{type(exc).__name__}: {exc}"}
    mt_summary = {}
    try:
        mt = getattr(app, "maintenance", None)
        if mt is not None:
            st = mt.api_state()
            mt_summary = {
                "running": st.get("running"),
                "history": (st.get("history") or [])[:20],
                "trash": st.get("trash"),
                "compressed": st.get("compressed"),
                "migrations": (st.get("migrations") or [])[:10],
                "config": st.get("config"),
            }
    except Exception as exc:
        mt_summary = {"error": f"{type(exc).__name__}: {exc}"}
    payload = {
        "app": "cam-viewer",
        "type": "diagnostics",
        "formatVersion": 1,
        "appVersion": VERSION,
        "exportedAt": now.astimezone().isoformat(timespec="seconds"),
        "notice": DIAG_LOG_NOTICE,
        "runtime": runtime,
        "config": cfg_payload.get("config"),
        "stats": stats,
        "export": exports_state,
        "maintenance": mt_summary,
        "logs": {
            "secretsRedactedOnly": True,
            "count": len(raw_lines),
            "notice": DIAG_LOG_NOTICE,
            "lines": log_text.splitlines() if log_text else [],
        },
    }
    filename = f"cam-viewer-diagnostics-{now.strftime('%Y%m%d-%H%M%S')}.json"
    return payload, filename


# ---- 目录浏览（给网页里的"选择文件夹"用）----

SKIP_DIRS = {
    "$RECYCLE.BIN", "System Volume Information", "Config.Msi",
    "Recovery", "Windows", "Program Files", "Program Files (x86)",
    "ProgramData", "$WinREAgent", "node_modules", "__pycache__",
}


# 服务器/容器里常见的一级挂载点；/proc/mounts 里的一堆系统挂载要排除掉
SYSTEM_MOUNT_HINTS = ("/videos", "/data", "/recordings", "/cache")
_SYS_MOUNT_PREFIX = (
    "/proc", "/sys", "/dev", "/run", "/tmp", "/etc", "/boot", "/usr",
    "/lib", "/lib64", "/bin", "/sbin", "/snap", "/var/lib", "/var/cache",
    "/var/log", "/var/run", "/var/tmp",
)


def list_drives() -> list[dict]:
    """列出盘符。Windows 走 GetLogicalDrives 位掩码，比逐个 exists() 快得多，
    也不会在掉线的映射盘上卡住。"""
    out: list[dict] = []
    roots = configured_roots()
    if roots:
        # 授权目录模式（fnOS fpk / CAM_ALLOWED_ROOTS）：只列出允许多选的目录，
        # 不把容器内 /、/videos、/cache 等目录交给前端。
        labels = root_labels()
        single = len(roots) == 1
        for root in roots:
            name = labels.get(root) or labels.get(os.path.normpath(root))
            if not name:
                name = "授权目录" if single else volume_label(os.path.basename(root) or root)
            out.append({"path": root, "name": name, "kind": "local"})
        return out
    if os.name == "nt":
        try:
            import ctypes
            mask = ctypes.windll.kernel32.GetLogicalDrives()
            for i, letter in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
                if not (mask >> i) & 1:
                    continue
                root = f"{letter}:\\"
                dtype = ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root))
                out.append({
                    "path": root,
                    "name": f"{letter}:",
                    # 2=可移动 3=本地 4=网络 5=光驱 6=RAM
                    "kind": {2: "removable", 3: "local", 4: "network",
                             5: "optical", 6: "ram"}.get(dtype, "other"),
                })
        except Exception:
            for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
                if os.path.exists(f"{letter}:\\"):
                    out.append({"path": f"{letter}:\\", "name": f"{letter}:", "kind": "other"})
    else:
        out.append({"path": "/", "name": "/", "kind": "local"})
        home = str(Path.home())
        out.append({"path": home, "name": "~", "kind": "local"})
        seen = {"/", home}
        for mnt in ("/mnt", "/media", "/Volumes"):
            try:
                for name in sorted(os.listdir(mnt)):
                    p = os.path.join(mnt, name)
                    if os.path.isdir(p) and p not in seen:
                        seen.add(p)
                        out.append({"path": p, "name": name, "kind": "local"})
            except OSError:
                pass
        # 容器里没有盘符，录像目录通常直接 bind mount 到 /videos、/data 这类一级路径。
        # 除了固定候选，再把 /proc/mounts 里非系统的挂载点列出来，页面里才有得选。
        for p in SYSTEM_MOUNT_HINTS + tuple(_linux_mount_points()):
            if p not in seen and os.path.isdir(p):
                seen.add(p)
                out.append({"path": p, "name": volume_label(p), "kind": "local"})
    return out


def _linux_mount_points(path: str = "/proc/mounts") -> list[str]:
    """读 /proc/mounts，返回看起来像"数据盘"的挂载点（最多三层深）。

    Docker 容器里 bind mount 进来的目录会出现在这里，用户就能在文件夹选择器
    里直接看到 /videos 之外自己挂的其它目录。
    """
    pts: list[str] = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fp:
            for line in fp:
                parts = line.split()
                if len(parts) < 2:
                    continue
                mp = parts[1].replace("\\040", " ").replace("\\011", "\t")
                if not mp.startswith("/") or mp == "/":
                    continue
                if any(mp == p or mp.startswith(p + "/") for p in _SYS_MOUNT_PREFIX):
                    continue
                if mp.count("/") > 3:
                    continue
                if mp not in pts:
                    pts.append(mp)
    except OSError:
        pass
    return sorted(pts)


def parent_of(path: Path) -> str | None:
    p = path.parent
    return str(p) if str(p) != str(path) else None


def list_subdirs(path: Path) -> list[dict]:
    """只列子目录，不做递归统计——网络盘上逐个扫描子目录会慢到无法使用。
    "含视频"标记共享一份 IO 预算，预算耗尽后不再探测（只是不显示标记，不影响使用）。"""
    items = []
    budget = [120]
    with os.scandir(path) as it:
        for e in it:
            try:
                if not e.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue
            name = e.name
            # 与 fnOS 文件管理器一致：跳过隐藏目录、@ 开头的系统目录与 lost+found
            if name.startswith((".", "@")) or name == "lost+found" or name in SKIP_DIRS:
                continue
            try:
                mtime = e.stat().st_mtime
            except OSError:
                mtime = 0
            has_video = _quick_has_mp4(e.path, 2, budget) if budget[0] > 0 else False
            try:
                writable = os.access(e.path, os.R_OK | os.W_OK | os.X_OK)
            except OSError:
                writable = False
            items.append({"name": name, "path": e.path, "video": has_video,
                          "mtime": int(mtime), "writable": bool(writable)})
    items.sort(key=lambda x: (not x["video"], x["name"].lower()))
    return items


def _quick_has_mp4(dirpath: str, depth: int = 3, budget: list | None = None) -> bool:
    """在有限的 IO 预算内判断这个目录树里有没有 mp4。

    米家是三层结构（根/摄像头ID/小时/*.mp4），所以至少要往下探三层；
    同时用 budget 限制总 scandir 次数，避免在盘符根目录上扫全盘。
    """
    if budget is None:
        budget = [24]
    if depth < 0 or budget[0] <= 0:
        return False
    subdirs: list[str] = []
    try:
        with os.scandir(dirpath) as it:
            for e in it:
                budget[0] -= 1
                if budget[0] <= 0:
                    break
                if e.name.lower().endswith(".mp4"):
                    return True
                try:
                    if e.is_dir(follow_symlinks=False):
                        subdirs.append(e.path)
                except OSError:
                    continue
                if len(subdirs) >= 6:
                    break
    except OSError:
        return False
    for p in subdirs:
        if _quick_has_mp4(p, depth - 1, budget):
            return True
    return False


def parse_rel_time(text: str) -> int | None:
    """'16:20' / '16:20:13' -> 当天秒偏移。"""
    if not text:
        return None
    try:
        nums = [int(p) for p in text.strip().split(":")]
    except ValueError:
        return None
    if len(nums) == 3:
        h, m, s = nums
    elif len(nums) == 2:
        h, m = nums
        s = 0
    elif len(nums) == 1:
        h, m, s = nums[0], 0, 0
    else:
        return None
    if not (0 <= h < 24 and 0 <= m < 60 and 0 <= s < 60):
        return None
    return h * 3600 + m * 60 + s


# --------------------------------------------------------------------------
# 索引
# --------------------------------------------------------------------------

class Segment:
    __slots__ = ("sid", "uid", "cam", "path", "start", "size", "dur", "day", "rel",
                 "sub", "root")

    def __init__(self, sid: str, cam: str, path: str, start: int, size: int, dur: float,
                 root: str = "", sub: str | None = None):
        self.sid = sid            # 相对路径（关联目录带 @hash 前缀），用于接口定位
        self.uid = os.path.normcase(path)   # 绝对路径，用于缓存键（换目录也不会撞）
        self.cam = cam
        self.path = path
        self.root = root          # 所属扫描根目录，用于迁移/清理定位
        self.sub = sub if sub is not None else sid   # 相对所属扫描根的路径
        self.start = start
        self.size = size
        self.dur = dur
        dt = datetime.fromtimestamp(start)
        self.day = dt.strftime("%Y-%m-%d")
        self.rel = dt.hour * 3600 + dt.minute * 60 + dt.second

    def api(self) -> dict:
        return {"id": self.sid, "s": self.rel, "t": round(self.dur, 2),
                "sz": self.size, "cam": self.cam}


class Index:
    """扫描录像目录并在内存中建立按日期分组的索引。

    慢速网络盘上逐次 os.path.getsize 每次要几十毫秒，上万文件会卡到不可用；
    这里统一用 os.scandir 的 DirEntry.stat()，它复用目录枚举时已有的元数据。
    """

    def __init__(self, root: Path, cache_dir: Path, linked_roots=None, camera_bindings=None):
        self.root = Path(root)
        self.cache_dir = cache_dir
        self.linked_roots = [dict(x) for x in (linked_roots or [])]
        self.camera_bindings = [dict(x) for x in (camera_bindings or [])]
        self.lock = threading.RLock()
        self.segs: list[Segment] = []
        self.by_id: dict[str, Segment] = {}
        self.by_day: dict[str, list[Segment]] = {}
        self.durations: dict[str, float] = {}
        self.cams: list[str] = []
        self.cam_stats: dict[str, dict] = {}
        self.skipped = 0
        self.scan_seconds = 0.0
        self.progress = 0          # 已遍历的文件数，供前端显示扫描进度
        self._load_durations()

    @property
    def _dur_file(self) -> Path:
        return self.cache_dir / "durations.json"

    def _load_durations(self) -> None:
        try:
            self.durations = json.loads(self._dur_file.read_text("utf-8"))
        except (OSError, ValueError):
            self.durations = {}

    def _save_durations(self) -> None:
        try:
            self._dur_file.write_text(json.dumps(self.durations), "utf-8")
        except OSError:
            pass

    def remember_duration(self, sid: str, dur: float) -> None:
        with self.lock:
            if abs(self.durations.get(sid, -1) - dur) < 0.05:
                return
            self.durations[sid] = round(dur, 3)
            seg = self.by_id.get(sid)
            if seg:
                seg.dur = dur
            self._save_durations()

    def refresh(self) -> None:
        t0 = time.time()
        segs: list[Segment] = []
        skipped = 0
        cams: set[str] = set()
        self.progress = 0

        scans: list[tuple[Path, str, str]] = [(self.root, "", "")]
        for ent in self.linked_roots:
            p = str(ent.get("path") or "").strip()
            if not p:
                continue
            tag = hashlib.sha1(os.path.normcase(os.path.abspath(p)).encode("utf-8")).hexdigest()[:8]
            scans.append((Path(p), f"@{tag}/", str(ent.get("camera") or "").strip()))

        # 允许一个录像目录嵌套在另一个录像目录里（例如把某个摄像头文件夹单独添加为活动目录）。
        # 扫描外层目录时跳过内层目录，交给内层扫描单独处理，避免同一文件被重复计算或归错摄像头。
        scan_abs = [os.path.normcase(os.path.abspath(str(r))) for r, _, _ in scans]
        scan_real = [_norm_real(r) for r, _, _ in scans]
        nested_skip: list[set[str]] = []
        for i, r in enumerate(scans):
            skip: set[str] = set()
            for j, key in enumerate(scan_abs):
                if i == j:
                    continue
                if _path_under(scan_real[j], scan_real[i]) and scan_real[j] != scan_real[i]:
                    skip.add(key)
                    skip.add(scan_real[j])
            nested_skip.append(skip)

        binding_map = {
            os.path.normcase(os.path.abspath(str(b.get("path") or ""))): str(b.get("camera") or "").strip()
            for b in self.camera_bindings
            if b.get("path") and str(b.get("camera") or "").strip()
        }
        cam_cache: dict[tuple[str, str], str] = {}

        for scan_i, (scan_root, prefix, fixed_cam) in enumerate(scans):
            stack = [scan_root]
            root_str = str(scan_root)
            single_cam = _is_single_camera_root(scan_root)
            root_cam_name = _root_camera_name(root_str)
            skip_roots = nested_skip[scan_i]
            while stack:
                d = stack.pop()
                meta = load_sources(str(d))
                try:
                    it = os.scandir(d)
                except OSError:
                    continue
                with it:
                    for e in it:
                        try:
                            self.progress += 1
                            if e.is_dir(follow_symlinks=False):
                                if e.name in (".git", "node_modules", "#recycle", "@eaDir", ".cam-viewer-recycle", ".cam-viewer-tmp"):
                                    continue
                                if skip_roots and (_norm_real(e.path) in skip_roots or
                                                   os.path.normcase(os.path.abspath(e.path)) in skip_roots):
                                    continue
                                stack.append(Path(e.path))
                                continue
                            if not e.is_file(follow_symlinks=False):
                                continue
                            if not e.name.lower().endswith(".mp4"):
                                continue
                            st = e.stat()
                            if st.st_size < 1024:          # 0 字节 / 拷贝中断的残片
                                skipped += 1
                                continue
                            m = NAME_RE.match(e.name)
                            info = meta.get(e.name)
                            if m:
                                start = int(m.group(3))
                            elif info:
                                start = info[0]
                            else:
                                start = int(st.st_mtime)
                            sub = os.path.relpath(e.path, root_str).replace("\\", "/")
                            sid = prefix + sub
                            first = "" if single_cam else (sub.split("/")[0] if "/" in sub else "")
                            ck = (root_str, first)
                            cam = cam_cache.get(ck)
                            if cam is None:
                                folder_path = os.path.join(root_str, first) if first else root_str
                                bound = binding_map.get(os.path.normcase(os.path.abspath(folder_path)))
                                cam = bound or fixed_cam or (first or root_cam_name)
                                cam_cache[ck] = cam
                            cams.add(cam)
                            dur = self.durations.get(sid) or (info[1] if info else 60.0)
                            segs.append(Segment(sid, cam, e.path, start, st.st_size, dur,
                                                root=root_str, sub=sub))
                        except OSError:
                            continue

        # 关联目录可能与主目录有重复文件（用户手动链接时已拦截嵌套，这里再按绝对路径兜底）
        seen_paths: set[str] = set()
        unique: list[Segment] = []
        for s in segs:
            key = os.path.normcase(os.path.abspath(s.path))
            if key in seen_paths:
                continue
            seen_paths.add(key)
            unique.append(s)
        segs = unique
        segs.sort(key=lambda s: s.start)
        by_day: dict[str, list[Segment]] = {}
        by_id: dict[str, Segment] = {}
        cam_stats: dict[str, dict] = {}
        for s in segs:
            by_day.setdefault(s.day, []).append(s)
            by_id[s.sid] = s
            ce = cam_stats.get(s.cam)
            if ce is None:
                ce = {"name": s.cam, "files": 0, "bytes": 0, "days": set(), "first": s.start, "last": s.start}
                cam_stats[s.cam] = ce
            ce["files"] += 1
            ce["bytes"] += s.size
            ce["days"].add(s.day)
            ce["first"] = min(ce["first"], s.start)
            ce["last"] = max(ce["last"], s.start)
        for ce in cam_stats.values():
            ce["days"] = len(ce["days"])

        with self.lock:
            self.segs = segs
            self.by_id = by_id
            self.by_day = by_day
            self.cams = sorted(cams)
            self.cam_stats = cam_stats
            self.skipped = skipped
            self.scan_seconds = time.time() - t0

    def day_list(self, camera: str | None = None) -> list[dict]:
        cam = str(camera or "").strip()
        out = []
        with self.lock:
            for day in sorted(self.by_day, reverse=True):
                items = self.by_day[day]
                if cam:
                    items = [i for i in items if i.cam == cam]
                    if not items:
                        continue
                out.append({
                    "date": day,
                    "count": len(items),
                    "seconds": round(sum(i.dur for i in items), 1),
                    "bytes": sum(i.size for i in items),
                })
        return out

    def day_segments(self, day: str, camera: str | None = None) -> list[Segment]:
        cam = str(camera or "").strip()
        with self.lock:
            items = list(self.by_day.get(day, []))
        if cam:
            items = [s for s in items if s.cam == cam]
        return items

    def get(self, sid: str) -> Segment | None:
        with self.lock:
            return self.by_id.get(sid)

    def stats(self) -> dict:
        with self.lock:
            cam_list = []
            for name in self.cams:
                ce = self.cam_stats.get(name)
                if ce:
                    cam_list.append({
                        "name": name, "files": ce["files"], "bytes": ce["bytes"],
                        "days": ce["days"], "first": ce["first"], "last": ce["last"],
                    })
            return {
                "files": len(self.segs),
                "bytes": sum(s.size for s in self.segs),
                "days": len(self.by_day),
                "cameras": self.cams,
                "camera_stats": cam_list,
                "skipped": self.skipped,
                "scan_seconds": round(self.scan_seconds, 2),
                "progress": self.progress,
                "first": self.segs[0].start if self.segs else None,
                "last": self.segs[-1].start if self.segs else None,
            }


# --------------------------------------------------------------------------
# 转码 / 缓存
# --------------------------------------------------------------------------

ENCODER_MODES = ("auto", "cpu", "vaapi", "qsv", "nvenc")
ENCODER_LABELS = {
    "auto": "自动（优先核显 / 独显）",
    "cpu": "CPU（libx264）",
    "vaapi": "核显 / 显卡（VAAPI）",
    "qsv": "Intel 核显（QSV）",
    "nvenc": "NVIDIA 独显（NVENC）",
}
# auto 模式的硬件优先级：有 NVIDIA 独显优先用 NVENC，其次 Intel QSV，最后通用 VAAPI
ENCODER_HW_ORDER = ("nvenc", "qsv", "vaapi")


def mp4_cache_valid(path) -> bool:
    """快速校验缓存 MP4 的顶层 box 是否完整（必须含 ftyp / moov / mdat）。

    只按 box 头跳读，不解析内容，扫描几百个片段也几乎无开销；
    用来识别被中断或转码异常留下的缺少 moov 的损坏缓存。
    """
    try:
        size = os.path.getsize(path)
        if size <= 4096:
            return False
        seen_ftyp = seen_moov = seen_mdat = False
        with open(path, "rb") as f:
            off = 0
            while off + 8 <= size:
                f.seek(off)
                hdr = f.read(16)
                if len(hdr) < 8:
                    return False
                box_size = int.from_bytes(hdr[0:4], "big")
                typ = hdr[4:8]
                if box_size == 1:
                    if len(hdr) < 16:
                        return False
                    box_size = int.from_bytes(hdr[8:16], "big")
                elif box_size == 0:
                    box_size = size - off
                if box_size < 8 or off + box_size > size:
                    return False
                if typ == b"ftyp":
                    seen_ftyp = True
                elif typ == b"moov":
                    seen_moov = True
                elif typ == b"mdat":
                    seen_mdat = True
                off += box_size
        return off == size and seen_ftyp and seen_moov and seen_mdat
    except (OSError, ValueError):
        return False


class Encoder:
    def __init__(self, cache_dir: Path, height=720, fps=15, crf=26, max_gb=20.0,
                 mode="auto", hwdecode=None):
        self.cache_dir = cache_dir
        self.vdir = cache_dir / "v"
        self.tdir = cache_dir / "thumb"
        self.vdir.mkdir(parents=True, exist_ok=True)
        self.tdir.mkdir(parents=True, exist_ok=True)
        self.height = height
        self.fps = fps
        self.crf = crf
        self.max_bytes = int(max_gb * 1024 ** 3)
        if hwdecode is None:
            raw = os.environ.get("CAM_HWDECODE", "auto").strip().lower()
            hwdecode = raw not in ("0", "off", "false", "no", "disable", "disabled")
        # 硬件解码：配合硬件编码时优先用 VAAPI / QSV / NVDEC 解 HEVC，
        # 省掉 CPU 软解的占用；失败会自动回退到软件解码。
        self.hwdecode = bool(hwdecode)
        self._jobs: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._sem = threading.Semaphore(max(1, min(3, (os.cpu_count() or 2) // 2)))
        self.logs = None
        # 自动探测并选择硬件解码器（按 ffmpeg 编译能力探测，失败自动回退下一种/软解）
        self._decoder_lock = threading.RLock()
        self._hwdec_info: dict | None = None
        self._failed_decoders: set[str] = set()
        self._preferred_decoder = ""
        self._last_decoder = ""
        self._codec_cache: dict[str, str] = {}

        self.mode = self._normalize_mode(mode)
        self.device = self._pick_render_device()
        self.availability: dict[str, tuple[bool, str]] = {
            "auto": (True, ""),
            "cpu": (True, ""),
        }
        for m in ENCODER_HW_ORDER:
            self.availability[m] = self._probe_mode(m)
        self.active, self.fallback_reason = self._resolve()

    # -- 转码方式 ---------------------------------------------------------
    @staticmethod
    def _normalize_mode(raw) -> str:
        m = str(raw or "").strip().lower()
        return m if m in ENCODER_MODES else "auto"

    def _pick_render_device(self) -> str:
        env = os.environ.get("CAM_RENDER_DEVICE", "").strip()
        if env:
            return env
        if os.name == "nt":
            return ""
        dri = Path("/dev/dri")
        if dri.is_dir():
            try:
                renders = sorted(dri.glob("renderD*"))
                if renders:
                    return str(renders[0])
                cards = sorted(dri.glob("card*"))
                if cards:
                    return str(cards[0])
            except OSError:
                pass
        return "/dev/dri/renderD128"

    def _device_available(self, mode: str) -> tuple[bool, str]:
        if mode == "vaapi":
            if os.name == "nt":
                return False, "Windows 不支持 VAAPI"
            if not self.device or not Path(self.device).exists():
                return False, f"未检测到核显设备 {self.device}（容器需映射 /dev/dri）"
            return True, ""
        if mode == "qsv":
            if os.name != "nt":
                if not self.device or not Path(self.device).exists():
                    return False, f"未检测到核显设备 {self.device}（容器需映射 /dev/dri）"
            return True, ""
        if mode == "nvenc":
            if os.name != "nt" and not (
                Path("/dev/nvidia0").exists() or Path("/dev/nvidiactl").exists()
            ):
                return False, "未检测到 NVIDIA 设备（容器需映射 /dev/nvidia0 与 /dev/nvidiactl）"
            return True, ""
        return True, ""

    def _probe_mode(self, mode: str) -> tuple[bool, str]:
        if mode == "cpu":
            return True, ""
        if not FFMPEG:
            return False, "未找到 ffmpeg"
        ok, reason = self._device_available(mode)
        if not ok:
            return False, reason
        cmd = self.ffmpeg_head(mode)
        cmd += [
            "-f", "lavfi", "-i",
            f"color=c=black:s=320x180:r={min(max(1, self.fps), 15)}:d=0.4",
            "-map", "0:v:0",
        ]
        cmd += self.encode_args(mode, test_height=180)
        cmd += ["-an", "-f", "null", "-"]
        try:
            r = subprocess.run(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                creationflags=CREATE_NO_WINDOW, timeout=12,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"编码测试失败：{type(exc).__name__}"
        if r.returncode == 0:
            return True, ""
        return False, "编码测试未通过，缺少驱动或设备未映射"

    def _resolve(self) -> tuple[str, str]:
        if self.mode == "cpu":
            return "cpu", ""
        if self.mode == "auto":
            for m in ENCODER_HW_ORDER:
                if self.availability.get(m, (False, ""))[0]:
                    return m, ""
            return "cpu", ""
        ok, detail = self.availability.get(self.mode, (False, ""))
        if ok:
            return self.mode, ""
        return "cpu", (
            f"{ENCODER_LABELS.get(self.mode, self.mode)}不可用"
            f"（{detail or '未检测到可用硬件'}），已回退到 CPU"
        )

    def describe(self) -> str:
        active = ENCODER_LABELS.get(self.active, self.active)
        if self.mode == "auto":
            return f"自动 → {active}"
        if self.active == self.mode:
            return active
        return f"{ENCODER_LABELS.get(self.mode, self.mode)}（不可用，实际使用 {active}）"

    def set_mode(self, mode) -> dict:
        m = str(mode or "").strip().lower()
        if m not in ENCODER_MODES:
            raise ValueError("不支持的转码方式")
        if m in ENCODER_HW_ORDER:
            self.availability[m] = self._probe_mode(m)
        with self._decoder_lock:
            self._failed_decoders.clear()
            self._preferred_decoder = ""
            self._last_decoder = ""
        with self._state_lock:
            self.mode = m
            self.active, self.fallback_reason = self._resolve()
            cfg = load_config(self.cache_dir)
            cfg["encoder"] = m
            save_config(self.cache_dir, cfg)
        return self.info()

    def info(self) -> dict:
        with self._state_lock:
            mode = self.mode
            active = self.active
            reason = self.fallback_reason
        options = []
        for key in ("auto", "cpu", "vaapi", "qsv", "nvenc"):
            if key == "auto":
                avail = True
                detail = f"当前实际使用：{ENCODER_LABELS.get(active, active)}"
            else:
                avail, detail = self.availability.get(key, (False, ""))
            options.append({
                "value": key,
                "label": ENCODER_LABELS[key],
                "available": bool(avail),
                "detail": detail,
            })
        device = ""
        if active in ("vaapi", "qsv"):
            device = self.device
        elif active == "nvenc":
            device = "NVIDIA GPU"
        with self._decoder_lock:
            preferred = self._preferred_decoder
            last = self._last_decoder
            failed = sorted(self._failed_decoders)
        candidates = self.decode_candidates(None) if self.hwdecode else ["software"]
        decode_active = last or ("auto" if any(c != "software" for c in candidates) else "software")
        return {
            "height": self.height,
            "fps": self.fps,
            "crf": self.crf,
            "ffmpeg": bool(FFMPEG),
            "mode": mode,
            "active": active,
            "activeLabel": ENCODER_LABELS.get(active, active),
            "hardware": active != "cpu",
            "hwdecode": bool(self.hwdecode and (
                active in ENCODER_HW_ORDER or (last and last != "software"))),
            "hwdecodeEnabled": self.hwdecode,
            "decode": {
                "enabled": bool(self.hwdecode),
                "active": decode_active,
                "preferred": preferred,
                "candidates": candidates,
                "failed": failed,
            },
            "fallback": bool(reason),
            "fallbackReason": reason,
            "device": device,
            "options": options,
        }

    # -- 路径 -------------------------------------------------------------
    def video_path(self, sid: str) -> Path:
        return self.vdir / (hashlib.md5(sid.encode("utf-8")).hexdigest()[:20] + ".mp4")

    def thumb_path(self, sid: str, t: float) -> Path:
        h = hashlib.md5(f"{sid}@{t:.1f}".encode("utf-8")).hexdigest()[:20]
        return self.tdir / (h + ".jpg")

    def is_cached(self, sid: str) -> bool:
        return mp4_cache_valid(self.video_path(sid))

    # -- 命令 -------------------------------------------------------------
    def ffmpeg_head(self, mode: str | None = None) -> list[str]:
        m = mode or self.active
        cmd = [FFMPEG or "ffmpeg", "-hide_banner", "-v", "error", "-nostdin"]
        if m == "vaapi":
            cmd += ["-vaapi_device", self.device]
        return cmd

    def encode_args(self, mode: str | None = None, test_height: int | None = None) -> list[str]:
        m = mode or self.active
        h = self.height if test_height is None else test_height
        crf = max(1, min(51, int(self.crf)))
        scale = f"scale=-2:{h}:force_original_aspect_ratio=decrease"
        gop = max(15, self.fps * 3)
        if m == "vaapi":
            return [
                "-vf", scale + ",format=nv12,hwupload",
                "-c:v", "h264_vaapi", "-qp", str(crf), "-g", str(gop),
                "-fps_mode", "cfr", "-r", str(self.fps),
            ]
        if m == "qsv":
            return [
                "-vf", scale + ",format=nv12",
                "-c:v", "h264_qsv", "-preset", "veryfast",
                "-global_quality", str(crf), "-g", str(gop),
                "-fps_mode", "cfr", "-r", str(self.fps),
            ]
        if m == "nvenc":
            return [
                "-vf", scale,
                "-c:v", "h264_nvenc", "-preset", "p4",
                "-cq", str(crf), "-b:v", "0", "-pix_fmt", "yuv420p",
                "-g", str(gop), "-fps_mode", "cfr", "-r", str(self.fps),
            ]
        return [
            "-vf", scale,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-g", str(gop),
            "-fps_mode", "cfr", "-r", str(self.fps),
        ]

    def decode_args(self, mode: str | None = None, hw: bool | None = None) -> list[str]:
        """输入侧硬件解码参数（放在 -i 之前）。

        硬件解码输出默认回落到系统内存，后面的 scale / hwupload 滤镜链保持不变，
        避免 VAAPI / QSV 滤镜语法差异导致起播失败；解码失败会自动回退软件解码。
        """
        m = mode or self.active
        use = self.hwdecode if hw is None else hw
        if not use or m not in ENCODER_HW_ORDER:
            return []
        if m == "vaapi":
            args = ["-hwaccel", "vaapi"]
            if self.device:
                args += ["-hwaccel_device", self.device]
            return args
        if m == "qsv":
            return ["-hwaccel", "qsv"]
        return ["-hwaccel", "cuda"]

    def _decoder_args(self, decoder: str | None) -> list[str]:
        """把解码器候选名转成输入侧参数（放在 -i 之前）。"""
        dec = str(decoder or "").strip()
        if not dec or dec == "software":
            return []
        if dec == "vaapi":
            args = ["-hwaccel", "vaapi"]
            if self.device:
                args += ["-hwaccel_device", self.device]
            return args
        if dec == "qsv":
            return ["-hwaccel", "qsv"]
        if dec == "cuda":
            return ["-hwaccel", "cuda"]
        # RKMPP / V4L2-M2M / QSV/CUVID 等具名硬件解码器
        return ["-c:v", dec]

    def _get_hwdec_info(self) -> dict:
        with self._decoder_lock:
            if self._hwdec_info is None:
                self._hwdec_info = probe_ffmpeg_hw_decoders(FFMPEG)
            return self._hwdec_info

    def _video_codec(self, src: str | None) -> str:
        """读取源视频编码名（h264/hevc 等），用于只尝试匹配的硬件解码器；结果按源缓存。"""
        if not src:
            return ""
        with self._decoder_lock:
            hit = self._codec_cache.get(src)
            if hit is not None:
                return hit
        codec = ""
        if FFPROBE:
            try:
                r = subprocess.run(
                    [FFPROBE, "-v", "error", "-select_streams", "v:0",
                     "-show_entries", "stream=codec_name",
                     "-of", "default=nw=1:nk=1", src],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    encoding="utf-8", errors="replace",
                    creationflags=CREATE_NO_WINDOW, timeout=8)
                if r.returncode == 0:
                    lines = [ln.strip().lower() for ln in (r.stdout or "").splitlines() if ln.strip()]
                    codec = lines[0] if lines else ""
            except (OSError, subprocess.SubprocessError):
                codec = ""
        with self._decoder_lock:
            if len(self._codec_cache) >= 4096:
                self._codec_cache.clear()
            self._codec_cache[src] = codec
        return codec

    @staticmethod
    def _decoder_matches_codec(decoder: str, codec: str) -> bool:
        if not codec:
            return True
        prefix = {"mpeg2video": "mpeg2"}.get(codec, codec)
        return decoder.lower().startswith(prefix + "_")

    def _decoder_fail_key(self, codec: str, decoder: str) -> str:
        if decoder in ("vaapi", "qsv", "cuda"):
            return f"*:{decoder}"
        return f"{codec or '*'}:{decoder}"

    def _is_decoder_failed(self, codec: str, decoder: str) -> bool:
        key = self._decoder_fail_key(codec, decoder)
        with self._decoder_lock:
            if key in self._failed_decoders:
                return True
            if not codec:
                suffix = ":" + decoder
                return any(k.endswith(suffix) for k in self._failed_decoders)
            return False

    def decode_candidates(self, src: str | None = None, codec: str | None = None) -> list[str]:
        """自动探测可用解码方式并按优先级排列，最后一定回退到软件解码。

        顺序：上次成功的解码器 > 当前硬件编码器对应的 hwaccel > ffmpeg 支持的其他 hwaccel
        > 按源编码过滤的具名硬件解码器（优先 Rockchip RKMPP、V4L2-M2M，其次 QSV/CUVID 等）
        > software。设备/驱动不可用的候选会在首次失败后记住并跳过。
        """
        if not self.hwdecode:
            return ["software"]
        if codec is None and src:
            codec = self._video_codec(src)
        codec = str(codec or "").strip().lower()
        info = self._get_hwdec_info()
        hwaccels = [str(x).strip().lower() for x in (info.get("hwaccels") or []) if str(x).strip()]
        decoders = [str(x).strip() for x in (info.get("decoders") or []) if str(x).strip()]
        out: list[str] = []

        def add(cand: str) -> None:
            if not cand or cand == "software" or cand in out:
                return
            if self._is_decoder_failed(codec, cand):
                return
            out.append(cand)

        with self._decoder_lock:
            pref = self._preferred_decoder
        if pref:
            add(pref)
        active_alias = {"vaapi": "vaapi", "qsv": "qsv", "nvenc": "cuda"}.get(self.active, "")
        if active_alias and active_alias in hwaccels:
            add(active_alias)
        for acc in ("vaapi", "qsv", "cuda"):
            if acc in hwaccels:
                add(acc)
        covered_backends = set()
        for acc in out:
            if acc == "qsv":
                covered_backends.add("_qsv")
            elif acc == "cuda":
                covered_backends.add("_cuvid")
            elif acc == "vaapi":
                covered_backends.add("_vaapi")
        suffix_order = ("_rkmpp", "_v4l2m2m", "_qsv", "_cuvid", "_vaapi",
                        "_mediacodec", "_videotoolbox", "_amf", "_vdpau",
                        "_dxva2", "_d3d11va", "_d3d12va")
        for suffix in suffix_order:
            if suffix in covered_backends:
                continue
            for name in decoders:
                if name.lower().endswith(suffix) and self._decoder_matches_codec(name, codec):
                    add(name)
        out.append("software")
        return out

    def _note_decode_success(self, decoder: str | None) -> None:
        dec = str(decoder or "software")
        with self._decoder_lock:
            old = self._last_decoder
            self._last_decoder = dec
            if dec != "software":
                self._preferred_decoder = dec
        if dec != "software" and old != dec:
            self._log_event(
                "info", f"自动选择硬件解码器 decoder={dec}（编码方式 {self.active}）")
        elif dec == "software" and old not in ("", "software"):
            self._log_event("info", "自动解码已回退为软件解码")

    def _note_decode_failure(self, decoder: str | None, codec: str, reason: str = "") -> None:
        dec = str(decoder or "software")
        if dec == "software":
            return
        key = self._decoder_fail_key(codec, dec)
        added = False
        with self._decoder_lock:
            if key not in self._failed_decoders:
                self._failed_decoders.add(key)
                added = True
            if self._preferred_decoder == dec:
                self._preferred_decoder = ""
        if added:
            tail = self._err_tail(reason, 300) or "首块输出为空或进程提前退出"
            self._log_event(
                "warn",
                f"硬件解码候选不可用 decoder={dec} codec={codec or '未知'}，"
                f"自动尝试下一种解码方式：{tail}")

    def hw_attempts(self) -> list[bool]:
        """兼容旧调用的布尔尝试顺序；自动硬件解码见 decode_candidates()。"""
        if self.hwdecode and self.active in ENCODER_HW_ORDER:
            return [True, False]
        return [False]

    def _cmd(self, src: str, ss: float | None, dur: float | None,
             hw: bool | None = None, height: int | None = None,
             decoder: str | None = None) -> list[str]:
        mode = self.active
        cmd = self.ffmpeg_head(mode)
        if decoder is not None:
            cmd += self._decoder_args(decoder)
        else:
            cmd += self.decode_args(mode, hw)
        if ss and ss > 0:
            cmd += ["-ss", f"{ss:.3f}"]
        cmd += ["-i", src]
        if dur and dur > 0:
            cmd += ["-t", f"{dur:.3f}"]
        cmd += ["-map", "0:v:0", "-map", "0:a:0?"]
        cmd += self.encode_args(mode, height)
        cmd += ["-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "16000"]
        return cmd

    def stream(self, src: str, ss: float | None, dur: float | None,
               hw: bool | None = None, height: int | None = None,
               decoder: str | None = None) -> subprocess.Popen:
        """fMP4 流式输出，首字节约 1 秒，用于立即起播。"""
        cmd = self._cmd(src, ss, dur, hw=hw, height=height, decoder=decoder)
        cmd += ["-movflags", "frag_keyframe+empty_moov+default_base_moof",
                "-f", "mp4", "pipe:1"]
        return subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )

    @staticmethod
    def read_chunk(stream, n: int = 65536) -> bytes:
        """读取当前已经产出的数据，不等待缓冲区凑满 n 字节。

        ffmpeg 输出是管道；BufferedReader.read(n) 会一直阻塞到凑满 n 字节或 EOF，
        低码率 360p 流可能要攒好几秒甚至整段结束才返回，浏览器就会一直卡缓冲。
        read1 只做一次底层读取，有多少返回多少，边转边播才顺畅。
        """
        reader = getattr(stream, "read1", None)
        if reader is not None:
            return reader(n)
        return stream.read(n)

    def _read_first_chunk(self, proc, n: int = 16384, timeout: float = 10.0) -> bytes:
        """带超时读取首块，避免未验证过的硬件解码器卡死拖住接口。"""
        pipe = getattr(proc, "stdout", None)
        if pipe is None:
            return b""
        box = {"data": b""}

        def reader():
            try:
                box["data"] = self.read_chunk(pipe, n)
            except (OSError, ValueError):
                box["data"] = b""

        th = threading.Thread(target=reader, daemon=True)
        th.start()
        th.join(timeout)
        if th.is_alive():
            return b""
        return box["data"] or b""

    def open_stream(self, src: str, ss: float | None, dur: float | None,
                    height: int | None = None):
        """启动流式转码并预读第一块数据。

        自动依次尝试探测到的硬件解码器，某个候选失败或无输出时自动换下一种，
        最终回退软件解码；失败候选会记住并在后续请求中跳过。返回 (proc, first_chunk, used_hw)。
        """
        codec = self._video_codec(src) if self.hwdecode else ""
        candidates = self.decode_candidates(src, codec) if self.hwdecode else ["software"]
        last_dec = "software"
        for dec in candidates:
            last_dec = dec
            proc = self.stream(src, ss, dur, height=height, decoder=dec)
            first = b""
            try:
                if proc.stdout is not None:
                    first = self._read_first_chunk(proc, 16384, timeout=10.0)
            except (OSError, ValueError):
                first = b""
            if first:
                self._note_decode_success(dec)
                return proc, first, dec != "software"
            try:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=3)
            except Exception:
                pass
            if dec != "software":
                self._note_decode_failure(dec, codec, "首块输出为空或进程提前退出")
        return None, b"", last_dec != "software"

    def _log_event(self, level: str, message: str) -> None:
        logs = getattr(self, "logs", None)
        if logs is None:
            return
        try:
            getattr(logs, level)(message)
        except Exception:
            pass

    @staticmethod
    def _err_tail(data, limit: int = 600) -> str:
        try:
            text = data.decode("utf-8", "replace") if isinstance(data, (bytes, bytearray)) else str(data or "")
        except Exception:
            text = ""
        text = text.replace("\r", "").strip()
        return text[-limit:]

    def cache(self, sid: str, src: str) -> Path | None:
        out = self.video_path(sid)
        if self.is_cached(sid):
            return out
        tmp = out.with_name(out.stem + f".{os.getpid()}.part")
        codec = self._video_codec(src) if self.hwdecode else ""
        candidates = self.decode_candidates(src, codec) if self.hwdecode else ["software"]
        with self._sem:
            for dec in candidates:
                tmp.unlink(missing_ok=True)
                cmd = self._cmd(src, None, None, decoder=dec) + [
                    "-movflags", "+faststart", "-f", "mp4", str(tmp)]
                # 硬件解码尝试设置较短超时，异常时尽快回退下一种解码方式
                attempt_timeout = 900 if dec == "software" else 180
                try:
                    r = subprocess.run(cmd, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.PIPE,
                                       creationflags=CREATE_NO_WINDOW, timeout=attempt_timeout)
                except subprocess.TimeoutExpired:
                    tmp.unlink(missing_ok=True)
                    if dec != "software":
                        self._note_decode_failure(dec, codec, f"转码缓存超时 {attempt_timeout}s")
                    self._log_event("warn", f"转码缓存超时 sid={sid} mode={self.active} decoder={dec} src={src}")
                    continue
                except (OSError, subprocess.SubprocessError) as exc:
                    tmp.unlink(missing_ok=True)
                    if dec != "software":
                        self._note_decode_failure(dec, codec, f"{type(exc).__name__}: {exc}")
                    self._log_event("warn", f"转码缓存启动失败 sid={sid} mode={self.active} decoder={dec}: {type(exc).__name__}: {exc}")
                    continue
                err = self._err_tail(r.stderr)
                if r.returncode == 0 and mp4_cache_valid(tmp):
                    try:
                        tmp.replace(out)
                        self._note_decode_success(dec)
                        self.enforce_limit()
                        return out
                    except OSError as exc:
                        self._log_event("warn", f"转码缓存写入失败 sid={sid}: {exc}")
                # 转码/封装不完整（如硬件解码产出缺少 moov）时丢弃并尝试下一种解码方式
                if dec != "software":
                    self._note_decode_failure(dec, codec, f"rc={r.returncode} stderr={err or '(空)'}")
                self._log_event(
                    "warn",
                    f"转码缓存失败 sid={sid} mode={self.active} decoder={dec} rc={r.returncode} "
                    f"valid={mp4_cache_valid(tmp)} src={src} stderr={err or '(空)'}")
                tmp.unlink(missing_ok=True)
            return None

    def enforce_limit(self) -> None:
        """按 mtime 淘汰最旧缓存，保留最近 10 分钟写的不动。"""
        if self.max_bytes <= 0:
            return
        try:
            files = [(p.stat().st_mtime, p.stat().st_size, p)
                     for p in self.vdir.glob("*.mp4")]
        except OSError:
            return
        total = sum(f[1] for f in files)
        if total <= self.max_bytes:
            return
        now = time.time()
        for mtime, size, p in sorted(files):
            if total <= self.max_bytes:
                break
            if now - mtime < 600:
                continue
            try:
                p.unlink()
                total -= size
            except OSError:
                pass

    def schedule_cache(self, seg: Segment) -> None:
        if self.max_bytes == 0 or self.is_cached(seg.uid):
            return
        with self._lock:
            if seg.uid in self._jobs:
                return
            th = threading.Thread(target=self._bg, args=(seg,), daemon=True)
            self._jobs[seg.uid] = th
            th.start()

    def _bg(self, seg: Segment) -> None:
        try:
            self.cache(seg.uid, seg.path)
        finally:
            with self._lock:
                self._jobs.pop(seg.uid, None)

    def thumb(self, src: str, sid: str, t: float) -> Path | None:
        out = self.thumb_path(sid, t)
        if out.is_file() and out.stat().st_size > 512:
            return out
        cmd = [FFMPEG or "ffmpeg", "-hide_banner", "-v", "error", "-nostdin",
               "-ss", f"{max(0.0, t):.2f}", "-i", src,
               "-frames:v", "1", "-vf", "scale=-2:180", "-q:v", "6",
               "-f", "image2", "-y", str(out)]
        try:
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                               creationflags=CREATE_NO_WINDOW, timeout=30)
            if r.returncode == 0 and out.is_file() and out.stat().st_size > 512:
                return out
            self._log_event(
                "warn",
                f"缩略图生成失败 sid={sid} t={max(0.0, t):.2f} rc={r.returncode} "
                f"src={src} stderr={self._err_tail(r.stderr) or '(空)'}")
            out.unlink(missing_ok=True)
        except subprocess.TimeoutExpired:
            self._log_event("warn", f"缩略图生成超时 sid={sid} t={max(0.0, t):.2f} src={src}")
            out.unlink(missing_ok=True)
        except (OSError, subprocess.SubprocessError) as exc:
            self._log_event("warn", f"缩略图生成失败 sid={sid} t={max(0.0, t):.2f} src={src}: {exc}")
            out.unlink(missing_ok=True)
        return None

    def probe_duration(self, src: str) -> float | None:
        if not FFPROBE:
            return None
        try:
            r = subprocess.run(
                [FFPROBE, "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=nw=1:nk=1", src],
                capture_output=True, text=True, timeout=30,
                creationflags=CREATE_NO_WINDOW)
            if r.returncode == 0 and r.stdout.strip():
                return float(r.stdout.strip())
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        return None

    def cache_stats(self) -> dict:
        try:
            files = list(self.vdir.glob("*.mp4"))
            total = sum(p.stat().st_size for p in files)
        except OSError:
            files, total = [], 0
        return {"items": len(files), "bytes": total, "limit": self.max_bytes}


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

class App:
    """运行期状态：当前打开的录像目录、索引、转码器。

    目录可以在运行中切换，所以 index 允许为空（还没选目录）。
    扫描在网络盘上要几十秒，放到后台线程跑，前端轮询 /api/scan。
    """

    def __init__(self, cache_dir: Path, height, fps, crf, max_gb,
                 root: Path | None = None, encoder_mode="auto", hwdecode=None):
        self.cache_dir = cache_dir
        self.logs = LogStore(cache_dir)
        self.encoder = Encoder(cache_dir, height, fps, crf, max_gb, encoder_mode,
                               hwdecode=hwdecode)
        self.encoder.logs = self.logs
        self.index: Index | None = None
        self.root: Path | None = None
        self.started = time.time()
        self._lock = threading.Lock()
        self.scanning = False
        self.scan_error = ""
        cfg = load_config(cache_dir)
        exp_cfg = cfg.get("export") if isinstance(cfg.get("export"), dict) else {}
        self.export_keep_days = norm_export_keep_days(exp_cfg.get("keep_days"))
        self.recent: list[str] = [p for p in cfg.get("recent", []) if isinstance(p, str)]
        self.linked_roots: list[dict] = self._norm_linked_roots(cfg.get("linked_roots"))
        self.camera_bindings: list[dict] = self._norm_camera_bindings(cfg.get("camera_bindings"))
        if root is not None:
            self.set_root(root, wait=True)
        self.maintenance = Maintenance(self)
        self.exports = ExportManager(self)
        if self.encoder.fallback_reason:
            self.logs.warn(
                f"转码方式 {self.encoder.mode} 不可用，已自动回退到 {self.encoder.active}："
                f"{self.encoder.fallback_reason}")
        self.logs.info(
            f"应用初始化完成 v{VERSION}，编码方式 {self.encoder.mode}（实际 {self.encoder.active}），"
            f"导出文件目录 {self.exports.dir}，导出保留 {self.export_keep_days} 天")

    @staticmethod
    def _norm_linked_roots(raw) -> list[dict]:
        """关联目录列表，格式 [{path, camera}]；兼容旧字符串写法。"""
        out: list[dict] = []
        seen: set[str] = set()
        if not isinstance(raw, list):
            return out
        for item in raw:
            if isinstance(item, str):
                path, camera = item, ""
            elif isinstance(item, dict):
                path, camera = item.get("path"), item.get("camera")
            else:
                continue
            path = str(path or "").strip()
            if not path or not os.path.isabs(path):
                continue
            p = Path(os.path.normpath(path))
            key = _norm_real(p)
            if key in seen:
                continue
            seen.add(key)
            cam = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(camera or "")).strip(" .")[:80]
            out.append({"path": str(p), "camera": cam, "archive": bool(item.get("archive"))})
        return out

    @staticmethod
    def _norm_camera_bindings(raw) -> list[dict]:
        """摄像头绑定列表，格式 [{path, camera}]：把某个文件夹（或根目录）归到指定摄像头。"""
        out: list[dict] = []
        seen: dict[str, int] = {}
        if not isinstance(raw, list):
            return out
        for item in raw:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path") or "").strip()
            if not path or not os.path.isabs(path):
                continue
            cam = _safe_camera_name(item.get("camera"))
            if not cam:
                continue
            p = Path(os.path.normpath(path))
            key = _norm_real(p)
            entry = {"path": str(p), "camera": cam}
            if key in seen:
                out[seen[key]] = entry
            else:
                seen[key] = len(out)
                out.append(entry)
        return out

    @staticmethod
    def _roots_overlap(a, b) -> bool:
        an, bn = _norm_real(a), _norm_real(b)
        sep = os.sep
        return an == bn or an.startswith(bn.rstrip(sep) + sep) or bn.startswith(an.rstrip(sep) + sep)

    def _active_linked_roots(self) -> list[dict]:
        if not self.root:
            return []
        out = []
        for ent in self.linked_roots:
            p = Path(ent["path"])
            try:
                if not p.is_dir() or not path_allowed(p, self.cache_dir):
                    continue
            except OSError:
                continue
            out.append({"path": str(p), "camera": ent.get("camera", ""),
                        "archive": bool(ent.get("archive"))})
        return out

    def scan_roots(self) -> list[Path]:
        roots = [Path(self.root)] if self.root else []
        roots += [Path(x["path"]) for x in self._active_linked_roots()]
        return roots

    def _save_root_cfg(self) -> None:
        cfg = load_config(self.cache_dir)
        if self.root:
            cfg["root"] = str(self.root)
        cfg["recent"] = self.recent
        cfg["linked_roots"] = self.linked_roots
        cfg["camera_bindings"] = self.camera_bindings
        save_config(self.cache_dir, cfg)

    def link_root(self, path, camera: str = "", wait: bool = False, archive: bool = False) -> dict:
        target = Path(os.path.normpath(os.path.expanduser(str(path or "").strip())))
        if not target.is_dir():
            raise NotADirectoryError(str(target))
        if not path_allowed(target, self.cache_dir):
            raise PermissionError("关联目录不在授权目录内")
        if not self.root:
            # 配置重置或首次使用时还没有主目录：把所选文件夹作为录像目录，而不是拒绝
            self.logs.info(f"设置录像目录: {target}")
            self.set_root(str(target), wait=wait)
            return self.status()
        key = _norm_real(target)
        if key == _norm_real(self.root):
            raise ValueError("不能把当前主录像目录重复添加为活动目录")
        existing = next((e for e in self.linked_roots if _norm_real(e["path"]) == key), None)
        cam = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(camera or "")).strip(" .")[:80]
        prev_roots = [dict(e) for e in self.linked_roots]
        if existing is not None:
            existing["camera"] = cam
            existing["path"] = str(target)
            if archive:
                existing["archive"] = True
        else:
            self.linked_roots.append({"path": str(target), "camera": cam, "archive": bool(archive)})
        try:
            self._save_root_cfg()
            self.set_root(self.root, wait=wait)
        except BaseException:
            # 扫描进行中导致 set_root 失败时，回滚刚写入的关联，避免留下“空归档目录”残留
            self.linked_roots = prev_roots
            try:
                self._save_root_cfg()
            except Exception:
                pass
            raise
        self.logs.info(f"添加活动目录: {target} camera={cam or '自动'} archive={bool(archive)}")
        return self.status()

    def unlink_root(self, path, wait: bool = False) -> dict:
        target = _norm_real(path)
        before = len(self.linked_roots)
        self.linked_roots = [e for e in self.linked_roots if _norm_real(e["path"]) != target]
        if len(self.linked_roots) == before:
            raise ValueError("关联目录不存在")
        self._save_root_cfg()
        self.logs.info(f"移除活动目录: {path}")
        if self.root:
            self.set_root(self.root, wait=wait)
        return self.status()

    def set_camera_bindings(self, items, wait: bool = True) -> dict:
        """保存「哪个文件夹归哪个摄像头」的手动绑定；同名摄像头会在时间轴和迁移里合并。"""
        if not self.root:
            raise RuntimeError("请先选择录像目录")
        if self.maintenance.running:
            raise RuntimeError("定时任务执行中，请稍候再调整摄像头绑定")
        roots = self.scan_roots()
        out: list[dict] = []
        seen: dict[str, int] = {}
        for item in (items if isinstance(items, list) else []):
            if not isinstance(item, dict):
                raise ValueError("绑定列表格式不正确")
            raw = str(item.get("path") or "").strip()
            if not raw:
                continue
            cam = _safe_camera_name(item.get("camera"))
            if not cam:
                continue  # 留空表示恢复自动识别，不保存显式绑定
            p = Path(os.path.normpath(os.path.expanduser(raw)))
            if not p.is_dir():
                raise ValueError(f"文件夹不存在或已被移除：{raw}")
            if not path_allowed(p, self.cache_dir):
                raise PermissionError("只能绑定飞牛「授权目录」中的文件夹")
            if not any(_path_under(p, r) for r in roots):
                raise ValueError("只能绑定当前已扫描的录像目录中的文件夹")
            key = _norm_real(p)
            entry = {"path": str(p), "camera": cam}
            if key in seen:
                out[seen[key]] = entry
            else:
                seen[key] = len(out)
                out.append(entry)
        self.camera_bindings = out
        # 新的逐文件夹绑定已经覆盖全部扫描结果；清掉旧版「整目录归入摄像头」兜底，避免留空时又回落
        for ent in self.linked_roots:
            ent["camera"] = ""
        self._save_root_cfg()
        self.logs.info(f"保存摄像头绑定: 共 {len(out)} 个文件夹")
        self.set_root(self.root, wait=wait)
        return self.status()

    def camera_sources(self) -> dict:
        """扫描结果：列出每个摄像头文件夹及其当前/自动归属，供「目录与摄像头」设置界面确认。"""
        root_ok = bool(self.root) and path_allowed(self.root, self.cache_dir)
        if not root_ok:
            return {"root": None, "roots": [], "folders": [], "cameras": [],
                    "scanning": False, "error": ""}
        idx = self.index
        segs: list = []
        if idx is not None:
            with idx.lock:
                segs = list(idx.segs)
        folders: dict[str, dict] = {}
        single_cache: dict[str, bool] = {}
        for seg in segs:
            scan_root = str(seg.root or self.root)
            if scan_root not in single_cache:
                single_cache[scan_root] = _is_single_camera_root(scan_root)
            single_cam = single_cache[scan_root]
            root_cam_name = _root_camera_name(scan_root)
            if single_cam:
                first = ""
                folder_path = scan_root
                detected = root_cam_name
            else:
                first = seg.sub.split("/")[0] if "/" in seg.sub else ""
                folder_path = os.path.join(scan_root, first) if first else scan_root
                detected = first or root_cam_name
            key = os.path.normcase(os.path.abspath(folder_path))
            item = folders.get(key)
            if item is None:
                item = {
                    "path": str(Path(os.path.normpath(folder_path))),
                    "root": scan_root, "folder": first,
                    "detected": detected, "camera": seg.cam,
                    "single_camera_root": single_cam,
                    "files": 0, "bytes": 0, "days": set(),
                }
                folders[key] = item
            item["files"] += 1
            item["bytes"] += int(seg.size or 0)
            item["days"].add(seg.day)
            item["camera"] = seg.cam
        binding_map = {
            os.path.normcase(os.path.abspath(os.path.normpath(str(b["path"])))): b["camera"]
            for b in self.camera_bindings
        }
        out = []
        for key, item in folders.items():
            item["days"] = len(item["days"])
            item["bound"] = binding_map.get(key, "")
            out.append(item)
        out.sort(key=lambda x: (x["root"], x["folder"]))
        main_root = str(self.root)
        roots = [{"path": main_root, "kind": "main", "camera": "", "archive": False}]
        for ent in self._active_linked_roots():
            roots.append({"path": ent["path"], "kind": "linked", "camera": ent.get("camera", ""),
                          "archive": bool(ent.get("archive"))})
        return {
            "root": main_root,
            "roots": roots,
            "folders": out,
            "cameras": sorted({f["camera"] for f in out if f.get("camera")}),
            "scanning": bool(self.scanning),
            "error": self.scan_error,
        }

    # -- 切换目录 ---------------------------------------------------------
    def set_root(self, path, wait: bool = False) -> dict:
        target = Path(path).expanduser()
        if not target.is_absolute():
            target = Path.cwd() / target
        # 不做 resolve()：映射盘会被解析成 \\\\host\\share 的 UNC 形式，显示难看，
        # 而且同一个目录会出现两种写法，缓存键对不上。
        target = Path(os.path.normpath(str(target)))
        if not target.is_dir():
            raise NotADirectoryError(str(target))
        if not path_allowed(target, self.cache_dir):
            raise PermissionError(str(target))

        with self._lock:
            if self.scanning:
                raise RuntimeError("正在扫描上一个目录，请稍候")
            self.root = target
            self.index = Index(target, self.cache_dir, self._active_linked_roots(), self.camera_bindings)
            self.scanning = True
            self.scan_error = ""

        idx = self.index

        def work():
            started_at = time.time()
            try:
                idx.refresh()
                st = idx.stats()
                self.logs.info(
                    f"扫描完成: 录像={st.get('files', 0)} 天={st.get('days', 0)} "
                    f"摄像头={len(st.get('cameras') or [])} 跳过={st.get('skipped', 0)} "
                    f"耗时={round(time.time() - started_at, 2)}s")
                self._remember(target)
            except Exception as exc:
                self.scan_error = f"{type(exc).__name__}: {exc}"
                self.logs.error(f"扫描失败: {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
            finally:
                self.scanning = False

        self.logs.info(f"开始扫描录像目录: {target}")
        if wait:
            work()
        else:
            threading.Thread(target=work, daemon=True, name="scan").start()
        return {"root": str(target), "scanning": self.scanning}

    def _remember(self, path: Path) -> None:
        s = str(path)
        self.recent = [s] + [p for p in self.recent if p.lower() != s.lower()]
        self.recent = self.recent[:8]
        self._save_root_cfg()

    # -- 状态 -------------------------------------------------------------
    def root_allowed(self) -> bool:
        return bool(self.root) and path_allowed(self.root, self.cache_dir)

    def status(self) -> dict:
        idx = self.index
        root_ok = bool(self.root) and path_allowed(self.root, self.cache_dir)
        linked = self._active_linked_roots() if root_ok else []
        return {
            "root": str(self.root) if root_ok else None,
            "name": self.root.name if root_ok else None,
            "scanning": self.scanning if root_ok else False,
            "error": self.scan_error if root_ok else "",
            "stats": idx.stats() if (idx and root_ok) else None,
            "recent": [p for p in self.recent if path_allowed(p, self.cache_dir)],
            "linked_roots": linked,
        }

    # -- 配置备份、导入与重置 ---------------------------------------------
    @staticmethod
    def _iso_now() -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")

    def export_config(self) -> dict:
        """导出可移植的应用配置（不包含录像、缓存、日志和维护运行历史）。"""
        linked = []
        for ent in self.linked_roots:
            try:
                p = Path(ent["path"])
                if not p.is_dir() or not path_allowed(p, self.cache_dir):
                    continue
            except OSError:
                continue
            linked.append({
                "path": ent["path"], "camera": ent.get("camera", ""),
                "archive": bool(ent.get("archive")),
            })
        bindings = []
        for ent in self.camera_bindings:
            try:
                p = Path(ent["path"])
                if not p.is_dir() or not path_allowed(p, self.cache_dir):
                    continue
            except OSError:
                continue
            bindings.append({"path": ent["path"], "camera": ent["camera"]})
        root_ok = bool(self.root) and path_allowed(self.root, self.cache_dir)
        return {
            "app": "cam-viewer",
            "type": "config",
            "configVersion": 1,
            "appVersion": VERSION,
            "exportedAt": self._iso_now(),
            "config": {
                "root": str(self.root) if root_ok else None,
                "linked_roots": linked,
                "camera_bindings": bindings,
                "encoder": self.encoder.mode,
                "export": {"keep_days": int(self.export_keep_days)},
                "maintenance": self.maintenance.export_config(),
            },
        }

    def import_config(self, payload) -> dict:
        """导入配置文件；目录不可用会跳过并给出警告，避免整份配置无法恢复。"""
        if not isinstance(payload, dict):
            raise ValueError("配置文件格式不正确")
        if payload.get("app") != "cam-viewer" or payload.get("type") != "config":
            raise ValueError("这不是摄像头回放台导出的配置文件")
        try:
            config_version = int(payload.get("configVersion"))
        except (TypeError, ValueError):
            raise ValueError("配置文件缺少版本信息")
        if config_version != 1:
            raise ValueError(f"暂不支持配置版本 {config_version}")
        data = payload.get("config")
        if not isinstance(data, dict):
            raise ValueError("配置文件缺少 config 内容")
        if self.scanning:
            raise RuntimeError("正在扫描录像目录，请稍候再导入配置")
        with self.maintenance.lock:
            if self.maintenance.running is not None:
                raise RuntimeError("定时任务执行中，请稍候再导入配置")

        warnings: list[str] = []
        seen_warn: set[str] = set()

        def warn(msg: str) -> None:
            msg = str(msg or "").strip()
            if msg and msg not in seen_warn and len(warnings) < 20:
                seen_warn.add(msg)
                warnings.append(msg)

        def check_dir(raw, label: str):
            text = str(raw or "").strip()
            if not text:
                return None
            if not os.path.isabs(text):
                warn(f"{label}不是绝对路径，已忽略")
                return None
            try:
                p = Path(os.path.normpath(os.path.expanduser(text)))
                if not p.is_dir():
                    warn(f"{label}不存在，已忽略：{p}")
                    return None
                if not path_allowed(p, self.cache_dir):
                    warn(f"{label}不在飞牛授权目录内，已忽略：{p}")
                    return None
            except OSError:
                warn(f"{label}无法访问，已忽略")
                return None
            return p

        root_path = check_dir(data.get("root"), "录像目录")
        root_key = _norm_real(root_path) if root_path else None

        linked: list[dict] = []
        seen_roots: set[str] = set()
        raw_linked = data.get("linked_roots")
        if isinstance(raw_linked, list):
            for item in raw_linked:
                if isinstance(item, str):
                    raw_path, cam, archive = item, "", False
                elif isinstance(item, dict):
                    raw_path = item.get("path")
                    cam = _safe_camera_name(item.get("camera"))
                    archive = bool(item.get("archive"))
                else:
                    continue
                label = f"活动目录「{cam or Path(str(raw_path or '')).name or '未命名'}」"
                p = check_dir(raw_path, label)
                if p is None:
                    continue
                key = _norm_real(p)
                if root_key and key == root_key:
                    warn(f"活动目录与录像主目录相同，已忽略：{p.name}")
                    continue
                if key in seen_roots:
                    continue
                seen_roots.add(key)
                linked.append({"path": str(p), "camera": cam, "archive": archive})

        active_roots = ([root_path] if root_path else []) + [Path(e["path"]) for e in linked]
        bindings: list[dict] = []
        seen_bind: dict[str, int] = {}
        raw_bind = data.get("camera_bindings")
        if isinstance(raw_bind, list):
            for item in raw_bind:
                if not isinstance(item, dict):
                    continue
                cam = _safe_camera_name(item.get("camera"))
                if not cam:
                    continue
                p = check_dir(item.get("path"), f"文件夹「{Path(str(item.get('path') or '')).name or '未命名'}」")
                if p is None:
                    continue
                if active_roots and not any(_path_under(p, r) for r in active_roots):
                    warn(f"绑定文件夹不在导入的录像目录中，已忽略：{p.name}")
                    continue
                key = _norm_real(p)
                ent = {"path": str(p), "camera": cam}
                if key in seen_bind:
                    bindings[seen_bind[key]] = ent
                else:
                    seen_bind[key] = len(bindings)
                    bindings.append(ent)

        enc = str(data.get("encoder") or "auto").strip().lower()
        if enc not in ENCODER_MODES:
            warn("未知的转码方式，已恢复为自动")
            enc = "auto"
        elif enc in ENCODER_HW_ORDER and not self.encoder.availability.get(enc, (False, ""))[0]:
            warn(f"当前设备不支持 {enc.upper()} 转码，已恢复为自动")
            enc = "auto"

        keep_days = int(self.export_keep_days)
        raw_export = data.get("export")
        if isinstance(raw_export, dict) and raw_export.get("keep_days") is not None:
            try:
                raw_keep = int(float(raw_export.get("keep_days")))
            except (TypeError, ValueError):
                raw_keep = -1
            if EXPORT_KEEP_DAYS_MIN <= raw_keep <= EXPORT_KEEP_DAYS_MAX:
                keep_days = raw_keep
            else:
                warn(f"导出视频保留天数需为 {EXPORT_KEEP_DAYS_MIN}~{EXPORT_KEEP_DAYS_MAX} 天，已使用默认 "
                     f"{EXPORT_KEEP_DAYS_DEFAULT} 天")
                keep_days = EXPORT_KEEP_DAYS_DEFAULT
        else:
            keep_days = EXPORT_KEEP_DAYS_DEFAULT

        mt_cfg, mt_cams = self.maintenance.prepare_import_config(
            data.get("maintenance"), warnings, warn)

        with self._lock:
            if self.scanning:
                raise RuntimeError("正在扫描录像目录，请稍候再导入配置")

        cfg_to_save = {
            "encoder": enc,
            "export": {"keep_days": keep_days},
            "recent": [str(root_path)] if root_path else [],
            "linked_roots": linked,
            "camera_bindings": bindings,
        }
        if root_path:
            cfg_to_save["root"] = str(root_path)
        save_config(self.cache_dir, cfg_to_save)
        with self.encoder._state_lock:
            self.encoder.mode = enc
            self.encoder.active, self.encoder.fallback_reason = self.encoder._resolve()
        self.maintenance.apply_import_config(mt_cfg, mt_cams)
        self.export_keep_days = keep_days
        self.exports.apply_keep_days(keep_days)
        self.recent = [str(root_path)] if root_path else []
        self.linked_roots = linked
        self.camera_bindings = bindings
        if root_path:
            self.root = root_path
            self.set_root(root_path, wait=False)
        else:
            with self._lock:
                self.root = None
                self.index = None
                self.scanning = False
                self.scan_error = ""
        self.logs.info(
            f"导入配置完成: root={'有' if root_path else '无'} 活动目录={len(linked)} "
            f"绑定={len(bindings)} 转码={enc} 导出保留={keep_days}天 警告={len(warnings)}")
        return {"ok": True, "warnings": warnings, "status": self.status(),
                "scanning": bool(root_path)}

    def reset_config(self) -> dict:
        """恢复默认配置；保留录像文件、缓存、日志、导出文件和定时任务历史。"""
        if self.scanning:
            raise RuntimeError("正在扫描录像目录，请稍候再重置配置")
        with self.maintenance.lock:
            if self.maintenance.running is not None:
                raise RuntimeError("定时任务执行中，请稍候再重置配置")
        with self._lock:
            if self.scanning:
                raise RuntimeError("正在扫描录像目录，请稍候再重置配置")
            self.root = None
            self.index = None
            self.scanning = False
            self.scan_error = ""
            self.recent = []
            self.linked_roots = []
            self.camera_bindings = []
        save_config(self.cache_dir, {"encoder": "auto", "export": {"keep_days": EXPORT_KEEP_DAYS_DEFAULT}})
        with self.encoder._state_lock:
            self.encoder.mode = "auto"
            self.encoder.active, self.encoder.fallback_reason = self.encoder._resolve()
        self.maintenance.reset_config()
        self.export_keep_days = EXPORT_KEEP_DAYS_DEFAULT
        self.exports.apply_keep_days(EXPORT_KEEP_DAYS_DEFAULT)
        self.logs.info("已重置配置为默认值（录像、缓存、日志、导出文件与定时任务历史保留）")
        return {"ok": True, "status": self.status()}



# --------------------------------------------------------------------------
# 录像维护：定时压缩 / 定时清理 / 分目录迁移
# --------------------------------------------------------------------------
RECYCLE_DIR = ".cam-viewer-recycle"
WORK_DIR = ".cam-viewer-tmp"
MT_TASKS = ("compress", "cleanup", "migrate")
MT_TASK_LABELS = {"compress": "压缩", "cleanup": "清理", "migrate": "迁移",
                  "restore": "恢复", "rollback_migration": "回滚迁移"}
DEFAULT_MAINT_CONFIG = {
    "compress": {"enabled": False, "time": "02:00", "min_age_days": 3,
                 "height": 480, "crf": 28, "fps": 15, "min_mb": 10,
                 "encoder": "auto"},
    "cleanup": {"enabled": False, "time": "03:00", "keep_days": 30, "trash_days": 7,
                "mode": "recycle", "max_gb": 0, "trash_max_gb": 0},
    "migrate": {"enabled": False, "time": "04:00", "dest": "",
                "dir_template": "{camera}/{date_us}",
                "name_template": "{date_us}_{time}",
                "merge": "none"},
}
MT_TEMPLATE_TOKENS = {
    "camera": "摄像头名称",
    "date": "YYYY-MM-DD",
    "date_us": "YYYY_MM_DD",
    "time": "HH_MM_SS",
    "hour": "HH",
    "minute": "MM",
    "second": "SS",
    "orig": "原文件名（不含扩展名）",
    "start": "起始 Unix 时间戳",
}
_MT_TPL_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")
HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
BATCH_ID_RE = re.compile(r"^[0-9A-Za-z_-]{4,64}$")


class _MaintCancelled(Exception):
    pass


def _atomic_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    os.replace(tmp, path)


def _safe_segment(text: str, fallback: str = "camera") -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(text or "")).strip(" .")
    return (s[:80] or fallback)


def _validate_mt_template(text, is_dir: bool, label: str) -> str:
    s = str(text or "").strip()
    if not s:
        raise ValueError(f"{label}不能为空")
    if len(s) > 200:
        raise ValueError(f"{label}过长")
    unknown = sorted(set(_MT_TPL_RE.findall(s)) - set(MT_TEMPLATE_TOKENS))
    if unknown:
        raise ValueError(f"{label}包含不支持的变量：{'、'.join('{' + k + '}' for k in unknown)}")
    rest = _MT_TPL_RE.sub("", s)
    if "{" in rest or "}" in rest:
        raise ValueError(f"{label}花括号格式不正确")
    if is_dir:
        if s.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", s):
            raise ValueError(f"{label}必须是目标目录下的相对路径")
        parts = re.split(r"[\\/]+", s)
        if any(p in ("", ".", "..") for p in parts):
            raise ValueError(f"{label}不能包含空目录名、. 或 ..")
    else:
        if any(ch in s for ch in r'/\:*?"<>|') or s in (".", ".."):
            raise ValueError(f"{label}不能包含路径分隔符或 : * ? \" < > |")
        if s.endswith(".mp4"):
            s = s[:-4].rstrip(" .")
            if not s:
                raise ValueError(f"{label}不能为空")
    return s


def _migrate_ctx(camera: str, start_ts: int, orig_name: str, merged_hour: bool = False) -> dict:
    dt = datetime.fromtimestamp(int(start_ts))
    if merged_hour:
        dt = dt.replace(minute=0, second=0, microsecond=0)
    stem = Path(str(orig_name or "clip")).stem
    return {
        "camera": _safe_segment(camera),
        "date": dt.strftime("%Y-%m-%d"),
        "date_us": dt.strftime("%Y_%m_%d"),
        "time": dt.strftime("%H_%M_%S"),
        "hour": dt.strftime("%H"),
        "minute": dt.strftime("%M"),
        "second": dt.strftime("%S"),
        "orig": _safe_segment(stem, "clip"),
        "start": str(int(start_ts)),
    }


def _render_mt_template(text: str, ctx: dict) -> str:
    return _MT_TPL_RE.sub(lambda m: str(ctx.get(m.group(1), "")), str(text or ""))


def _render_migrate_paths(dest: Path, dir_template: str, name_template: str,
                          ctx: dict) -> tuple[Path, str]:
    """把自定义模板渲染成 (绝对目标路径, 相对目标目录的 POSIX 路径)。"""
    dir_raw = _render_mt_template(dir_template, ctx)
    dir_parts = [_safe_segment(p, "folder") for p in re.split(r"[\\/]+", dir_raw) if p]
    if not dir_parts or any(p in (".", "..") for p in dir_parts):
        raise ValueError("迁移目录模板渲染结果无效")
    name_raw = _render_mt_template(name_template, ctx).strip(" .")
    name_clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name_raw).strip(" .")
    if not name_clean:
        raise ValueError("迁移文件名模板渲染结果为空")
    if name_clean.lower().endswith(".mp4"):
        name_clean = name_clean[:-4].rstrip(" .")
    if not name_clean:
        raise ValueError("迁移文件名模板渲染结果为空")
    filename = name_clean + ".mp4"
    out_dir = dest.joinpath(*dir_parts)
    dst = out_dir / filename
    if not _path_under(dst, dest) or os.path.normcase(os.path.abspath(str(dst))) == \
            os.path.normcase(os.path.abspath(str(dest))):
        raise ValueError("迁移目标路径越界")
    rel = "/".join(dir_parts + [filename])
    return dst, rel


def _write_sources_meta(dirpath: Path, entries: list[dict], remove: list[str] | None = None) -> None:
    """在目标目录的 sources.json 中登记起始时间与时长，让自定义文件名也能按正确时间轴回放。"""
    path = Path(dirpath) / "sources.json"
    data = []
    if path.is_file():
        try:
            raw = json.loads(path.read_text("utf-8"))
            if isinstance(raw, list):
                data = [x for x in raw if isinstance(x, dict) and x.get("name")]
        except (OSError, ValueError):
            data = []
    by_name = {str(x.get("name")): dict(x) for x in data if x.get("name")}
    # 自愈：目标目录里已不存在的文件不再保留登记，避免失败回滚后留下空壳清单
    for old_name in list(by_name):
        try:
            if not (Path(dirpath) / old_name).is_file():
                by_name.pop(old_name, None)
        except OSError:
            pass
    for name in (remove or []):
        by_name.pop(name, None)
    for ent in entries:
        try:
            by_name[str(ent["name"])] = {
                "name": str(ent["name"]),
                "start": int(ent["start"]),
                "dur": round(float(ent.get("dur") or 60.0), 3),
            }
        except (KeyError, TypeError, ValueError):
            continue
    out = sorted(by_name.values(), key=lambda x: (int(x.get("start") or 0), str(x.get("name"))))
    if not out:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_json(path, out)
    except OSError:
        pass


def _sha256_file(path: Path, cancel_event=None) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise _MaintCancelled()
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _copy_verified(src: Path, tmp: Path, cancel_event=None, on_bytes=None) -> None:
    """复制到临时文件并做 SHA-256 校验，任何一步失败都抛异常且不动源文件。"""
    st = os.stat(src)
    h = hashlib.sha256()
    copied = 0
    tmp.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(src, "rb") as fi, open(tmp, "wb") as fo:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise _MaintCancelled()
                chunk = fi.read(4 * 1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
                fo.write(chunk)
                copied += len(chunk)
                if on_bytes is not None:
                    on_bytes(copied)
            fo.flush()
            os.fsync(fo.fileno())
        if copied != st.st_size:
            raise RuntimeError("复制后文件大小不一致")
        h2 = hashlib.sha256()
        with open(tmp, "rb") as f:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise _MaintCancelled()
                chunk = f.read(4 * 1024 * 1024)
                if not chunk:
                    break
                h2.update(chunk)
        if h2.hexdigest() != h.hexdigest():
            raise RuntimeError("复制校验失败（SHA-256 不一致）")
        # 极端情况加固：复制期间源文件被摄像头继续写入、被压缩或其他程序改写时，
        # 即使临时文件本身校验一致，也不能当作稳定副本使用。
        st_after = os.stat(src)
        if st_after.st_size != st.st_size or st_after.st_mtime_ns != st.st_mtime_ns:
            raise RuntimeError("复制期间源文件发生变化（可能仍在写入或被修改），已中止")
        os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


class Maintenance:
    """录像维护任务：默认全部关闭，手动执行必须先预览再确认。

    定时任务由后台线程检查每天的执行时间；压缩/清理/迁移都不会静默改原始录像：
    - 压缩先写临时文件，ffmpeg 成功且 MP4 结构完整才原子替换；
    - 清理先移入 .cam-viewer-recycle，可按批次恢复，超期后彻底删除；
    - 迁移逐文件复制并校验 SHA-256 后才删源文件，失败自动回滚并支持反向回滚。
    """

    PLAN_TTL = 900

    def __init__(self, app):
        self.app = app
        self.cache_dir = app.cache_dir
        self.lock = threading.RLock()
        self.running: dict | None = None
        self.cancel_event = threading.Event()
        self._plans: dict[str, dict] = {}
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.config = {k: dict(v) for k, v in DEFAULT_MAINT_CONFIG.items()}
        self.camera_configs: dict[str, dict] = {}
        self.history: list[dict] = []
        self.last_scheduled: dict = {}
        self.compressed: dict[str, dict] = {}
        self._probe_cache: dict[str, dict] = {}
        self._load()

    # -- 持久化 -----------------------------------------------------------
    def _state_file(self) -> Path:
        return self.cache_dir / "maintenance.json"

    def _load(self) -> None:
        try:
            data = json.loads(self._state_file().read_text("utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        try:
            self.config = self._norm_config(data.get("config") or {}, base=None)
        except ValueError:
            self.config = {k: dict(v) for k, v in DEFAULT_MAINT_CONFIG.items()}
        self.camera_configs = {}
        raw_cc = data.get("camera_configs")
        if isinstance(raw_cc, dict):
            for cam, ccfg in raw_cc.items():
                if not str(cam or "").strip() or not isinstance(ccfg, dict):
                    continue
                try:
                    # 校验/补全每台摄像头自己的配置；单台配置损坏时跳过，不影响其它摄像头
                    self.camera_configs[str(cam)] = self._norm_config(ccfg, base=ccfg)
                except ValueError:
                    continue
        hist = data.get("history")
        self.history = [h for h in hist if isinstance(h, dict)][:50] if isinstance(hist, list) else []
        ls = data.get("last_scheduled")
        self.last_scheduled = dict(ls) if isinstance(ls, dict) else {}
        comp = data.get("compressed")
        self.compressed = dict(comp) if isinstance(comp, dict) else {}

    def _save(self) -> None:
        with self.lock:
            payload = {
                "config": self.config,
                "camera_configs": self.camera_configs,
                "history": self.history[:50],
                "last_scheduled": self.last_scheduled,
                "compressed": self.compressed,
            }
        try:
            _atomic_json(self._state_file(), payload)
        except OSError:
            pass

    # -- 配置备份、导入与重置 ---------------------------------------------
    def export_config(self) -> dict:
        with self.lock:
            return {
                "config": self._copy_cfg(self.config),
                "camera_configs": {k: self._copy_cfg(v) for k, v in self.camera_configs.items()},
            }

    def reset_config(self) -> None:
        """恢复维护默认配置；保留运行历史与压缩统计。"""
        with self.lock:
            self.config = {k: dict(v) for k, v in DEFAULT_MAINT_CONFIG.items()}
            self.camera_configs = {}
            self.last_scheduled = {}
            self._plans = {}
            self._save()

    def _sanitize_import_cfg(self, patch, label: str, warn) -> dict:
        if not isinstance(patch, dict):
            raise ValueError(f"{label}格式不正确")
        clean = json.loads(json.dumps(patch))
        comp = clean.get("compress")
        if isinstance(comp, dict):
            enc = str(comp.get("encoder") or "auto").strip().lower()
            if enc not in ENCODER_MODES:
                warn(f"{label}的压缩编码器未知，已恢复为自动")
                comp["encoder"] = "auto"
            elif enc in ENCODER_HW_ORDER:
                avail = getattr(self.app.encoder, "availability", {}).get(enc, (False, ""))[0]
                if not avail:
                    warn(f"{label}的压缩编码器 {enc.upper()} 当前不可用，已恢复为自动")
                    comp["encoder"] = "auto"
        mig = clean.get("migrate")
        if isinstance(mig, dict) and str(mig.get("dest") or "").strip():
            raw_dest = str(mig.get("dest") or "").strip()
            dest_ok = False
            try:
                if os.path.isabs(raw_dest):
                    dpath = Path(os.path.normpath(os.path.expanduser(raw_dest)))
                    if dpath.is_dir() and path_allowed(dpath, self.cache_dir) and dir_writable(dpath):
                        mig["dest"] = str(dpath)
                        dest_ok = True
            except OSError:
                dest_ok = False
            if not dest_ok:
                warn(f"{label}的迁移目标目录不可用，已清空：{Path(raw_dest).name or raw_dest}")
                mig["dest"] = ""
        return clean

    def prepare_import_config(self, raw, warnings: list, warn) -> tuple[dict, dict]:
        """校验导入的维护配置并与主配置导入的目录状态解耦。"""
        default_cfg = {k: dict(v) for k, v in DEFAULT_MAINT_CONFIG.items()}
        if raw is None:
            return default_cfg, {}
        if not isinstance(raw, dict):
            warn("维护配置格式不正确，已恢复为默认设置")
            return default_cfg, {}
        raw_cfg = raw.get("config") if "config" in raw else raw
        try:
            clean = self._sanitize_import_cfg(raw_cfg, "维护配置", warn)
            global_cfg = self._norm_config(
                clean, base=DEFAULT_MAINT_CONFIG, check_dest_context=False)
        except ValueError as exc:
            raise ValueError(f"维护配置无效：{exc}")
        cam_cfgs: dict[str, dict] = {}
        raw_cams = raw.get("camera_configs")
        if isinstance(raw_cams, dict):
            for cam, ccfg in raw_cams.items():
                cam_name = str(cam or "").strip()[:80]
                if not cam_name:
                    continue
                try:
                    clean_c = self._sanitize_import_cfg(ccfg, f"摄像头「{cam_name}」的维护配置", warn)
                    cam_cfgs[cam_name] = self._norm_config(
                        clean_c, base=DEFAULT_MAINT_CONFIG, check_dest_context=False)
                except ValueError as exc:
                    warn(f"摄像头「{cam_name}」的维护配置无效，已跳过")
        return global_cfg, cam_cfgs

    def apply_import_config(self, global_cfg: dict, cam_cfgs: dict) -> None:
        with self.lock:
            self.config = {k: dict(v) for k, v in global_cfg.items()}
            self.camera_configs = {k: self._copy_cfg(v) for k, v in cam_cfgs.items()}
            self.last_scheduled = {}
            self._plans = {}
            self._save()

    # -- 配置校验 ---------------------------------------------------------
    @staticmethod
    def _int_range(value, lo: int, hi: int, name: str) -> int:
        if isinstance(value, bool):
            raise ValueError(f"{name} 需为整数")
        try:
            n = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{name} 需为整数")
        if n < lo or n > hi:
            raise ValueError(f"{name} 需在 {lo}–{hi} 之间")
        return n

    @staticmethod
    def _num_range(value, lo: float, hi: float, name: str) -> float:
        if isinstance(value, bool):
            raise ValueError(f"{name} 需为数字")
        try:
            n = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{name} 需为数字")
        if n < lo or n > hi:
            raise ValueError(f"{name} 需在 {lo}–{hi} 之间")
        return round(n, 2)

    def _norm_config(self, patch, base=None, check_dest_context: bool = True) -> dict:
        old = base if base is not None else self.config
        merged = {k: dict(v) for k, v in old.items()}
        for k in MT_TASKS:
            merged.setdefault(k, dict(DEFAULT_MAINT_CONFIG[k]))
            for kk, vv in DEFAULT_MAINT_CONFIG[k].items():
                merged[k].setdefault(kk, vv)
        if not isinstance(patch, dict):
            raise ValueError("配置格式不正确")
        for task in MT_TASKS:
            p = patch.get(task)
            if p is None:
                continue
            if not isinstance(p, dict):
                raise ValueError(f"{task} 配置格式不正确")
            merged[task].update({k: v for k, v in p.items() if k in DEFAULT_MAINT_CONFIG[task]})

        c = merged["compress"]
        if not isinstance(c["enabled"], bool):
            raise ValueError("compress.enabled 需为布尔值")
        if not HHMM_RE.match(str(c["time"])):
            raise ValueError("压缩时间需为 HH:MM")
        c["time"] = str(c["time"])
        c["min_age_days"] = self._int_range(c["min_age_days"], 0, 3650, "保留天数阈值")
        c["height"] = self._int_range(c["height"], 240, 2160, "目标分辨率")
        c["crf"] = self._int_range(c["crf"], 18, 35, "CRF")
        c["fps"] = self._int_range(c["fps"], 5, 30, "帧率")
        c["min_mb"] = self._int_range(c["min_mb"], 0, 10240, "最小文件体积")
        enc = str(c.get("encoder") or "auto").strip().lower()
        if enc not in ENCODER_MODES:
            raise ValueError("压缩编码器不受支持")
        if enc in ENCODER_HW_ORDER:
            avail, detail = getattr(self.app.encoder, "availability", {}).get(enc, (False, ""))
            if not avail:
                label = ENCODER_LABELS.get(enc, enc)
                raise ValueError(f"压缩编码器「{label}」当前不可用：{detail or '未检测到可用硬件'}")
        c["encoder"] = enc

        cl = merged["cleanup"]
        if not isinstance(cl["enabled"], bool):
            raise ValueError("cleanup.enabled 需为布尔值")
        if not HHMM_RE.match(str(cl["time"])):
            raise ValueError("清理时间需为 HH:MM")
        cl["time"] = str(cl["time"])
        cl["keep_days"] = self._int_range(cl["keep_days"], 1, 3650, "保留天数")
        cl["trash_days"] = self._int_range(cl["trash_days"], 1, 365, "回收站保留天数")
        cl["mode"] = str(cl.get("mode") or "recycle")
        if cl["mode"] not in ("recycle", "delete"):
            raise ValueError("cleanup.mode 需为 recycle 或 delete")
        cl["max_gb"] = self._num_range(cl.get("max_gb", 0) or 0, 0, 1000000, "录像库容量上限")
        cl["trash_max_gb"] = self._num_range(cl.get("trash_max_gb", 0) or 0, 0, 1000000, "回收站容量上限")

        m = merged["migrate"]
        if not isinstance(m["enabled"], bool):
            raise ValueError("migrate.enabled 需为布尔值")
        if not HHMM_RE.match(str(m["time"])):
            raise ValueError("迁移时间需为 HH:MM")
        m["time"] = str(m["time"])
        m["dir_template"] = _validate_mt_template(
            m.get("dir_template") or DEFAULT_MAINT_CONFIG["migrate"]["dir_template"],
            True, "迁移目录模板")
        m["name_template"] = _validate_mt_template(
            m.get("name_template") or DEFAULT_MAINT_CONFIG["migrate"]["name_template"],
            False, "迁移文件名模板")
        merge = str(m.get("merge") or "none").strip().lower()
        if merge not in ("none", "hourly"):
            raise ValueError("迁移合并方式需为 none（不合并）或 hourly（按小时合并）")
        m["merge"] = merge
        dest_raw = str(m.get("dest") or "").strip()
        if dest_raw:
            dest = Path(os.path.normpath(os.path.expanduser(dest_raw)))
            if not dest.is_dir():
                raise ValueError("迁移目标目录不存在")
            if not path_allowed(dest, self.cache_dir):
                raise ValueError("迁移目标目录不在授权目录内")
            if not dir_writable(dest):
                raise ValueError("迁移目标目录没有读写权限，请选择飞牛授权的可写文件夹")
            if check_dest_context:
                reason = self._migration_dest_error(dest)
                if reason:
                    raise ValueError(reason)
            m["dest"] = str(dest)
        else:
            m["dest"] = ""
        return merged

    def _active_source_roots(self) -> list[str]:
        """迁移源：主录像目录 + 用户添加的活动目录（不含迁移生成的归档目录）。"""
        app = self.app
        out: list[str] = []
        seen: set[str] = set()
        if app.root:
            p = str(Path(app.root))
            out.append(p)
            seen.add(_norm_real(p))
        for ent in app._active_linked_roots():
            if ent.get("archive"):
                continue
            p = str(Path(ent["path"]))
            k = _norm_real(p)
            if k not in seen:
                seen.add(k)
                out.append(p)
        return out

    def _camera_conflict_folders(self) -> list[str]:
        """实际存放录像的摄像头文件夹（不是外层的查看录像总目录）。"""
        app = self.app
        folders: dict[str, str] = {}
        linked = {_norm_real(e["path"]): e for e in app._active_linked_roots()}
        for key, ent in linked.items():
            if ent.get("camera"):
                folders[key] = ent["path"]
        try:
            segs = self._snapshot_segments()
        except Exception:
            segs = []
        for seg in segs:
            r = str(seg.root or app.root or "")
            if not r:
                continue
            key = _norm_real(r)
            ent = linked.get(key)
            if ent and ent.get("camera"):
                folders.setdefault(key, r)
                continue
            rootp = Path(r)
            sub = str(seg.sub or "").replace("\\", "/")
            if _is_single_camera_root(rootp) or "/" not in sub:
                folders.setdefault(key, r)
            else:
                fp = rootp / sub.split("/")[0]
                folders.setdefault(_norm_real(fp), str(fp))
        for b in (app.camera_bindings or []):
            p = str(b.get("path") or "").strip()
            if p:
                folders.setdefault(_norm_real(p), p)
        return list(folders.values())

    def _migration_dest_error(self, dest) -> str:
        dest = Path(dest)
        if self.app.root and _norm_real(dest) == _norm_real(self.app.root):
            return "目标目录不能就是录像目录本身，请选择录像目录下的子文件夹"
        for ent in self.app._active_linked_roots():
            if _norm_real(dest) == _norm_real(ent["path"]):
                # 已归档目录允许继续往里归档新文件
                if ent.get("archive"):
                    return ""
                return "目标目录不能就是活动录像目录本身，请选择活动录像目录下的子文件夹"
        for folder in self._camera_conflict_folders():
            if self.app._roots_overlap(dest, folder):
                return f"目标目录不能与摄像头文件夹相同或互相嵌套：{folder}"
        return ""

    def _copy_cfg(self, cfg: dict) -> dict:
        return {k: dict(v) for k, v in cfg.items()}

    def config_for(self, camera: str | None = None) -> dict:
        """指定摄像头的配置；不传 camera 时返回旧版全局配置（兼容旧调用与测试）。"""
        cam = str(camera or "").strip()
        if not cam:
            return self._copy_cfg(self.config)
        with self.lock:
            if cam in self.camera_configs:
                return self._copy_cfg(self.camera_configs[cam])
            # 首次为某台摄像头保存设置时，以当前全局配置作为初始值
            return self._copy_cfg(self.config)

    def _camera_names(self) -> list[str]:
        names: list[str] = []
        try:
            for c in self.app.index.stats().get("cameras") or []:
                if c and c not in names:
                    names.append(c)
        except Exception:
            pass
        for c in self.camera_configs:
            if c and c not in names:
                names.append(c)
        return names

    def update_config(self, patch, camera: str | None = None) -> dict:
        cam = str(camera or "").strip()
        with self.lock:
            if cam:
                old = self._copy_cfg(self.camera_configs.get(cam) or self.config)
            else:
                old = self._copy_cfg(self.config)
            new = self._norm_config(patch, base=old)
            # 开启一个当天已过设定时间的任务时，从明天开始执行；
            # 避免用户刚打开开关就被“当天补跑”逻辑立刻执行。
            info = local_now_info()
            today, hhmm = info["date"], info["time"]
            if cam:
                sched = self.last_scheduled.get(cam)
                if not isinstance(sched, dict):
                    sched = {}
                    self.last_scheduled[cam] = sched
            else:
                sched = self.last_scheduled
            for task in MT_TASKS:
                if not new[task].get("enabled"):
                    continue
                o, n = old.get(task, {}), new[task]
                enabled_now = not o.get("enabled")
                time_changed = str(o.get("time", "")) != str(n.get("time", ""))
                if (enabled_now or time_changed) and hhmm >= str(n.get("time", "00:00")):
                    sched[task] = today
            if cam:
                self.camera_configs[cam] = new
            else:
                self.config = new
            self._save()
        self.app.logs.info(
            f"保存维护配置 camera={cam or '默认'} "
            f"压缩={'开' if new['compress'].get('enabled') else '关'} "
            f"清理={'开' if new['cleanup'].get('enabled') else '关'} "
            f"迁移={'开' if new['migrate'].get('enabled') else '关'}")
        return self.api_state(camera=cam or None)

    # -- 后台调度 ---------------------------------------------------------
    def start_scheduler(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._scheduler_loop, name="maintenance",
                                        daemon=True)
        self._thread.start()

    def stop_scheduler(self) -> None:
        self._stop.set()
        th = getattr(self, "_thread", None)
        if th is not None and th.is_alive() and th is not threading.current_thread():
            try:
                th.join(timeout=3)
            except Exception:
                pass

    def _scheduler_loop(self) -> None:
        while not self._stop.wait(15):
            try:
                self.tick()
            except Exception as exc:
                try:
                    self.app.logs.error(
                        f"定时任务调度异常: {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
                except Exception:
                    pass

    def tick(self, now: float | None = None) -> str | None:
        """检查是否有到点的定时任务；返回本次启动的任务名（测试用）。

        新版本：压缩 / 清理 / 迁移按摄像头各自独立调度，每次只启动一个任务，
        其它到点摄像头会在后续调度周期依次执行。未保存过按摄像头配置时保留
        旧版全局调度行为（兼容旧配置与单元测试）。
        """
        now = time.time() if now is None else float(now)
        dt = datetime.fromtimestamp(now)
        today = dt.strftime("%Y-%m-%d")
        hhmm = dt.strftime("%H:%M")
        with self.lock:
            if self.running is not None or self.app.scanning:
                return None
        if not self.app.root_allowed():
            return None
        if self.camera_configs:
            for cam in self._camera_names():
                for task in MT_TASKS:
                    with self.lock:
                        scoped = self._copy_cfg(self.camera_configs.get(cam) or self.config)
                        cfg = dict(scoped[task])
                        if not cfg.get("enabled"):
                            continue
                        sched = self.last_scheduled.get(cam)
                        if isinstance(sched, dict) and sched.get(task) == today:
                            continue
                        if hhmm < cfg.get("time", "00:00"):
                            continue
                    try:
                        plan = self._build_plan(task, scheduled=True, camera=cam, cfg=scoped)
                    except Exception as exc:
                        self.app.logs.warn(
                            f"定时任务计划失败 task={task} camera={cam or '默认'}: "
                            f"{type(exc).__name__}: {exc}")
                        with self.lock:
                            self.last_scheduled.setdefault(cam, {})[task] = today
                            self._add_history(task, False, time.time(), "failed", {}, str(exc), camera=cam)
                            self._save()
                        continue
                    trash_sel = (plan.get("summary") or {}).get("trash_purge") or {}
                    has_work = bool(plan["items"]) or (task == "cleanup" and trash_sel.get("batches", 0) > 0)
                    if not has_work:
                        with self.lock:
                            self.last_scheduled.setdefault(cam, {})[task] = today
                            self._save()
                        if task == "cleanup":
                            self.purge_expired_trash(camera=cam)
                        continue
                    with self.lock:
                        self.last_scheduled.setdefault(cam, {})[task] = today
                        self._save()
                    try:
                        self._launch(task, plan, manual=False)
                        return task
                    except RuntimeError:
                        return None
            return None
        for task in MT_TASKS:
            with self.lock:
                cfg = dict(self.config[task])
                if not cfg.get("enabled"):
                    continue
                if self.last_scheduled.get(task) == today:
                    continue
                if hhmm < cfg.get("time", "00:00"):
                    continue
            try:
                plan = self._build_plan(task, scheduled=True)
            except Exception as exc:
                with self.lock:
                    self.last_scheduled[task] = today
                    self._add_history(task, False, time.time(), "failed", {}, str(exc))
                    self._save()
                continue
            if not plan["items"]:
                with self.lock:
                    self.last_scheduled[task] = today
                    self._save()
                if task == "cleanup":
                    self.purge_expired_trash()
                continue
            with self.lock:
                self.last_scheduled[task] = today
                self._save()
            try:
                self._launch(task, plan, manual=False)
                return task
            except RuntimeError:
                return None
        return None

    # -- 计划与预览 -------------------------------------------------------
    def _ensure_idle(self) -> None:
        if self.app.scanning:
            raise RuntimeError("正在扫描录像目录，请稍候")
        with self.lock:
            if self.running is not None:
                raise RuntimeError("已有维护任务正在执行，请稍候")

    def _snapshot_segments(self) -> list[Segment]:
        if not self.app.root_allowed() or not self.app.index:
            raise ValueError("还没有选择可用的录像目录")
        idx = self.app.index
        with idx.lock:
            return list(idx.segs)

    # -- 压缩预估 ---------------------------------------------------------
    def _probe_video_info(self, path: str) -> dict:
        try:
            st = os.stat(path)
            ck = f"{os.path.abspath(path)}|{st.st_size}|{st.st_mtime_ns}"
        except OSError:
            ck = f"{os.path.abspath(path)}|0|0"
        cached = self._probe_cache.get(ck)
        if cached is not None:
            return cached
        info = {"width": 0, "height": 0, "vcodec": "", "duration": 0.0, "fps": 0.0}
        if FFPROBE:
            try:
                r = subprocess.run(
                    [FFPROBE, "-v", "error", "-select_streams", "v:0",
                     "-show_entries", "stream=width,height,codec_name,avg_frame_rate:format=duration",
                     "-of", "json", str(path)],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW, timeout=6,
                )
                if r.returncode == 0:
                    data = json.loads((r.stdout or b"{}").decode("utf-8", "ignore"))
                    streams = data.get("streams") or []
                    stream = streams[0] if streams else {}
                    fmt = data.get("format") or {}
                    try:
                        info["width"] = int(stream.get("width") or 0)
                        info["height"] = int(stream.get("height") or 0)
                    except (TypeError, ValueError):
                        pass
                    info["vcodec"] = str(stream.get("codec_name") or "")
                    try:
                        info["duration"] = float(fmt.get("duration") or 0)
                    except (TypeError, ValueError):
                        pass
                    rate = str(stream.get("avg_frame_rate") or "0/1")
                    try:
                        a, b = rate.split("/")
                        if float(b):
                            info["fps"] = round(float(a) / float(b), 2)
                    except (ValueError, ZeroDivisionError):
                        pass
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
        self._probe_cache[ck] = info
        if len(self._probe_cache) > 4000:
            self._probe_cache.pop(next(iter(self._probe_cache)))
        return info

    def _resolve_compress_encoder(self, choice: str) -> tuple[str, str]:
        choice = str(choice or "auto").strip().lower()
        enc = getattr(self.app, "encoder", None)
        if enc is None:
            return "cpu", ""
        avail = getattr(enc, "availability", {}) or {}
        if choice == "auto":
            for m in ENCODER_HW_ORDER:
                if avail.get(m, (False, ""))[0]:
                    return m, ""
            return "cpu", ""
        if choice == "cpu":
            return "cpu", ""
        ok, detail = avail.get(choice, (False, ""))
        if ok:
            return choice, ""
        return "cpu", f"{ENCODER_LABELS.get(choice, choice)}不可用（{detail or '未检测到可用硬件'}），已改用 CPU"

    def _estimate_compress(self, item: dict, cfg: dict, mode: str, do_probe: bool) -> None:
        size = int(item.get("size") or 0)
        dur = float(item.get("dur") or 60.0)
        if do_probe:
            info = self._probe_video_info(item["path"])
            if info.get("duration", 0) > 0:
                dur = float(info["duration"])
            item["width"] = int(info.get("width") or 0)
            item["height"] = int(info.get("height") or 0)
            item["vcodec"] = str(info.get("vcodec") or "")
            item["probed"] = bool(item["width"] and item["height"])
            if info.get("fps", 0) > 0:
                item["src_fps"] = float(info["fps"])
        else:
            item.setdefault("width", 0)
            item.setdefault("height", 0)
            item.setdefault("vcodec", "")
            item["probed"] = bool(item.get("probed"))
        dur = max(1.0, dur)
        item["dur"] = round(dur, 1)
        src_w = int(item.get("width") or 2304)
        src_h = int(item.get("height") or 1296)
        target_h = min(int(cfg["height"]), src_h)
        aspect = (src_w / src_h) if src_h else (16 / 9)
        target_w = max(2, int(round(target_h * aspect / 2.0)) * 2)
        fps = int(cfg["fps"])
        if item.get("src_fps"):
            fps = max(1, min(fps, int(round(item["src_fps"]))))
        crf = int(cfg["crf"])
        # 经验码率模型：x264 veryfast 下 480p15 / CRF28 约 0.06 bpp（含 64k 音频按 1.0 倍计）
        bpp = 0.06 * (2.0 ** ((28 - crf) / 6.0))
        factor = {"cpu": 1.0, "auto": 1.0, "vaapi": 1.05, "qsv": 1.03, "nvenc": 1.02}.get(mode, 1.0)
        video_kbps = target_w * target_h * fps * bpp * factor / 1000.0
        target_bytes = int((video_kbps + 64.0) * 1000.0 * dur / 8.0)
        if target_bytes >= size:
            after = size
        else:
            after = max(1024, target_bytes)
        saved = max(0, size - after)
        item["est_after"] = int(after)
        item["est_saved"] = int(saved)
        item["est_ratio"] = round((saved / size) * 100.0, 1) if size else 0.0

    def _build_plan(self, task: str, scheduled: bool = False,
                    camera: str | None = None, cfg: dict | None = None) -> dict:
        if task not in MT_TASKS:
            raise ValueError("未知的维护任务")
        self._ensure_idle()
        root = self.app.root
        if not root or not self.app.root_allowed():
            raise ValueError("还没有选择可用的录像目录")
        cam = str(camera or "").strip()
        scoped = self._copy_cfg(cfg) if cfg is not None else self.config_for(cam or None)
        tcfg = dict(scoped[task])
        now = int(time.time())
        segs = self._snapshot_segments()
        if cam:
            segs = [s for s in segs if s.cam == cam]
        items: list[dict] = []
        summary: dict = {}
        groups: list[dict] = []

        if task == "compress":
            mode, enc_note = self._resolve_compress_encoder(tcfg.get("encoder", "auto"))
            cutoff = now - int(tcfg["min_age_days"]) * 86400
            min_bytes = int(tcfg["min_mb"]) * 1024 * 1024
            active_cutoff = now - 120
            for seg in segs:
                try:
                    st = os.stat(seg.path)
                except OSError:
                    continue
                if st.st_size < 1024 or seg.start > cutoff or st.st_mtime > active_cutoff:
                    continue
                if min_bytes > 0 and st.st_size < min_bytes:
                    continue
                key = os.path.normcase(os.path.abspath(seg.path))
                rec = self.compressed.get(key)
                if rec and rec.get("size") == st.st_size and rec.get("mtime_ns") == st.st_mtime_ns:
                    continue
                items.append({
                    "path": seg.path, "rel": seg.sub, "sid": seg.sid,
                    "name": os.path.basename(seg.path), "cam": seg.cam, "day": seg.day,
                    "time": seg.rel, "start": seg.start, "size": st.st_size,
                    "dur": round(float(seg.dur or 60.0), 1),
                    "mtime_ns": st.st_mtime_ns, "scan_root": seg.root or str(root),
                })
            items.sort(key=lambda x: x["start"])
            for i, it in enumerate(items):
                self._estimate_compress(it, tcfg, mode, do_probe=(i < 80))
            total = sum(i["size"] for i in items)
            est_after = sum(int(i.get("est_after") or 0) for i in items)
            est_saved = max(0, total - est_after)
            probed = sum(1 for i in items if i.get("probed"))
            summary = {
                "files": len(items), "bytes": total, "conflicts": 0,
                "min_age_days": tcfg["min_age_days"], "min_mb": tcfg["min_mb"],
                "height": tcfg["height"], "crf": tcfg["crf"], "fps": tcfg["fps"],
                "encoder": mode, "encoder_requested": tcfg.get("encoder", "auto"),
                "encoder_label": ENCODER_LABELS.get(mode, mode),
                "encoder_note": enc_note,
                "probed": probed,
                "est_after_bytes": est_after, "est_saved_bytes": est_saved,
                "est_saved_pct": round((est_saved / total) * 100.0, 1) if total else 0.0,
                "est_after_pct": round((est_after / total) * 100.0, 1) if total else 0.0,
                "camera": cam,
                "note": "预计值为按目标分辨率 / 帧率 / CRF 与源文件大小估算，实际以转码结果为准；探测不到视频信息的文件按 2304×1296 估算。",
            }

        elif task == "cleanup":
            cutoff = now - int(tcfg["keep_days"]) * 86400
            active_cutoff = now - 120
            limit_bytes = int(round(float(tcfg.get("max_gb") or 0) * 1024 ** 3))
            pool: list[dict] = []
            total_lib = 0
            for seg in segs:
                try:
                    st = os.stat(seg.path)
                except OSError:
                    continue
                if st.st_size < 1024:
                    continue
                total_lib += st.st_size
                if st.st_mtime > active_cutoff:
                    continue
                pool.append({
                    "path": seg.path, "rel": seg.sub, "sid": seg.sid,
                    "name": os.path.basename(seg.path), "cam": seg.cam, "day": seg.day,
                    "time": seg.rel, "start": seg.start, "size": st.st_size,
                    "mtime_ns": st.st_mtime_ns, "scan_root": seg.root or str(root),
                    "age_hit": seg.start <= cutoff,
                })
            pool.sort(key=lambda x: (x["start"], x["path"]))
            selected = [i for i in pool if i["age_hit"]]
            picked_paths = {i["path"] for i in selected}
            size_files = 0
            remaining_bytes = total_lib - sum(i["size"] for i in selected)
            if limit_bytes > 0:
                for it in pool:
                    if remaining_bytes <= limit_bytes:
                        break
                    if it["path"] in picked_paths:
                        continue
                    picked_paths.add(it["path"])
                    selected.append(it)
                    size_files += 1
                    remaining_bytes -= it["size"]
                remaining_bytes = max(0, remaining_bytes)
            selected.sort(key=lambda x: x["start"])
            for i in selected:
                i.pop("age_hit", None)
            items = selected
            # 仅用于手动预览提示：统计当前摄像头/范围内尚未压缩且符合压缩条件的大文件，定时执行不会提醒
            ccfg = scoped["compress"]
            c_cutoff = now - int(ccfg["min_age_days"]) * 86400
            c_min = int(ccfg["min_mb"]) * 1024 * 1024
            hint_files = hint_bytes = 0
            for seg in segs:
                if seg.start > c_cutoff:
                    continue
                try:
                    st = os.stat(seg.path)
                except OSError:
                    continue
                if st.st_size < max(1024, c_min):
                    continue
                key = os.path.normcase(os.path.abspath(seg.path))
                rec = self.compressed.get(key)
                if rec and rec.get("size") == st.st_size and rec.get("mtime_ns") == st.st_mtime_ns:
                    continue
                hint_files += 1
                hint_bytes += st.st_size
            total = sum(i["size"] for i in selected)
            trash_days = int(tcfg["trash_days"])
            trash_max_gb = float(tcfg.get("trash_max_gb") or 0)
            trash_sel = self._select_trash_purge(root, trash_days, trash_max_gb, camera=cam or None)
            summary = {
                "files": len(selected), "bytes": total, "conflicts": 0,
                "keep_days": tcfg["keep_days"], "trash_days": trash_days,
                "trash_max_gb": trash_max_gb,
                "trash_purge": {
                    "batches": len(trash_sel),
                    "files": sum(int(b.get("files") or 0) for b in trash_sel),
                    "bytes": sum(int(b.get("bytes") or 0) for b in trash_sel),
                },
                "cutoff": cutoff, "mode": tcfg.get("mode", "recycle"),
                "max_gb": float(tcfg.get("max_gb") or 0),
                "total_bytes": total_lib, "remaining_bytes": remaining_bytes,
                "age_files": sum(1 for i in selected if i["start"] <= cutoff),
                "size_files": size_files,
                "scheduled": bool(scheduled),
                "compress_hint": {"files": hint_files, "bytes": hint_bytes},
                "recycle": str(root / RECYCLE_DIR),
                "camera": cam,
            }

        else:  # migrate
            dest_raw = str(tcfg.get("dest") or "").strip()
            if not dest_raw:
                raise ValueError("请先选择迁移目标目录")
            dest = Path(os.path.normpath(os.path.expanduser(dest_raw)))
            if not dest.is_dir():
                raise ValueError("迁移目标目录不存在")
            if not path_allowed(dest, self.cache_dir):
                raise ValueError("迁移目标目录不在授权目录内")
            if not dir_writable(dest):
                raise ValueError("迁移目标目录没有读写权限，请选择飞牛授权的可写文件夹")
            reason = self._migration_dest_error(dest)
            if reason:
                raise ValueError(reason)
            merge = str(tcfg.get("merge") or "none").lower()
            if merge == "hourly" and not FFMPEG:
                raise ValueError("未找到 ffmpeg，无法按小时合并迁移")
            dir_tpl = tcfg["dir_template"]
            name_tpl = tcfg["name_template"]
            active_cutoff = now - 120
            skipped_recent = 0
            source_roots = self._active_source_roots()
            source_keys = {os.path.normcase(os.path.abspath(str(p))) for p in source_roots}
            raw_items: list[dict] = []
            for seg in segs:
                # 迁移所有活动目录里的当前摄像头文件；已归档目录和迁移目标目录不再重复迁移
                if os.path.normcase(os.path.abspath(seg.root or "")) not in source_keys:
                    continue
                try:
                    st = os.stat(seg.path)
                except OSError:
                    continue
                if st.st_size < 1024:
                    continue
                if st.st_mtime > active_cutoff:
                    skipped_recent += 1
                    continue
                item = {
                    "path": seg.path, "rel": seg.sub, "sid": seg.sid,
                    "name": os.path.basename(seg.path), "cam": seg.cam, "day": seg.day,
                    "time": seg.rel, "start": seg.start, "size": st.st_size,
                    "dur": round(float(seg.dur or 60.0), 1),
                    "mtime_ns": st.st_mtime_ns, "scan_root": seg.root or str(root),
                }
                if merge == "hourly":
                    dt = datetime.fromtimestamp(seg.start)
                    item["_gkey"] = (seg.cam, dt.strftime("%Y-%m-%d"), dt.hour)
                else:
                    item["_gkey"] = ("single", seg.sid)
                raw_items.append(item)
            raw_items.sort(key=lambda x: (x["start"], x["path"]))
            gmap: dict = {}
            group_list: list[dict] = []
            for it in raw_items:
                gk = it["_gkey"]
                g = gmap.get(gk)
                if g is None:
                    g = {"id": uuid.uuid4().hex[:10], "cam": it["cam"], "day": it["day"],
                         "start": it["start"], "first_name": it["name"], "sources": [],
                         "size": 0, "dur": 0.0}
                    if merge == "hourly":
                        g["hour"] = int(it["_gkey"][2])
                    gmap[gk] = g
                    group_list.append(g)
                g["sources"].append(it)
                g["size"] += it["size"]
                g["dur"] += float(it.get("dur") or 60.0)
            used_dest: dict[str, dict] = {}
            for g in group_list:
                ctx = _migrate_ctx(g["cam"], g["start"], g["first_name"], merged_hour=(merge == "hourly"))
                dst, rel = _render_migrate_paths(dest, dir_tpl, name_tpl, ctx)
                g["dest"] = str(dst)
                g["dest_rel"] = rel
                g["conflict"] = dst.exists()
                prev = used_dest.get(rel.lower())
                if prev is not None:
                    g["conflict"] = True
                    prev["conflict"] = True
                else:
                    used_dest[rel.lower()] = g
                g["count"] = len(g["sources"])
                g["dur"] = round(g["dur"], 1)
                for it in g["sources"]:
                    it["dest"] = g["dest"]
                    it["dest_rel"] = g["dest_rel"]
                    it["conflict"] = g["conflict"]
                    it["group_id"] = g["id"]
                    it.pop("_gkey", None)
                groups.append(g)
            items = raw_items
            items.sort(key=lambda x: (x["cam"], x["day"], x["name"]))
            conflicts = sum(1 for g in group_list if g["conflict"])
            total = sum(i["size"] for i in items)
            summary = {
                "files": len(items), "bytes": total, "conflicts": conflicts,
                "outputs": len(group_list),
                "dest": str(dest), "source": "、".join(source_roots),
                "sources": source_roots, "source_root": str(root),
                "dir_template": dir_tpl, "name_template": name_tpl,
                "layout": f"{dir_tpl}/{name_tpl}.mp4",
                "merge": merge, "skipped_recent": skipped_recent,
                "camera": cam,
            }

        return {
            "id": uuid.uuid4().hex[:12], "task": task, "created": now,
            "expires": now + self.PLAN_TTL, "root": str(root),
            "roots": source_roots if task == "migrate" else [str(root)],
            "camera": cam, "params": tcfg, "summary": summary, "items": items,
            "groups": groups, "scheduled": scheduled,
        }

    @staticmethod
    def _public_item(it: dict) -> dict:
        out = {
            "rel": it.get("rel", ""), "name": it.get("name", ""),
            "cam": it.get("cam", ""), "day": it.get("day", ""),
            "time": it.get("time", 0), "size": it.get("size", 0),
        }
        if "dest_rel" in it:
            out["dest_rel"] = it["dest_rel"]
            out["conflict"] = bool(it.get("conflict"))
        if "est_after" in it:
            for k in ("dur", "width", "height", "vcodec", "probed",
                      "est_after", "est_saved", "est_ratio"):
                out[k] = it.get(k)
        return out

    def _public_plan(self, plan: dict) -> dict:
        items = plan["items"]
        public_items = [self._public_item(i) for i in items[:200]]
        return {
            "id": plan["id"], "task": plan["task"], "created": plan["created"],
            "expires": plan["expires"], "camera": plan.get("camera", ""),
            "summary": plan["summary"],
            "items": public_items, "truncated": max(0, len(items) - len(public_items)),
        }

    def preview(self, task: str, camera: str | None = None) -> dict:
        plan = self._build_plan(task, camera=camera)
        with self.lock:
            now = time.time()
            self._plans = {k: v for k, v in self._plans.items() if v.get("expires", 0) > now}
            self._plans[plan["id"]] = plan
            while len(self._plans) > 12:
                self._plans.pop(next(iter(self._plans)))
        return self._public_plan(plan)

    def start_run(self, task: str, plan_id: str) -> dict:
        if task not in MT_TASKS:
            raise ValueError("未知的维护任务")
        with self.lock:
            plan = self._plans.get(plan_id)
            if not plan or plan.get("task") != task:
                raise ValueError("预览已失效，请重新预览")
            if plan.get("expires", 0) < time.time():
                self._plans.pop(plan_id, None)
                raise ValueError("预览已过期，请重新预览")
        if task == "migrate" and plan["summary"].get("conflicts", 0):
            raise RuntimeError("目标目录存在同名文件，请更换目标目录或处理冲突后再试")
        self._ensure_idle()
        return self._launch(task, plan, manual=True, consume_plan=True)

    # -- 任务启动与历史 ---------------------------------------------------
    def _launch(self, task: str, plan: dict | None, manual: bool,
                consume_plan: bool = False, runner=None,
                total: int = 0, bytes_total: int = 0, camera: str = "") -> dict:
        with self.lock:
            if self.running is not None:
                raise RuntimeError("已有维护任务正在执行，请稍候")
        if self.app.scanning:
            raise RuntimeError("正在扫描录像目录，请稍候")
        if plan is not None:
            total = int((plan.get("summary") or {}).get("outputs") or 0) \
                if plan.get("task") == "migrate" and plan.get("groups") else len(plan.get("items") or [])
            if not total:
                total = len(plan.get("items") or [])
            bytes_total = sum(int(i.get("size") or 0) for i in (plan.get("items") or []))
        cam = str((plan or {}).get("camera") or camera or "")
        job_camera = cam
        job = {
            "id": uuid.uuid4().hex[:12], "task": task, "manual": bool(manual),
            "camera": job_camera,
            "phase": "running", "started": int(time.time()),
            "done": 0, "total": int(total), "bytes_done": 0, "bytes_total": int(bytes_total),
            "current": "", "saved_bytes": 0, "error": "", "cancel_requested": False,
        }
        with self.lock:
            if self.running is not None:
                raise RuntimeError("已有维护任务正在执行，请稍候")
            self.running = job
            self.cancel_event.clear()
            if consume_plan and plan:
                self._plans.pop(plan["id"], None)

        if runner is None:
            runner = lambda j: self._run_dispatch(task, plan, j)

        def worker():
            status = "done"
            summary: dict = {}
            error = ""
            error_tb = ""
            try:
                status, summary = runner(job)
            except _MaintCancelled:
                status = "cancelled"
            except Exception as exc:
                status = "failed"
                error = str(exc) or type(exc).__name__
                error_tb = traceback.format_exc()
            finally:
                ended = {
                    "id": job["id"], "task": task, "manual": bool(manual),
                    "camera": job.get("camera", ""),
                    "started": job["started"], "finished": int(time.time()),
                    "status": status, "summary": summary, "error": error,
                    "files": summary.get("files", job.get("done", 0)) if isinstance(summary, dict) else 0,
                    "bytes": summary.get("bytes", 0) if isinstance(summary, dict) else 0,
                }
                with self.lock:
                    self.history.insert(0, ended)
                    self.history = self.history[:50]
                    self._save()
                detail = ""
                if isinstance(summary, dict):
                    keys = ("files", "compressed", "skipped", "failed", "no_gain",
                            "deleted", "freed", "offs", "saved", "moved", "merged",
                            "groups", "outputs", "purged", "trash_purged")
                    parts = [f"{k}={summary[k]}" for k in keys if k in summary]
                    if parts:
                        detail = " " + " ".join(parts)
                level = "ERROR" if status == "failed" else "INFO"
                text = (f"维护任务结束 task={task} id={job['id']} status={status} "
                        f"trigger={'manual' if manual else 'scheduled'} "
                        f"camera={job.get('camera') or '默认'}{detail}")
                if error:
                    text += f" error={error}"
                if level == "ERROR":
                    self.app.logs.error(text)
                    if error_tb:
                        self.app.logs.error(f"定时任务异常堆栈 id={job['id']}\n{error_tb}")
                else:
                    self.app.logs.info(text)
                # 日志写入完成后再释放 running，确保测试/接口看到空闲时不会再有收尾日志落盘
                with self.lock:
                    if self.running is job:
                        self.running = None
                    self.cancel_event.clear()

        self.app.logs.info(
            f"维护任务开始 task={task} id={job['id']} "
            f"trigger={'manual' if manual else 'scheduled'} "
            f"camera={job_camera or '默认'} total={job['total']} bytes={job['bytes_total']}")
        threading.Thread(target=worker, daemon=True, name=f"maintenance-{task}").start()
        return dict(job)

    def cancel(self) -> bool:
        with self.lock:
            if self.running is None:
                return False
            self.cancel_event.set()
            self.running["cancel_requested"] = True
            task = self.running.get("task", "")
            job_id = self.running.get("id", "")
        self.app.logs.info(f"请求取消维护任务 task={task} id={job_id}")
        return True

    def _job_update(self, **kw) -> None:
        with self.lock:
            if self.running is not None:
                self.running.update(kw)

    def _add_history(self, task, manual, started, status, summary, error="", camera="") -> None:
        self.history.insert(0, {
            "id": uuid.uuid4().hex[:12], "task": task, "manual": bool(manual),
            "camera": str(camera or ""),
            "started": int(started), "finished": int(time.time()), "status": status,
            "summary": summary if isinstance(summary, dict) else {}, "error": error,
            "files": (summary or {}).get("files", 0) if isinstance(summary, dict) else 0,
            "bytes": (summary or {}).get("bytes", 0) if isinstance(summary, dict) else 0,
        })
        self.history = self.history[:50]
        if status == "failed":
            self.app.logs.warn(
                f"维护任务未能执行 task={task} trigger={'manual' if manual else 'scheduled'} "
                f"camera={camera or '默认'} error={error}")

    # -- 压缩 -------------------------------------------------------------
    def _run_dispatch(self, task: str, plan: dict, job: dict):
        if task == "compress":
            return self._run_compress(plan, job)
        if task == "cleanup":
            return self._run_cleanup(plan, job)
        if task == "migrate":
            return self._run_migrate(plan, job)
        raise RuntimeError("未知的维护任务")

    def _compress_cmd(self, src: Path, tmp: Path, mode: str, params: dict, hwdecode: bool) -> list[str]:
        enc = self.app.encoder
        cmd = [FFMPEG, "-hide_banner", "-v", "error", "-nostdin", "-y"]
        if mode == "vaapi":
            cmd += ["-vaapi_device", enc.device]
        if hwdecode and mode in ENCODER_HW_ORDER:
            cmd += enc.decode_args(mode, True)
        cmd += ["-i", str(src), "-map", "0:v:0", "-map", "0:a:0?"]
        h = int(params["height"])
        fps = int(params["fps"])
        crf = max(1, min(51, int(params["crf"])))
        scale = f"scale=-2:{h}:force_original_aspect_ratio=decrease"
        gop = max(15, fps * 3)
        if mode == "vaapi":
            cmd += ["-vf", scale + ",format=nv12,hwupload",
                    "-c:v", "h264_vaapi", "-qp", str(crf), "-g", str(gop),
                    "-fps_mode", "cfr", "-r", str(fps)]
        elif mode == "qsv":
            cmd += ["-vf", scale + ",format=nv12",
                    "-c:v", "h264_qsv", "-preset", "veryfast",
                    "-global_quality", str(crf), "-g", str(gop),
                    "-fps_mode", "cfr", "-r", str(fps)]
        elif mode == "nvenc":
            cmd += ["-vf", scale,
                    "-c:v", "h264_nvenc", "-preset", "p4",
                    "-cq", str(crf), "-b:v", "0", "-pix_fmt", "yuv420p",
                    "-g", str(gop), "-fps_mode", "cfr", "-r", str(fps)]
        else:
            cmd += ["-vf", scale,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
                    "-pix_fmt", "yuv420p", "-g", str(gop),
                    "-fps_mode", "cfr", "-r", str(fps)]
        cmd += ["-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "16000",
                "-movflags", "+faststart", "-f", "mp4", str(tmp)]
        return cmd

    def _run_compress(self, plan: dict, job: dict):
        if not FFMPEG:
            raise RuntimeError("未找到 ffmpeg，无法压缩")
        root = Path(plan["root"])
        params = plan["params"]
        items = plan["items"]
        enc = self.app.encoder
        mode = str((plan.get("summary") or {}).get("encoder") or "cpu")
        if mode not in ("cpu", "vaapi", "qsv", "nvenc"):
            mode = "cpu"
        hwdecode_on = bool(getattr(enc, "hwdecode", False) and mode in ENCODER_HW_ORDER)
        done = skipped = failed = saved = fallback_files = 0
        errors: list[str] = []
        status = "done"
        camera = str(plan.get("camera") or "")
        try:
            for idx, item in enumerate(items):
                if self.cancel_event.is_set():
                    status = "cancelled"
                    break
                src = Path(item["path"])
                scan_root = Path(item.get("scan_root") or plan["root"])
                if not _path_under(src, scan_root) or not src.is_file():
                    skipped += 1
                    continue
                try:
                    st = src.stat()
                except OSError:
                    skipped += 1
                    continue
                if st.st_size != item["size"] or st.st_mtime_ns != item.get("mtime_ns", st.st_mtime_ns):
                    skipped += 1
                    continue
                avail = free_bytes(src.parent)
                if 0 <= avail < max(st.st_size, 64 * 1024 * 1024):
                    raise RuntimeError("磁盘剩余空间不足，无法创建压缩临时文件")
                self._job_update(current=item["rel"])
                # 临时文件放在源文件同目录，避免跨文件系统 os.replace 失败
                tmp = src.parent / f".{src.name}.cam-viewer-compress-{os.getpid()}-{uuid.uuid4().hex[:6]}.part"
                attempts: list[tuple[str, bool]] = []
                if mode == "cpu":
                    attempts = [("cpu", False)]
                else:
                    if hwdecode_on:
                        attempts.append((mode, True))
                    attempts += [(mode, False), ("cpu", False)]
                seen: set[tuple[str, bool]] = set()
                ok = False
                cancelled = False
                used_mode = mode
                for amode, hw in attempts:
                    if (amode, hw) in seen:
                        continue
                    seen.add((amode, hw))
                    tmp.unlink(missing_ok=True)
                    cmd = self._compress_cmd(src, tmp, amode, params, hw)
                    try:
                        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                                stderr=subprocess.DEVNULL,
                                                creationflags=CREATE_NO_WINDOW)
                    except OSError as exc:
                        errors.append(f"{item['rel']}: 启动 ffmpeg 失败：{exc}")
                        break
                    while proc.poll() is None:
                        if self.cancel_event.is_set():
                            cancelled = True
                            try:
                                proc.kill()
                            except Exception:
                                pass
                            break
                        time.sleep(0.2)
                    try:
                        proc.wait(timeout=5)
                    except Exception:
                        pass
                    if cancelled:
                        tmp.unlink(missing_ok=True)
                        break
                    if proc.returncode == 0 and tmp.is_file() and mp4_cache_valid(tmp):
                        ok = True
                        used_mode = amode
                        break
                    tmp.unlink(missing_ok=True)
                if cancelled:
                    status = "cancelled"
                    break
                if not ok:
                    failed += 1
                    errors.append(f"{item['rel']}: 转码失败")
                    self._job_update(done=done + skipped + failed)
                    continue
                if used_mode != mode:
                    fallback_files += 1
                # 转码期间源文件被写入/替换/压缩时放弃替换，避免覆盖新内容
                try:
                    st_now = src.stat()
                except OSError:
                    tmp.unlink(missing_ok=True)
                    skipped += 1
                    continue
                if st_now.st_size != st.st_size or st_now.st_mtime_ns != st.st_mtime_ns:
                    tmp.unlink(missing_ok=True)
                    skipped += 1
                    continue
                old_size = st.st_size
                new_size = tmp.stat().st_size
                key = os.path.normcase(os.path.abspath(str(src)))
                if new_size >= old_size * 0.98:
                    tmp.unlink(missing_ok=True)
                    skipped += 1
                    with self.lock:
                        self.compressed[key] = {
                            "size": old_size, "mtime_ns": st.st_mtime_ns,
                            "at": int(time.time()), "no_gain": True, "saved": 0,
                            "cam": item.get("cam") or camera, "camera": camera,
                            "encoder": used_mode,
                        }
                    self._job_update(done=done + skipped + failed)
                    continue
                try:
                    os.replace(tmp, src)
                    os.utime(src, ns=(st.st_atime_ns, st.st_mtime_ns))
                except OSError as exc:
                    tmp.unlink(missing_ok=True)
                    failed += 1
                    errors.append(f"{item['rel']}: 替换原文件失败：{exc}")
                    self._job_update(done=done + skipped + failed)
                    continue
                newst = src.stat()
                gain = old_size - newst.st_size
                saved += max(0, gain)
                done += 1
                with self.lock:
                    self.compressed[key] = {
                        "size": newst.st_size, "mtime_ns": newst.st_mtime_ns,
                        "at": int(time.time()), "no_gain": False, "saved": max(0, gain),
                        "cam": item.get("cam") or camera, "camera": camera,
                        "encoder": used_mode,
                    }
                self._job_update(done=done + skipped + failed, saved_bytes=saved)
        finally:
            pass
        self._rescan(root)
        self._rescan_linked()
        summary = {"files": len(items), "bytes": sum(i["size"] for i in items),
                   "compressed": done, "skipped": skipped, "failed": failed,
                   "saved": saved, "encoder": mode, "fallback_files": fallback_files,
                   "camera": camera, "errors": errors[:5]}
        if failed and status == "done":
            status = "failed" if done == 0 else "done"
        return status, summary

    # -- 清理 / 回收 ------------------------------------------------------
    def _run_cleanup(self, plan: dict, job: dict):
        root = Path(plan["root"])
        cfg = plan["params"]
        items = plan["items"]
        camera = str(plan.get("camera") or "")
        mode = cfg.get("mode", "recycle")
        status = "done"
        errors: list[str] = []
        if mode == "delete":
            deleted = deleted_bytes = 0
            for item in items:
                if self.cancel_event.is_set():
                    status = "cancelled"
                    break
                src = Path(item["path"])
                scan_root = Path(item.get("scan_root") or root)
                if not _path_under(src, scan_root) or not src.is_file():
                    continue
                try:
                    st = src.stat()
                except OSError as exc:
                    errors.append(f"{item['rel']}: {exc}")
                    continue
                if st.st_size != item.get("size", st.st_size) or st.st_mtime_ns != item.get("mtime_ns", st.st_mtime_ns):
                    continue
                self._job_update(current=item["rel"])
                try:
                    src.unlink()
                except OSError as exc:
                    errors.append(f"{item['rel']}: {exc}")
                    continue
                key = os.path.normcase(os.path.abspath(str(src)))
                with self.lock:
                    self.compressed.pop(key, None)
                deleted += 1
                deleted_bytes += st.st_size
                self._job_update(done=deleted, bytes_done=deleted_bytes)
            for sr in self.app.scan_roots():
                self._prune_empty_dirs(sr)
            purged = self._purge_expired_trash(root, int(cfg.get("trash_days", 7)),
                                              float(cfg.get("trash_max_gb") or 0),
                                              camera=camera or None)
            self._rescan(root)
            self._rescan_linked()
            summary = {"files": len(items), "bytes": deleted_bytes, "moved": 0,
                       "deleted": deleted, "freed": deleted_bytes, "mode": "delete",
                       "camera": camera, "batch": "", "purged": purged, "errors": errors[:5]}
            if errors and deleted == 0 and status == "done":
                status = "failed"
            return status, summary

        batch_id = time.strftime("%Y%m%d-%H%M%S")
        recycle_root = root / RECYCLE_DIR
        batch_dir = recycle_root / batch_id
        n = 2
        while batch_dir.exists():
            batch_dir = recycle_root / f"{batch_id}-{n}"
            n += 1
        batch_id = batch_dir.name
        manifest = {"id": batch_id, "task": "cleanup", "created": int(time.time()),
                    "root": str(root), "status": "running", "ops": [],
                    "camera": camera, "files": 0, "bytes": 0}
        ops = manifest["ops"]
        try:
            recycle_root.mkdir(parents=True, exist_ok=True)
            for item in items:
                if self.cancel_event.is_set():
                    status = "cancelled"
                    break
                src = Path(item["path"])
                scan_root = Path(item.get("scan_root") or root)
                if not _path_under(src, scan_root) or not src.is_file():
                    continue
                rel_parts = [p for p in str(item["rel"]).split("/") if p and p not in (".", "..")]
                if not rel_parts:
                    continue
                if os.path.normcase(os.path.abspath(str(scan_root))) == \
                        os.path.normcase(os.path.abspath(str(root))):
                    tag = "main"
                else:
                    tag = "@" + hashlib.sha1(
                        os.path.normcase(os.path.abspath(str(scan_root))).encode("utf-8")
                    ).hexdigest()[:8]
                dst = batch_dir / tag
                dst = dst.joinpath(*rel_parts)
                if not _path_under(dst, batch_dir):
                    continue
                dst.parent.mkdir(parents=True, exist_ok=True)
                try:
                    st = src.stat()
                    self._job_update(current=item["rel"])
                    try:
                        os.replace(src, dst)
                    except OSError:
                        shutil.move(str(src), str(dst))
                except OSError as exc:
                    errors.append(f"{item['rel']}: {exc}")
                    continue
                ops.append({"rel": "/".join(rel_parts), "trash_rel": str(dst.relative_to(batch_dir)).replace("\\", "/"),
                            "orig_path": str(src), "scan_root": str(scan_root), "size": st.st_size,
                            "mtime_ns": st.st_mtime_ns, "cam": item["cam"], "day": item["day"]})
                manifest["files"] = len(ops)
                manifest["bytes"] = sum(o["size"] for o in ops)
                _atomic_json(batch_dir / "manifest.json", manifest)
                self._prune_empty_dirs(scan_root)
                self._job_update(done=len(ops), bytes_done=manifest["bytes"])
            manifest["status"] = status
            manifest["finished"] = int(time.time())
            if ops:
                _atomic_json(batch_dir / "manifest.json", manifest)
            else:
                try:
                    if batch_dir.is_dir() and not any(batch_dir.iterdir()):
                        batch_dir.rmdir()
                except OSError:
                    pass
        except Exception:
            manifest["status"] = "failed"
            if ops:
                try:
                    _atomic_json(batch_dir / "manifest.json", manifest)
                except OSError:
                    pass
            raise
        purged = self._purge_expired_trash(root, int(cfg.get("trash_days", 7)),
                                              float(cfg.get("trash_max_gb") or 0),
                                              camera=camera or None)
        self._rescan(root)
        self._rescan_linked()
        summary = {"files": len(ops), "bytes": manifest["bytes"], "moved": len(ops),
                   "deleted": 0, "freed": 0, "mode": "recycle", "camera": camera,
                   "batch": batch_id if ops else "", "purged": purged, "errors": errors[:5]}
        return status, summary

    def _list_trash_batches(self, root: Path | None = None, camera: str | None = None) -> list[dict]:
        root = root or self.app.root
        if not root:
            return []
        rdir = Path(root) / RECYCLE_DIR
        out = []
        cam_filter = str(camera or "").strip()
        try:
            dirs = [p for p in rdir.iterdir() if p.is_dir()]
        except OSError:
            return []
        for d in dirs:
            try:
                m = json.loads((d / "manifest.json").read_text("utf-8"))
            except (OSError, ValueError):
                continue
            ops = m.get("ops")
            if not isinstance(ops, list):
                continue
            batch_cam = str(m.get("camera") or "").strip()
            if not batch_cam:
                cams = {str(o.get("cam") or "").strip() for o in ops if isinstance(o, dict)}
                cams.discard("")
                if len(cams) == 1:
                    batch_cam = next(iter(cams))
            if cam_filter and batch_cam != cam_filter:
                continue
            out.append({
                "id": d.name, "created": int(m.get("created") or 0),
                "files": len(ops), "camera": batch_cam,
                "bytes": sum(int(o.get("size") or 0) for o in ops if isinstance(o, dict)),
            })
        out.sort(key=lambda x: x.get("created", 0), reverse=True)
        return out

    def _select_trash_purge(self, root: Path, days: int, max_gb: float = 0,
                            camera: str | None = None) -> list[dict]:
        """回收站清理规则：超过保留天数或总大小超过上限，满足任意一条即删除，按最旧批次优先。"""
        batches = sorted(self._list_trash_batches(root, camera=camera),
                         key=lambda x: (x.get("created", 0), x.get("id", "")))
        limit = int(round(float(max_gb or 0) * 1024 ** 3))
        total = sum(int(b.get("bytes") or 0) for b in batches)
        now = time.time()
        chosen = []
        for b in batches:
            expired = now - b["created"] > days * 86400
            over_size = limit > 0 and total > limit
            if expired or over_size:
                chosen.append(b)
                total -= int(b.get("bytes") or 0)
        return chosen

    def _purge_expired_trash(self, root: Path, days: int, max_gb: float = 0,
                             camera: str | None = None) -> dict:
        rdir = root / RECYCLE_DIR
        purged_files = purged_bytes = 0
        for b in self._select_trash_purge(root, days, max_gb, camera=camera):
            batch_dir = rdir / b["id"]
            try:
                m = json.loads((batch_dir / "manifest.json").read_text("utf-8"))
            except (OSError, ValueError):
                m = {}
            for op in (m.get("ops") or []):
                rel = op.get("rel") if isinstance(op, dict) else None
                if not rel:
                    continue
                if op.get("orig_path"):
                    original = Path(op["orig_path"])
                else:
                    original = root.joinpath(*[p for p in str(rel).split("/") if p and p not in (".", "..")])
                key = os.path.normcase(os.path.abspath(str(original)))
                with self.lock:
                    self.compressed.pop(key, None)
            try:
                shutil.rmtree(batch_dir)
                purged_files += b["files"]
                purged_bytes += b["bytes"]
            except OSError:
                continue
        return {"files": purged_files, "bytes": purged_bytes}

    def purge_expired_trash(self, camera: str | None = None) -> dict:
        root = self.app.root
        if not root:
            return {}
        cl = self.config_for(camera)["cleanup"] if camera else self.config["cleanup"]
        return self._purge_expired_trash(Path(root), int(cl["trash_days"]),
                                         float(cl.get("trash_max_gb") or 0),
                                         camera=str(camera or "").strip() or None)

    def restore_batch(self, batch_id: str) -> dict:
        if not BATCH_ID_RE.match(str(batch_id or "")):
            raise ValueError("批次号格式不正确")
        root = self.app.root
        if not root or not self.app.root_allowed():
            raise ValueError("还没有选择可用的录像目录")
        self._ensure_idle()
        batch_dir = Path(root) / RECYCLE_DIR / batch_id
        if not batch_dir.is_dir():
            raise ValueError("回收批次不存在")
        try:
            m = json.loads((batch_dir / "manifest.json").read_text("utf-8"))
        except (OSError, ValueError):
            raise ValueError("回收批次清单损坏")
        ops = m.get("ops") if isinstance(m.get("ops"), list) else []
        total = len(ops)
        total_bytes = sum(int(o.get("size") or 0) for o in ops if isinstance(o, dict))

        def runner(job):
            return self._run_restore(batch_dir, ops, job)

        return self._launch("restore", None, True, runner=runner,
                            total=total, bytes_total=total_bytes,
                            camera=str(m.get("camera") or ""))

    def _run_restore(self, batch_dir: Path, ops: list, job: dict):
        root = Path(self.app.root)
        allowed_roots = self.app.scan_roots()
        recycle_manifest = batch_dir / "manifest.json"
        # 先确认所有原路径都空着，避免恢复一半覆盖新文件
        todo = []
        for op in ops:
            rel = str(op.get("rel") or "")
            parts = [p for p in rel.split("/") if p and p not in (".", "..")]
            if not parts:
                continue
            trash_rel = str(op.get("trash_rel") or rel)
            trash_parts = [p for p in trash_rel.split("/") if p and p not in (".", "..")]
            src_trash = batch_dir.joinpath(*trash_parts)
            if not src_trash.is_file():
                # 兼容旧批次：文件直接按原相对路径放在批次目录下
                alt = batch_dir.joinpath(*parts)
                if alt.is_file():
                    src_trash = alt
                else:
                    continue
            dst = Path(op["orig_path"]) if op.get("orig_path") else root.joinpath(*parts)
            if not any(_path_under(dst, sr) for sr in allowed_roots) or not path_allowed(dst, self.cache_dir):
                continue
            if dst.exists():
                raise RuntimeError(f"原位置已存在同名文件：{rel}")
            todo.append((src_trash, dst, op))
        remaining = list(todo)
        status = "done"
        for i, (src_trash, dst, op) in enumerate(todo):
            if self.cancel_event.is_set():
                status = "cancelled"
                break
            dst.parent.mkdir(parents=True, exist_ok=True)
            self._job_update(current=op.get("rel", ""))
            try:
                try:
                    os.replace(src_trash, dst)
                except OSError:
                    shutil.move(str(src_trash), str(dst))
            except OSError as exc:
                raise RuntimeError(f"恢复失败：{op.get('rel', '')}：{exc}")
            remaining.remove((src_trash, dst, op))
            with self.lock:
                self._job_update(done=i + 1, bytes_done=job.get("bytes_done", 0))
        if status == "done":
            shutil.rmtree(batch_dir, ignore_errors=True)
            try:
                p = batch_dir.parent
                if p.is_dir() and not any(p.iterdir()):
                    p.rmdir()
            except OSError:
                pass
        else:
            m = {"id": batch_dir.name, "task": "cleanup", "created": int(time.time()),
                 "root": str(root), "status": "partial",
                 "camera": str(job.get("camera") or ""),
                 "ops": [op for _, _, op in remaining],
                 "files": len(remaining),
                 "bytes": sum(int(op.get("size") or 0) for _, _, op in remaining)}
            _atomic_json(recycle_manifest, m)
        self._rescan(root)
        self._rescan_linked()
        return status, {"files": len(todo) - len(remaining), "bytes": 0,
                        "remaining": len(remaining)}

    # -- 迁移 / 回滚 ------------------------------------------------------
    def _migration_dir(self) -> Path:
        return self.cache_dir / "migration-runs"

    def _list_migrations(self) -> list[dict]:
        out = []
        mdir = self._migration_dir()
        try:
            files = sorted(mdir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return []
        for p in files[:12]:
            try:
                m = json.loads(p.read_text("utf-8"))
            except (OSError, ValueError):
                continue
            ops = m.get("ops") if isinstance(m.get("ops"), list) else []
            status = m.get("status", "unknown")
            out.append({
                "id": p.stem, "created": int(m.get("created") or 0),
                "finished": int(m.get("finished") or 0), "status": status,
                "camera": str(m.get("camera") or ""),
                "merge": str(m.get("merge") or "none"),
                "source_root": m.get("source_root", ""), "dest_root": m.get("dest_root", ""),
                "files": len(ops), "bytes": sum(int(o.get("size") or 0) for o in ops if isinstance(o, dict)),
                "error": m.get("error", ""),
                "can_rollback": status == "done" and bool(ops),
            })
        out.sort(key=lambda x: x.get("created", 0), reverse=True)
        return out

    def _rewrite_compressed_prefix(self, old_root, new_root) -> None:
        oldp = os.path.normcase(os.path.abspath(str(old_root))).rstrip(os.sep) + os.sep
        newp = os.path.normcase(os.path.abspath(str(new_root))).rstrip(os.sep) + os.sep
        with self.lock:
            out = {}
            for k, v in self.compressed.items():
                if k.startswith(oldp):
                    out[newp + k[len(oldp):]] = v
                else:
                    out[k] = v
            self.compressed = out

    def _rewrite_compressed_ops(self, ops: list[dict], reverse: bool = False) -> None:
        """迁移/回滚后同步已压缩记录：普通迁移把记录从源路径搬到目标路径。

        目录模板可自定义后，目标文件名与源不同，不能再用目录前缀改写；按 op 精确搬迁。
        合并迁移的源文件已被合并文件替代，源文件的已压缩记录直接移除。
        """
        changed = False
        with self.lock:
            for op in ops:
                if op.get("merged"):
                    for p in (op.get("orig_paths") or []):
                        k = os.path.normcase(os.path.abspath(str(p)))
                        if self.compressed.pop(k, None) is not None:
                            changed = True
                    k = os.path.normcase(os.path.abspath(str(op.get("dst") or "")))
                    if self.compressed.pop(k, None) is not None:
                        changed = True
                    continue
                old_p = op.get("dst") if reverse else op.get("src")
                new_p = op.get("src") if reverse else op.get("dst")
                if not old_p or not new_p:
                    continue
                ok = os.path.normcase(os.path.abspath(str(old_p)))
                nk = os.path.normcase(os.path.abspath(str(new_p)))
                rec = self.compressed.pop(ok, None)
                if rec:
                    rec = dict(rec)
                    rec["mtime_ns"] = int(op.get("mtime_ns") or rec.get("mtime_ns") or 0)
                    rec["cam"] = str(op.get("cam") or rec.get("cam") or "")
                    self.compressed[nk] = rec
                    changed = True
        if changed:
            self._save()

    def _run_ffmpeg_merge(self, cmd: list[str], tmp: Path) -> bool:
        """执行合并用的 ffmpeg 命令；可被取消。返回是否成功产出文件。"""
        tmp.unlink(missing_ok=True)
        err_path = tmp.parent / f".{tmp.name}.ffmpeg-err"
        self._last_ffmpeg_error = ""
        try:
            err_file = open(err_path, "wb")
        except OSError:
            err_file = None
        try:
            try:
                proc = subprocess.Popen(
                    cmd, stdout=subprocess.DEVNULL,
                    stderr=err_file if err_file is not None else subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW)
            except OSError as exc:
                self._last_ffmpeg_error = f"无法启动 ffmpeg：{exc}"
                return False
            cancelled = False
            while proc.poll() is None:
                if self.cancel_event.is_set():
                    cancelled = True
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    break
                time.sleep(0.2)
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
            if err_file is not None:
                try:
                    err_file.close()
                except OSError:
                    pass
                err_file = None
                try:
                    raw_err = err_path.read_text("utf-8", errors="replace").strip()
                except OSError:
                    raw_err = ""
                self._last_ffmpeg_error = " ".join(raw_err.split())[-600:]
            if cancelled:
                tmp.unlink(missing_ok=True)
                raise _MaintCancelled()
            if proc.returncode != 0:
                tmp.unlink(missing_ok=True)
                return False
            return tmp.is_file() and mp4_cache_valid(tmp)
        finally:
            if err_file is not None:
                try:
                    err_file.close()
                except OSError:
                    pass
            err_path.unlink(missing_ok=True)

    def _run_migrate(self, plan: dict, job: dict):
        root = Path(plan["root"])
        dest = Path(plan["summary"]["dest"])
        source_roots = [str(x) for x in (plan.get("roots") or plan["summary"].get("sources") or [root])]
        items = plan["items"]
        groups = plan.get("groups") or []
        merge = str(plan["summary"].get("merge") or "none")
        camera = str(plan.get("camera") or "")
        if plan["summary"].get("conflicts"):
            raise RuntimeError("目标目录存在同名文件，请处理冲突后再试")
        if not _path_under(dest, dest) or not path_allowed(dest, self.cache_dir):
            raise RuntimeError("迁移目标目录不在授权目录内")
        if not dir_writable(dest):
            raise RuntimeError("迁移目标目录没有读写权限")
        available = free_bytes(dest)
        total_bytes = sum(int(i["size"]) for i in items)
        if 0 <= available < total_bytes + 16 * 1024 * 1024:
            raise RuntimeError("目标目录剩余空间不足")
        if not groups:
            raise RuntimeError("迁移清单为空")
        run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        manifest_path = self._migration_dir() / f"{run_id}.json"
        dest_key = os.path.normcase(os.path.abspath(str(dest)))
        already_linked = any(
            os.path.normcase(os.path.abspath(str(e.get("path") or ""))) == dest_key
            for e in (self.app.linked_roots or [])
        )
        manifest = {"id": run_id, "created": int(time.time()), "source_root": str(root),
                    "source_roots": source_roots,
                    "dest_root": str(dest), "status": "running", "ops": [], "error": "",
                    "camera": camera, "merge": merge,
                    "dir_template": plan["summary"].get("dir_template", ""),
                    "name_template": plan["summary"].get("name_template", ""),
                    "linked_created": not already_linked}
        ops = manifest["ops"]
        moved: list[dict] = []
        backups: list[tuple[Path, Path, dict]] = []
        status = "done"
        try:
            _atomic_json(manifest_path, manifest)
            for gi, group in enumerate(groups):
                if self.cancel_event.is_set():
                    raise _MaintCancelled()
                srcs = [Path(it["path"]) for it in group["sources"]]
                dst = Path(group["dest"])
                if not _path_under(dst, dest):
                    raise RuntimeError(f"目标路径越界：{group['dest_rel']}")
                if dst.exists():
                    raise RuntimeError(f"目标文件已存在：{group['dest_rel']}")
                snaps = []
                for it, src in zip(group["sources"], srcs):
                    if not any(_path_under(src, sr) for sr in source_roots) or not src.is_file():
                        raise RuntimeError(f"源文件不存在：{it['rel']}")
                    st = src.stat()
                    if st.st_size != it["size"] or st.st_mtime_ns != it["mtime_ns"]:
                        raise RuntimeError(
                            f"源文件在预览后发生变化（可能已被压缩或仍在写入）：{it['rel']}，请重新预览")
                    snaps.append(st)
                dst.parent.mkdir(parents=True, exist_ok=True)
                tmp = dst.parent / f".{dst.name}.cam-viewer-part"
                self._job_update(current=group["dest_rel"])
                base_done = job.get("bytes_done", 0)
                base_units = gi
                if len(group["sources"]) == 1:
                    item = group["sources"][0]
                    src = srcs[0]
                    def on_bytes(n, base=base_done):
                        with self.lock:
                            if self.running is not None:
                                self.running["bytes_done"] = base + n
                    _copy_verified(src, tmp, self.cancel_event, on_bytes)
                    st = src.stat()
                    if st.st_size != item["size"] or st.st_mtime_ns != item["mtime_ns"]:
                        tmp.unlink(missing_ok=True)
                        raise RuntimeError(f"迁移期间源文件发生变化：{item['rel']}")
                    try:
                        os.replace(tmp, dst)
                        os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))
                    except BaseException:
                        tmp.unlink(missing_ok=True)
                        raise
                    _write_sources_meta(dst.parent, [{
                        "name": dst.name, "start": item["start"], "dur": item.get("dur") or 60.0,
                    }])
                    op = {"src": str(src), "dst": str(dst), "rel": item["rel"],
                          "dest_rel": item["dest_rel"], "size": st.st_size,
                          "mtime_ns": st.st_mtime_ns, "cam": item["cam"], "day": item["day"],
                          "start": item["start"], "dur": item.get("dur") or 60.0}
                    ops.append(op)
                    moved.append(op)
                    _atomic_json(manifest_path, manifest)
                    try:
                        src.unlink()
                    except OSError as exc:
                        # 源文件删不掉：清掉刚复制出的目标副本与元数据，保持一致
                        try:
                            dst.unlink(missing_ok=True)
                        except OSError:
                            pass
                        _write_sources_meta(dst.parent, [], remove=[dst.name])
                        ops.remove(op)
                        moved.remove(op)
                        _atomic_json(manifest_path, manifest)
                        raise RuntimeError(f"删除源文件失败：{item['rel']}：{exc}")
                    self._job_update(done=base_units + 1, bytes_done=base_done + st.st_size)
                    continue

                # ---- 按小时合并：多个源片段无损拼接（失败自动改用 CPU 重编码兜底）----
                if not FFMPEG:
                    raise RuntimeError("未找到 ffmpeg，无法按小时合并")
                list_path = dst.parent / f".{dst.name}.cam-viewer-concat.txt"
                lines = []
                for src in srcs:
                    esc_path = str(src).replace("'", "'\\''")
                    lines.append(f"file '{esc_path}'\n")
                try:
                    list_path.write_text("".join(lines), "utf-8")
                except OSError as exc:
                    raise RuntimeError(f"写入合并清单失败：{exc}")
                # 校验合并结果时长，避免 ffmpeg 只写出第一个片段却被当成完整合并结果。
                # 只有结果明显短于预览时长时才逐个 probe 源片段，正常合并无需额外开销。
                expected_dur = None

                def expected_total() -> float:
                    nonlocal expected_dur
                    if expected_dur is not None:
                        return expected_dur
                    total = 0.0
                    probed = 0
                    for s in srcs:
                        try:
                            d = self.app.encoder.probe_duration(str(s))
                        except Exception:
                            d = None
                        if d and d > 0.5:
                            total += float(d)
                            probed += 1
                    expected_dur = total if probed == len(srcs) else 0.0
                    return expected_dur

                def merge_ok(path: Path) -> tuple[bool, float]:
                    if not path.is_file() or not mp4_cache_valid(path):
                        return False, 0.0
                    try:
                        dur = float(self.app.encoder.probe_duration(str(path)) or 0.0)
                    except Exception:
                        dur = 0.0
                    if dur <= 0.2:
                        return False, dur
                    planned = float(group.get("dur") or 0.0)
                    if planned > 1.0 and dur >= planned * 0.75:
                        return True, dur
                    exp = expected_total()
                    if exp > 0 and dur < exp * 0.75:
                        return False, dur
                    return True, dur

                def reenc_cmd(mode: str) -> list[str]:
                    cmd = [FFMPEG, "-hide_banner", "-v", "error", "-nostdin", "-y"]
                    if mode == "vaapi":
                        cmd += ["-vaapi_device", self.app.encoder.device]
                    cmd += ["-f", "concat", "-safe", "0", "-i", str(list_path),
                            "-map", "0:v:0", "-map", "0:a:0?"]
                    if mode == "qsv":
                        cmd += ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=nv12",
                                "-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", "20"]
                    elif mode == "vaapi":
                        cmd += ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=nv12,hwupload",
                                "-c:v", "h264_vaapi", "-qp", "20"]
                    elif mode == "nvenc":
                        cmd += ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "20",
                                "-b:v", "0", "-pix_fmt", "yuv420p"]
                    else:
                        cmd += ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                                "-pix_fmt", "yuv420p"]
                    cmd += ["-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "16000",
                            "-movflags", "+faststart", "-f", "mp4", str(tmp)]
                    return cmd

                ok = False
                probe_dur = 0.0
                last_dur = 0.0
                last_err = ""
                try:
                    copy_cmd = [
                        FFMPEG, "-hide_banner", "-v", "error", "-nostdin", "-y",
                        "-f", "concat", "-safe", "0", "-i", str(list_path),
                        "-map", "0:v:0", "-map", "0:a:0?",
                        "-c", "copy", "-movflags", "+faststart", "-f", "mp4", str(tmp),
                    ]
                    ok = self._run_ffmpeg_merge(copy_cmd, tmp)
                    if ok:
                        ok, probe_dur = merge_ok(tmp)
                    if not ok:
                        last_dur = max(last_dur, probe_dur)
                        last_err = getattr(self, "_last_ffmpeg_error", "") or last_err
                        tmp.unlink(missing_ok=True)
                        modes: list[str] = []
                        active = getattr(self.app.encoder, "active", "cpu")
                        if active in ("qsv", "vaapi", "nvenc"):
                            modes.append(active)
                        modes.append("cpu")
                        for m in ("qsv", "vaapi", "nvenc"):
                            if m not in modes and self.app.encoder.availability.get(m, (False, ""))[0]:
                                modes.append(m)
                        for mode in modes:
                            if self.cancel_event.is_set():
                                raise _MaintCancelled()
                            ok = self._run_ffmpeg_merge(reenc_cmd(mode), tmp)
                            if ok:
                                ok, probe_dur = merge_ok(tmp)
                            if ok:
                                break
                            if probe_dur > 0:
                                last_dur = max(last_dur, probe_dur)
                            last_err = getattr(self, "_last_ffmpeg_error", "") or last_err
                            tmp.unlink(missing_ok=True)
                finally:
                    list_path.unlink(missing_ok=True)
                if not ok:
                    tmp.unlink(missing_ok=True)
                    exp_total = expected_dur or 0.0
                    if exp_total > 0 and last_dur > 0.2:
                        raise RuntimeError(
                            f"按小时合并结果时长异常：{group['dest_rel']}（实际约 {round(last_dur, 1)} 秒，"
                            f"源片段合计约 {round(exp_total, 1)} 秒）")
                    detail = f"：{last_err[:200]}" if last_err else ""
                    raise RuntimeError(f"按小时合并失败：{group['dest_rel']}{detail}")
                if probe_dur <= 0.2:
                    tmp.unlink(missing_ok=True)
                    raise RuntimeError(f"合并结果时长校验失败：{group['dest_rel']}")
                # 合并耗时较长，落盘前再次确认所有源文件在合并期间没有被改写/追加
                for it, src, st0 in zip(group["sources"], srcs, snaps):
                    try:
                        st1 = src.stat()
                    except OSError:
                        tmp.unlink(missing_ok=True)
                        raise RuntimeError(f"合并期间源文件消失：{it['rel']}")
                    if st1.st_size != st0.st_size or st1.st_mtime_ns != st0.st_mtime_ns:
                        tmp.unlink(missing_ok=True)
                        raise RuntimeError(f"合并期间源文件发生变化：{it['rel']}")
                try:
                    os.replace(tmp, dst)
                    os.utime(dst, ns=(snaps[0].st_atime_ns, snaps[0].st_mtime_ns))
                except BaseException:
                    tmp.unlink(missing_ok=True)
                    raise
                _write_sources_meta(dst.parent, [{
                    "name": dst.name, "start": group["start"], "dur": round(probe_dur, 3),
                }])
                group_backups: list[tuple[Path, Path, dict]] = []
                try:
                    for bi, (it, src) in enumerate(zip(group["sources"], srcs)):
                        # 隐藏备份文件放在源文件同目录，保证 os.replace 不会跨分区失败
                        bp = src.parent / f".{src.name}.cam-viewer-migrate-{run_id}"
                        os.replace(src, bp)
                        group_backups.append((src, bp, it))
                except BaseException:
                    for orig, bp, _it in reversed(group_backups):
                        try:
                            if bp.exists():
                                orig.parent.mkdir(parents=True, exist_ok=True)
                                os.replace(bp, orig)
                        except OSError:
                            pass
                    try:
                        dst.unlink(missing_ok=True)
                    except OSError:
                        pass
                    _write_sources_meta(dst.parent, [], remove=[dst.name])
                    raise
                backups.extend(group_backups)
                restore_path = srcs[0].parent / dst.name
                op = {"src": str(restore_path), "dst": str(dst), "rel": group["sources"][0]["rel"],
                      "dest_rel": group["dest_rel"], "size": dst.stat().st_size,
                      "orig_bytes": group["size"], "mtime_ns": snaps[0].st_mtime_ns,
                      "cam": group["cam"], "day": group["day"], "start": group["start"],
                      "dur": round(probe_dur, 3), "merged": True,
                      "count": len(srcs), "sources": [it["rel"] for it in group["sources"]],
                      "orig_paths": [str(s) for s in srcs]}
                ops.append(op)
                moved.append(op)
                _atomic_json(manifest_path, manifest)
                self._job_update(done=base_units + 1, bytes_done=base_done + group["size"])
            for _orig, bp, _it in backups:
                try:
                    bp.unlink(missing_ok=True)
                except OSError:
                    pass
            for sr in source_roots:
                self._prune_empty_dirs(Path(sr))
            # 不切换当前主目录：摄像头继续往原目录写，新目录作为归档目录关联进来，
            # 两个目录里同名顶层摄像头文件夹会合并到同一条时间轴。
            # 如果目标目录位于某个活动目录内部，会作为固定归属当前摄像头的归档目录关联。
            if already_linked:
                # 目标目录之前已经关联为归档目录，无需重复关联，只刷新索引
                self._rescan(root)
            else:
                self.app.link_root(dest, camera=camera, wait=True, archive=True)
            manifest["linked"] = True
            manifest["status"] = "done"
            manifest["finished"] = int(time.time())
            _atomic_json(manifest_path, manifest)
            self._rewrite_compressed_ops(ops)
            merged_saved = 0
            if merge == "hourly":
                merged_saved = max(0, total_bytes - sum(int(o.get("size") or 0) for o in ops))
            summary = {"files": len(items), "outputs": len(ops),
                       "bytes": total_bytes, "dest": str(dest),
                       "run_id": run_id, "linked": True, "merge": merge,
                       "camera": camera,
                       "saved_by_merge": merged_saved}
            return "done", summary
        except BaseException as exc:
            cancelled = isinstance(exc, _MaintCancelled) or self.cancel_event.is_set()
            if manifest.get("linked") and manifest.get("linked_created", True):
                try:
                    self.app.unlink_root(dest, wait=True)
                except Exception:
                    pass
                manifest["linked"] = False
            rb_errors: list[str] = []
            merged_ops = [o for o in moved if o.get("merged")]
            plain_ops = [o for o in moved if not o.get("merged")]
            for op in reversed(merged_ops):
                try:
                    p = Path(op["dst"])
                    p.unlink(missing_ok=True)
                    _write_sources_meta(p.parent, [], remove=[p.name])
                except OSError as e:
                    rb_errors.append(f"{op.get('dest_rel', '?')}: {e}")
            for orig, bp, _it in reversed(backups):
                try:
                    if bp.exists():
                        if orig.exists():
                            rb_errors.append(f"原位置已存在文件：{orig}")
                        else:
                            orig.parent.mkdir(parents=True, exist_ok=True)
                            os.replace(bp, orig)
                except OSError as e:
                    rb_errors.append(f"{orig}: {e}")
            if plain_ops:
                rb_errors += self._rollback_ops(plain_ops, source_roots)
            self._prune_empty_dirs(dest)
            manifest["status"] = "rolled_back" if not rb_errors else "rollback_failed"
            manifest["error"] = "" if cancelled else (str(exc) or type(exc).__name__)
            if rb_errors:
                manifest["error"] = (manifest["error"] + "；回滚错误：" + "; ".join(rb_errors[:3])).strip("；")
            manifest["finished"] = int(time.time())
            try:
                _atomic_json(manifest_path, manifest)
            except OSError:
                pass
            self._rescan(root)
            if cancelled:
                raise _MaintCancelled()
            raise

    def _rollback_ops(self, ops: list[dict], roots) -> list[str]:
        """把已迁移的文件按逆序复制回原位置，校验 SHA-256 后删除目标文件。"""
        errors: list[str] = []
        if isinstance(roots, (str, Path)):
            roots = [roots]
        for op in reversed(ops):
            try:
                src = Path(op["dst"])
                dst = Path(op["src"])
                if not src.is_file():
                    errors.append(f"缺少目标文件：{op['dest_rel']}")
                    continue
                if dst.exists():
                    errors.append(f"原位置已存在文件：{op['rel']}")
                    continue
                dst.parent.mkdir(parents=True, exist_ok=True)
                tmp = dst.parent / f".{dst.name}.cam-viewer-rb-part"
                _copy_verified(src, tmp)
                os.replace(tmp, dst)
                src.unlink()
                _write_sources_meta(src.parent, [], remove=[src.name])
            except Exception as exc:
                errors.append(f"{op.get('rel', '?')}: {exc}")
        if self.app.root:
            self._prune_empty_dirs(Path(self.app.root))
        for r in roots:
            if r:
                self._prune_empty_dirs(Path(r))
        return errors

    def rollback_migration(self, run_id: str) -> dict:
        if not BATCH_ID_RE.match(str(run_id or "")):
            raise ValueError("迁移记录编号格式不正确")
        self._ensure_idle()
        manifest_path = self._migration_dir() / f"{run_id}.json"
        if not manifest_path.is_file():
            raise ValueError("迁移记录不存在")
        try:
            manifest = json.loads(manifest_path.read_text("utf-8"))
        except (OSError, ValueError):
            raise ValueError("迁移记录损坏")
        if manifest.get("status") != "done":
            raise RuntimeError("只有已完成的迁移才能回滚")
        ops = manifest.get("ops") if isinstance(manifest.get("ops"), list) else []
        if not ops:
            raise RuntimeError("迁移记录里没有文件")
        for op in ops:
            if Path(op["src"]).exists():
                raise RuntimeError(f"原位置已存在同名文件：{op.get('rel', '')}")
            if not Path(op["dst"]).is_file():
                raise RuntimeError(f"迁移后的文件不存在：{op.get('dest_rel', '')}")
        total_bytes = sum(int(o.get("size") or 0) for o in ops)

        def runner(job):
            return self._run_rollback(manifest_path, manifest, job)

        return self._launch("rollback_migration", None, True, runner=runner,
                            total=len(ops), bytes_total=total_bytes,
                            camera=str(manifest.get("camera") or ""))

    def _run_rollback(self, manifest_path: Path, manifest: dict, job: dict):
        ops = manifest["ops"]
        done = 0
        try:
            for i, op in enumerate(ops):
                src_dest = Path(op["dst"])
                original = Path(op["src"])
                original.parent.mkdir(parents=True, exist_ok=True)
                tmp = original.parent / f".{original.name}.cam-viewer-rb-part"
                self._job_update(current=op.get("dest_rel", ""))
                base_done = job.get("bytes_done", 0)
                def on_bytes(n, base=base_done):
                    with self.lock:
                        if self.running is not None:
                            self.running["bytes_done"] = base + n
                _copy_verified(src_dest, tmp, self.cancel_event, on_bytes)
                os.replace(tmp, original)
                if op.get("start") is not None:
                    _write_sources_meta(original.parent, [{
                        "name": original.name, "start": int(op.get("start") or 0),
                        "dur": float(op.get("dur") or 60.0),
                    }])
                _write_sources_meta(src_dest.parent, [], remove=[src_dest.name])
                src_dest.unlink()
                done += 1
                self._job_update(done=i + 1, bytes_done=base_done + int(op.get("size") or 0))
            source_root = Path(manifest["source_root"])
            source_roots = manifest.get("source_roots") or [str(source_root)]
            dest_root = Path(manifest["dest_root"])
            self._rewrite_compressed_ops(ops, reverse=True)
            for sr in source_roots:
                self._prune_empty_dirs(Path(sr))
            self._prune_empty_dirs(dest_root)
            manifest["status"] = "rolled_back"
            manifest["rollback_finished"] = int(time.time())
            _atomic_json(manifest_path, manifest)
            cur_root = self.app.root
            if cur_root and os.path.normcase(os.path.abspath(str(cur_root))) == \
                    os.path.normcase(os.path.abspath(str(source_root))):
                if manifest.get("linked_created", True):
                    try:
                        self.app.unlink_root(dest_root, wait=True)
                    except ValueError:
                        self._rescan(source_root)
                else:
                    # 目标目录在本轮迁移前就已关联，回滚文件时保留该归档关联
                    self._rescan(source_root)
            elif source_root.is_dir() and path_allowed(source_root, self.cache_dir):
                self.app.set_root(source_root, wait=True)
            else:
                self._rescan(dest_root)
            return "done", {"files": done, "bytes": sum(int(o.get("size") or 0) for o in ops)}
        except BaseException:
            manifest["status"] = "rollback_partial"
            manifest["error"] = "回滚中断"
            try:
                _atomic_json(manifest_path, manifest)
            except OSError:
                pass
            raise

    # -- 杂项 -------------------------------------------------------------
    def _prune_empty_dirs(self, root: Path) -> None:
        root = Path(root)
        if not root.is_dir():
            return
        for dirpath, dirnames, filenames in os.walk(root, topdown=False):
            p = Path(dirpath)
            if p == root or p.name in (RECYCLE_DIR, WORK_DIR):
                continue
            try:
                if not any(p.iterdir()):
                    p.rmdir()
            except OSError:
                pass

    def _rescan(self, root: Path) -> None:
        try:
            idx = self.app.index
            if idx and os.path.normcase(os.path.abspath(str(idx.root))) == \
                    os.path.normcase(os.path.abspath(str(root))):
                idx.refresh()
        except Exception:
            pass

    def _rescan_linked(self) -> None:
        """刷新当前索引（Index 内部会同时扫描所有已关联目录）。"""
        if self.app.root:
            self._rescan(Path(self.app.root))

    def api_state(self, camera: str | None = None) -> dict:
        root = self.app.root if self.app.root_allowed() else None
        cam = str(camera or "").strip()
        cfg = self.config_for(cam or None)
        with self.lock:
            running = dict(self.running) if self.running else None
            history = [dict(h) for h in self.history[:50] if
                       (not cam or str(h.get("camera") or "") == cam)][:12]
            comp = {k: v for k, v in self.compressed.items() if
                    (not cam or str((v or {}).get("cam") or (v or {}).get("camera") or "") == cam)}
            compressed_info = {
                "count": len(comp),
                "saved": sum(int((v or {}).get("saved") or 0) for v in comp.values()),
                "camera": cam,
            }
            cameras = self._camera_names()
        batches = self._list_trash_batches(root, camera=cam or None)
        trash = {
            "batches": batches[:10],
            "files": sum(b["files"] for b in batches),
            "bytes": sum(b["bytes"] for b in batches),
            "keep_days": int(cfg["cleanup"]["trash_days"]),
            "max_gb": float(cfg["cleanup"].get("trash_max_gb") or 0),
            "camera": cam,
        }
        migrations = [m for m in self._list_migrations()
                      if (not cam or not m.get("camera") or m.get("camera") == cam)]
        return {
            "version": VERSION,
            "root": str(root) if root else None,
            "camera": cam,
            "cameras": cameras,
            "config": cfg, "running": running, "history": history,
            "trash": trash, "migrations": migrations,
            "compressed": compressed_info,
            "linked_roots": self.app._active_linked_roots() if root else [],
            "now": int(time.time()),
            "server_now": local_now_info(),
        }

class ExportManager:
    """异步导出视频：先在 NAS 本地合并（无损复制，失败回退转码）成 mp4，再供下载。

    - 支持跨天时间范围，按摄像头收集片段；
    - 任务记录持久化到 cache/exports.json，文件保存在 cache/exports/；
    - 完成后的文件按保留天数（默认 3 天，可配置 1~30 天）自动清理，记录保留状态；
    - 服务重启时把中断的 queued/running 任务标为失败，清理临时文件。
    """

    def __init__(self, app):
        self.app = app
        self.cache_dir = Path(app.cache_dir)
        self.dir = self.cache_dir / "exports"
        self.state_file = self.cache_dir / "exports.json"
        self.lock = threading.RLock()
        self.records: list[dict] = []
        self._queue: queue.Queue[str] = queue.Queue()
        self._worker: threading.Thread | None = None
        self._worker_lock = threading.Lock()
        self._stop = threading.Event()
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        self._load()
        self._recover()

    # -- 持久化 -----------------------------------------------------------
    def _load(self) -> None:
        try:
            data = json.loads(self.state_file.read_text("utf-8"))
        except (OSError, ValueError):
            data = {}
        raw = data.get("records") if isinstance(data, dict) else None
        out: list[dict] = []
        allowed = {"queued", "running", "done", "error", "expired", "deleted"}
        for item in (raw if isinstance(raw, list) else []):
            if not isinstance(item, dict):
                continue
            rid = str(item.get("id") or "").strip()
            if not rid:
                continue
            fn = os.path.basename(str(item.get("filename") or "").strip())
            if not fn:
                continue
            try:
                start_ts = int(item.get("start_ts") or 0)
                end_ts = int(item.get("end_ts") or 0)
                created_ts = int(item.get("created_ts") or 0)
            except (TypeError, ValueError):
                continue
            if end_ts <= start_ts or created_ts <= 0:
                continue
            status = str(item.get("status") or "error")
            if status not in allowed:
                status = "error"
            rec = {
                "id": rid,
                "camera": str(item.get("camera") or "")[:80],
                "start_ts": start_ts, "end_ts": end_ts,
                "start_text": str(item.get("start_text") or ""),
                "end_text": str(item.get("end_text") or ""),
                "created_ts": created_ts,
                "status": status,
                "progress": max(0, min(100, int(item.get("progress") or 0))),
                "message": str(item.get("message") or ""),
                "error": str(item.get("error") or ""),
                "filename": fn,
                "size": max(0, int(item.get("size") or 0)),
                "segments": max(0, int(item.get("segments") or 0)),
                "started_ts": max(0, int(item.get("started_ts") or 0)),
                "finished_ts": max(0, int(item.get("finished_ts") or 0)),
                "expires_ts": max(0, int(item.get("expires_ts") or 0)),
                "expired_ts": max(0, int(item.get("expired_ts") or 0)),
                "deleted_ts": max(0, int(item.get("deleted_ts") or 0)),
            }
            out.append(rec)
        out.sort(key=lambda r: int(r.get("created_ts") or 0), reverse=True)
        self.records = out[:EXPORT_RECORD_LIMIT]

    def _save_locked(self) -> None:
        try:
            _atomic_json(self.state_file, {"formatVersion": 1, "records": self.records})
        except OSError as exc:
            self.app.logs.warn(f"保存导出记录失败: {exc}")

    def _recover(self) -> None:
        """重启恢复：中断任务标记失败，删除遗留的临时合并/输出文件。"""
        now = int(time.time())
        changed = False
        with self.lock:
            for rec in self.records:
                if rec.get("status") in ("queued", "running"):
                    rec["status"] = "error"
                    rec["message"] = "服务重启导致导出中断，请重新创建导出"
                    rec["error"] = "服务重启导致导出中断"
                    rec["finished_ts"] = now
                    changed = True
                elif rec.get("status") == "done":
                    path = self._file_path(rec)
                    if not path.is_file():
                        rec["status"] = "expired"
                        rec["message"] = "导出文件已不存在"
                        rec["expired_ts"] = now
                        rec["size"] = 0
                        changed = True
            if changed:
                self._save_locked()
        try:
            for p in list(self.dir.glob(".part-*")) + list(self.dir.glob(".concat-*")):
                try:
                    p.unlink(missing_ok=True)
                except OSError:
                    pass
        except OSError:
            pass
        self.cleanup_expired()

    # -- 后台线程 ---------------------------------------------------------
    def ensure_worker(self) -> None:
        with self._worker_lock:
            if self._worker is not None and self._worker.is_alive():
                return
            self._stop.clear()
            self._worker = threading.Thread(target=self._worker_loop, name="export-worker", daemon=True)
            self._worker.start()

    def start_housekeeping(self) -> None:
        """启动后台线程，定时清理过期导出文件（即使没有新任务）。"""
        self.ensure_worker()

    def _worker_loop(self) -> None:
        while not self._stop.is_set():
            try:
                job_id = self._queue.get(timeout=30)
            except queue.Empty:
                try:
                    self.cleanup_expired()
                except Exception:
                    pass
                continue
            try:
                self._run_job(job_id)
            except Exception:
                self.app.logs.error(f"导出后台线程异常 id={job_id}\n{traceback.format_exc()}")
            finally:
                try:
                    self._queue.task_done()
                except Exception:
                    pass
            try:
                self.cleanup_expired()
            except Exception:
                pass

    # -- 工具 -------------------------------------------------------------
    @staticmethod
    def _parse_dt(raw) -> datetime:
        text = str(raw or "").strip().replace(" ", "T")
        if not text:
            raise ValueError("缺少开始或结束时间")
        text = text.replace("Z", "")
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            dt = None
            for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
                try:
                    dt = datetime.strptime(str(raw or "").strip(), fmt)
                    break
                except ValueError:
                    continue
            if dt is None:
                raise ValueError("时间格式不正确，应为 YYYY-MM-DD HH:MM:SS")
        return dt.replace(tzinfo=None, microsecond=0)

    def _file_path(self, rec: dict) -> Path:
        return self.dir / os.path.basename(str(rec.get("filename") or ""))

    def _collect_segments(self, camera: str, start_ts: int, end_ts: int) -> list[Segment]:
        if self.app.scanning:
            raise RuntimeError("正在扫描录像目录，请稍候再创建导出")
        if not self.app.root_allowed() or not self.app.index:
            raise RuntimeError("请先选择录像目录并等待扫描完成")
        idx = self.app.index
        with idx.lock:
            cams = list(idx.cams)
            all_segs = list(idx.segs)
        cam = str(camera or "").strip()
        if cam and cams and cam not in cams:
            raise ValueError(f"摄像头「{cam}」不存在或没有录像")
        picked: list[Segment] = []
        for s in all_segs:
            if cam and s.cam != cam:
                continue
            dur = max(float(s.dur or 0), 1.0)
            if s.start < end_ts and (s.start + dur) > start_ts:
                picked.append(s)
        picked.sort(key=lambda s: s.start)
        return picked

    def _next_filename_locked(self, camera: str, start_dt: datetime, end_dt: datetime, rid: str) -> str:
        cam_part = _safe_segment(camera or "录像", "录像")
        base = f"{cam_part}_{start_dt:%Y%m%d-%H%M%S}_{end_dt:%Y%m%d-%H%M%S}.mp4"
        used = {str(r.get("filename") or "") for r in self.records}
        if base not in used and not (self.dir / base).exists():
            return base
        stem, ext = os.path.splitext(base)
        cand = f"{stem}_{rid[:4]}{ext}"
        i = 2
        while cand in used or (self.dir / cand).exists():
            cand = f"{stem}_{rid[:4]}-{i}{ext}"
            i += 1
        return cand

    def _update(self, rec_id: str, **fields) -> dict | None:
        with self.lock:
            rec = next((r for r in self.records if r.get("id") == rec_id), None)
            if rec is None:
                return None
            rec.update(fields)
            self._save_locked()
            return dict(rec)

    def _event(self, rec_id: str, level: str, message: str) -> None:
        try:
            fn = getattr(self.app.logs, level)
            fn(f"{message} id={rec_id}")
        except Exception:
            pass

    @staticmethod
    def _write_concat_list(listfile: Path, segs: list[Segment]) -> None:
        lines = ["ffconcat version 1.0"]
        for s in segs:
            p = str(s.path).replace("\\", "/").replace("'", "'\\''")
            lines.append(f"file '{p}'")
        listfile.write_text("\n".join(lines) + "\n", "utf-8")

    # -- 创建、查询、设置 -------------------------------------------------
    def create(self, camera="", start="", end="") -> dict:
        if not FFMPEG:
            raise RuntimeError("未找到 ffmpeg，无法导出视频")
        start_dt = self._parse_dt(start)
        end_dt = self._parse_dt(end)
        start_ts = int(start_dt.timestamp())
        end_ts = int(end_dt.timestamp())
        if end_ts <= start_ts:
            raise ValueError("结束时间需晚于开始时间")
        if end_ts - start_ts > EXPORT_MAX_RANGE_DAYS * 86400:
            raise ValueError(f"单次导出最长 {EXPORT_MAX_RANGE_DAYS} 天，请缩短时间范围")
        mt_running = getattr(getattr(self.app, "maintenance", None), "running", None)
        if mt_running:
            raise RuntimeError("定时任务执行中，请稍候再创建导出")
        cam = str(camera or "").strip()
        segs = self._collect_segments(cam, start_ts, end_ts)
        if not segs:
            raise ValueError("所选时间范围内没有录像")
        if len(segs) > EXPORT_MAX_SEGMENTS:
            raise ValueError(f"时间范围内片段过多（{len(segs)} 个，上限 {EXPORT_MAX_SEGMENTS}），请缩短时间范围")
        try:
            if free_bytes(self.dir) < 128 * 1024 * 1024:
                raise RuntimeError("导出目录所在磁盘剩余空间不足 128 MB")
        except OSError:
            pass
        with self.lock:
            active = sum(1 for r in self.records if r.get("status") in ("queued", "running"))
            if active >= 5:
                raise RuntimeError("同时进行的导出任务过多，请等待完成后再创建")
            rid = uuid.uuid4().hex[:12]
            filename = self._next_filename_locked(cam, start_dt, end_dt, rid)
            now = int(time.time())
            rec = {
                "id": rid,
                "camera": cam,
                "start_ts": start_ts, "end_ts": end_ts,
                "start_text": start_dt.strftime("%Y-%m-%d %H:%M:%S"),
                "end_text": end_dt.strftime("%Y-%m-%d %H:%M:%S"),
                "created_ts": now,
                "status": "queued", "progress": 0,
                "message": "排队等待合并…", "error": "",
                "filename": filename, "size": 0,
                "segments": len(segs),
                "started_ts": 0, "finished_ts": 0, "expires_ts": 0,
                "expired_ts": 0, "deleted_ts": 0,
            }
            self.records.insert(0, rec)
            self._prune_locked()
            self._save_locked()
        self.ensure_worker()
        self._queue.put(rid)
        self.app.logs.info(
            f"导出任务已创建 id={rid} camera={cam or '全部'} 范围={rec['start_text']}~{rec['end_text']} "
            f"片段={len(segs)} 文件={rec['filename']}")
        return self._public_record(rec)

    def retry(self, rec_id: str) -> dict:
        """重新排队失败的导出任务：沿用原记录与文件名，不新增重复条目。"""
        rid = str(rec_id or "").strip()
        with self.lock:
            rec = next((r for r in self.records if r.get("id") == rid), None)
            if rec is None:
                raise KeyError("导出记录不存在")
            if rec.get("status") != "error":
                raise RuntimeError("只有失败的导出任务可以重试")
            camera = str(rec.get("camera") or "")
            start_ts = int(rec.get("start_ts") or 0)
            end_ts = int(rec.get("end_ts") or 0)
        if not FFMPEG:
            raise RuntimeError("未找到 ffmpeg，无法重试导出")
        mt_running = getattr(getattr(self.app, "maintenance", None), "running", None)
        if mt_running:
            raise RuntimeError("定时任务执行中，请稍候再重试导出")
        segs = self._collect_segments(camera, start_ts, end_ts)
        if not segs:
            raise ValueError("所选时间范围内已没有可用录像片段，无法重试")
        if len(segs) > EXPORT_MAX_SEGMENTS:
            raise ValueError(f"时间范围内片段过多（{len(segs)} 个，上限 {EXPORT_MAX_SEGMENTS}）")
        try:
            if free_bytes(self.dir) < 128 * 1024 * 1024:
                raise RuntimeError("导出目录所在磁盘剩余空间不足 128 MB")
        except OSError:
            pass
        with self.lock:
            rec = next((r for r in self.records if r.get("id") == rid), None)
            if rec is None:
                raise KeyError("导出记录不存在")
            if rec.get("status") != "error":
                raise RuntimeError("只有失败的导出任务可以重试")
            active = sum(1 for r in self.records if r.get("status") in ("queued", "running"))
            if active >= 5:
                raise RuntimeError("同时进行的导出任务过多，请等待完成后再重试")
            now = int(time.time())
            rec.update(
                status="queued", progress=0, message="排队等待合并…", error="",
                size=0, segments=len(segs),
                started_ts=0, finished_ts=0, expires_ts=0, expired_ts=0, deleted_ts=0,
                retry_count=int(rec.get("retry_count") or 0) + 1, retried_ts=now)
            out = self._public_record(rec)
            # 重试记录移到最前面，方便马上看到进度
            try:
                self.records.remove(rec)
            except ValueError:
                pass
            self.records.insert(0, rec)
            self._save_locked()
        self.ensure_worker()
        self._queue.put(rid)
        self.app.logs.info(
            f"导出任务重试 id={rid} camera={camera or '全部'} 范围={rec.get('start_text')}~{rec.get('end_text')} "
            f"片段={len(segs)} 文件={rec.get('filename')} 第{out.get('retry_count')}次")
        return out

    def _prune_locked(self) -> None:
        if len(self.records) <= EXPORT_RECORD_LIMIT:
            return
        active = [r for r in self.records if r.get("status") in ("queued", "running")]
        terminal = [r for r in self.records if r.get("status") not in ("queued", "running")]
        keep_n = max(0, EXPORT_RECORD_LIMIT - len(active))
        self.records = sorted(active + terminal[:keep_n],
                              key=lambda r: int(r.get("created_ts") or 0), reverse=True)

    def _public_record(self, rec: dict) -> dict:
        out = dict(rec)
        path = self._file_path(rec)
        downloadable = rec.get("status") == "done" and path.is_file()
        out["downloadable"] = bool(downloadable)
        if rec.get("status") == "done" and not downloadable:
            out["status"] = "expired"
            out["message"] = "导出文件已不存在"
        return out

    def state(self, cleanup: bool = True) -> dict:
        if cleanup:
            self.cleanup_expired()
        with self.lock:
            records = [self._public_record(r) for r in self.records]
            active = sum(1 for r in records if r.get("status") in ("queued", "running"))
            done_recs = [r for r in records if r.get("status") == "done"]
            done_bytes = sum(int(r.get("size") or 0) for r in done_recs)
            try:
                used = sum(p.stat().st_size for p in self.dir.iterdir()
                           if p.is_file() and not p.name.startswith("."))
            except OSError:
                used = 0
            storage = {
                "dir": str(self.dir),
                "used_bytes": used,
                "free_bytes": free_bytes(self.dir),
            }
        return {
            "version": VERSION,
            "config": {
                "keep_days": int(getattr(self.app, "export_keep_days", EXPORT_KEEP_DAYS_DEFAULT)),
                "min_days": EXPORT_KEEP_DAYS_MIN,
                "max_days": EXPORT_KEEP_DAYS_MAX,
                "max_range_days": EXPORT_MAX_RANGE_DAYS,
                "max_segments": EXPORT_MAX_SEGMENTS,
            },
            "records": records,
            "summary": {
                "total": len(records), "active": active,
                "done": len(done_recs), "done_bytes": done_bytes,
            },
            "storage": storage,
            "now": int(time.time()),
            "server_now": local_now_info(),
        }

    def download_info(self, rec_id: str) -> tuple[Path, str]:
        rid = str(rec_id or "").strip()
        with self.lock:
            rec = next((r for r in self.records if r.get("id") == rid), None)
            if rec is None:
                raise KeyError("导出记录不存在")
            status = rec.get("status")
            path = self._file_path(rec)
            if status == "done":
                if path.is_file():
                    return path, str(rec.get("filename") or path.name)
                rec["status"] = "expired"
                rec["message"] = "导出文件已不存在"
                rec["expired_ts"] = int(time.time())
                rec["size"] = 0
                self._save_locked()
                raise FileNotFoundError("导出文件不存在或已过期")
            if status in ("expired", "deleted"):
                raise FileNotFoundError("导出文件已过期或已删除")
            if status in ("queued", "running"):
                raise RuntimeError("导出尚未完成，请稍后再下载")
            raise FileNotFoundError("导出任务未生成文件")

    def delete(self, rec_id: str) -> dict:
        rid = str(rec_id or "").strip()
        with self.lock:
            rec = next((r for r in self.records if r.get("id") == rid), None)
            if rec is None:
                raise KeyError("导出记录不存在")
            if rec.get("status") in ("queued", "running"):
                raise RuntimeError("导出任务执行中，完成后再删除")
            path = self._file_path(rec)
            if path.exists():
                try:
                    path.unlink()
                except OSError as exc:
                    raise RuntimeError(f"删除导出文件失败：{exc}")
            rec["status"] = "deleted"
            rec["deleted_ts"] = int(time.time())
            rec["expires_ts"] = 0
            rec["size"] = 0
            rec["message"] = "已手动删除"
            rec["error"] = ""
            self._save_locked()
        self.app.logs.info(f"手动删除导出文件 id={rid} file={rec.get('filename')}")
        return self.state(cleanup=False)

    def update_keep_days(self, raw) -> dict:
        try:
            days = int(float(raw))
        except (TypeError, ValueError):
            raise ValueError(f"保留天数需为 {EXPORT_KEEP_DAYS_MIN}~{EXPORT_KEEP_DAYS_MAX} 的整数")
        if days < EXPORT_KEEP_DAYS_MIN or days > EXPORT_KEEP_DAYS_MAX:
            raise ValueError(f"保留天数需为 {EXPORT_KEEP_DAYS_MIN}~{EXPORT_KEEP_DAYS_MAX} 天")
        cfg = load_config(self.cache_dir)
        cfg["export"] = {"keep_days": days}
        save_config(self.cache_dir, cfg)
        self.app.export_keep_days = days
        self.apply_keep_days(days)
        self.app.logs.info(f"更新导出视频设置: 保留天数={days}天（已立即应用到现有导出文件）")
        return self.state(cleanup=False)

    def apply_keep_days(self, days, persist_warning: bool = False) -> None:
        days = norm_export_keep_days(days)
        now = int(time.time())
        changed = False
        with self.lock:
            for rec in self.records:
                if rec.get("status") != "done":
                    continue
                base = int(rec.get("finished_ts") or rec.get("created_ts") or now)
                new_exp = base + days * 86400
                if int(rec.get("expires_ts") or 0) != new_exp:
                    rec["expires_ts"] = new_exp
                    changed = True
            if changed:
                self._save_locked()
        self.cleanup_expired()

    def cleanup_expired(self, now: int | None = None) -> int:
        now = int(time.time()) if now is None else int(now)
        expired = 0
        changed = False
        logs: list[tuple[str, str]] = []
        with self.lock:
            for rec in self.records:
                if rec.get("status") != "done":
                    continue
                path = self._file_path(rec)
                exp = int(rec.get("expires_ts") or 0)
                if not exp:
                    base = int(rec.get("finished_ts") or rec.get("created_ts") or now)
                    exp = base + int(getattr(self.app, "export_keep_days", EXPORT_KEEP_DAYS_DEFAULT)) * 86400
                    rec["expires_ts"] = exp
                    changed = True
                if not path.is_file():
                    rec["status"] = "expired"
                    rec["expired_ts"] = now
                    rec["message"] = "导出文件已不存在"
                    rec["size"] = 0
                    changed = True
                    expired += 1
                    logs.append(("info", f"导出文件已不存在，标记过期 id={rec.get('id')} file={rec.get('filename')}"))
                    continue
                if exp <= now:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError as exc:
                        logs.append(("warn", f"自动删除过期导出文件失败 id={rec.get('id')} file={rec.get('filename')}: {exc}"))
                        continue
                    rec["status"] = "expired"
                    rec["expired_ts"] = now
                    rec["size"] = 0
                    rec["message"] = "已到期自动删除"
                    changed = True
                    expired += 1
                    logs.append(("info", f"已自动删除过期导出文件 id={rec.get('id')} file={rec.get('filename')}"))
            before = len(self.records)
            self._prune_locked()
            if len(self.records) != before:
                changed = True
            if changed:
                self._save_locked()
        for level, msg in logs:
            try:
                getattr(self.app.logs, level)(msg)
            except Exception:
                pass
        return expired

    # -- 后台执行 ---------------------------------------------------------
    def _copy_concat(self, listfile: Path, tmp: Path) -> tuple[bool, str, int]:
        base = [FFMPEG or "ffmpeg", "-hide_banner", "-v", "error", "-nostdin", "-y",
                "-f", "concat", "-safe", "0", "-i", str(listfile),
                "-map", "0:v:0", "-map", "0:a:0?"]
        # 1) 完全无损：视频与音频全部 copy；
        # 2) 小米等摄像头录像常带 pcm_alaw 音轨，mp4 容器不支持直接 copy 该音轨，
        #    改为视频流无损 copy、音频单独转 AAC，避免整段视频回退重编码。
        attempts = [
            base + ["-c", "copy", "-movflags", "+faststart", str(tmp)],
            base + ["-c:v", "copy", "-c:a", "aac", "-b:a", "96k",
                    "-movflags", "+faststart", str(tmp)],
        ]
        last_err = ""
        last_rc = 1
        for idx, cmd in enumerate(attempts):
            tmp.unlink(missing_ok=True)
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                        creationflags=CREATE_NO_WINDOW)
                try:
                    _out, err = proc.communicate(timeout=1800)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    try:
                        proc.communicate(timeout=5)
                    except Exception:
                        pass
                    last_err, last_rc = "合并超时", -1
                    continue
                text = (err or b"").decode("utf-8", "replace").replace("\r", "").strip()
                ok = proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 1024 and mp4_cache_valid(tmp)
                if ok:
                    return True, text, 0
                last_err, last_rc = text[-800:], int(proc.returncode)
                if idx == 0:
                    self.app.logs.warn(
                        f"直接无损复制失败，尝试视频无损复制+音频转 AAC rc={last_rc} "
                        f"stderr={last_err or '(空)'}")
            except (OSError, subprocess.SubprocessError) as exc:
                last_err, last_rc = f"{type(exc).__name__}: {exc}", -1
        tmp.unlink(missing_ok=True)
        return False, last_err, last_rc

    def _transcode_concat(self, rec_id: str, listfile: Path, tmp: Path,
                          expected_dur: float) -> tuple[bool, str]:
        enc = self.app.encoder
        if not FFMPEG:
            return False, "未找到 ffmpeg"
        attempts: list[tuple[str, bool]] = [(enc.active, hw) for hw in enc.hw_attempts()]
        if enc.active != "cpu":
            attempts.append(("cpu", False))
        last_err = ""
        for mode, hw in attempts:
            tmp.unlink(missing_ok=True)
            cmd = enc.ffmpeg_head(mode) + ["-y"] + enc.decode_args(mode, hw)
            cmd += [
                "-f", "concat", "-safe", "0", "-i", str(listfile),
                "-map", "0:v:0", "-map", "0:a:0?",
            ]
            cmd += enc.encode_args(mode)
            cmd += [
                "-c:a", "aac", "-b:a", "96k",
                "-movflags", "+faststart", "-progress", "pipe:1", "-nostats",
                str(tmp),
            ]
            proc = None
            timer = None
            err_lines: deque[str] = deque(maxlen=80)
            try:
                proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", errors="replace",
                    creationflags=CREATE_NO_WINDOW)
                timer = threading.Timer(7200, lambda p=proc: p.kill() if p.poll() is None else None)
                timer.daemon = True
                timer.start()

                def drain(stream, buf):
                    try:
                        for ln in stream:
                            s = ln.rstrip()
                            if s:
                                buf.append(s)
                    except Exception:
                        pass

                err_thread = threading.Thread(target=drain, args=(proc.stderr, err_lines), daemon=True)
                err_thread.start()
                last_save = 0.0
                expect = max(1.0, float(expected_dur or 1.0))
                assert proc.stdout is not None
                for line in proc.stdout:
                    line = line.strip()
                    if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                        try:
                            sec = float(line.split("=", 1)[1]) / 1_000_000.0
                        except (TypeError, ValueError):
                            continue
                        pct = min(95, max(12, int(12 + 83 * min(1.0, sec / expect))))
                        now = time.time()
                        if now - last_save >= 1.0:
                            last_save = now
                            self._update(rec_id, progress=pct, message=f"正在转码合并… {pct}%")
                try:
                    rc = proc.wait(timeout=7200)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    rc = -1
                err_thread.join(timeout=2)
                tail = "\n".join(err_lines)[-800:]
                ok = rc == 0 and tmp.is_file() and tmp.stat().st_size > 1024 and mp4_cache_valid(tmp)
                if ok:
                    return True, tail
                last_err = f"mode={mode} hwdecode={hw} rc={rc} stderr={tail or '(空)'}"
                self._event(rec_id, "warn", f"导出转码尝试失败 {last_err}")
            except (OSError, subprocess.SubprocessError) as exc:
                last_err = f"mode={mode} hwdecode={hw} {type(exc).__name__}: {exc}"
                self._event(rec_id, "warn", f"导出转码启动失败 {last_err}")
            finally:
                if timer is not None:
                    timer.cancel()
                if proc is not None and proc.poll() is None:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                for stream in (getattr(proc, "stdout", None), getattr(proc, "stderr", None)) if proc is not None else ():
                    try:
                        if stream is not None:
                            stream.close()
                    except Exception:
                        pass
        tmp.unlink(missing_ok=True)
        return False, last_err or "转码失败"

    def _run_job(self, rec_id: str) -> None:
        with self.lock:
            rec = next((r for r in self.records if r.get("id") == rec_id), None)
            if rec is None or rec.get("status") != "queued":
                return
            rec["status"] = "running"
            rec["started_ts"] = int(time.time())
            rec["progress"] = 3
            rec["message"] = "正在准备片段…"
            rec["error"] = ""
            snapshot = dict(rec)
            self._save_locked()
        t0 = time.time()
        listfile = self.dir / f".concat-{rec_id}.txt"
        tmp = self.dir / f".part-{rec_id}.mp4"
        final_path = self._file_path(snapshot)
        filename = snapshot["filename"]
        self._event(rec_id, "info",
                    f"导出任务开始 camera={snapshot.get('camera') or '全部'} "
                    f"范围={snapshot.get('start_text')}~{snapshot.get('end_text')} "
                    f"片段={snapshot.get('segments')} 文件={filename}")
        try:
            segs = self._collect_segments(snapshot.get("camera") or "",
                                          int(snapshot["start_ts"]), int(snapshot["end_ts"]))
            if not segs:
                raise RuntimeError("所选时间范围内没有可用录像片段（可能已被清理或移动）")
            missing = [s.path for s in segs if not os.path.isfile(s.path)]
            if missing:
                raise RuntimeError(f"有 {len(missing)} 个录像片段不存在，无法合并：{missing[0]}")
            self._write_concat_list(listfile, segs)
            expected = max(1.0, min(float(snapshot["end_ts"] - snapshot["start_ts"]),
                                    sum(max(float(s.dur or 0), 1.0) for s in segs)))
            self._update(rec_id, progress=20, message="正在无损合并片段…")
            ok, copy_err, copy_rc = self._copy_concat(listfile, tmp)
            method = "lossless"
            if ok:
                self._update(rec_id, progress=85, message="正在校验合并结果…")
            else:
                tmp.unlink(missing_ok=True)
                self._event(rec_id, "warn",
                            f"无损合并失败，改用转码合并 rc={copy_rc} stderr={copy_err or '(空)'}")
                self._update(rec_id, progress=12, message="无损合并不可用，改为转码合并…")
                ok2, trans_err = self._transcode_concat(rec_id, listfile, tmp, expected)
                if not ok2:
                    raise RuntimeError(f"合并失败：{trans_err or copy_err or '解码器没有输出'}")
                method = "transcode"
            if not tmp.is_file() or tmp.stat().st_size <= 1024 or not mp4_cache_valid(tmp):
                raise RuntimeError("合并输出文件校验失败")
            final_path.parent.mkdir(parents=True, exist_ok=True)
            os.replace(str(tmp), str(final_path))
            size = final_path.stat().st_size
            finished = int(time.time())
            expires = finished + int(getattr(self.app, "export_keep_days", EXPORT_KEEP_DAYS_DEFAULT)) * 86400
            self._update(
                rec_id, status="done", progress=100, message="已完成，可下载",
                error="", size=size, finished_ts=finished, expires_ts=expires,
                filename=final_path.name)
            self._event(
                rec_id, "info",
                f"导出任务完成 method={method} 文件={filename} 大小={human_size(size)} "
                f"耗时={round(finished - t0, 1)}s 保留至={datetime.fromtimestamp(expires):%Y-%m-%d %H:%M:%S}")
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            finished = int(time.time())
            msg = str(exc) or type(exc).__name__
            self._update(
                rec_id, status="error", progress=0, message="导出失败", error=msg,
                finished_ts=finished)
            self._event(
                rec_id, "error",
                f"导出任务失败 耗时={round(finished - t0, 1)}s 文件={filename} error={msg}")
        finally:
            listfile.unlink(missing_ok=True)
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


class Handler(BaseHTTPRequestHandler):
    server_version = f"XiaomiCamViewer/{VERSION}"
    protocol_version = "HTTP/1.1"
    app: App

    def address_string(self):
        # Unix Socket 的客户端地址为空，日志里统一记 local
        return "local"

    # -- 输出 -------------------------------------------------------------
    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _err(self, code, msg):
        self._json({"error": msg}, code)

    def _raw_download(self, body: bytes, ctype: str, filename: str):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Disposition",
                         f"attachment; filename*=UTF-8''{urllib.parse.quote(filename)}")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _serve_file(self, path: Path, ctype: str, download: str | None = None,
                    range_ok=True):
        try:
            size = path.stat().st_size
        except OSError:
            return self._err(404, "文件不存在")

        start, end, partial = 0, size - 1, False
        rng = self.headers.get("Range")
        if range_ok and rng and rng.startswith("bytes="):
            a, _, b = rng[6:].split(",")[0].strip().partition("-")
            try:
                if a:
                    start = int(a)
                    end = int(b) if b else size - 1
                elif b:
                    start = max(0, size - int(b))
                start = max(0, min(start, size - 1))
                end = max(start, min(end, size - 1))
                partial = True
            except ValueError:
                partial = False

        length = end - start + 1
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if download:
            self.send_header("Content-Disposition",
                             f"attachment; filename*=UTF-8''{urllib.parse.quote(download)}")
        self.end_headers()

        try:
            with open(path, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(262144, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # -- 路由 -------------------------------------------------------------
    def do_HEAD(self):
        self.route(head=True)

    def do_GET(self):
        self.route(head=False)

    def do_POST(self):
        try:
            u = urllib.parse.urlparse(self.path)
            path = strip_base_path(urllib.parse.unquote(u.path))
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            if path == "/api/encoder":
                return self._api_set_encoder()
            if path == "/api/upload":
                return self._api_upload(q)
            if path == "/api/upload/finish":
                return self._api_upload_finish(q)
            if path == "/api/maintenance/config":
                return self._api_mt_config()
            if path == "/api/maintenance/preview":
                return self._api_mt_preview()
            if path == "/api/maintenance/run":
                return self._api_mt_run()
            if path == "/api/maintenance/cancel":
                return self._api_mt_cancel()
            if path == "/api/maintenance/restore":
                return self._api_mt_restore()
            if path == "/api/maintenance/rollback":
                return self._api_mt_rollback()
            if path == "/api/roots/link":
                return self._api_root_link()
            if path == "/api/roots/unlink":
                return self._api_root_unlink()
            if path == "/api/cameras/bindings":
                return self._api_cam_bindings()
            if path == "/api/fs/mkdir":
                return self._api_fs_mkdir()
            if path == "/api/config/import":
                return self._api_config_import()
            if path == "/api/config/reset":
                return self._api_config_reset()
            if path == "/api/exports":
                return self._api_exports_create()
            if path == "/api/exports/delete":
                return self._api_exports_delete()
            if path == "/api/exports/retry":
                return self._api_exports_retry()
            if path == "/api/exports/config":
                return self._api_exports_config()
            return self._err(404, "未知路径")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:  # 顶层兜底
            self.close_connection = True
            try:
                self.app.logs.error(
                    f"POST 接口异常 path={urllib.parse.urlsplit(self.path).path} "
                    f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}")
            except Exception:
                pass
            try:
                self._err(500, f"{type(exc).__name__}: {exc}")
            except Exception:
                pass

    # -- 上传（手机/其他设备上的视频文件）----------------------------------
    def _api_upload(self, q):
        raw = q.get("name", "").strip()
        batch = q.get("batch", "").strip()
        if not raw:
            return self._err(400, "缺少 name 参数")
        if not re.fullmatch(r"\d{8}-\d{6}", batch):
            return self._err(400, "batch 需为 YYYYMMDD-HHMMSS")
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", os.path.basename(raw)).strip(" .")
        name = name[:120] or f"video-{int(time.time())}.mp4"
        if not name.lower().endswith((".mp4", ".mov", ".m4v", ".mkv", ".avi")):
            name += ".mp4"
        try:
            total = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            total = 0
        if total <= 0:
            return self._err(411, "需要 Content-Length")

        target_dir = self.app.cache_dir / "uploads" / batch
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return self._err(500, f"无法创建上传目录：{exc}")

        target = target_dir / name
        n = 1
        while target.exists():
            target = target_dir / f"{Path(name).stem}_{n}{Path(name).suffix}"
            n += 1

        wrote = 0
        try:
            with open(target, "wb") as f:
                left = total
                while left > 0:
                    chunk = self.rfile.read(min(1048576, left))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
                    wrote += len(chunk)
        except OSError as exc:
            target.unlink(missing_ok=True)
            self.close_connection = True
            return self._err(500, f"写盘失败：{exc}")

        if wrote < total:                     # 客户端断流，别留下半截文件
            target.unlink(missing_ok=True)
            self.close_connection = True
            return self._err(400, "上传中断")

        self._json({"ok": True, "name": target.name, "bytes": wrote,
                    "dir": str(target_dir)})

    def _api_upload_finish(self, q):
        """上传结束：探测每段真实时长，按顺序写时间表，避免时间轴重叠。"""
        batch = q.get("batch", "").strip()
        if not re.fullmatch(r"\d{8}-\d{6}", batch):
            return self._err(400, "batch 需为 YYYYMMDD-HHMMSS")
        target_dir = self.app.cache_dir / "uploads" / batch
        if not target_dir.is_dir():
            return self._err(404, "上传目录不存在")
        try:
            files = [p for p in target_dir.iterdir()
                     if p.is_file() and p.suffix.lower() in
                     (".mp4", ".mov", ".m4v", ".mkv", ".avi")
                     and p.stat().st_size >= 1024]
        except OSError as exc:
            return self._err(500, str(exc))
        files.sort(key=lambda p: p.name.lower())
        if not files:
            return self._err(400, "没有可用的视频文件")

        start = int(files[0].stat().st_mtime)
        items = []
        for p in files:
            dur = self.app.encoder.probe_duration(str(p)) or 60.0
            items.append({"name": p.name, "start": start, "dur": round(dur, 3)})
            start += int(round(dur)) + 1
        try:
            (target_dir / "sources.json").write_text(
                json.dumps(items, ensure_ascii=False, indent=1), "utf-8")
        except OSError as exc:
            return self._err(500, f"写入时间表失败：{exc}")
        self._json({"ok": True, "dir": str(target_dir), "files": len(items),
                    "seconds": round(sum(i["dur"] for i in items), 1)})

    def route(self, head=False):
        try:
            u = urllib.parse.urlparse(self.path)
            path = strip_base_path(urllib.parse.unquote(u.path))
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}

            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path.startswith("/static/"):
                return self._static(path[8:])
            api = {
                "/api/config": self._api_config,
                "/api/scan": self._api_scan,
                "/api/days": self._api_days,
                "/api/day": self._api_day,
                "/api/status": self._api_status,
                "/api/prepare": self._api_prepare,
                "/api/stream": self._api_stream,
                "/api/media": self._api_media,
                "/api/thumb": self._api_thumb,
                "/api/export": self._api_export_legacy,
                "/api/exports": self._api_exports_list,
                "/api/exports/download": self._api_exports_download,
                "/api/reindex": self._api_reindex,
                "/api/fs/drives": self._api_fs_drives,
                "/api/fs/list": self._api_fs_list,
                "/api/fs/open": self._api_open,
                "/api/cameras/sources": self._api_cam_sources,
                "/api/maintenance": self._api_mt_status,
                "/api/config/export": self._api_config_export,
                "/api/logs": self._api_logs,
                "/api/logs/export": self._api_logs_export,
                "/api/diagnostics/export": self._api_diagnostics_export,
            }.get(path)
            if api:
                return api(q)
            return self._err(404, "未知路径")
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as exc:  # 顶层兜底，单请求出错不影响服务
            try:
                self.app.logs.error(
                    f"GET 接口异常 path={urllib.parse.urlsplit(self.path).path} "
                    f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}")
            except Exception:
                pass
            try:
                self._err(500, f"{type(exc).__name__}: {exc}")
            except Exception:
                pass

    def _static(self, rel):
        rel = rel.lstrip("/")
        base = WEB_DIR.resolve()
        target = (base / rel).resolve()
        if not str(target).startswith(str(base)) or not target.is_file():
            return self._err(404, "not found")
        ctype = {".html": "text/html; charset=utf-8",
                 ".js": "application/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8",
                 ".svg": "image/svg+xml",
                 ".png": "image/png",
                 ".ico": "image/x-icon"}.get(target.suffix.lower(), "application/octet-stream")
        body = target.read_bytes()
        if rel == "index.html":
            # 注入 <base>，让页面里的静态资源与 API 在统一网关子路径下也能用相对地址
            html = body.decode("utf-8")
            base_href = (base_path() or "") + "/"
            html = html.replace("<head>", f'<head>\n<base href="{base_href}">', 1)
            body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # -- API --------------------------------------------------------------
    def _api_config(self, q):
        enc = self.app.encoder
        st = self.app.status()
        gateway = bool(ThreadingUnixHTTPServer is not None and
                       isinstance(self.server, ThreadingUnixHTTPServer))
        if gateway:
            bound_host, bound_port = "gateway", 0
            lan = []
        else:
            try:
                bound_host, bound_port = self.server.server_address[:2]
            except Exception:
                bound_host, bound_port = "127.0.0.1", 8765
            lan = lan_addresses(bound_port) if bound_host in ("0.0.0.0", "", "::") else []
        roots = configured_roots()
        labels = root_labels()
        drive_info = []
        for r in roots:
            name = labels.get(r) or labels.get(os.path.normpath(r))
            if not name:
                name = "授权目录" if len(roots) == 1 else volume_label(os.path.basename(r) or r)
            drive_info.append({"path": r, "name": name})
        self._json({
            "version": VERSION,
            "root": st["root"],
            "name": st["name"],
            "scanning": st["scanning"],
            "error": st["error"],
            "lan": lan,
            "lan_enabled": bool(lan),
            "gateway": gateway,
            "local_only": (not gateway) and bound_host in ("127.0.0.1", "localhost", "::1"),
            "restricted": bool(roots),
            "authorized_roots": drive_info,
            "stats": st["stats"] or {
                "files": 0, "bytes": 0, "days": 0, "cameras": [], "camera_stats": [],
                "skipped": 0, "scan_seconds": 0, "first": None, "last": None,
            },
            "recent": st["recent"],
            "linked_roots": st["linked_roots"],
            "cache": enc.cache_stats(),
            "encoder": enc.info(),
            "export_keep_days": int(self.app.export_keep_days),
            "export_max_range_days": EXPORT_MAX_RANGE_DAYS,
            "now": int(time.time()),
            "server_now": local_now_info(),
        })

    # -- 配置导入导出、重置与日志 -----------------------------------------
    def _api_config_export(self, q):
        payload = self.app.export_config()
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        filename = f"cam-viewer-config-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
        cfg = payload.get("config") or {}
        self.app.logs.info(
            f"导出配置 v{VERSION} 活动目录={len(cfg.get('linked_roots') or [])} "
            f"绑定={len(cfg.get('camera_bindings') or [])}")
        self._raw_download(body, "application/json; charset=utf-8", filename)

    def _api_config_import(self):
        try:
            data = self._read_json_body(limit=1024 * 1024)
        except ValueError as exc:
            return self._err(400, str(exc))
        try:
            res = self.app.import_config(data)
        except Exception as exc:
            self.app.logs.warn(f"导入配置失败: {type(exc).__name__}: {exc}")
            return self._mt_fail(exc)
        for warning in (res.get("warnings") or [])[:20]:
            self.app.logs.warn(f"导入配置提示: {warning}")
        self._json(res)

    def _api_config_reset(self):
        try:
            data = self._read_json_body()
            if data.get("confirm") is not True:
                raise ValueError("请先确认要重置配置")
            res = self.app.reset_config()
        except Exception as exc:
            return self._mt_fail(exc)
        self._json(res)

    def _api_logs(self, q):
        try:
            limit = int(q.get("limit") or 200)
        except (TypeError, ValueError):
            limit = 200
        limit = max(20, min(2000, limit))
        raw_lines = self.app.logs.recent(limit)
        lines = redact_log_text("\n".join(raw_lines), self.app).splitlines()[-limit:]
        self._json({
            "lines": lines,
            "count": len(lines),
            "redacted": True,
            "notice": LOG_REDACT_NOTICE,
            "file_size": self.app.logs.file_size(),
            "max_bytes": LOG_MAX_BYTES,
            "backups": LOG_BACKUPS,
        })

    def _api_logs_export(self, q):
        text, filename = build_log_export(self.app)
        self.app.logs.info("已导出脱敏日志")
        self._raw_download(text.encode("utf-8"), "text/plain; charset=utf-8", filename)

    def _api_diagnostics_export(self, q):
        payload, filename = build_diagnostics_export(self.app)
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.app.logs.info(
            f"已导出诊断包（含配置与详细日志） 日志行数={(payload.get('logs') or {}).get('count', 0)} "
            f"大小={human_size(len(body))}")
        self._raw_download(body, "application/json; charset=utf-8", filename)

    def _api_set_encoder(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 16384:
            return self._err(400, "缺少请求体")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return self._err(400, "JSON 格式不正确")
        if not isinstance(data, dict) or not isinstance(data.get("mode"), str):
            return self._err(400, "缺少 mode 参数")
        try:
            info = self.app.encoder.set_mode(data["mode"])
        except ValueError as exc:
            return self._err(400, str(exc))
        self._json({"ok": True, "encoder": info})

    def _api_scan(self, q):
        self._json(self.app.status())

    def _api_days(self, q):
        idx = self.app.index if self.app.root_allowed() else None
        cam = (q.get("camera") or "").strip() or None
        self._json(idx.day_list(camera=cam) if idx else [])

    # -- 目录浏览 ---------------------------------------------------------
    def _api_fs_drives(self, q):
        drives = list_drives()
        for d in drives:
            d["writable"] = dir_writable(d["path"])
        self._json(drives)

    def _api_fs_list(self, q):
        raw = q.get("path", "")
        if not raw:
            return self._json({"path": "", "parent": None, "dirs": [], "root": True,
                               "current_writable": False})
        p = Path(os.path.normpath(raw))
        if configured_roots() and not path_allowed(p, self.app.cache_dir):
            return self._err(403, "只能选择飞牛「授权目录」中的文件夹，请从上方「授权目录」进入")
        if not p.is_dir():
            return self._err(404, f"目录不存在或无权访问：{raw}")
        try:
            dirs = list_subdirs(p)
        except OSError as exc:
            return self._err(403, f"无法读取该目录：{exc.strerror or exc}")
        parent = parent_of(p)
        if parent and configured_roots() and not path_allowed(parent, self.app.cache_dir):
            parent = None
        self._json({"path": str(p), "parent": parent, "dirs": dirs, "root": False,
                    "current_writable": dir_writable(p)})

    def _api_open(self, q):
        """切换录像目录，扫描在后台跑，前端轮询 /api/scan。"""
        if self.app.maintenance.running:
            return self._err(409, "定时任务执行中，请稍候再切换目录")
        raw = q.get("path", "").strip()
        if not raw:
            return self._err(400, "缺少 path 参数")
        if configured_roots() and not path_allowed(raw, self.app.cache_dir):
            return self._err(403, "只能选择飞牛「授权目录」中的文件夹，请从上方「授权目录」进入")
        try:
            res = self.app.set_root(raw, wait=False)
        except PermissionError:
            return self._err(403, "只能选择飞牛「授权目录」中的文件夹")
        except NotADirectoryError:
            return self._err(400, f"不是一个有效目录：{raw}")
        except RuntimeError as exc:
            return self._err(409, str(exc))
        self._json({"ok": True, **res})

    # -- 录像维护 ---------------------------------------------------------
    def _read_json_body(self, limit=65536):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > limit:
            raise ValueError("缺少请求体或请求体过大")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ValueError("JSON 格式不正确")
        if not isinstance(data, dict):
            raise ValueError("请求体需为 JSON 对象")
        return data

    def _mt_fail(self, exc):
        if isinstance(exc, ValueError):
            return self._err(400, str(exc))
        if isinstance(exc, RuntimeError):
            return self._err(409, str(exc))
        if isinstance(exc, PermissionError):
            return self._err(403, str(exc) or "没有权限")
        return self._err(500, f"{type(exc).__name__}: {exc}")

    def _api_mt_status(self, q):
        cam = (q.get("camera") or "").strip() or None
        self._json(self.app.maintenance.api_state(camera=cam))

    def _api_mt_config(self):
        try:
            data = self._read_json_body()
            patch = data.get("config") if isinstance(data.get("config"), dict) else data
            cam = str(data.get("camera") or (patch.get("camera") if isinstance(patch, dict) else "") or "").strip() or None
            state = self.app.maintenance.update_config(patch, camera=cam)
        except Exception as exc:
            return self._mt_fail(exc)
        self._json(state)

    def _api_mt_preview(self):
        try:
            data = self._read_json_body()
            task = str(data.get("task") or "")
            cam = str(data.get("camera") or "").strip() or None
            self._json(self.app.maintenance.preview(task, camera=cam))
        except Exception as exc:
            return self._mt_fail(exc)

    def _api_mt_run(self):
        try:
            data = self._read_json_body()
            if data.get("confirm") is not True:
                raise ValueError("需要先确认清单后再执行")
            task = str(data.get("task") or "")
            plan_id = str(data.get("plan_id") or "")
            self._json(self.app.maintenance.start_run(task, plan_id))
        except Exception as exc:
            return self._mt_fail(exc)

    def _api_mt_cancel(self):
        try:
            self._read_json_body()
        except ValueError:
            pass
        self._json({"ok": True, "cancelled": self.app.maintenance.cancel(),
                    "running": self.app.maintenance.running})

    def _api_mt_restore(self):
        try:
            data = self._read_json_body()
            batch = str(data.get("batch") or "")
            self._json(self.app.maintenance.restore_batch(batch))
        except Exception as exc:
            return self._mt_fail(exc)

    def _api_mt_rollback(self):
        try:
            data = self._read_json_body()
            run_id = str(data.get("id") or "")
            self._json(self.app.maintenance.rollback_migration(run_id))
        except Exception as exc:
            return self._mt_fail(exc)

    # -- 关联目录（把多个文件夹合并成同一个摄像头时间轴）-------------------
    def _api_root_link(self):
        if self.app.maintenance.running:
            return self._err(409, "定时任务执行中，请稍候再调整关联目录")
        try:
            data = self._read_json_body()
            path = str(data.get("path") or "").strip()
            camera = str(data.get("camera") or "").strip()
            if not path:
                raise ValueError("缺少目录路径")
            if configured_roots() and not path_allowed(path, self.app.cache_dir):
                raise PermissionError("只能关联飞牛「授权目录」中的文件夹")
            st = self.app.link_root(path, camera=camera, wait=True)
            self._json({"ok": True, "status": st})
        except Exception as exc:
            return self._mt_fail(exc)

    def _api_root_unlink(self):
        if self.app.maintenance.running:
            return self._err(409, "定时任务执行中，请稍候再调整关联目录")
        try:
            data = self._read_json_body()
            path = str(data.get("path") or "").strip()
            if not path:
                raise ValueError("缺少目录路径")
            st = self.app.unlink_root(path, wait=True)
            self._json({"ok": True, "status": st})
        except Exception as exc:
            return self._mt_fail(exc)

    def _api_cam_sources(self, q):
        self._json(self.app.camera_sources())

    def _api_cam_bindings(self):
        if self.app.maintenance.running:
            return self._err(409, "定时任务执行中，请稍候再调整摄像头绑定")
        try:
            data = self._read_json_body(limit=262144)
            items = data.get("bindings")
            if not isinstance(items, list):
                raise ValueError("缺少 bindings 列表")
            st = self.app.set_camera_bindings(items, wait=True)
            self._json({"ok": True, "status": st, "sources": self.app.camera_sources()})
        except Exception as exc:
            return self._mt_fail(exc)

    def _api_fs_mkdir(self):
        try:
            data = self._read_json_body()
            parent_raw = str(data.get("path") or "").strip()
            if not parent_raw:
                raise ValueError("缺少父目录路径")
            name = _safe_new_folder_name(data.get("name"))
            parent = Path(os.path.normpath(os.path.expanduser(parent_raw)))
            if not parent.is_dir():
                raise ValueError("父目录不存在或无权访问")
            if not path_allowed(parent, self.app.cache_dir):
                raise PermissionError("只能选择飞牛「授权目录」中的文件夹")
            if not dir_writable(parent):
                raise PermissionError("当前目录没有读写权限，不能新建文件夹")
            target = parent / name
            if not _path_under(target, parent) or not path_allowed(target, self.app.cache_dir):
                raise PermissionError("新文件夹不在授权目录内")
            if target.exists():
                raise ValueError("同名文件夹已存在")
            try:
                target.mkdir()
            except OSError as exc:
                raise RuntimeError(f"新建文件夹失败：{exc.strerror or exc}")
            self._json({"ok": True, "path": str(target), "name": name})
        except Exception as exc:
            return self._mt_fail(exc)

    def _api_reindex(self, q):
        if not self.app.root:
            return self._err(400, "还没有选择录像目录")
        if self.app.maintenance.running:
            return self._err(409, "定时任务执行中，请稍候再重新扫描")
        try:
            self.app.set_root(self.app.root, wait=False)
        except PermissionError:
            return self._err(403, "当前录像目录不在飞牛「授权目录」中，请重新选择")
        except RuntimeError as exc:
            return self._err(409, str(exc))
        self.app.logs.info("手动触发重新扫描录像目录")
        self._json({"ok": True, "scanning": True})

    def _seg(self, q):
        """取片段：统一处理"还没选目录"和"片段不存在"。"""
        idx = self.app.index
        if not idx or not self.app.root:
            self._err(400, "还没有选择录像目录")
            return None
        if not self.app.root_allowed():
            self._err(403, "当前录像目录不在飞牛「授权目录」中，请重新选择")
            return None
        seg = idx.get(q.get("id", ""))
        if not seg:
            self._err(404, "片段不存在")
            return None
        return seg

    def _api_day(self, q):
        day = q.get("date", "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            return self._err(400, "date 需为 YYYY-MM-DD")
        idx = self.app.index if self.app.root_allowed() else None
        if not idx:
            return self._json({"date": day, "count": 0, "seconds": 0, "segments": []})
        segs = idx.day_segments(day, camera=(q.get("camera") or "").strip() or None)
        enc = self.app.encoder
        items = []
        for s in segs:
            d = s.api()
            d["cached"] = enc.is_cached(s.uid)
            items.append(d)
        self._json({
            "date": day,
            "count": len(items),
            "seconds": round(sum(i["t"] for i in items), 1),
            "segments": items,
        })

    def _api_status(self, q):
        seg = self._seg(q)
        if not seg:
            return
        self._json({"id": seg.sid, "cached": self.app.encoder.is_cached(seg.uid),
                    "dur": seg.dur, "size": seg.size})

    def _api_prepare(self, q):
        seg = self._seg(q)
        if not seg:
            return
        self.app.encoder.schedule_cache(seg)
        self._json({"queued": True, "cached": self.app.encoder.is_cached(seg.uid)})

    def _api_thumb(self, q):
        seg = self._seg(q)
        if not seg:
            return
        try:
            t = float(q.get("t", "1"))
        except ValueError:
            t = 1.0
        p = self.app.encoder.thumb(seg.path, seg.uid, min(t, max(0.0, seg.dur - 0.5)))
        if not p:
            return self._err(500, "缩略图生成失败")
        self._serve_file(p, "image/jpeg")

    def _api_media(self, q):
        seg = self._seg(q)
        if not seg:
            return
        enc = self.app.encoder
        if not enc.is_cached(seg.uid):
            if not enc.cache(seg.uid, seg.path):
                return self._err(500, "转码失败")
        self._serve_file(enc.video_path(seg.uid), "video/mp4")

    def _api_stream(self, q):
        """实时转码边转边播：首字节约 1 秒，适合立即起播。"""
        seg = self._seg(q)
        if not seg:
            return
        if not FFMPEG:
            return self._err(500, "未找到 ffmpeg，无法转码")

        try:
            ss = max(0.0, min(float(q.get("ss", "0")), max(0.0, seg.dur - 0.2)))
        except ValueError:
            ss = 0.0
        try:
            want = float(q.get("t", "0"))
        except ValueError:
            want = 0.0
        left = max(0.3, seg.dur - ss)
        dur = min(left, want) if want > 0 else left
        height = None
        try:
            if q.get("h"):
                height = max(180, min(1080, int(float(q["h"]))))
        except (TypeError, ValueError):
            height = None

        proc, first, _used_hw = self.app.encoder.open_stream(seg.path, ss, dur, height=height)
        if proc is None:
            self.app.logs.warn(
                f"实时转码失败 id={seg.sid} camera={seg.cam} ss={ss:.2f} dur={dur:.2f} "
                f"height={height} encoder={self.app.encoder.mode}/{self.app.encoder.active} "
                f"path={seg.path}")
            return self._err(500, "转码失败：解码器没有输出")

        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Cache-Control", "no-store")
        self.close_connection = True
        self.end_headers()

        sent = 0
        try:
            self.wfile.write(first)
            sent += len(first)
            assert proc.stdout is not None
            while True:
                chunk = self.app.encoder.read_chunk(proc.stdout, 65536)
                if not chunk:
                    break
                self.wfile.write(chunk)
                sent += len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            try:
                proc.stdout.close()   # type: ignore[union-attr]
            except Exception:
                pass
            if proc.poll() is None:
                proc.kill()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            if sent > 8192 and height is None:
                self.app.encoder.schedule_cache(seg)   # 默认清晰度播过的顺手转好，下次秒开

    # -- 导出视频（NAS 本地异步合并 + 记录 + 自动清理）--------------------
    def _api_export_legacy(self, q):
        return self._err(410, "导出接口已升级：请在前端页面使用新的导出视频任务（POST /api/exports）")

    def _api_exports_list(self, q):
        try:
            state = self.app.exports.state(cleanup=True)
        except Exception as exc:
            self.app.logs.error(f"读取导出记录失败: {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
            return self._err(500, f"读取导出记录失败：{exc}")
        self._json(state)

    def _api_exports_create(self):
        try:
            data = self._read_json_body(limit=65536)
            rec = self.app.exports.create(
                camera=str(data.get("camera") or "").strip(),
                start=str(data.get("start") or "").strip(),
                end=str(data.get("end") or "").strip(),
            )
            self._json({"ok": True, "record": rec, "state": self.app.exports.state(cleanup=False)})
        except ValueError as exc:
            return self._err(400, str(exc))
        except RuntimeError as exc:
            return self._err(409, str(exc))
        except Exception as exc:
            self.app.logs.error(f"创建导出任务失败: {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
            return self._err(500, f"创建导出任务失败：{exc}")

    def _api_exports_download(self, q):
        rec_id = str(q.get("id") or "").strip()
        try:
            path, filename = self.app.exports.download_info(rec_id)
        except KeyError as exc:
            return self._err(404, str(exc).strip("'"))
        except FileNotFoundError as exc:
            return self._err(404, str(exc))
        except RuntimeError as exc:
            return self._err(409, str(exc))
        except Exception as exc:
            self.app.logs.error(f"下载导出文件失败 id={rec_id}: {type(exc).__name__}: {exc}")
            return self._err(500, f"下载失败：{exc}")
        self.app.logs.info(f"下载导出文件 id={rec_id} file={filename}")
        return self._serve_file(path, "video/mp4", download=filename)

    def _api_exports_delete(self):
        try:
            data = self._read_json_body(limit=16384)
            rec_id = str(data.get("id") or "").strip()
            state = self.app.exports.delete(rec_id)
            self._json({"ok": True, "state": state})
        except ValueError as exc:
            return self._err(400, str(exc))
        except KeyError as exc:
            return self._err(404, str(exc).strip("'"))
        except RuntimeError as exc:
            return self._err(409, str(exc))
        except Exception as exc:
            self.app.logs.error(f"删除导出文件失败: {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
            return self._err(500, f"删除导出文件失败：{exc}")

    def _api_exports_retry(self):
        try:
            data = self._read_json_body(limit=16384)
            rec = self.app.exports.retry(str(data.get("id") or "").strip())
            self._json({"ok": True, "record": rec, "state": self.app.exports.state(cleanup=False)})
        except ValueError as exc:
            return self._err(400, str(exc))
        except KeyError as exc:
            return self._err(404, str(exc).strip("'"))
        except RuntimeError as exc:
            return self._err(409, str(exc))
        except Exception as exc:
            self.app.logs.error(f"重试导出任务失败: {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
            return self._err(500, f"重试导出任务失败：{exc}")

    def _api_exports_config(self):
        try:
            data = self._read_json_body(limit=16384)
            state = self.app.exports.update_keep_days(data.get("keep_days"))
            self._json({"ok": True, "state": state})
        except ValueError as exc:
            return self._err(400, str(exc))
        except Exception as exc:
            self.app.logs.error(f"保存导出设置失败: {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
            return self._err(500, f"保存导出设置失败：{exc}")

    def log_message(self, fmt, *args):
        try:
            line = fmt % args
        except Exception:
            line = str(fmt)
        m = re.match(
            r'"(?P<method>[A-Z]+)\s+(?P<target>\S+)(?:\s+HTTP/[\d.]+)?"\s+(?P<status>\d{3})',
            line)
        status = None
        raw_path = ""
        target_path = ""
        if m:
            try:
                status = int(m.group("status"))
                raw_path = urllib.parse.urlsplit(m.group("target")).path
                target_path = strip_base_path(urllib.parse.unquote(raw_path))
            except Exception:
                status = None
        # 正常流媒体/轮询请求不写日志，避免刷屏；但出错（>=400）都要记录，便于排障
        noisy = ("/api/stream", "/api/media", "/api/thumb", "/api/prepare",
                 "/api/status", "/api/scan", "/api/logs")
        if status is not None and status < 400:
            if target_path in ("/api/stream", "/api/media", "/api/thumb", "/api/prepare",
                               "/api/status", "/api/scan", "/api/logs"):
                return
            if m and m.group("method") == "GET" and target_path in ("/api/exports", "/api/maintenance"):
                return
        if target_path == "/api/stream" or target_path == "/api/media":
            if status is None or status < 400:
                return
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), line))
        if status is None or not m:
            return
        if not target_path.startswith("/api/"):
            if status >= 400:
                self._log_http(m.group("method"), "/static", status)
            return
        self._log_http(m.group("method"), target_path, status)

    def _log_http(self, method: str, path: str, status: int) -> None:
        try:
            logs = self.app.logs
        except Exception:
            return
        text = f"HTTP {method} {path} -> {status}"
        if status >= 500:
            logs.error(text)
        elif status >= 400:
            logs.warn(text)
        else:
            logs.info(text)


# --------------------------------------------------------------------------
# 启动
# --------------------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(
        prog="xiaomi-camera-viewer",
        description="把摄像头碎片录像整合成可拖时间轴回放的监控台（已实测小米摄像头，同目录结构与命名规则的其他品牌理论适用）",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--root", default=None,
                   help="录像根目录；不填则启动后在网页里选择（会记住上次选的）")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--host", default="0.0.0.0",
                   help="监听地址；默认 0.0.0.0 表示同一局域网的手机也能访问，"
                        "只想本机用就填 127.0.0.1")
    p.add_argument("--socket", default=None,
                   help="监听 Unix Domain Socket（飞牛统一网关使用），设置后不监听任何 TCP 端口")
    p.add_argument("--cache", default=None, help="转码缓存目录，默认用户本地缓存")
    p.add_argument("--cache-max-gb", type=float, default=20.0,
                   help="缓存上限，超出按最久未用淘汰；0 表示不缓存")
    p.add_argument("--height", type=int, default=720, help="转码输出高度")
    p.add_argument("--fps", type=int, default=15, help="转码输出帧率")
    p.add_argument("--crf", type=int, default=26, help="转码质量，越小越清晰")
    p.add_argument("--encoder", choices=ENCODER_MODES, default=None,
                   help="视频编码方式：auto 自动优先核显/独显、cpu 纯 CPU、"
                        "vaapi 核显/显卡、qsv Intel 核显、nvenc NVIDIA 独显；"
                        "也可用环境变量 CAM_ENCODER 指定")
    p.add_argument("--hwdecode", dest="hwdecode", action="store_true", default=None,
                   help="硬件编码模式下同时使用硬件解码（默认开启，可用 CAM_HWDECODE=0 关闭）")
    p.add_argument("--no-hwdecode", dest="hwdecode", action="store_false",
                   help="关闭硬件解码，只做硬件编码（输入始终用 CPU 解码）")
    p.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    p.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    return p


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", line_buffering=True)   # type: ignore[attr-defined]
        except Exception:
            pass

    args = build_parser().parse_args(argv)
    if not FFMPEG:
        print("[!] 未找到 ffmpeg，请先安装并加入 PATH：https://ffmpeg.org", file=sys.stderr)
        return 2

    cache_dir = Path(args.cache).expanduser().resolve() if args.cache else default_cache_dir()
    cache_dir.mkdir(parents=True, exist_ok=True)
    if free_bytes(cache_dir) < 1024 ** 3:
        print(f"[!] 缓存目录所在磁盘剩余空间不足 1GB: {cache_dir}", file=sys.stderr)
        return 2

    print(f"[*] 缓存目录 : {cache_dir}")

    saved_encoder = load_config(cache_dir).get("encoder")
    encoder_mode = args.encoder or os.environ.get("CAM_ENCODER") or saved_encoder or "auto"
    app = App(cache_dir, args.height, args.fps, args.crf, args.cache_max_gb,
              encoder_mode=encoder_mode, hwdecode=args.hwdecode)
    app.logs.info(
        f"服务启动 v{VERSION} 平台={platform.system()} {platform.release()} "
        f"Python={platform.python_version()}")
    app.logs.info(f"缓存目录: {cache_dir}")
    app.logs.info(f"ffmpeg={FFMPEG or '(缺失)'} ffprobe={FFPROBE or '(缺失)'} 日志目录={app.logs.path.parent}")
    app.logs.info(
        f"编码方式: {app.encoder.mode} 实际={app.encoder.active} "
        f"硬件解码={'开' if app.encoder.hwdecode else '关'}")
    print(f"[*] 转码方式 : {app.encoder.describe()}"
          + ("（含硬件解码）" if app.encoder.hwdecode and app.encoder.active in ENCODER_HW_ORDER
             else ("（硬件解码已关闭）" if not app.encoder.hwdecode else "")))
    if app.encoder.fallback_reason:
        print(f"[!] {app.encoder.fallback_reason}", file=sys.stderr)

    # 初始目录：命令行 --root 最优先；其次是网页里上次选的（重启后不会又被默认 /videos 覆盖）；
    # 都不可用时再用环境变量 CAM_ROOT（容器默认 /videos）兜底。
    candidates: list[Path] = []
    if args.root:
        candidates.append(Path(args.root).expanduser())
    last = load_config(cache_dir).get("root")
    if last:
        candidates.append(Path(last))
    env_root = os.environ.get("CAM_ROOT", "").strip()
    if not args.root and env_root:
        candidates.append(Path(env_root).expanduser())

    chosen: Path | None = None
    for cand in candidates:
        try:
            if cand.is_dir() and path_allowed(cand, cache_dir):
                chosen = cand
                break
            if args.root:
                print(f"[!] 目录不存在或未授权，忽略：{cand}", file=sys.stderr)
        except OSError:
            continue

    if chosen:
        print(f"[*] 录像目录 : {chosen}")
        print("[*] 扫描索引 ...", end="", flush=True)
        app.set_root(chosen, wait=True)
        st = app.index.stats() if app.index else None
        if st:
            print(f"\r[*] 索引完成 : {st['files']} 片段 / {human_size(st['bytes'])} / "
                  f"{st['days']} 天 / 摄像头 {len(st['cameras'])} 个 / "
                  f"{st['scan_seconds']}s / 跳过损坏 {st['skipped']}")
            if not st["files"]:
                print("[!] 该目录里没有可识别的 mp4，请在网页里换一个目录。",
                      file=sys.stderr)
        avail = free_bytes(chosen)
        if 0 <= avail < 1024 ** 3:
            print(f"[i] 提示：录像所在磁盘仅剩 {human_size(avail)}，只读取不写入。")
    else:
        print("[i] 尚未选择录像目录，启动后在网页里点「选择文件夹」。")
        app.logs.info("尚未选择录像目录")

    app.maintenance.start_scheduler()
    app.exports.start_housekeeping()

    handler = type("BoundHandler", (Handler,), {"app": app})
    socket_path = None
    if args.socket:
        if ThreadingUnixHTTPServer is None:
            print("[!] 当前系统不支持 Unix Socket，请改用 --host / --port 监听 TCP", file=sys.stderr)
            return 2
        socket_path = Path(args.socket).expanduser()
        try:
            socket_path.parent.mkdir(parents=True, exist_ok=True)
            socket_path.unlink(missing_ok=True)
            httpd = ThreadingUnixHTTPServer(str(socket_path), handler)
            try:
                os.chmod(socket_path, 0o666)  # 与飞牛官方示例一致，供统一网关本地转发
            except OSError:
                pass
        except OSError as exc:
            print(f"[!] Unix Socket {socket_path} 无法监听: {exc}", file=sys.stderr)
            return 2
        print(f"[*] 统一网关 : {base_path() or '/'}  (socket {socket_path})")
        print("[*] 未监听 TCP 端口，仅通过飞牛统一网关访问")
        url = ""
    else:
        try:
            httpd = ThreadingHTTPServer((args.host, args.port), handler)
        except OSError as exc:
            print(f"[!] 端口 {args.port} 无法监听: {exc}", file=sys.stderr)
            return 2
        url = f"http://127.0.0.1:{args.port}/"
    httpd.daemon_threads = True

    if url:
        print(f"[*] 本机访问 : {url}")
        if args.host in ("0.0.0.0", "", "::"):
            lan = lan_addresses(args.port)
            if lan:
                print("[*] 手机访问 : " + "   ".join(lan))
                print("[i] 同一 Wi-Fi 下的手机/平板打开上面的地址即可，"
                      "文件夹列表就是这台电脑的磁盘。")
            print("[!] 注意：服务没有密码，局域网内任何人都能看这些录像。"
                  "不想开放时用 --host 127.0.0.1 重开。")
        else:
            print(f"[*] 仅监听 {args.host}，其他设备无法访问")
    print("[*] Ctrl+C 停止")

    if not args.no_browser and url:
        try:
            import webbrowser
            threading.Timer(1.0, lambda: webbrowser.open(url)).start()
        except Exception:
            pass

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] 已停止")
    finally:
        app.logs.info("服务停止")
        app.maintenance.stop_scheduler()
        httpd.server_close()
        if socket_path is not None:
            try:
                socket_path.unlink(missing_ok=True)
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
