#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Xiaomi Camera Viewer
====================

把米家摄像头导出的碎片录像（每分钟一个 mp4）整合成一台可按时间轴回放的
监控台：选日期、拖时间轴、跨片段连播。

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
import re
import shutil
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "1.8.0"


def base_path() -> str:
    """统一网关子路径前缀（如 /app/xiaomi-cam-viewer）；独立运行时为空。"""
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
            items.append({"name": name, "path": e.path, "video": has_video,
                          "mtime": int(mtime)})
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
    __slots__ = ("sid", "uid", "cam", "path", "start", "size", "dur", "day", "rel")

    def __init__(self, sid: str, cam: str, path: str, start: int, size: int, dur: float):
        self.sid = sid            # 相对路径，用于接口定位
        self.uid = os.path.normcase(path)   # 绝对路径，用于缓存键（换目录也不会撞）
        self.cam = cam
        self.path = path
        self.start = start
        self.size = size
        self.dur = dur
        dt = datetime.fromtimestamp(start)
        self.day = dt.strftime("%Y-%m-%d")
        self.rel = dt.hour * 3600 + dt.minute * 60 + dt.second

    def api(self) -> dict:
        return {"id": self.sid, "s": self.rel, "t": round(self.dur, 2), "sz": self.size}


class Index:
    """扫描录像目录并在内存中建立按日期分组的索引。

    慢速网络盘上逐次 os.path.getsize 每次要几十毫秒，上万文件会卡到不可用；
    这里统一用 os.scandir 的 DirEntry.stat()，它复用目录枚举时已有的元数据。
    """

    def __init__(self, root: Path, cache_dir: Path):
        self.root = root
        self.cache_dir = cache_dir
        self.lock = threading.RLock()
        self.segs: list[Segment] = []
        self.by_id: dict[str, Segment] = {}
        self.by_day: dict[str, list[Segment]] = {}
        self.durations: dict[str, float] = {}
        self.cams: list[str] = []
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
        stack = [self.root]
        root_str = str(self.root)
        self.progress = 0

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
                            if e.name in (".git", "node_modules", "#recycle", "@eaDir"):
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
                        rel = os.path.relpath(e.path, root_str).replace("\\", "/")
                        cam = rel.split("/")[0] if "/" in rel else "default"
                        cams.add(cam)
                        dur = self.durations.get(rel) or (info[1] if info else 60.0)
                        segs.append(Segment(rel, cam, e.path, start, st.st_size, dur))
                    except OSError:
                        continue

        segs.sort(key=lambda s: s.start)
        by_day: dict[str, list[Segment]] = {}
        by_id: dict[str, Segment] = {}
        for s in segs:
            by_day.setdefault(s.day, []).append(s)
            by_id[s.sid] = s

        with self.lock:
            self.segs = segs
            self.by_id = by_id
            self.by_day = by_day
            self.cams = sorted(cams)
            self.skipped = skipped
            self.scan_seconds = time.time() - t0

    def day_list(self) -> list[dict]:
        out = []
        with self.lock:
            for day in sorted(self.by_day, reverse=True):
                items = self.by_day[day]
                out.append({
                    "date": day,
                    "count": len(items),
                    "seconds": round(sum(i.dur for i in items), 1),
                    "bytes": sum(i.size for i in items),
                })
        return out

    def day_segments(self, day: str) -> list[Segment]:
        with self.lock:
            return list(self.by_day.get(day, []))

    def get(self, sid: str) -> Segment | None:
        with self.lock:
            return self.by_id.get(sid)

    def stats(self) -> dict:
        with self.lock:
            return {
                "files": len(self.segs),
                "bytes": sum(s.size for s in self.segs),
                "days": len(self.by_day),
                "cameras": self.cams,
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
        return {
            "height": self.height,
            "fps": self.fps,
            "crf": self.crf,
            "ffmpeg": bool(FFMPEG),
            "mode": mode,
            "active": active,
            "activeLabel": ENCODER_LABELS.get(active, active),
            "hardware": active != "cpu",
            "hwdecode": bool(self.hwdecode and active in ENCODER_HW_ORDER),
            "hwdecodeEnabled": self.hwdecode,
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

    def hw_attempts(self) -> list[bool]:
        """解码尝试顺序：硬件编码模式下先试硬件解码，失败再回退软件解码。"""
        if self.hwdecode and self.active in ENCODER_HW_ORDER:
            return [True, False]
        return [False]

    def _cmd(self, src: str, ss: float | None, dur: float | None,
             hw: bool | None = None) -> list[str]:
        mode = self.active
        cmd = self.ffmpeg_head(mode)
        cmd += self.decode_args(mode, hw)
        if ss and ss > 0:
            cmd += ["-ss", f"{ss:.3f}"]
        cmd += ["-i", src]
        if dur and dur > 0:
            cmd += ["-t", f"{dur:.3f}"]
        cmd += ["-map", "0:v:0", "-map", "0:a:0?"]
        cmd += self.encode_args(mode)
        cmd += ["-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "16000"]
        return cmd

    def stream(self, src: str, ss: float | None, dur: float | None,
               hw: bool | None = None) -> subprocess.Popen:
        """fMP4 流式输出，首字节约 1 秒，用于立即起播。"""
        cmd = self._cmd(src, ss, dur, hw=hw)
        cmd += ["-movflags", "frag_keyframe+empty_moov+default_base_moof",
                "-f", "mp4", "pipe:1"]
        return subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )

    def open_stream(self, src: str, ss: float | None, dur: float | None):
        """启动流式转码并预读第一块数据。

        硬件解码失败通常会在输出任何字节前退出，这里在发送响应头之前就探测到，
        自动退回软件解码重试，对浏览器完全透明。返回 (proc, first_chunk, used_hw)。
        """
        last_hw: bool | None = None
        for hw in self.hw_attempts():
            proc = self.stream(src, ss, dur, hw=hw)
            last_hw = hw
            first = b""
            try:
                if proc.stdout is not None:
                    first = proc.stdout.read(65536)
            except (OSError, ValueError):
                first = b""
            if first:
                return proc, first, hw
            try:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=3)
            except Exception:
                pass
        return None, b"", bool(last_hw)

    def cache(self, sid: str, src: str) -> Path | None:
        out = self.video_path(sid)
        if self.is_cached(sid):
            return out
        tmp = out.with_name(out.stem + f".{os.getpid()}.part")
        with self._sem:
            for hw in self.hw_attempts():
                tmp.unlink(missing_ok=True)
                cmd = self._cmd(src, None, None, hw=hw) + [
                    "-movflags", "+faststart", "-f", "mp4", str(tmp)]
                try:
                    r = subprocess.run(cmd, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL,
                                       creationflags=CREATE_NO_WINDOW, timeout=900)
                except (OSError, subprocess.SubprocessError):
                    tmp.unlink(missing_ok=True)
                    continue
                if r.returncode == 0 and mp4_cache_valid(tmp):
                    try:
                        tmp.replace(out)
                        self.enforce_limit()
                        return out
                    except OSError:
                        pass
                # 转码/封装不完整（如硬件解码产出缺少 moov）时丢弃并尝试下一种解码方式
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
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=CREATE_NO_WINDOW, timeout=30)
            if r.returncode == 0 and out.is_file() and out.stat().st_size > 512:
                return out
            out.unlink(missing_ok=True)
        except (OSError, subprocess.SubprocessError):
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
        self.encoder = Encoder(cache_dir, height, fps, crf, max_gb, encoder_mode,
                               hwdecode=hwdecode)
        self.index: Index | None = None
        self.root: Path | None = None
        self.started = time.time()
        self._lock = threading.Lock()
        self.scanning = False
        self.scan_error = ""
        cfg = load_config(cache_dir)
        self.recent: list[str] = [p for p in cfg.get("recent", []) if isinstance(p, str)]
        if root is not None:
            self.set_root(root, wait=True)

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
            self.index = Index(target, self.cache_dir)
            self.scanning = True
            self.scan_error = ""

        idx = self.index

        def work():
            try:
                idx.refresh()
                self._remember(target)
            except Exception as exc:
                self.scan_error = f"{type(exc).__name__}: {exc}"
            finally:
                self.scanning = False

        if wait:
            work()
        else:
            threading.Thread(target=work, daemon=True, name="scan").start()
        return {"root": str(target), "scanning": self.scanning}

    def _remember(self, path: Path) -> None:
        s = str(path)
        self.recent = [s] + [p for p in self.recent if p.lower() != s.lower()]
        self.recent = self.recent[:8]
        cfg = load_config(self.cache_dir)
        cfg["root"] = s
        cfg["recent"] = self.recent
        save_config(self.cache_dir, cfg)

    # -- 状态 -------------------------------------------------------------
    def root_allowed(self) -> bool:
        return bool(self.root) and path_allowed(self.root, self.cache_dir)

    def status(self) -> dict:
        idx = self.index
        root_ok = bool(self.root) and path_allowed(self.root, self.cache_dir)
        return {
            "root": str(self.root) if root_ok else None,
            "name": self.root.name if root_ok else None,
            "scanning": self.scanning if root_ok else False,
            "error": self.scan_error if root_ok else "",
            "stats": idx.stats() if (idx and root_ok) else None,
            "recent": [p for p in self.recent if path_allowed(p, self.cache_dir)],
        }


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
            return self._err(404, "未知路径")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:  # 顶层兜底
            self.close_connection = True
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
                "/api/export": self._api_export,
                "/api/reindex": self._api_reindex,
                "/api/fs/drives": self._api_fs_drives,
                "/api/fs/list": self._api_fs_list,
                "/api/fs/open": self._api_open,
            }.get(path)
            if api:
                return api(q)
            return self._err(404, "未知路径")
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as exc:  # 顶层兜底，单请求出错不影响服务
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
            "restricted": bool(roots),
            "authorized_roots": drive_info,
            "stats": st["stats"] or {
                "files": 0, "bytes": 0, "days": 0, "cameras": [],
                "skipped": 0, "scan_seconds": 0, "first": None, "last": None,
            },
            "recent": st["recent"],
            "cache": enc.cache_stats(),
            "encoder": enc.info(),
            "now": int(time.time()),
        })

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
        self._json(idx.day_list() if idx else [])

    # -- 目录浏览 ---------------------------------------------------------
    def _api_fs_drives(self, q):
        self._json(list_drives())

    def _api_fs_list(self, q):
        raw = q.get("path", "")
        if not raw:
            return self._json({"path": "", "parent": None, "dirs": [], "root": True})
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
        self._json({"path": str(p), "parent": parent, "dirs": dirs, "root": False})

    def _api_open(self, q):
        """切换录像目录，扫描在后台跑，前端轮询 /api/scan。"""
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

    def _api_reindex(self, q):
        if not self.app.root:
            return self._err(400, "还没有选择录像目录")
        try:
            self.app.set_root(self.app.root, wait=False)
        except PermissionError:
            return self._err(403, "当前录像目录不在飞牛「授权目录」中，请重新选择")
        except RuntimeError as exc:
            return self._err(409, str(exc))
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
        segs = idx.day_segments(day)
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

        proc, first, _used_hw = self.app.encoder.open_stream(seg.path, ss, dur)
        if proc is None:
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
                chunk = proc.stdout.read(65536)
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
            if sent > 8192:
                self.app.encoder.schedule_cache(seg)   # 播过的顺手转好，下次秒开

    def _api_export(self, q):
        day = q.get("date", "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            return self._err(400, "date 需为 YYYY-MM-DD")
        segs = (self.app.index.day_segments(day)
                if (self.app.index and self.app.root_allowed()) else [])
        if not segs:
            return self._err(404, "该日期没有录像")
        if not FFMPEG:
            return self._err(500, "未找到 ffmpeg")

        lo = parse_rel_time(q.get("from", ""))
        hi = parse_rel_time(q.get("to", ""))
        lo = 0 if lo is None else lo
        hi = 86399 if hi is None else hi
        if hi <= lo:
            return self._err(400, "结束时间需晚于开始时间")

        picked = [s for s in segs if lo <= s.rel <= hi]
        if not picked:
            return self._err(404, "该区间没有录像")
        if len(picked) > 720:
            return self._err(400, "区间过大，请缩小到 6 小时以内")

        enc = self.app.encoder
        listfile = enc.cache_dir / f"concat-{os.getpid()}-{int(time.time() * 1000)}.txt"
        lines = ["ffconcat version 1.0"]
        for s in picked:
            lines.append("file '" + s.path.replace("'", r"'\''") + "'")
        listfile.write_text("\n".join(lines) + "\n", "utf-8")

        mode = enc.active
        proc = None
        first = b""
        for hw in enc.hw_attempts():
            cmd = enc.ffmpeg_head(mode)
            cmd += enc.decode_args(mode, hw)
            cmd += [
                "-f", "concat", "-safe", "0", "-i", str(listfile),
                "-map", "0:v:0", "-map", "0:a:0?",
            ]
            cmd += enc.encode_args(mode)
            cmd += [
                "-c:a", "aac", "-b:a", "96k",
                "-movflags", "frag_keyframe+empty_moov+default_base_moof",
                "-f", "mp4", "pipe:1",
            ]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL,
                                    creationflags=CREATE_NO_WINDOW)
            try:
                first = proc.stdout.read(262144) if proc.stdout is not None else b""
            except (OSError, ValueError):
                first = b""
            if first:
                break
            try:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=3)
            except Exception:
                pass
            proc = None
        if proc is None or not first:
            listfile.unlink(missing_ok=True)
            return self._err(500, "导出失败：解码器没有输出")

        name = f"{day}_{q.get('from', '0000')}-{q.get('to', '2400')}.mp4".replace(":", "")
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Disposition",
                         f"attachment; filename*=UTF-8''{urllib.parse.quote(name)}")
        self.close_connection = True
        self.end_headers()
        try:
            self.wfile.write(first)
            assert proc.stdout is not None
            while True:
                chunk = proc.stdout.read(262144)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            try:
                proc.kill()
            except Exception:
                pass
            listfile.unlink(missing_ok=True)

    def log_message(self, fmt, *args):
        if "/api/stream" in self.path or "/api/media" in self.path:
            return
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))


# --------------------------------------------------------------------------
# 启动
# --------------------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(
        prog="xiaomi-camera-viewer",
        description="把米家摄像头碎片录像整合成可拖时间轴回放的监控台",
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
        httpd.server_close()
        if socket_path is not None:
            try:
                socket_path.unlink(missing_ok=True)
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
