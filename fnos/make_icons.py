#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 icon_source.png（512x512 绿色米家云台图标源图）生成飞牛应用图标。

    python make_icons.py

需要系统 PATH 中有 ffmpeg。产物直接覆盖 ICON.PNG / ICON_256.PNG 与桌面入口图标。
"""

import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "icon_source.png"


def main() -> None:
    if not SOURCE.is_file():
        raise SystemExit(f"缺少源图: {SOURCE}")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("未找到 ffmpeg，请先安装或加入 PATH")
    targets = [
        (HERE / "ICON.PNG", 64),
        (HERE / "ICON_256.PNG", 256),
        (HERE / "app" / "ui" / "images" / "icon_64.png", 64),
        (HERE / "app" / "ui" / "images" / "icon_256.png", 256),
    ]
    for path, size in targets:
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [ffmpeg, "-y", "-v", "error", "-i", str(SOURCE),
             "-vf", f"scale={size}:{size}:flags=lanczos", "-frames:v", "1", str(path)],
            check=True,
        )
        print(f"{path.relative_to(HERE)}  {size}x{size}  {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()