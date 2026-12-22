#!/bin/bash
# 飞牛 fnOS 生命周期脚本公共变量与函数（由各 cmd 脚本 source）
# 约定：appname 保持 xiaomi-cam-viewer，升级覆盖安装不丢数据。
set -u

APPNAME="${TRIM_APPNAME:-xiaomi-cam-viewer}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -n "${TRIM_APPDEST:-}" ]; then
    APP_DIR="${TRIM_APPDEST}"
    APP_ROOT="$(cd "${TRIM_APPDEST}/.." 2>/dev/null && pwd || echo "/var/apps/${APPNAME}")"
elif [ -d "/var/apps/${APPNAME}" ]; then
    APP_DIR="/var/apps/${APPNAME}/target"
    APP_ROOT="/var/apps/${APPNAME}"
else
    APP_DIR="/var/apps/${APPNAME}/target"
    APP_ROOT="/var/apps/${APPNAME}"
fi

PKGVAR="${TRIM_PKGVAR:-${APP_ROOT}/var}"
SHARE_VIDEOS="${APP_ROOT}/share/${APPNAME}/videos"
CACHE_DIR="${PKGVAR}/cache"
AUTH_FILE="${PKGVAR}/authorized_paths.list"
CONTAINER_SIG_FILE="${PKGVAR}/container.sig"
CONTAINER_NAME="${CAM_CONTAINER_NAME:-xiaomi-cam-viewer}"
HOST_PORT="${CAM_HOST_PORT:-18765}"
INNER_PORT="${CAM_INNER_PORT:-8765}"
LOG_FILE="${PKGVAR}/fpk.log"

if [ -n "${CAM_IMAGE:-}" ]; then
    IMAGE="${CAM_IMAGE}"
elif [ -f "${APP_DIR}/image" ]; then
    IMAGE="$(tr -d '\r\n' < "${APP_DIR}/image")"
else
    IMAGE="ghcr.io/szjmhxd/xiaomi-camera-viewer:${TRIM_APPVER:-1.5.0}"
fi

mkdir -p "${PKGVAR}" 2>/dev/null || true

log() {
    printf '%s %s\n' "$(date '+%F %T')" "$*" >>"${LOG_FILE}" 2>/dev/null || true
    [ -n "${TRIM_TEMP_LOGFILE:-}" ] && printf '%s\n' "$*" >>"$TRIM_TEMP_LOGFILE" 2>/dev/null || true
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