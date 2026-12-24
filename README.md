# 米家摄像头回放台 (Xiaomi Camera Viewer)

把米家摄像头导出的碎片录像，整合成一台能拖时间轴、能跨片段连播的本地监控台。

米家摄像头往存储卡里写的是一个小时一个目录、一分钟一个 mp4。想回看某个时间点，只能在几百个文件里翻，或者接受 App 里那个按片段点选的播放器。这个工具把「一天」还原成一条连续时间轴：选日期、拖时间轴、连续播放、随时截图导出。

![主界面](docs/screenshot-main.jpg)

> 配图使用的是 1.8.1 的真实界面，播放区为蓝色渐变示例录像。

设计思路与实现见[博客文章](https://szjmhxd.github.io/posts/3607da41/)，安装包见 [Releases](https://github.com/szjmhxd/xiaomi-camera-viewer/releases)。

## 快速开始

```
python server.py
```

浏览器自动打开 `http://127.0.0.1:8765/`，点右上角的文件夹按钮选录像目录。选过之后每次启动都会自动打开上次那个目录。

启动时还会打印一条局域网地址，同一 Wi-Fi 下的手机、平板打开它就能用同一个页面：

```
[*] 本机访问 : http://127.0.0.1:8765/
[*] 手机访问 : http://192.168.2.41:8765/
```

也可以跳过选择，直接指定目录：

```
python server.py --root "D:/xiaomi_camera_videos"
```

只依赖 Python 3.9+ 和系统里的 ffmpeg，没有 pip 依赖。不想装 Python 也行，两个免安装选择：Windows 用 [Releases](https://github.com/szjmhxd/xiaomi-camera-viewer/releases) 提供的单文件可执行程序（把 `ffmpeg.exe`/`ffprobe.exe` 放同目录或加进 PATH），NAS 用 Docker 镜像 `docker compose up -d`，见 [Docker 部署](#docker-部署)；飞牛 fnOS 则可以直接安装 `.fpk` 应用。

---

## 选择文件夹

如果录像不在默认位置，或者有好几份备份想换着看，点顶栏的文件夹按钮：

![选择文件夹](docs/screenshot-folder.jpg)

- 顶部是磁盘列表，网络盘会标出来，省得你在一堆映射盘里猜；Linux / NAS 上的 `/volN` 会显示为「存储空间N」
- 进入目录后会标记哪些子目录里真的有 mp4（标「含视频」），并显示修改时间；隐藏目录、`@` 开头的系统目录与 `lost+found` 自动过滤
- 底部保留最近打开过的 5 个目录，同时显示手机访问地址
- 选错的代价很低：切过去扫一遍，发现是 0 个片段会自动弹回来让你重选
- 通过环境变量 `CAM_ALLOWED_ROOTS`（或 fnOS 授权目录）限制访问范围时，文件夹选择器只列出授权目录，越权进入或切换会被服务端以 403 拒绝；`CAM_ROOT_LABELS` 可给这些目录起展示名
- 目录浏览按 `realpath` 判断是否位于授权根内，`..` 与符号链接逃逸都会被拦截；上传功能内部使用的 `uploads/` 目录不会出现在磁盘列表里

扫描在后台线程跑，网络盘上扫一万个文件要半分钟，期间页面会显示已读取的条目数，不会像卡死一样白等。

扫描结束不会自动播放。页面停在这一天第一段的画面上，中间一个大播放按钮，点一下才真正开始加载——省得你只是想翻个日期，后台却已经在转码了。换日期同理：只换封面和索引，不碰解码器；真正起播要等你点某个时间点或按播放键。

## 手机访问

默认监听 `0.0.0.0`，同一局域网里的手机、平板用浏览器打开启动时打印的地址即可。竖屏是单独排的版：视频按 16:9 贴顶，中间是当天的日期与统计，时间轴和控件固定在底部，单手够得到。

![手机端](docs/screenshot-mobile.jpg)

**手机看到的是运行服务那台电脑的磁盘**，所以：

- 电脑上的 `J:\xiaomi_camera_videos` 在手机上一样能选、能播
- 手机上点「更换文件夹」，盘符列表是电脑的
- 选目录、扫描、转码全部在电脑上完成，手机只负责显示

手机自己相册里的视频，浏览器没法把「一个目录」交给后台（网页只能拿到文件内容，拿不到路径），所以走另一条路：选择器底部有「上传本机视频」，多选后直接传给服务，落在缓存目录的 `uploads/<时间戳>/` 下，传完自动切过去播放。上传的文件会按真实时长排好时间轴，不会全挤在同一秒。

> iOS Safari 支持多选视频，但不支持选整个文件夹；Android Chrome 也一样。要整目录备份还是用数据线拷到电脑上。

## Docker 部署

镜像里自带 ffmpeg，宿主机不需要 Python，也不用在 NAS 上装任何转码工具。仓库根目录的 `docker-compose.yml` 就是给 NAS 准备的，改一行路径即可：

```yaml
services:
  xiaomi-cam:
    image: ghcr.io/szjmhxd/xiaomi-camera-viewer:latest
    container_name: xiaomi-cam-viewer
    restart: unless-stopped
    ports:
      - "8765:8765"
    volumes:
      - /vol1/1000/xiaomi_camera_videos:/videos:ro   # 改成你的录像目录
      - ./cache:/cache
```

```bash
docker compose up -d
# 打开 http://NAS地址:8765/
```

只有两个挂载点，职责分得很清楚：

| 挂载 | 作用 | 能否省略 |
| --- | --- | --- |
| `录像目录:/videos` | 唯一的数据来源，建议 `:ro` 只读 | 不能 |
| `缓存目录:/cache` | 转码产物，删掉只影响二次播放速度 | 能，但容器重建后会重新转码 |

容器内以 `/videos` 作为默认根目录。页面里的「选择文件夹」浏览的是**容器内**的路径，所以想切换目录就在 compose 里多挂几个，它们会自动出现在磁盘列表里。

环境变量（都有默认值，一般不用改）：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `CAM_ROOT` | `/videos` | 录像根目录 |
| `CAM_CACHE` | `/cache` | 缓存目录 |
| `CAM_PORT` | `8765` | 容器内监听端口，改这里要同步改 compose 的端口映射 |
| `CAM_CACHE_MAX_GB` | `20` | 缓存上限，NAS 上建议 10–20 |
| `CAM_HEIGHT` / `CAM_FPS` / `CAM_CRF` | `720` / `15` / `26` | 转码参数，CPU 弱的 NAS 可以降到 480p |
| `CAM_ENCODER` | `auto` | 默认转码方式：`auto`、`cpu`、`vaapi`、`qsv`、`nvenc`，详见[硬件加速转码](#硬件加速转码) |
| `CAM_HWDECODE` | `auto`（开启） | 硬件编码模式下同时用硬件解码 HEVC；设为 `0`/`off` 只做硬件编码、始终软件解码 |
| `CAM_ALLOWED_ROOTS` | 不限制 | 用冒号 / 分号 / 逗号 / 换行或 JSON 数组指定允许浏览的根目录；设置后文件夹选择器只列出这些目录，其他路径返回 403 |
| `CAM_ROOT_LABELS` | — | 给授权目录起展示名，JSON 对象如 `{"/videos":"共享目录","/nas/0":"录像"}`，或每行 `路径=名称` |
| `CAM_FFMPEG` / `CAM_FFPROBE` | PATH 自动查找 | 显式指定 ffmpeg / ffprobe 可执行文件路径（也兼容 `PM_FFMPEG` / `PM_FFPROBE`） |

镜像由 GitHub Actions 构建（amd64 + arm64），推 tag 或改主分支都会触发。**首次构建完成后，需要到 GitHub 仓库的 Packages 页面把镜像可见性改成 public**，否则 NAS 拉取会返回 401。不想用现成镜像就本地构建：

```bash
docker build -t xiaomi-camera-viewer:1.9.0 .
```

然后把 compose 里的 `image:` 换成 `xiaomi-camera-viewer:1.9.0`，或改成 `build: .`。

### 国内拉取镜像（ghcr.io 被重置）

在国内直连 `ghcr.io` 常见 `read: connection reset by peer`，层下到一半反复 `Retrying`——这是链路问题，不是镜像坏了。用加速源做**前缀替换**即可，路径其余部分不变。

先探活加速站（不下载东西，秒回）：

```bash
curl -sI https://ghcr.1ms.run/v2/ | head -1
curl -sI https://ghcr.nju.edu.cn/v2/ | head -1
curl -sI https://ghcr.m.daocloud.io/v2/ | head -1
```

`401 Unauthorized` 或 `404 Not Found` 都算站点在线（registry 不带 token 时根路径返回 401 是正常的）；只有超时或拒绝连接才说明这个站不可用。

换个前缀拉，拉完打回原名，compose 就不用改：

```bash
# 1) 拉
docker pull ghcr.1ms.run/szjmhxd/xiaomi-camera-viewer:1.9.0
#    或 docker pull ghcr.nju.edu.cn/szjmhxd/xiaomi-camera-viewer:1.9.0

# 2) 打回原名（关键，否则 compose 认不到）
docker tag ghcr.1ms.run/szjmhxd/xiaomi-camera-viewer:1.9.0 \
           ghcr.io/szjmhxd/xiaomi-camera-viewer:1.9.0

# 3) 直接起，本地已有镜像就不会再去拉
docker compose up -d
```

飞牛 fnOS 应用 1.6.0 起改为原生 Python 运行，不再使用这个镜像，见下方[飞牛 fnOS 应用](#飞牛-fnos-应用)；上面的镜像拉取说明只用于独立 Docker 部署。

一点提醒：网上常见的「`/etc/docker/daemon.json` 里配 `registry-mirrors` 做全局加速」，Docker 官方只保证对 `docker.io` 生效，对 `ghcr.io` 不一定管用。**别当主方案**，以前缀替换为准。

## 飞牛 fnOS 应用

`fnos/` 是可直接打包成 `.fpk` 的工程。**1.6.0 起改为原生代码运行**：`app.tgz` 直接携带 `server.py` 与 `web/` 前端，安装后由生命周期脚本用 Python 运行时启动，**不依赖 Docker，也不会拉取镜像**；转码与探测优先复用飞牛影视内置的 `/usr/trim/lib/mediasrv/ffmpeg` / `ffprobe`，没有时再找 PATH 或常见路径。**1.8.0 起按飞牛应用中心规范接入统一网关**：只监听应用目录下的 `app.sock`，不再监听 / 占用 TCP 端口，NAS 登录态由系统统一校验；应用以专用低权限用户运行（加入 `video` / `render` 组保留核显、独显加速），并声明依赖 `python312` 运行时。装完后桌面会出现绿色米家云台图标，点开即用。

安装后有几件事要清楚：

- **录像放哪（两种，推荐第二种）**：
  1. **放进应用共享目录**：文件管理 → 应用文件 → `cam-viewer/videos`。共享目录和你的录像在同一存储卷时，移动过去是一次 rename，不复制数据（100 GB 也是秒级）。
  2. **直接授权已有目录（推荐）**：录像已经在别的共享文件夹里不想搬，就在飞牛 → 应用 → 摄像头回放台 → 设置 → **授权目录 / 可访问文件**，勾选文件夹（**可以一次勾多个**）。网页的文件夹选择器会直接显示这些目录的真实宿主路径（例如 `/vol4/1000/摄像头/xiaomi_camera_videos`），且只能在这些授权目录内选择，只读访问、不复制不占空间。
- **授权热生效**：新增 / 删除授权目录保存后，`cmd/config_callback` 会通过 `cmd/sync_env` 重新解析授权并对比配置签名；只有授权目录确实变化时才重启原生服务，配置没变不会打断正在播放的页面。应用中心重启时 `cmd/main start` 也会做同样的自愈。
- **多种授权路径格式都兼容**：`cmd/sync_env` 支持 fnOS 各版本可能下发的冒号 / 分号 / 逗号 / 换行分隔与 JSON 数组格式（含引号、空值清空授权），并把结果持久化到 `var/authorized_paths.list`；平台没下发变量（开机自启、升级等时机）时沿用上次记录，升级时还会自动迁移 1.4.x 的 `.env` / `nas_dir.list`。排查问题看 `var/` 下的 `main.log`、`app.log`、`sync_env.log`。
- **从 1.5.x 升级**：升级时会自动清理旧版遗留的 Docker 容器（`docker rm -f xiaomi-cam-viewer`），避免旧容器继续占用 18765 端口；缓存与授权目录沿用，不需要重新配置。
- **安装 / 启用不再卡住**：原生启动只做环境检查与拉起 `python3 server.py`，没有镜像下载，几秒内完成启动。
- **统一网关访问，不开放端口**：桌面图标通过飞牛统一网关 `/app/cam-viewer` 转发到 `target/app.sock`，不再声明 `service_port`，也不依赖 18765 端口；在浏览器里直接访问 NAS 地址下的 `/app/cam-viewer/` 同样会先经过 NAS 登录校验。独立运行（直接 `python server.py`）仍保留 TCP 监听方式，方便本机开发与 Docker 使用。
- **缓存与日志**写在应用数据目录 `@appdata/cam-viewer`（`cache/`、`app.log`），上限 15 GB，升级应用不会丢。卸载只删应用本体，录像与缓存保留。
- **核显解码 + 转码**：原生进程配合飞牛内置 ffmpeg，带 Intel 核显的机器（如 i3-8100T 的 UHD 630）在顶栏「视频转码」里选「自动」或硬件项即可使用硬件解码 + 编码，失败自动回退 CPU；需要时可用 `CAM_FFMPEG` / `CAM_FFPROBE` 指定自定义 ffmpeg。

### 工程结构

| 文件 | 作用 |
| --- | --- |
| `manifest` | 应用元数据：appname、版本、统一网关入口（不再写 service_port）、python312 依赖、开发者「十早九木」 |
| `config/resource` | 只声明共享目录 `cam-viewer/videos` |
| `config/privilege` | 运行身份：专用应用用户 `run-as=package`，加入 `video` / `render` 组访问硬件编解码设备 |
| `app/ui/config` | 桌面入口：统一网关 `/app/cam-viewer`，Socket 为 `app.sock` |
| `app/ui/images/icon_*.png` | 绿色米家渐变背景 + 白色云台摄像头图标（64 / 256） |
| `cmd/common.sh` | 公共变量、python3 / ffmpeg 查找、授权路径解析、旧容器清理 |
| `cmd/sync_env` | 解析并持久化 `TRIM_DATA_ACCESSIBLE_PATHS`（多格式兼容 + 旧版本迁移） |
| `cmd/main` | 原生服务管理：`start` 组装 `CAM_ALLOWED_ROOTS` / `CAM_ROOT_LABELS` 并启动（配置或版本变化时自动重启）；`stop` 停止；`status` 查询进程 |
| `cmd/recreate` | 兼容旧入口，等价于 `cmd/main start` |
| `cmd/install_callback` `cmd/upgrade_callback` | 装完 / 升级完调用 `cmd/main start`，首次安装即自动启动 |
| `cmd/config_callback` | 授权目录变更后调用 `cmd/main start`，签名变化才重启 |
| `cmd/upgrade_init` | 升级前清理旧版 Docker 容器，并把 1.4.x 的授权目录迁移进 `authorized_paths.list` |
| `cmd/uninstall_init` `cmd/uninstall_callback` | 卸载时停止原生服务并清理旧容器 |
| `wizard/install` | 安装时的说明页 |

### 打包（零依赖 Node，不需要 fnpack）

```bash
node scripts/build-fpk.mjs                 # 默认 platform=all → dist/cam-viewer_1.9.0.fpk，并生成 dist/fnpack-src/
node scripts/build-fpk.mjs --platform both # 同时产出 x86 / arm 两个包
node scripts/build-fpk.mjs --version 1.9.0
# 兼容入口（内部同样调用 Node 脚本）：./fnos/build.sh
```

- 不依赖 fnpack 与开发者证书，Windows / macOS / Linux 都能直接打包。
- 打包前会强制检查 `cmd/`、`wizard/` 脚本必须是 LF 换行（避免 fnOS 上报 `/bin/bash^M`），并校验 `config/resource` 不再声明 `docker-project`。
- 自动写入 `manifest` 的 `version` / `platform` / `checksum`（`app.tgz` 的 MD5），`app.tgz` 内包含 `server.py`、`web/`、`ui/`、`config/`，并输出 `dist/SHA256SUMS.txt`。
- 把生成的 `.fpk` 传到 NAS，应用中心 → 设置 → 手动安装应用即可；1.4.x / 1.5.x 覆盖升级可直接保留授权目录与缓存。

一条限制要提前说：**网页里的文件夹选择器只能看到应用共享目录和你在 fnOS「授权目录 / 可访问文件」里勾选过的目录**。看不到的地方不是应用偷懒，是 fnOS 的权限模型——应用默认读不到任意 `/vol1/1000/...`，要读就得走「授权目录」这一步。授权是只读的，录像不会被改坏；fnOS 模式下服务端通过 `CAM_ALLOWED_ROOTS` 强制收口，越权路径直接 403。


## 硬件加速转码

默认的 CPU 转码（libx264）兼容性最好，但 HEVC 源逐分钟实时转码很吃 CPU。网页顶栏的「视频转码」按钮可以选择硬件加速方式，选择会立刻保存到缓存目录的 `config.json`，新播放的片段和导出视频立即生效：

| 选项 | 编码器 | 适用设备 | 备注 |
| --- | --- | --- | --- |
| 自动（优先核显 / 独显） | 自动探测 | 通用 | 按 NVENC → QSV → VAAPI 顺序选第一个可用的，都不可用就回退 CPU |
| CPU（libx264） | `libx264` | 通用 | 兼容性最好；没有 GPU 时选这个 |
| 核显 / 显卡（VAAPI） | `h264_vaapi` | Intel / AMD 核显或显卡 | Linux 容器需要映射 `/dev/dri`；Windows 不支持 |
| Intel 核显（QSV） | `h264_qsv` | Intel 核显 | Linux 需要映射 `/dev/dri` 和 Intel 驱动；探测失败会自动回退 |
| NVIDIA 独显（NVENC） | `h264_nvenc` | NVIDIA 独显 | Linux 需要 NVIDIA 容器运行时并映射 `/dev/nvidia*` |

- 启动和切换时都会用一小段测试画面真实跑一遍对应编码器，**探测通过才标为可用**；不可用的选项会灰掉并显示原因。
- **硬件解码 + 自动回退**：选中硬件方式时默认同时启用输入侧硬件解码（VAAPI 用 `-hwaccel vaapi` + `-hwaccel_device`，QSV 用 `-hwaccel qsv`，NVENC 用 `-hwaccel cuda`），省掉 HEVC 2304×1296 的 CPU 软解开销。解码器不可用/驱动异常时会在输出任何字节前探测到并**自动改用软件解码重试**，对页面无感；缓存转码与区间导出同样遵循该回退逻辑。
- 不想用硬件解码可在网页外的启动参数加 `--no-hwdecode` 或设置环境变量 `CAM_HWDECODE=0`，此时仍是「CPU 解码 + 硬件编码」。
- 选了硬件方式但测试失败（比如设备没映射、驱动缺失）不会让播放报错，而是自动回退到 CPU，并在菜单里显示黄色回退提示。
- 命令行用 `--encoder` 或环境变量 `CAM_ENCODER` 设置启动时的偏好；优先级为命令行 > 环境变量 > 网页上次保存 > `auto`。
- Docker 部署时，Intel 核显需要在 compose 里加 `devices: ["/dev/dri:/dev/dri"]`（仓库根目录的 `docker-compose.yml` 已写好注释，取消即可）；NVIDIA 独显还需要安装 nvidia-container-toolkit 并映射 NVIDIA 设备。
- 飞牛 fnOS 版本以原生进程运行并复用飞牛内置 ffmpeg，只要有 `/dev/dri` 且进程有权访问即可启用硬件解码 + 编码（无需改任何配置），i3-8100T 这类带 UHD 630 核显的机器升级后打开页面，顶栏显示「自动 · 核显 VAAPI」或「自动 · 核显 QSV」即表示硬件解码 + 编码已生效；画面左下角的「实时转码 720p · 核显 VAAPI」也会同步显示实际使用的编码器。

## 为什么需要服务端转码

这是整个方案绕不开的前提。米家这批录像的编码：

| 项目 | 实测值 |
| --- | --- |
| 视频 | HEVC (H.265)，2304×1296，10–20 fps 可变帧率 |
| 音频 | PCM A-law (G.711)，16 kHz |
| 封装 | MP4，每段约 60 秒 |
| 码率 | 约 2 Mbps，单段 10–15 MB |

Chrome 和 Edge 默认都解不了这两项：HEVC 需要系统级解码器扩展且依赖硬件，A-law 音频浏览器完全不支持。直接把这些 mp4 丢给 `<video>` 的结果是黑屏，或者有画面没声音。

服务端用 x264 实时转成 H.264 + AAC 再推给浏览器，同时把转好的结果缓存到本地磁盘。第二次播放同一片段就直接读缓存文件，支持 Range 请求，拖动进度条能精确跳转。

## 目录结构约定

默认按 `<根目录>/<摄像头ID>/<YYYYMMDDHH>/*.mp4` 识别，文件名形如：

```
b88880054a3f/2026102516/20M13S_1792916413.mp4
                        └──────┬──────┘
                      Unix 起始时间戳（权威）
```

尾部的 Unix 时间戳是片段时间的唯一可靠来源，`20M13S` 只是整点偏移的冗余显示。文件名不符合规则时退回文件修改时间。目录层级不同也能扫到——递归遍历，只要文件是 mp4 就会纳入索引。

网页上传的视频没有这套命名，时间表写在同目录的 `sources.json` 里（文件名、起始秒、真实时长），扫描时优先读它，这样多段上传能排在连续的时间轴上，而不是挤在同一秒。

## 功能

- **24 小时可缩放时间轴**：蓝色区块表示有录像的时段，空白就是真的没录，**已缓存的时段颜色更实**。支持从 24 小时放大到 1 分钟视图精确到秒：右上角 `− / +` 按钮、`全天` 复位（快捷键 `+` / `−` / `0`），也可以滚轮缩放、双击放大、触屏双指捏合；放大后拖动时间轴或在下方全天概览窗口里拖动即可平移，`Shift` 拖动也能平移。播放时时间窗会自动跟随游标。
- **空档也能定位**：时间轴任意位置都可以单击或拖动，游标跟着指针走（松手前不触发转码）。落在没有录像的空档时，游标停在原地并在时间轴下方提示下一段开始时间；此时按播放、下一段或前进 10 秒会从最近的后续片段继续。
- **独立页面打开**：顶栏右上角的 ↗ 按钮会在新标签页打开回放台（带当前日期），方便在多显示器或手机主屏单独使用；飞牛小管家「摄像头」页的工具栏同样保留独立打开入口。
- **跟随系统外观**：按 Apple HIG 重做界面，使用系统字体与分组卡片，自动跟随系统浅色 / 深色，不再提供应用内主题切换。
- **选日期不自动播**：点日期只换索引、抽一帧当封面，播放器不解码、也不产生转码任务。点时间轴上的某一刻（或顶栏定位、按播放键）才起播。
- **跨片段连播**：播完一段自动接下一段，不需要手动点。切换瞬间保留上一帧画面，避免黑屏。
- **日期筛选**：日子多了翻列表很难受。支持文本筛（输入 `11-1` 只剩 11-10 到 11-19）和快捷条件（近 7 天 / 近 30 天 / 录像超过 2 小时的日子），右侧实时显示筛掉了多少天。列表按月份分组，每行带星期。
- **倍数播放**：右下角下拉选 0.5×–8×，键盘 `1`–`9` 同样生效，两边状态同步。
- **精确定位**：顶栏输入 `16:20` 或 `16:20:30` 跳转到该时刻；落在空档时也会把游标移到该时间并提示下一段从几点开始。
- **截图**：当前帧存 PNG，文件名带日期和时间。
- **导出**：把指定区间的片段拼接转码成一个 mp4，流式下载，不用等整个文件生成完。
- **续播记忆**：关掉页面再打开，回到上次的目录、日期和位置。
- **录像定时压缩（默认关闭）**：在「录像维护」里手动开启，可设置每日执行时间、仅处理早于多少天、大于多少 MB 的片段，并调整目标分辨率与压缩质量。执行前先预览清单并确认；低峰时段用 CPU 重新编码为 H.264，先写临时文件校验完整后原子替换原文件，保留原文件名与时间戳；压缩后没变小就保持原样，并记录已处理片段避免重复压缩。
- **录像定时清理与回收站（默认关闭）**：按保留天数筛选旧录像，先预览清单再确认。录像不会立刻删除，而是先移入当前录像目录下的 `.cam-viewer-recycle/<批次>/` 回收目录，可在维护面板按批次恢复；超过回收保留期限后自动彻底删除。
- **目录迁移与回滚**：把当前录像按「摄像头 / 日期 / 原文件名」归档到新目录。逐文件复制并校验 SHA-256 后才删除源文件；全部完成后自动切换录像库，失败或取消会自动回滚；已完成的迁移也可在「迁移记录」里手动回滚。目标目录不能与当前录像目录相同或互相嵌套。

## 实测数据

一个真实的导出目录（33 天录像）：

| 指标 | 数值 |
| --- | --- |
| 文件总数 | 10,562 个 mp4 |
| 有效片段 | 8,702 个（99.4 GB） |
| 跳过 | 1,860 个 0 字节残片（17.6%） |
| 可回放天数 | 26 天 |
| 全量扫描耗时 | 26 秒（千兆内网 SMB） |

那 1,860 个 0 字节文件是拷贝中断或写入失败留下的空壳。播放器直接忽略它们，不会在时间轴上画出虚假的录像段。最后几天的录像如果全是 0 字节，那几天在选择列表里不会出现——这通常说明拷贝没做完，或者存储卡在那之后就写不动了。

## 缓存策略

**扫描不建缓存。** 扫描只读目录元数据（文件名、大小），一个视频字节都不读，也不生成任何转码产物。一万个文件的那次扫描是 26 秒，全程只是在读目录项。

真正的缓存发生在播放时，粒度是「一个片段」：

1. 你在时间轴上落到某一段，服务端才开始转这一段（约 60 秒 → 720p）
2. 用 `ffmpeg` 边转边推，浏览器 1 秒左右就能起播，不用等转完
3. 转完同时在后台落一份完整文件
4. 下次再播这一段就走 Range 读缓存，能精确拖动

所以缓存体积取决于你看过多少，不是取决于库有多大。

转码结果写在用户本地缓存目录，不碰录像目录：

```
Windows  %LOCALAPPDATA%\XiaomiCamViewer\cache
Linux    ~/.cache/xiaomi-camera-viewer
macOS    ~/Library/Caches/XiaomiCamViewer
容器     /cache（对应宿主机上你挂的那个目录）
```

录像通常放在 NAS 或写满的存储卡上，那里既慢又可能一点空间都没有——把缓存放过去会直接失败。缓存默认上限 20 GB，超出后按最久未用淘汰。

转码后的 720p 每分钟约 7 MB，20 GB 大约能缓存 50 小时录像。看过的片段会一直在，所以常用时段的第二次打开是秒开的。

## 参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--root` | 不填 | 录像根目录。不填则启动后在网页里选，下次自动记住 |
| `--port` | `8765` | 监听端口 |
| `--host` | `0.0.0.0` | 监听地址。默认允许局域网访问；只想本机用就填 `127.0.0.1` |
| `--cache` | 见上 | 缓存目录 |
| `--cache-max-gb` | `20` | 缓存上限，`0` 关闭缓存 |
| `--height` | `720` | 转码输出高度，等比缩放 |
| `--fps` | `15` | 转码输出帧率。源是可变帧率，统一到固定帧率才能保证时间戳准确 |
| `--crf` | `26` | 转码质量，越小越清晰、体积越大 |
| `--encoder` | `auto` | 转码方式：`auto` / `cpu` / `vaapi` / `qsv` / `nvenc`，也可用环境变量 `CAM_ENCODER` |
| `--hwdecode` / `--no-hwdecode` | 开启 | 硬件编码模式下是否同时启用硬件解码；也可用环境变量 `CAM_HWDECODE=0` 关闭 |
| `--no-browser` | — | 不自动开浏览器 |

## 接口

服务端只有标准库，接口就这几个：

| 路径 | 说明 |
| --- | --- |
| `GET /api/config` | 版本、目录、统计、缓存占用、局域网访问地址、当前转码方式与可用编码器 |
| `POST /api/encoder` | 切换转码方式，请求体 `{"mode":"auto|cpu|vaapi|qsv|nvenc"}`，返回最新编码器状态 |
| `GET /api/scan` | 扫描进度（后台扫描时轮询这个） |
| `GET /api/fs/drives` | 磁盘列表 |
| `GET /api/fs/list?path=` | 列出子目录，标注哪些里面真的有 mp4 |
| `GET /api/fs/open?path=` | 切换录像目录，扫描转入后台 |
| `GET /api/days` | 有录像的日期列表 |
| `GET /api/day?date=YYYY-MM-DD` | 当天全部片段 |
| `GET /api/status?id=` | 单个片段是否已缓存、真实时长 |
| `GET /api/stream?id=&ss=` | 流式转码，边转边播 |
| `GET /api/media?id=` | 已缓存文件，支持 Range |
| `GET /api/thumb?id=&t=` | 抽帧缩略图 |
| `GET /api/export?date=&from=&to=` | 拼接导出 |
| `GET /api/reindex` | 重新扫描 |
| `POST /api/upload?batch=&name=` | 上传一个视频，请求体是原始文件字节 |
| `POST /api/upload/finish?batch=` | 上传结束，探测时长并写时间表 |
| `GET /api/maintenance` | 录像维护状态：配置、运行进度、回收站、迁移记录与最近操作 |
| `POST /api/maintenance/config` | 保存压缩 / 清理 / 迁移配置，可只传部分字段 |
| `POST /api/maintenance/preview` | 生成待执行清单（`{"task":"compress\|cleanup\|migrate"}`） |
| `POST /api/maintenance/run` | 按清单执行（`{"task","plan_id","confirm":true}`） |
| `POST /api/maintenance/cancel` | 取消当前维护任务（进行中的压缩 / 迁移会清理临时文件或自动回滚） |
| `POST /api/maintenance/restore` | 按批次从回收目录恢复（`{"batch":"..."}`） |
| `POST /api/maintenance/rollback` | 回滚已完成的目录迁移（`{"id":"迁移编号"}`） |

`id` 是片段相对根目录的路径，需要 URL 编码。

## 安全

默认监听 `0.0.0.0`，同一局域网内的设备都能打开页面，**没有任何认证**。这是为了让手机直接能用，代价也要说清楚：

- 同网段的人可以看到全部录像，并且能浏览这台电脑上所有可读目录里的 mp4（设置了 `CAM_ALLOWED_ROOTS` 时只能浏览授权目录）
- 也能往缓存目录上传文件

只在自家 Wi-Fi 下用问题不大，但不要放进公共网络。只想本机用：

```
python server.py --host 127.0.0.1
```

更重要的是：**不要把这个端口直接映射到公网**。没有登录、没有限流、没有 HTTPS，摄像头画面会裸奔。要给外网用，至少套一层带认证的反向代理，或者走 Tailscale 这类点对点方案。

## 已知限制

- **不能替代专业 NVR**。没有移动侦测标记、没有事件检索、没有人脸或物体识别，这些信息米家只存在自己的云和 App 里，文件里没有。
- **不支持音频以外的多轨**。米家录像只有一路视频一路音频，如果有设备导出多路流，只会取第一路。
- **导出很慢**。要重新编码，速度取决于源文件读盘速度。慢速网络盘上 1 小时录像可能要十几分钟。
- **一次只看一个目录**。同时有多个录像根目录时，需要在网页里切换，不能并列展示。
- **HEVC 源仍然要全量转码**。如果浏览器和系统支持 HEVC 硬解（部分 Windows 11 + Edge 环境），理论上可以跳过转码，但 `canPlayType` 的可靠性太差，没做这条路。
- **上传的文件不参与缓存淘汰**。转码缓存按 20 GB 上限 LRU 淘汰，但 `uploads/` 下的原始文件一直留着，长期用要自己清。
- **容器版只能看到挂载进容器的目录**。页面里的文件夹选择器浏览的是容器内文件系统，想切到另一个录像目录，要么在 compose 里多挂一个，要么重新起容器。原生运行时没有这个限制。

## 目录

```
server.py                服务端：索引、转码、缓存、HTTP
web/index.html           页面结构
web/app.js               时间轴渲染与缩放、连播状态机、交互
web/style.css            界面样式（Apple HIG，浅色 / 深色跟随系统）
Dockerfile               容器镜像（自带 ffmpeg）
docker-compose.yml       NAS 部署模板
docker-entrypoint.sh     环境变量 → 启动参数
scripts/build-fpk.mjs    零依赖 .fpk 打包器（原生代码载荷、自动校验 LF / checksum）
fnos/                    飞牛 fnOS 应用工程（.fpk 源文件与生命周期脚本）
tests/                   服务端单元测试（python -m unittest discover -s tests）
.github/workflows/       镜像构建与发布
docs/                    README 配图、对话记录（docs/对话记录.md）与重启资料
run.bat / run.sh         本地启动脚本
```

## 文档

- [对话记录与重启资料](docs/对话记录.md)：v1.5.0 ~ v1.8.1 的优化过程、上架踩坑、引用文件与后续上手步骤。

## 许可

MIT
