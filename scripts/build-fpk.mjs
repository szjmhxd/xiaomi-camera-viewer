#!/usr/bin/env node
/**
 * 零依赖 .fpk 打包器（适配飞牛 fnOS，Windows / macOS / Linux 都能直接跑，不需要 fnpack）。
 *
 * fpk 本质是一个 tar.gz：
 *   manifest      key=value 清单（含 app.tgz 的 md5、版本号、平台）
 *   app.tgz       应用载荷（解压到 TRIM_APPDEST）：server.py、web/、ui/、config/
 *   cmd/          生命周期脚本（main / recreate / sync_env / 各回调）
 *   config/       privilege / resource
 *   wizard/       安装向导
 *   ICON.PNG / ICON_256.PNG
 *
 * 1.6.0 起为原生代码运行：fpk 直接携带 Python 服务端与网页前端，宿主机 python3 启动，
 * 不再写入 Docker 镜像 tag、不再依赖镜像拉取。
 *
 * 与旧版 fnos/build.sh（依赖 fnpack + python3）相比：
 *   - 不依赖 fnpack，不需要签名证书，任何平台都能打包
 *   - 自动校验 cmd/、wizard/ 脚本必须是 LF 换行（避免 fnOS 上报 /bin/bash^M）
 *   - manifest 的 version / platform / checksum 自动同步
 *   - 同一版本支持 all / x86 / arm / both 平台参数，并输出 SHA256SUMS.txt
 *
 * 用法：
 *   node scripts/build-fpk.mjs                 # 默认 platform=all，产物 xiaomi-cam-viewer_<ver>.fpk
 *   node scripts/build-fpk.mjs --platform x86  # x86 专用包
 *   node scripts/build-fpk.mjs --platform arm
 *   node scripts/build-fpk.mjs --platform both # 同时产出 x86 / arm
 *   node scripts/build-fpk.mjs --version 1.6.0
 */
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const FPK_DIR = path.join(ROOT, 'fnos');
const DIST = path.join(ROOT, 'dist');
const args = process.argv.slice(2);
function arg(name, fallback) {
  const i = args.indexOf(`--${name}`);
  return i >= 0 && args[i + 1] ? args[i + 1] : fallback;
}

const manifestPath = path.join(FPK_DIR, 'manifest');
if (!fs.existsSync(manifestPath)) {
  console.error(`[build-fpk] 找不到 ${path.relative(ROOT, manifestPath)}`);
  process.exit(1);
}
const baseManifest = fs.readFileSync(manifestPath, 'utf8');
function manifestValue(name) {
  const m = baseManifest.match(new RegExp(`^${name}\\s*=\\s*(.+)$`, 'm'));
  return m ? m[1].trim() : '';
}
const APPNAME = manifestValue('appname') || 'xiaomi-cam-viewer';
const versionArg = arg('version', '') || manifestValue('version');
if (!/^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$/.test(versionArg)) {
  console.error(`[build-fpk] 版本号不合法：${versionArg}`);
  process.exit(1);
}
const platformArg = arg('platform', 'all');

/* ---------- 极简 tar 写入（ustar），Windows 也可构建 ---------- */
function octal(value, width) {
  return Math.max(0, Math.floor(value)).toString(8).padStart(width - 1, '0') + '\0';
}
function tarHeader(name, size, mode, type, mtime) {
  const buf = Buffer.alloc(512, 0);
  let nm = name;
  let prefix = '';
  if (Buffer.byteLength(nm) > 100) {
    let idx = nm.lastIndexOf('/');
    while (idx > 0) {
      const p = nm.slice(0, idx);
      const n = nm.slice(idx + 1);
      if (Buffer.byteLength(n) <= 100 && Buffer.byteLength(p) <= 155) {
        prefix = p;
        nm = n;
        break;
      }
      idx = nm.lastIndexOf('/', idx - 1);
    }
  }
  buf.write(nm, 0, 100, 'utf8');
  buf.write(octal(mode & 0o7777, 7), 100, 8, 'ascii');
  buf.write(octal(0, 7), 108, 8, 'ascii');
  buf.write(octal(0, 7), 116, 8, 'ascii');
  buf.write(octal(size, 11), 124, 12, 'ascii');
  buf.write(octal(mtime, 11), 136, 12, 'ascii');
  buf.fill(' ', 148, 156);
  buf.write(type, 156, 1, 'ascii');
  buf.write('ustar\0', 257, 6, 'ascii');
  buf.write('00', 263, 2, 'ascii');
  buf.write('root', 265, 32, 'ascii');
  buf.write('root', 297, 32, 'ascii');
  buf.write(octal(0, 7), 329, 8, 'ascii');
  buf.write(octal(0, 7), 337, 8, 'ascii');
  buf.write(prefix, 345, 155, 'utf8');
  let sum = 0;
  for (const b of buf) sum += b;
  buf.write(sum.toString(8).padStart(6, '0') + '\0 ', 148, 8, 'ascii');
  return buf;
}
function walkTar(dir, base = '') {
  const entries = [];
  const items = fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name));
  for (const item of items) {
    const rel = base ? `${base}/${item.name}` : item.name;
    const full = path.join(dir, item.name);
    if (item.isDirectory()) {
      entries.push({ name: `${rel}/`, type: '5', mode: 0o755, size: 0, full });
      entries.push(...walkTar(full, rel));
    } else if (item.isFile()) {
      const isScript = rel.startsWith('cmd/') || /\.sh$/.test(item.name);
      entries.push({ name: rel, type: '0', mode: isScript ? 0o755 : 0o644, size: fs.statSync(full).size, full });
    }
  }
  return entries;
}
function tarBuffer(dir) {
  const chunks = [];
  const mtime = Math.floor(Date.now() / 1000);
  for (const entry of walkTar(dir)) {
    chunks.push(tarHeader(entry.name, entry.size, entry.mode, entry.type, mtime));
    if (entry.type === '0') {
      const data = fs.readFileSync(entry.full);
      chunks.push(data);
      const pad = (512 - (data.length % 512)) % 512;
      if (pad) chunks.push(Buffer.alloc(pad, 0));
    }
  }
  chunks.push(Buffer.alloc(1024, 0));
  return Buffer.concat(chunks);
}
function tarGz(dir) {
  return zlib.gzipSync(tarBuffer(dir), { level: 9 });
}

/* ---------- 构建 ---------- */
function copyDir(src, dest) {
  fs.cpSync(src, dest, {
    recursive: true,
    filter: (p) =>
      !p.includes(`${path.sep}__pycache__`) &&
      !p.endsWith('.pyc') &&
      !p.endsWith('.log') &&
      !p.endsWith('.DS_Store'),
  });
}
function assertFile(file) {
  if (!fs.existsSync(file)) {
    console.error(`[build-fpk] 缺少必需文件：${path.relative(ROOT, file)}`);
    process.exit(1);
  }
}
/** 生命周期脚本在 Windows 上容易被编辑成 CRLF，进包后在 fnOS 上会报 /bin/bash^M；打包前强制检查 */
function assertLfScripts() {
  const bad = [];
  for (const dir of ['cmd', 'wizard']) {
    const full = path.join(FPK_DIR, dir);
    if (!fs.existsSync(full)) continue;
    const stack = [full];
    while (stack.length) {
      const cur = stack.pop();
      for (const item of fs.readdirSync(cur, { withFileTypes: true })) {
        const file = path.join(cur, item.name);
        if (item.isDirectory()) stack.push(file);
        else if (item.isFile() && fs.readFileSync(file).includes(Buffer.from('\r\n'))) {
          bad.push(path.relative(ROOT, file));
        }
      }
    }
  }
  if (bad.length) {
    console.error('[build-fpk] 以下 fpk 脚本包含 CRLF 换行，请改为 LF 后再打包：');
    for (const file of bad) console.error(`  - ${file}`);
    process.exit(1);
  }
}
function checkPayloadConfig() {
  const resource = path.join(FPK_DIR, 'config', 'resource');
  assertFile(resource);
  try {
    const parsed = JSON.parse(fs.readFileSync(resource, 'utf8'));
    if (parsed['docker-project']) {
      console.error('[build-fpk] fnos/config/resource 仍声明了 docker-project；1.6+ 为原生 Python 运行，请移除该段。');
      process.exit(1);
    }
  } catch (e) {
    console.error(`[build-fpk] fnos/config/resource 不是合法 JSON：${e.message}`);
    process.exit(1);
  }
}
function buildAppTgz(appDir, version) {
  fs.mkdirSync(appDir, { recursive: true });
  // 桌面入口配置与图标（解压后 target/ui/config）
  copyDir(path.join(FPK_DIR, 'app', 'ui'), path.join(appDir, 'ui'));
  // 应用配置（与旧 fnpack 产物保持一致，一并放进 app.tgz）
  copyDir(path.join(FPK_DIR, 'config'), path.join(appDir, 'config'));
  // 原生代码：服务端 + 网页前端，宿主机 python3 直接运行（不再需要 Docker 镜像）
  fs.copyFileSync(path.join(ROOT, 'server.py'), path.join(appDir, 'server.py'));
  copyDir(path.join(ROOT, 'web'), path.join(appDir, 'web'));
  return tarGz(appDir);
}

function fpkFileName(version, platform) {
  // 与历史发布产物保持一致：all 平台不带后缀
  return platform === 'all'
    ? `${APPNAME}_${version}.fpk`
    : `${APPNAME}_${version}_${platform}.fpk`;
}

function buildOne(platform, version) {
  const stage = path.join(DIST, 'stage', platform);
  fs.rmSync(stage, { recursive: true, force: true });
  fs.mkdirSync(stage, { recursive: true });
  const appDir = path.join(stage, 'app');

  for (const req of [
    ['app', 'ui', 'config'],
    ['config', 'privilege'],
    ['config', 'resource'],
    ['cmd', 'common.sh'],
    ['cmd', 'main'],
    ['cmd', 'recreate'],
    ['cmd', 'sync_env'],
    ['wizard', 'install'],
    ['ICON.PNG'],
    ['ICON_256.PNG'],
  ]) {
    assertFile(path.join(FPK_DIR, ...req));
  }
  for (const req of [['server.py'], ['web', 'index.html'], ['web', 'app.js'], ['web', 'style.css']]) {
    assertFile(path.join(ROOT, ...req));
  }

  const appTgz = buildAppTgz(appDir, version);
  const checksum = crypto.createHash('md5').update(appTgz).digest('hex');

  const pkgDir = path.join(stage, 'package');
  fs.mkdirSync(pkgDir, { recursive: true });
  fs.writeFileSync(path.join(pkgDir, 'app.tgz'), appTgz);
  for (const dir of ['cmd', 'config', 'wizard']) {
    assertFile(path.join(FPK_DIR, dir));
    copyDir(path.join(FPK_DIR, dir), path.join(pkgDir, dir));
  }
  for (const icon of ['ICON.PNG', 'ICON_256.PNG']) {
    fs.copyFileSync(path.join(FPK_DIR, icon), path.join(pkgDir, icon));
  }
  if (fs.existsSync(path.join(ROOT, 'LICENSE'))) {
    fs.copyFileSync(path.join(ROOT, 'LICENSE'), path.join(pkgDir, 'LICENSE'));
  }

  let manifest = baseManifest;
  if (!manifest.endsWith('\n')) manifest += '\n';
  manifest = manifest.replace(/^version\s*=.*$/m, `version=${version}`);
  manifest = manifest.replace(/^platform\s*=.*$/m, `platform=${platform}`);
  if (/^checksum\s*=.*$/m.test(manifest)) {
    manifest = manifest.replace(/^checksum\s*=.*$/m, `checksum=${checksum}`);
  } else {
    manifest += `checksum=${checksum}\n`;
  }
  manifest = manifest.replace(/\n{2,}$/, '\n');
  fs.writeFileSync(path.join(pkgDir, 'manifest'), manifest, 'utf8');

  const fpkName = fpkFileName(version, platform);
  const outFile = path.join(DIST, fpkName);
  const outerGz = tarGz(pkgDir);
  const sha256 = crypto.createHash('sha256').update(outerGz).digest('hex');
  fs.writeFileSync(outFile, outerGz);
  const size = fs.statSync(outFile).size;
  console.log(`[build-fpk] ${fpkName}  ${(size / 1024).toFixed(1)} KB`);
  console.log(`[build-fpk]   app.tgz md5 = ${checksum}`);
  console.log(`[build-fpk]   fpk sha256 = ${sha256}`);
  console.log(`[build-fpk]   平台=${platform}  版本=${version}  运行方式=原生 Python（python3 直接运行，无需 Docker）`);
  return { outFile, name: fpkName, sha256 };
}

/** 生成可供官方 fnpack（带开发者证书签名）直接打包的源目录。 */
function prepareFnpackSrc() {
  const out = path.join(DIST, 'fnpack-src');
  fs.rmSync(out, { recursive: true, force: true });
  fs.mkdirSync(out, { recursive: true });
  for (const dir of ['cmd', 'config', 'wizard']) {
    copyDir(path.join(FPK_DIR, dir), path.join(out, dir));
  }
  for (const file of ['ICON.PNG', 'ICON_256.PNG']) {
    fs.copyFileSync(path.join(FPK_DIR, file), path.join(out, file));
  }
  if (fs.existsSync(path.join(ROOT, 'LICENSE'))) {
    fs.copyFileSync(path.join(ROOT, 'LICENSE'), path.join(out, 'LICENSE'));
  }
  const manifest = baseManifest.replace(/^checksum\s*=.*\r?\n?/m, '').replace(/\r\n/g, '\n');
  fs.writeFileSync(path.join(out, 'manifest'), manifest.endsWith('\n') ? manifest : manifest + '\n', 'utf8');
  const appDir = path.join(out, 'app');
  fs.mkdirSync(appDir, { recursive: true });
  copyDir(path.join(FPK_DIR, 'app', 'ui'), path.join(appDir, 'ui'));
  fs.copyFileSync(path.join(ROOT, 'server.py'), path.join(appDir, 'server.py'));
  copyDir(path.join(ROOT, 'web'), path.join(appDir, 'web'));
  console.log('[build-fpk] 已生成官方 fnpack 签名源目录：' + path.relative(process.cwd(), out));
}

function main() {
  fs.mkdirSync(DIST, { recursive: true });
  assertLfScripts();
  checkPayloadConfig();

  let platforms;
  if (platformArg === 'both') platforms = ['x86', 'arm'];
  else platforms = [platformArg];
  if (!platforms.every((p) => ['x86', 'arm', 'all'].includes(p))) {
    console.error('[build-fpk] platform 只能是 all / x86 / arm / both');
    process.exit(1);
  }

  const outputs = platforms.map((p) => buildOne(p, versionArg));
  if (platforms.includes('all')) prepareFnpackSrc();
  if (outputs.length) {
    fs.writeFileSync(
      path.join(DIST, 'SHA256SUMS.txt'),
      outputs.map((o) => o.sha256 + '  ' + o.name).join('\n') + '\n',
      'ascii',
    );
  }
  console.log('');
  for (const out of outputs) console.log('安装包：' + path.relative(process.cwd(), out.outFile));
  console.log('安装：fnOS 应用中心 → 手动安装 → 选择 .fpk 文件');
}
main();