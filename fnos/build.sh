#!/usr/bin/env bash
# 打包飞牛 fnOS 应用（.fpk）—— 兼容入口，真正逻辑在 scripts/build-fpk.mjs（零依赖 Node，不再需要 fnpack）。
#
#   ./fnos/build.sh                              # 用 manifest 里的版本号，platform=all
#   ./fnos/build.sh --platform both              # 同时产出 x86 / arm
#   ./fnos/build.sh --version 1.5.1
#   IMAGE_REPO=ghcr.io/you/xiaomi-camera-viewer ./fnos/build.sh
#   IMAGE_TAG=1.4.0 ./fnos/build.sh              # fpk 升级但复用已存在的镜像
#
# 产物：仓库根目录 dist/xiaomi-cam-viewer_<version>.fpk 与 SHA256SUMS.txt
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}"

if ! command -v node >/dev/null 2>&1; then
    echo "找不到 node（>=18），请安装 Node.js 后重试；也可以直接运行：node scripts/build-fpk.mjs" >&2
    exit 1
fi

exec node scripts/build-fpk.mjs "$@"