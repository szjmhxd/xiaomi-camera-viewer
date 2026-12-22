#!/bin/bash
# 飞牛 fnOS 生命周期脚本公共变量与函数（由各 cmd 脚本 source）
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
CONTAINER_SIG_FILE="${PKGVAR}/container.sig"
CONTAINER_NAME="${CAM_CONTAINER_NAME:-xiaomi-cam-viewer}"
HOST_PORT="${CAM_HOST_PORT:-18765}"
INNER_PORT="${CAM_INNER_PORT:-8765}"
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

if [ -n "${CAM_IMAGE:-}" ]; then
    IMAGE="${CAM_IMAGE}"
else
    IMAGE=""
    for _img in "${APP_DIR}/image" "${APP_DIR}/target/image" \
                "${HERE}/../image" "${HERE}/../target/image"; do
        if [ -f "${_img}" ]; then
            IMAGE="$(tr -d '\r\n' < "${_img}")"
            [ -n "${IMAGE}" ] && break
        fi
    done
    if [ -z "${IMAGE}" ]; then
        IMAGE="ghcr.io/szjmhxd/xiaomi-camera-viewer:${TRIM_APPVER:-1.5.2}"
    fi
fi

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

# 本地是否已有镜像（需要 docker 可用）
image_present() {
    command -v docker >/dev/null 2>&1 || return 1
    docker image inspect "${IMAGE}" >/dev/null 2>&1
}

# 在后台执行 recreate：安装/启用回调先把控制权还给应用中心，
# 首次拉取镜像（几百 MB）不再阻塞「安装中 / 启用中」弹窗。
spawn_recreate_bg() {
    local script="${HERE}/recreate"
    if [ ! -x "${script}" ]; then
        log "spawn_recreate_bg: 找不到可执行的 ${script}"
        return 1
    fi
    mkdir -p "${PKGVAR}" 2>/dev/null || true
    if command -v setsid >/dev/null 2>&1; then
        setsid nohup "${script}" >>"${PKGVAR}/recreate.bg.log" 2>&1 </dev/null &
    else
        nohup "${script}" >>"${PKGVAR}/recreate.bg.log" 2>&1 </dev/null &
    fi
    disown 2>/dev/null || true
    return 0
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
        # 共享目录本身固定挂在 /videos，不重复挂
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
    case "${raw}" in
        \[*)
            if command -v python3 >/dev/null 2>&1; then
                python3 - "${raw}" <<'PY' 2>/dev/null && return 0
import json, sys
raw = sys.argv[1]
try:
    data = json.loads(raw)
except Exception:
    sys.exit(1)
if not isinstance(data, list):
    sys.exit(1)
for item in data:
    if isinstance(item, str) and item.strip():
        print(item.strip())
PY
            fi
            ;;
    esac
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

json_escape() {
    local s="$1"
    s="${s//\\/\\\\}"
    s="${s//\"/\\\"}"
    printf '%s' "${s}"
}

json_bool() {
    case "${1:-}" in
        1|true|yes|on) printf 'true' ;;
        *) printf 'false' ;;
    esac
}