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
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "1.11.0"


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

        binding_map = {
            os.path.normcase(os.path.abspath(str(b.get("path") or ""))): str(b.get("camera") or "").strip()
            for b in self.camera_bindings
            if b.get("path") and str(b.get("camera") or "").strip()
        }
        cam_cache: dict[tuple[str, str], str] = {}

        for scan_root, prefix, fixed_cam in scans:
            stack = [scan_root]
            root_str = str(scan_root)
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
                            first = sub.split("/")[0] if "/" in sub else ""
                            ck = (root_str, first)
                            cam = cam_cache.get(ck)
                            if cam is None:
                                folder_path = os.path.join(root_str, first) if first else root_str
                                bound = binding_map.get(os.path.normcase(os.path.abspath(folder_path)))
                                cam = bound or fixed_cam or (first or "default")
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
             hw: bool | None = None, height: int | None = None) -> list[str]:
        mode = self.active
        cmd = self.ffmpeg_head(mode)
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
               hw: bool | None = None, height: int | None = None) -> subprocess.Popen:
        """fMP4 流式输出，首字节约 1 秒，用于立即起播。"""
        cmd = self._cmd(src, ss, dur, hw=hw, height=height)
        cmd += ["-movflags", "frag_keyframe+empty_moov+default_base_moof",
                "-f", "mp4", "pipe:1"]
        return subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )

    def open_stream(self, src: str, ss: float | None, dur: float | None,
                    height: int | None = None):
        """启动流式转码并预读第一块数据。

        硬件解码失败通常会在输出任何字节前退出，这里在发送响应头之前就探测到，
        自动退回软件解码重试，对浏览器完全透明。返回 (proc, first_chunk, used_hw)。
        """
        last_hw: bool | None = None
        for hw in self.hw_attempts():
            proc = self.stream(src, ss, dur, hw=hw, height=height)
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
        self.linked_roots: list[dict] = self._norm_linked_roots(cfg.get("linked_roots"))
        self.camera_bindings: list[dict] = self._norm_camera_bindings(cfg.get("camera_bindings"))
        if root is not None:
            self.set_root(root, wait=True)
        self.maintenance = Maintenance(self)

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
            out.append({"path": str(p), "camera": cam})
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
            if self._roots_overlap(p, self.root):
                continue
            out.append({"path": str(p), "camera": ent.get("camera", "")})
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

    def link_root(self, path, camera: str = "", wait: bool = False) -> dict:
        if not self.root:
            raise RuntimeError("请先选择录像目录")
        target = Path(os.path.normpath(os.path.expanduser(str(path or "").strip())))
        if not target.is_dir():
            raise NotADirectoryError(str(target))
        if not path_allowed(target, self.cache_dir):
            raise PermissionError("关联目录不在授权目录内")
        if not dir_writable(target):
            raise PermissionError("关联目录没有读写权限，请选择可写文件夹")
        key = _norm_real(target)
        existing = next((e for e in self.linked_roots if _norm_real(e["path"]) == key), None)
        for other in self.scan_roots():
            # 已在关联列表里的目录允许更新“归入摄像头”，只拦截与其他目录的嵌套
            if existing is not None and _norm_real(other) == key:
                continue
            if self._roots_overlap(target, other):
                raise ValueError("关联目录不能与当前录像目录或已关联目录相同或互相嵌套")
        cam = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(camera or "")).strip(" .")[:80]
        if existing is not None:
            existing["camera"] = cam
            existing["path"] = str(target)
        else:
            self.linked_roots.append({"path": str(target), "camera": cam})
        self._save_root_cfg()
        self.set_root(self.root, wait=wait)
        return self.status()

    def unlink_root(self, path, wait: bool = False) -> dict:
        target = _norm_real(path)
        before = len(self.linked_roots)
        self.linked_roots = [e for e in self.linked_roots if _norm_real(e["path"]) != target]
        if len(self.linked_roots) == before:
            raise ValueError("关联目录不存在")
        self._save_root_cfg()
        if self.root:
            self.set_root(self.root, wait=wait)
        return self.status()

    def set_camera_bindings(self, items, wait: bool = True) -> dict:
        """保存「哪个文件夹归哪个摄像头」的手动绑定；同名摄像头会在时间轴和迁移里合并。"""
        if not self.root:
            raise RuntimeError("请先选择录像目录")
        if self.maintenance.running:
            raise RuntimeError("录像维护任务执行中，请稍候再调整摄像头绑定")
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
        for seg in segs:
            scan_root = str(seg.root or self.root)
            first = seg.sub.split("/")[0] if "/" in seg.sub else ""
            folder_path = os.path.join(scan_root, first) if first else scan_root
            key = os.path.normcase(os.path.abspath(folder_path))
            item = folders.get(key)
            if item is None:
                item = {
                    "path": str(Path(os.path.normpath(folder_path))),
                    "root": scan_root, "folder": first,
                    "detected": first or "default", "camera": seg.cam,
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
        roots = [{"path": main_root, "kind": "main", "camera": ""}]
        for ent in self._active_linked_roots():
            roots.append({"path": ent["path"], "kind": "linked", "camera": ent.get("camera", "")})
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
                 "height": 480, "crf": 28, "fps": 15, "min_mb": 10},
    "cleanup": {"enabled": False, "time": "03:00", "keep_days": 30, "trash_days": 7,
                "mode": "recycle", "max_gb": 0, "trash_max_gb": 0},
    "migrate": {"enabled": False, "time": "04:00", "dest": ""},
}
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
        self.history: list[dict] = []
        self.last_scheduled: dict[str, str] = {}
        self.compressed: dict[str, dict] = {}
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
                "history": self.history[:50],
                "last_scheduled": self.last_scheduled,
                "compressed": self.compressed,
            }
        try:
            _atomic_json(self._state_file(), payload)
        except OSError:
            pass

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

    def _norm_config(self, patch, base=None) -> dict:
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
        dest_raw = str(m.get("dest") or "").strip()
        if dest_raw:
            dest = Path(os.path.normpath(os.path.expanduser(dest_raw)))
            if not dest.is_dir():
                raise ValueError("迁移目标目录不存在")
            if not path_allowed(dest, self.cache_dir):
                raise ValueError("迁移目标目录不在授权目录内")
            if not dir_writable(dest):
                raise ValueError("迁移目标目录没有读写权限，请选择飞牛授权的可写文件夹")
            root = getattr(self.app, "root", None)
            if root and self.app._roots_overlap(root, dest):
                raise ValueError("目标目录不能与当前录像目录相同或互相嵌套")
            for ent in getattr(self.app, "linked_roots", []) or []:
                if _norm_real(ent["path"]) == _norm_real(dest):
                    continue
                if self.app._roots_overlap(ent["path"], dest):
                    raise ValueError("目标目录不能与已关联的录像目录互相嵌套")
            m["dest"] = str(dest)
        else:
            m["dest"] = ""
        return merged

    def update_config(self, patch) -> dict:
        with self.lock:
            old = {k: dict(v) for k, v in self.config.items()}
            new = self._norm_config(patch)
            # 开启一个当天已过设定时间的任务时，从明天开始执行；
            # 避免用户刚打开开关就被“当天补跑”逻辑立刻执行。
            info = local_now_info()
            today, hhmm = info["date"], info["time"]
            for task in MT_TASKS:
                if not new[task].get("enabled"):
                    continue
                o, n = old.get(task, {}), new[task]
                enabled_now = not o.get("enabled")
                time_changed = str(o.get("time", "")) != str(n.get("time", ""))
                if (enabled_now or time_changed) and hhmm >= str(n.get("time", "00:00")):
                    self.last_scheduled[task] = today
            self.config = new
            self._save()
        return self.api_state()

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

    def _scheduler_loop(self) -> None:
        while not self._stop.wait(15):
            try:
                self.tick()
            except Exception:
                pass

    def tick(self, now: float | None = None) -> str | None:
        """检查是否有到点的定时任务；返回本次启动的任务名（测试用）。"""
        now = time.time() if now is None else float(now)
        dt = datetime.fromtimestamp(now)
        today = dt.strftime("%Y-%m-%d")
        hhmm = dt.strftime("%H:%M")
        with self.lock:
            if self.running is not None or self.app.scanning:
                return None
        if not self.app.root_allowed():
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

    def _build_plan(self, task: str, scheduled: bool = False) -> dict:
        if task not in MT_TASKS:
            raise ValueError("未知的维护任务")
        self._ensure_idle()
        root = self.app.root
        if not root or not self.app.root_allowed():
            raise ValueError("还没有选择可用的录像目录")
        cfg = dict(self.config[task])
        now = int(time.time())
        segs = self._snapshot_segments()
        items: list[dict] = []
        summary: dict = {}

        if task == "compress":
            cutoff = now - int(cfg["min_age_days"]) * 86400
            min_bytes = int(cfg["min_mb"]) * 1024 * 1024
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
                    "mtime_ns": st.st_mtime_ns, "scan_root": seg.root or str(root),
                })
            items.sort(key=lambda x: x["start"])
            total = sum(i["size"] for i in items)
            summary = {
                "files": len(items), "bytes": total, "conflicts": 0,
                "min_age_days": cfg["min_age_days"], "min_mb": cfg["min_mb"],
                "height": cfg["height"], "crf": cfg["crf"], "fps": cfg["fps"],
            }

        elif task == "cleanup":
            cutoff = now - int(cfg["keep_days"]) * 86400
            active_cutoff = now - 120
            limit_bytes = int(round(float(cfg.get("max_gb") or 0) * 1024 ** 3))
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
            # 仅用于手动预览提示：统计尚未压缩且符合压缩条件的大文件，定时执行不会提醒
            ccfg = self.config["compress"]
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
            trash_days = int(cfg["trash_days"])
            trash_max_gb = float(cfg.get("trash_max_gb") or 0)
            trash_sel = self._select_trash_purge(root, trash_days, trash_max_gb)
            summary = {
                "files": len(selected), "bytes": total, "conflicts": 0,
                "keep_days": cfg["keep_days"], "trash_days": trash_days,
                "trash_max_gb": trash_max_gb,
                "trash_purge": {
                    "batches": len(trash_sel),
                    "files": sum(int(b.get("files") or 0) for b in trash_sel),
                    "bytes": sum(int(b.get("bytes") or 0) for b in trash_sel),
                },
                "cutoff": cutoff, "mode": cfg.get("mode", "recycle"),
                "max_gb": float(cfg.get("max_gb") or 0),
                "total_bytes": total_lib, "remaining_bytes": remaining_bytes,
                "age_files": sum(1 for i in selected if i["start"] <= cutoff),
                "size_files": size_files,
                "scheduled": bool(scheduled),
                "compress_hint": {"files": hint_files, "bytes": hint_bytes},
                "recycle": str(root / RECYCLE_DIR),
            }

        else:  # migrate
            dest_raw = str(cfg.get("dest") or "").strip()
            if not dest_raw:
                raise ValueError("请先选择迁移目标目录")
            dest = Path(os.path.normpath(os.path.expanduser(dest_raw)))
            if not dest.is_dir():
                raise ValueError("迁移目标目录不存在")
            if not path_allowed(dest, self.cache_dir):
                raise ValueError("迁移目标目录不在授权目录内")
            if not dir_writable(dest):
                raise ValueError("迁移目标目录没有读写权限，请选择飞牛授权的可写文件夹")
            if self.app._roots_overlap(root, dest):
                raise ValueError("目标目录不能与当前录像目录相同或互相嵌套")
            dest_key = os.path.normcase(os.path.abspath(str(dest)))
            for ent in self.app.linked_roots:
                try:
                    if os.path.normcase(os.path.abspath(str(ent["path"]))) == dest_key:
                        continue  # 目标目录已是归档目录：继续把活动目录里的新文件归档进去
                    if self.app._roots_overlap(ent["path"], dest):
                        raise ValueError("目标目录与已关联的录像目录互相嵌套，不能迁移")
                except (KeyError, TypeError):
                    continue
            active_cutoff = now - 120
            skipped_recent = 0
            root_key = os.path.normcase(os.path.abspath(str(root)))
            for seg in segs:
                # 只迁移主（活动）目录里的文件；已关联的归档目录不再重复迁移
                if os.path.normcase(os.path.abspath(seg.root or "")) != root_key:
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
                cam = _safe_segment(seg.cam)
                dst = dest / cam / seg.day / os.path.basename(seg.path)
                items.append({
                    "path": seg.path, "rel": seg.sub, "sid": seg.sid,
                    "name": os.path.basename(seg.path), "cam": seg.cam, "day": seg.day,
                    "time": seg.rel, "start": seg.start, "size": st.st_size,
                    "mtime_ns": st.st_mtime_ns, "scan_root": seg.root or str(root),
                    "dest": str(dst), "dest_rel": f"{cam}/{seg.day}/{os.path.basename(seg.path)}",
                    "conflict": dst.exists(),
                })
            items.sort(key=lambda x: (x["cam"], x["day"], x["name"]))
            conflicts = sum(1 for i in items if i["conflict"])
            total = sum(i["size"] for i in items)
            summary = {
                "files": len(items), "bytes": total, "conflicts": conflicts,
                "dest": str(dest), "source": str(root),
                "layout": "<摄像头>/<日期>/<原文件名>",
                "skipped_recent": skipped_recent,
            }

        return {
            "id": uuid.uuid4().hex[:12], "task": task, "created": now,
            "expires": now + self.PLAN_TTL, "root": str(root),
            "params": cfg, "summary": summary, "items": items,
            "scheduled": scheduled,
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
        return out

    def _public_plan(self, plan: dict) -> dict:
        items = plan["items"]
        public_items = [self._public_item(i) for i in items[:200]]
        return {
            "id": plan["id"], "task": plan["task"], "created": plan["created"],
            "expires": plan["expires"], "summary": plan["summary"],
            "items": public_items, "truncated": max(0, len(items) - len(public_items)),
        }

    def preview(self, task: str) -> dict:
        plan = self._build_plan(task)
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
                total: int = 0, bytes_total: int = 0) -> dict:
        with self.lock:
            if self.running is not None:
                raise RuntimeError("已有维护任务正在执行，请稍候")
        if self.app.scanning:
            raise RuntimeError("正在扫描录像目录，请稍候")
        if plan is not None:
            total = len(plan.get("items") or [])
            bytes_total = sum(int(i.get("size") or 0) for i in (plan.get("items") or []))
        job = {
            "id": uuid.uuid4().hex[:12], "task": task, "manual": bool(manual),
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
            try:
                status, summary = runner(job)
            except _MaintCancelled:
                status = "cancelled"
            except Exception as exc:
                status = "failed"
                error = str(exc) or type(exc).__name__
            finally:
                ended = {
                    "id": job["id"], "task": task, "manual": bool(manual),
                    "started": job["started"], "finished": int(time.time()),
                    "status": status, "summary": summary, "error": error,
                    "files": summary.get("files", job.get("done", 0)) if isinstance(summary, dict) else 0,
                    "bytes": summary.get("bytes", 0) if isinstance(summary, dict) else 0,
                }
                with self.lock:
                    self.history.insert(0, ended)
                    self.history = self.history[:50]
                    self.running = None
                    self.cancel_event.clear()
                    self._save()

        threading.Thread(target=worker, daemon=True, name=f"maintenance-{task}").start()
        return dict(job)

    def cancel(self) -> bool:
        with self.lock:
            if self.running is None:
                return False
            self.cancel_event.set()
            self.running["cancel_requested"] = True
            return True

    def _job_update(self, **kw) -> None:
        with self.lock:
            if self.running is not None:
                self.running.update(kw)

    def _add_history(self, task, manual, started, status, summary, error="") -> None:
        self.history.insert(0, {
            "id": uuid.uuid4().hex[:12], "task": task, "manual": bool(manual),
            "started": int(started), "finished": int(time.time()), "status": status,
            "summary": summary if isinstance(summary, dict) else {}, "error": error,
            "files": (summary or {}).get("files", 0) if isinstance(summary, dict) else 0,
            "bytes": (summary or {}).get("bytes", 0) if isinstance(summary, dict) else 0,
        })
        self.history = self.history[:50]

    # -- 压缩 -------------------------------------------------------------
    def _run_dispatch(self, task: str, plan: dict, job: dict):
        if task == "compress":
            return self._run_compress(plan, job)
        if task == "cleanup":
            return self._run_cleanup(plan, job)
        if task == "migrate":
            return self._run_migrate(plan, job)
        raise RuntimeError("未知的维护任务")

    def _run_compress(self, plan: dict, job: dict):
        if not FFMPEG:
            raise RuntimeError("未找到 ffmpeg，无法压缩")
        root = Path(plan["root"])
        params = plan["params"]
        items = plan["items"]
        done = skipped = failed = saved = 0
        errors: list[str] = []
        status = "done"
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
                if st.st_size != item["size"]:
                    skipped += 1
                    continue
                avail = free_bytes(src.parent)
                if 0 <= avail < max(st.st_size, 64 * 1024 * 1024):
                    raise RuntimeError("磁盘剩余空间不足，无法创建压缩临时文件")
                self._job_update(current=item["rel"])
                # 临时文件放在源文件同目录，避免跨文件系统 os.replace 失败
                tmp = src.parent / f".{src.name}.cam-viewer-compress-{os.getpid()}-{uuid.uuid4().hex[:6]}.part"
                cmd = [
                    FFMPEG, "-hide_banner", "-v", "error", "-nostdin", "-y",
                    "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?",
                    "-vf", f"scale=-2:{int(params['height'])}", "-r", str(int(params["fps"])),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", str(int(params["crf"])),
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "64k",
                    "-movflags", "+faststart", "-f", "mp4", str(tmp),
                ]
                try:
                    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL,
                                            creationflags=CREATE_NO_WINDOW)
                except OSError as exc:
                    failed += 1
                    errors.append(f"{item['rel']}: 启动 ffmpeg 失败：{exc}")
                    continue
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
                if cancelled:
                    tmp.unlink(missing_ok=True)
                    status = "cancelled"
                    break
                if proc.returncode != 0 or not tmp.is_file() or not mp4_cache_valid(tmp):
                    tmp.unlink(missing_ok=True)
                    failed += 1
                    errors.append(f"{item['rel']}: 转码失败")
                    self._job_update(done=done + skipped + failed)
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
                    }
                self._job_update(done=done + skipped + failed, saved_bytes=saved)
        finally:
            pass
        self._rescan(root)
        self._rescan_linked()
        summary = {"files": len(items), "bytes": sum(i["size"] for i in items),
                   "compressed": done, "skipped": skipped, "failed": failed,
                   "saved": saved, "errors": errors[:5]}
        if failed and status == "done":
            status = "failed" if done == 0 else "done"
        return status, summary

    # -- 清理 / 回收 ------------------------------------------------------
    def _run_cleanup(self, plan: dict, job: dict):
        root = Path(plan["root"])
        cfg = plan["params"]
        items = plan["items"]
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
                self._job_update(current=item["rel"])
                try:
                    st = src.stat()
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
                                              float(cfg.get("trash_max_gb") or 0))
            self._rescan(root)
            self._rescan_linked()
            summary = {"files": len(items), "bytes": deleted_bytes, "moved": 0,
                       "deleted": deleted, "freed": deleted_bytes, "mode": "delete",
                       "batch": "", "purged": purged, "errors": errors[:5]}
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
                    "files": 0, "bytes": 0}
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
                                              float(cfg.get("trash_max_gb") or 0))
        self._rescan(root)
        self._rescan_linked()
        summary = {"files": len(ops), "bytes": manifest["bytes"], "moved": len(ops),
                   "deleted": 0, "freed": 0, "mode": "recycle",
                   "batch": batch_id if ops else "", "purged": purged, "errors": errors[:5]}
        return status, summary

    def _list_trash_batches(self, root: Path | None = None) -> list[dict]:
        root = root or self.app.root
        if not root:
            return []
        rdir = Path(root) / RECYCLE_DIR
        out = []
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
            out.append({
                "id": d.name, "created": int(m.get("created") or 0),
                "files": len(ops),
                "bytes": sum(int(o.get("size") or 0) for o in ops if isinstance(o, dict)),
            })
        out.sort(key=lambda x: x.get("created", 0), reverse=True)
        return out

    def _select_trash_purge(self, root: Path, days: int, max_gb: float = 0) -> list[dict]:
        """回收站清理规则：超过保留天数或总大小超过上限，满足任意一条即删除，按最旧批次优先。"""
        batches = sorted(self._list_trash_batches(root),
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

    def _purge_expired_trash(self, root: Path, days: int, max_gb: float = 0) -> dict:
        rdir = root / RECYCLE_DIR
        purged_files = purged_bytes = 0
        for b in self._select_trash_purge(root, days, max_gb):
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

    def purge_expired_trash(self) -> dict:
        root = self.app.root
        if not root:
            return {}
        cl = self.config["cleanup"]
        return self._purge_expired_trash(Path(root), int(cl["trash_days"]),
                                         float(cl.get("trash_max_gb") or 0))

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
                            total=total, bytes_total=total_bytes)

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

    def _run_migrate(self, plan: dict, job: dict):
        root = Path(plan["root"])
        dest = Path(plan["summary"]["dest"])
        items = plan["items"]
        if plan["summary"].get("conflicts"):
            raise RuntimeError("目标目录存在同名文件，请处理冲突后再试")
        if not _path_under(dest, dest) or not path_allowed(dest, self.cache_dir):
            raise RuntimeError("迁移目标目录不在授权目录内")
        if not dir_writable(dest):
            raise RuntimeError("迁移目标目录没有读写权限")
        avail = free_bytes(dest)
        total_bytes = sum(i["size"] for i in items)
        if 0 <= avail < total_bytes + 16 * 1024 * 1024:
            raise RuntimeError("目标目录剩余空间不足")
        run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        manifest_path = self._migration_dir() / f"{run_id}.json"
        dest_key = os.path.normcase(os.path.abspath(str(dest)))
        already_linked = any(
            os.path.normcase(os.path.abspath(str(e.get("path") or ""))) == dest_key
            for e in (self.app.linked_roots or [])
        )
        manifest = {"id": run_id, "created": int(time.time()), "source_root": str(root),
                    "dest_root": str(dest), "status": "running", "ops": [], "error": "",
                    "linked_created": not already_linked}
        ops = manifest["ops"]
        moved: list[dict] = []
        status = "done"
        try:
            _atomic_json(manifest_path, manifest)
            for idx, item in enumerate(items):
                if self.cancel_event.is_set():
                    raise _MaintCancelled()
                src = Path(item["path"])
                dst = Path(item["dest"])
                if not _path_under(src, root) or not src.is_file():
                    raise RuntimeError(f"源文件不存在：{item['rel']}")
                if not _path_under(dst, dest):
                    raise RuntimeError(f"目标路径越界：{item['dest_rel']}")
                if dst.exists():
                    raise RuntimeError(f"目标文件已存在：{item['dest_rel']}")
                dst.parent.mkdir(parents=True, exist_ok=True)
                tmp = dst.parent / f".{dst.name}.cam-viewer-part"
                self._job_update(current=item["dest_rel"])
                base_done = job.get("bytes_done", 0)
                def on_bytes(n, base=base_done):
                    with self.lock:
                        if self.running is not None:
                            self.running["bytes_done"] = base + n
                _copy_verified(src, tmp, self.cancel_event, on_bytes)
                try:
                    st = src.stat()
                    os.replace(tmp, dst)
                    os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))
                except BaseException:
                    tmp.unlink(missing_ok=True)
                    raise
                op = {"src": str(src), "dst": str(dst), "rel": item["rel"],
                      "dest_rel": item["dest_rel"], "size": st.st_size,
                      "mtime_ns": st.st_mtime_ns, "cam": item["cam"], "day": item["day"]}
                ops.append(op)
                moved.append(op)
                _atomic_json(manifest_path, manifest)
                try:
                    src.unlink()
                except OSError as exc:
                    # 源文件删不掉：直接清掉刚复制出的目标副本，保持一致
                    try:
                        dst.unlink(missing_ok=True)
                    except OSError:
                        pass
                    ops.remove(op)
                    moved.remove(op)
                    _atomic_json(manifest_path, manifest)
                    raise RuntimeError(f"删除源文件失败：{item['rel']}：{exc}")
                self._job_update(done=idx + 1, bytes_done=base_done + st.st_size)
            self._prune_empty_dirs(root)
            # 不切换当前主目录：摄像头继续往原目录写，新目录作为归档目录关联进来，
            # 两个目录里同名顶层摄像头文件夹会合并到同一条时间轴。
            if already_linked:
                # 目标目录之前已经关联为归档目录，无需重复关联，只刷新索引
                self._rescan(root)
            else:
                self.app.link_root(dest, wait=True)
            manifest["linked"] = True
            manifest["status"] = "done"
            manifest["finished"] = int(time.time())
            _atomic_json(manifest_path, manifest)
            self._rewrite_compressed_prefix(root, dest)
            return "done", {"files": len(ops), "bytes": sum(o["size"] for o in ops),
                            "dest": str(dest), "run_id": run_id, "linked": True}
        except BaseException as exc:
            cancelled = isinstance(exc, _MaintCancelled) or self.cancel_event.is_set()
            if manifest.get("linked") and manifest.get("linked_created", True):
                try:
                    self.app.unlink_root(dest, wait=True)
                except Exception:
                    pass
                manifest["linked"] = False
            rb_errors = self._rollback_ops(moved, root)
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

    def _rollback_ops(self, ops: list[dict], root: Path) -> list[str]:
        """把已迁移的文件按逆序复制回原位置，校验 SHA-256 后删除目标文件。"""
        errors: list[str] = []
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
            except Exception as exc:
                errors.append(f"{op.get('rel', '?')}: {exc}")
        self._prune_empty_dirs(Path(self.app.root) if self.app.root else root)
        self._prune_empty_dirs(root)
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
                            total=len(ops), bytes_total=total_bytes)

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
                src_dest.unlink()
                done += 1
                self._job_update(done=i + 1, bytes_done=base_done + int(op.get("size") or 0))
            source_root = Path(manifest["source_root"])
            dest_root = Path(manifest["dest_root"])
            self._rewrite_compressed_prefix(dest_root, source_root)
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

    def api_state(self) -> dict:
        root = self.app.root if self.app.root_allowed() else None
        with self.lock:
            running = dict(self.running) if self.running else None
            history = [dict(h) for h in self.history[:12]]
            cfg = {k: dict(v) for k, v in self.config.items()}
            comp = self.compressed
            compressed_info = {
                "count": len(comp),
                "saved": sum(int((v or {}).get("saved") or 0) for v in comp.values()),
            }
        batches = self._list_trash_batches(root)
        trash = {
            "batches": batches[:10],
            "files": sum(b["files"] for b in batches),
            "bytes": sum(b["bytes"] for b in batches),
            "keep_days": int(cfg["cleanup"]["trash_days"]),
            "max_gb": float(cfg["cleanup"].get("trash_max_gb") or 0),
        }
        migrations = self._list_migrations()
        return {
            "version": VERSION,
            "root": str(root) if root else None,
            "config": cfg, "running": running, "history": history,
            "trash": trash, "migrations": migrations,
            "compressed": compressed_info,
            "linked_roots": self.app._active_linked_roots() if root else [],
            "now": int(time.time()),
            "server_now": local_now_info(),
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
                "/api/cameras/sources": self._api_cam_sources,
                "/api/maintenance": self._api_mt_status,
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
                "files": 0, "bytes": 0, "days": 0, "cameras": [],
                "skipped": 0, "scan_seconds": 0, "first": None, "last": None,
            },
            "recent": st["recent"],
            "linked_roots": st["linked_roots"],
            "cache": enc.cache_stats(),
            "encoder": enc.info(),
            "now": int(time.time()),
            "server_now": local_now_info(),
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
            return self._err(409, "录像维护任务执行中，请稍候再切换目录")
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
        self._json(self.app.maintenance.api_state())

    def _api_mt_config(self):
        try:
            data = self._read_json_body()
            patch = data.get("config") if isinstance(data.get("config"), dict) else data
            state = self.app.maintenance.update_config(patch)
        except Exception as exc:
            return self._mt_fail(exc)
        self._json(state)

    def _api_mt_preview(self):
        try:
            data = self._read_json_body()
            task = str(data.get("task") or "")
            self._json(self.app.maintenance.preview(task))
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
            return self._err(409, "录像维护任务执行中，请稍候再调整关联目录")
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
            return self._err(409, "录像维护任务执行中，请稍候再调整关联目录")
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
            return self._err(409, "录像维护任务执行中，请稍候再调整摄像头绑定")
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
            return self._err(409, "录像维护任务执行中，请稍候再重新扫描")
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
        height = None
        try:
            if q.get("h"):
                height = max(180, min(1080, int(float(q["h"]))))
        except (TypeError, ValueError):
            height = None

        proc, first, _used_hw = self.app.encoder.open_stream(seg.path, ss, dur, height=height)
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
            if sent > 8192 and height is None:
                self.app.encoder.schedule_cache(seg)   # 默认清晰度播过的顺手转好，下次秒开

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

    app.maintenance.start_scheduler()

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
