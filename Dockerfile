# 摄像头回放台 — 容器镜像
#
# 只做两件事：把录像目录只读挂进来，把转码缓存写到可持久化的卷里。
# 镜像内自带 ffmpeg，不需要在宿主机装任何依赖。
# 默认使用 CPU（libx264）转码；把 /dev/dri 映射进容器后，可在网页顶栏
# 切换到 Intel 核显（VAAPI / QSV）硬件加速；NVIDIA 独显需要 NVENC 运行时。
FROM python:3.12-slim

LABEL org.opencontainers.image.title="xiaomi-camera-viewer" \
      org.opencontainers.image.description="把摄像头导出的碎片录像整合成可按时间轴回放的监控台（已实测小米摄像头，同目录结构与命名规则的其他品牌理论适用）" \
      org.opencontainers.image.source="https://github.com/szjmhxd/xiaomi-camera-viewer" \
      org.opencontainers.image.licenses="MIT"

# amd64 额外安装 Intel 核显的 VAAPI 驱动（iHD 非自由版 + 旧版 i965 兜底）；
# arm64 保持精简，不安装 x86 专用驱动。
RUN set -eux; \
    arch="$(dpkg --print-architecture)"; \
    if [ "$arch" = "amd64" ]; then \
      codename="$(. /etc/os-release; echo ${VERSION_CODENAME:-bookworm})"; \
      echo "deb http://deb.debian.org/debian ${codename} non-free" > /etc/apt/sources.list.d/non-free.list; \
    fi; \
    apt-get update; \
    apt-get install -y --no-install-recommends ffmpeg tini tzdata; \
    if [ "$arch" = "amd64" ]; then \
      apt-get install -y --no-install-recommends intel-media-va-driver-non-free i965-va-driver; \
    fi; \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY server.py /app/server.py
COPY web /app/web
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh \
 && mkdir -p /videos /cache

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CAM_ROOT=/videos \
    CAM_CACHE=/cache \
    CAM_PORT=8765 \
    CAM_CACHE_MAX_GB=20 \
    CAM_ENCODER=auto

VOLUME ["/cache"]
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python3 -c "import os,urllib.request,sys; p=os.environ.get('CAM_PORT','8765'); sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:'+p+'/api/config',timeout=4).status==200 else 1)"

ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/docker-entrypoint.sh"]
