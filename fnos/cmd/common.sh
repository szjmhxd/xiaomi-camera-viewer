#!/bin/bash
# 飞牛 fnOS 生命周期脚本公共变量与函数（由各 cmd 脚本 source）
# 1.6.0 起为原生 Python 运行：不再拉取 / 运行 Docker 镜像，
# 直接使用宿主机 python3 启动 server.py，ffmpeg 优先复用飞牛影视内置版本。
# 约定：appname 保持 xiaomi-cam-viewer，升级覆盖安装不丢数据。
set -u

APPNAME="${TRIM_APPNAME:-xiaomi-cam-viewer}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -n "${TRIM_APPDEST:-}" ]; then
    APP_DIR="${TRIM_APPDEST}"
elif [ -d "/var/apps/${APPNAME}/target" ]; then
    APP_DIR="/var/apps/${APPNAME}/target"
else
    APP_DIR="/vol1/@appcenter/${APPNAME}"
fi

PKGVAR="${TRIM_PKGVAR:-/var/apps/${APPNAME}/var}"
CACHE_DIR="${PKGVAR}/cache"
AUTH_FILE="${PKGVAR}/authorized_paths.list"
PID_FILE="${PKGVAR}/app.pid"
SIG_FILE="${PKGVAR}/app.sig"
APP_LOG="${PKGVAR}/app.log"
# 通过飞牛统一网关访问：只监听应用目录下的 Unix Socket，不开放任何 TCP 端口
SOCKET_PATH="${APP_DIR}/app.sock"
GATEWAY_PREFIX="/app/${APPNAME}"
# 仅用于清理 1.5.x 及更早版本遗留的 Docker 容器
CONTAINER_NAME="${CAM_CONTAINER_NAME:-xiaomi-cam-viewer}"
LOG_FILE="${PKGVAR}/fpk.log"

# 应用共享目录：fnOS 会把 data-share 的宿主路径放进 TRIM_DATA_SHARE_PATHS
# （新版是 /vol1/@appshare/<app>/videos，旧版可能在 /var/apps/...），优先用它。
resolve_share_videos() {
    local raw="${TRIM_DATA_SHARE_PATHS:-}" first="" cand
    raw="${raw//$'\r'/}"
    if [ -n "${raw}" ]; then
        # 可能多个路径用冒号 / 分号 / 换行分隔，取第一个 videos 目录（或第一个路径）
        local IFS=$'\n:;,'
        for cand in ${raw}; do
            cand="${cand#"${cand%%[![:space:]]*}"}"
            cand="${cand%"${cand##*[![:space:]]}"}"
            [ -n "${cand}" ] || continue
            if [ -z "${first}" ]; then
                first="${cand}"
            fi
            case "${cand%/}" in
                */videos) first="${cand}"; break ;;
            esac
        done
    fi
    if [ -n "${first}" ]; then
        printf '%s' "${first}"
        return 0
    fi
    for cand in "/vol1/@appshare/${APPNAME}/videos" \
                "/var/apps/${APPNAME}/share/${APPNAME}/videos" \
                "${APP_DIR}/../share/${APPNAME}/videos"; do
        if [ -d "${cand}" ] || [ -d "$(dirname "${cand}")" ]; then
            printf '%s' "${cand}"
            return 0
        fi
    done
    printf '%s' "/vol1/@appshare/${APPNAME}/videos"
}
SHARE_VIDEOS="$(resolve_share_videos)"
[ -n "${SHARE_VIDEOS}" ] && SHARE_VIDEOS="${SHARE_VIDEOS%/}"
SHARE_VIDEOS="${SHARE_VIDEOS:-/}"

mkdir -p "${PKGVAR}" 2>/dev/null || true

# 运行日志只写文件，避免把整段环境变量塞进应用中心弹窗
log() {
    printf '%s %s\n' "$(date '+%F %T')" "$*" >>"${LOG_FILE}" 2>/dev/null || true
    return 0
}

# 给应用中心弹窗 / 安装向导看的简短提示
user_msg() {
    [ -n "${TRIM_TEMP_LOGFILE:-}" ] && printf '%s\n' "$*" >>"${TRIM_TEMP_LOGFILE}" 2>/dev/null || true
    return 0
}

# 查找宿主机 python3（fnOS 自带 /usr/bin/python3，可用 CAM_PYTHON 覆盖）
find_python3() {
    local p
    for p in "${CAM_PYTHON:-}" \
             /var/apps/python312/target/bin/python3 \
             "$(command -v python3 2>/dev/null || true)" \
             /usr/bin/python3 /usr/local/bin/python3 /usr/trim/bin/python3 \
             /usr/bin/python3.12 /usr/bin/python3.11 /usr/bin/python3.10 /usr/bin/python3.9; do
        [ -n "${p}" ] || continue
        if [ -x "${p}" ]; then
            printf '%s' "${p}"
            return 0
        fi
    done
    return 1
}

# 查找 ffmpeg：CAM_FFMPEG > PATH > 应用自带 bin > 飞牛影视内置 > 常见路径
find_ffmpeg() {
    local p
    for p in "${CAM_FFMPEG:-}" "$(command -v ffmpeg 2>/dev/null || true)" \
             "${APP_DIR}/bin/ffmpeg" \
             /usr/trim/lib/mediasrv/ffmpeg /usr/trim/bin/ffmpeg \
             /usr/bin/ffmpeg /usr/local/bin/ffmpeg /opt/ffmpeg/bin/ffmpeg; do
        [ -n "${p}" ] || continue
        if [ -x "${p}" ]; then
            printf '%s' "${p}"
            return 0
        fi
    done
    return 1
}

# 查找 ffprobe：CAM_FFPROBE > PATH > 与 ffmpeg 同目录 > 飞牛影视内置 > 常见路径
find_ffprobe() {
    local ff="${1:-}" p
    for p in "${CAM_FFPROBE:-}" "$(command -v ffprobe 2>/dev/null || true)"; do
        [ -n "${p}" ] || continue
        if [ -x "${p}" ]; then
            printf '%s' "${p}"
            return 0
        fi
    done
    if [ -n "${ff}" ]; then
        p="$(dirname "${ff}")/ffprobe"
        if [ -x "${p}" ]; then
            printf '%s' "${p}"
            return 0
        fi
    fi
    for p in "${APP_DIR}/bin/ffprobe" \
             /usr/trim/lib/mediasrv/ffprobe /usr/trim/bin/ffprobe \
             /usr/bin/ffprobe /usr/local/bin/ffprobe /opt/ffmpeg/bin/ffprobe; do
        if [ -x "${p}" ]; then
            printf '%s' "${p}"
            return 0
        fi
    done
    return 1
}

# 读取已保存的授权目录（每行一个绝对路径），过滤不存在 / 重复 / 共享目录本身
load_mount_dirs() {
    MOUNT_DIRS=()
    [ -f "${AUTH_FILE}" ] || return 0
    local p seen
    while IFS= read -r p || [ -n "${p}" ]; do
        p="${p%$'\r'}"
        [ -n "${p}" ] || continue
        case "${p}" in
            /*) ;;
            *) continue ;;
        esac
        [ "${p}" = "/" ] && continue
        [ -d "${p}" ] || continue
        # 共享目录本身固定作为第一个根目录，不重复添加
        [ "${p%/}" = "${SHARE_VIDEOS%/}" ] && continue
        for seen in "${MOUNT_DIRS[@]:-}"; do
            [ -n "${seen}" ] && [ "${seen}" = "${p}" ] && continue 2
        done
        MOUNT_DIRS+=("${p}")
    done < "${AUTH_FILE}"
    return 0
}

# 把任意格式的授权路径字符串规范成一行一个路径（兼容冒号 / 分号 / 逗号 / 换行 / JSON 数组）
normalize_authorized_paths() {
    local raw="$1"
    raw="${raw//$'\r'/}"
    if [ -z "${raw}" ]; then
        return 0
    fi
    if command -v python3 >/dev/null 2>&1; then
        python3 - "${raw}" <<'PY' 2>/dev/null && return 0
import json, re, sys
raw = sys.argv[1]
text = raw.strip()
# JSON 数组里每一项就是完整路径，不再拆分（原生模式下是真实宿主路径，可能含逗号）
if text.startswith("["):
    try:
        data = json.loads(text)
        if isinstance(data, list):
            for item in data:
                if isinstance(item, str) and item.strip():
                    print(item.strip())
            sys.exit(0)
    except Exception:
        pass
text = text.strip("[]").replace('"', "").replace("'", "")
# 有冒号 / 分号 / 换行时按这些分隔（保留下一个路径里的逗号）；仅逗号分隔时才按逗号拆
if "\n" in text or ";" in text or ":" in text:
    parts = re.split(r"[\r\n;:]+", text)
else:
    parts = re.split(r"[\r\n,]+", text)
for part in parts:
    part = part.strip()
    if part:
        print(part)
PY
    fi
    raw="${raw//\[/}"
    raw="${raw//\]/}"
    raw="${raw//\"/}"
    raw="${raw//\'/}"
    raw="${raw//,/$'\n'}"
    raw="${raw//;/$'\n'}"
    raw="${raw//:/$'\n'}"
    local line
    while IFS= read -r line || [ -n "${line}" ]; do
        line="${line#"${line%%[![:space:]]*}"}"
        line="${line%"${line##*[![:space:]]}"}"
        [ -n "${line}" ] && printf '%s\n' "${line}"
    done <<< "${raw}"
    return 0
}

# 1.5.x 及更早版本用 Docker 容器运行，升级到原生版本后若仍占着 18765 端口，
# 新进程会监听失败；这里顺手把旧容器清掉（没有 docker 或容器不存在时静默跳过）。
cleanup_legacy_container() {
    command -v docker >/dev/null 2>&1 || return 0
    local out
    if command -v timeout >/dev/null 2>&1; then
        out="$(timeout 8 docker inspect "${CONTAINER_NAME}" 2>/dev/null || true)"
    else
        out="$(docker inspect "${CONTAINER_NAME}" 2>/dev/null || true)"
    fi
    [ -n "${out}" ] || return 0
    log "检测到旧版 Docker 容器 ${CONTAINER_NAME}，迁移为原生运行前先清理"
    if command -v timeout >/dev/null 2>&1; then
        timeout 20 docker rm -f "${CONTAINER_NAME}" >>"${PKGVAR}/legacy_cleanup.log" 2>&1 || true
    else
        docker rm -f "${CONTAINER_NAME}" >>"${PKGVAR}/legacy_cleanup.log" 2>&1 || true
    fi
    return 0
}