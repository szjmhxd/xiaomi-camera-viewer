/* 摄像头回放台 — 前端
 * 把"一天"当成一条连续时间轴，把碎片 mp4 串成可拖动、可连播的回放。
 */
(() => {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const DAY = 86400;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  const el = {
    video: $("#video"), player: $("#player"),
    cover: $("#playerCover"), bigPlay: $("#playerBigPlay"), hint: $("#playerHint"),
    msg: $("#playerMsg"), msgText: $("#msgText"), msgSpin: $("#msgSpin"),
    badge: $("#playerBadge"), osd: $("#osd"),
    days: $("#days"), daysEmpty: $("#daysEmpty"), sideStat: $("#sideStat"),
    camName: $("#camName"),
    dayLabel: $("#dayLabel"), dayMeta: $("#dayMeta"),
    daySearch: $("#daySearch"), daySearchClear: $("#daySearchClear"),
    dayChips: $("#dayChips"), filterCount: $("#filterCount"),
    folderName: $("#folderName"),
    tl: $("#timeline"), canvas: $("#tlCanvas"), overview: $("#tlOverview"),
    overviewCanvas: $("#tlOverviewCanvas"), tlWindow: $("#tlWindow"),
    cursor: $("#tlCursor"), hover: $("#tlHover"),
    tlClock: $("#tlClock"), tlGap: $("#tlGap"), tlScale: $("#tlScale"),
    tlZoomIn: $("#tlZoomIn"), tlZoomOut: $("#tlZoomOut"),
    tlZoomLabel: $("#tlZoomLabel"), tlFit: $("#tlFit"),
    jump: $("#jumpTime"),
    play: $("#btnPlay"), prev: $("#btnPrev"), next: $("#btnNext"),
    back10: $("#btnBack10"), fwd10: $("#btnFwd10"),
    rateSel: $("#rateSel"),
    mute: $("#btnMute"), shot: $("#btnShot"),
    full: $("#btnFull"), exportBtn: $("#btnExport"), standalone: $("#btnStandalone"),
    mtBtn: $("#btnMaintenance"), mtBtnSide: $("#btnMaintenanceSide"),
    camBtn: $("#btnCameras"), camBtnSide: $("#btnCamerasSide"),
    camModal: $("#camModal"), camClose: $("#camClose"), camMsg: $("#camMsg"), camBody: $("#camBody"),
    camRoots: $("#camRoots"), camAddRoot: $("#camAddRoot"), camRescan: $("#camRescan"),
    camFolders: $("#camFolders"), camNames: $("#camNames"), camPreview: $("#camPreview"),
    camSummary: $("#camSummary"), camHint: $("#camHint"), camSave: $("#camSave"), camCancel: $("#camCancel"),
    camSwitchModal: $("#camSwitchModal"), camSwitchClose: $("#camSwitchClose"),
    camSwitchList: $("#camSwitchList"), camSwitchSetup: $("#camSwitchSetup"), camSwitchDone: $("#camSwitchDone"),
    mtOpenCameras: $("#mtOpenCameras"),
    multiBtn: $("#btnMulti"), multiModal: $("#multiModal"), multiClose: $("#multiClose"),
    multiSub: $("#multiSub"), multiPlay: $("#multiPlay"), multiClock: $("#multiClock"),
    multiSeek: $("#multiSeek"), multiMode: $("#multiMode"), multiRate: $("#multiRate"),
    multiAdd: $("#multiAdd"), multiGrid: $("#multiGrid"), multiTip: $("#multiTip"),
    refresh: $("#btnRefresh"), folder2: $("#btnFolder2"), folder: $("#btnFolder"),
    side: $("#side"), sideOpen: $("#btnSideOpen"), sideClose: $("#btnSideClose"),
    // 文件夹选择器
    fsModal: $("#fsModal"), fsDrives: $("#fsDrives"), fsPath: $("#fsPath"),
    fsList: $("#fsList"), fsUp: $("#fsUp"), fsRecent: $("#fsRecent"),
    fsNote: $("#fsNote"),
    fsHint: $("#fsHint"), fsOk: $("#fsOk"), fsCancel: $("#fsCancel"), fsClose: $("#fsClose"),
    fsTitle: $("#fsTitle"),
    fsMkdirBtn: $("#fsMkdirBtn"), fsMkdir: $("#fsMkdir"), fsMkdirName: $("#fsMkdirName"),
    fsMkdirOk: $("#fsMkdirOk"), fsMkdirCancel: $("#fsMkdirCancel"),
    fsUploadBtn: $("#fsUploadBtn"), fsUploadInput: $("#fsUploadInput"),
    fsUploadState: $("#fsUploadState"), fsNet: $("#fsNet"),
    // 录像维护
    mtModal: $("#mtModal"), mtClose: $("#mtClose"), mtTabs: Array.from(document.querySelectorAll(".mt-tab")),
    mtPanelCompress: $("#mtPanelCompress"), mtPanelCleanup: $("#mtPanelCleanup"), mtPanelMigrate: $("#mtPanelMigrate"),
    mtMsg: $("#mtMsg"), mtRunning: $("#mtRunning"), mtRunTitle: $("#mtRunTitle"), mtRunPct: $("#mtRunPct"),
    mtRunBar: $("#mtRunBar"), mtRunProgress: $("#mtRunProgress"), mtRunText: $("#mtRunText"), mtCancel: $("#mtCancel"),
    mtServerTime: $("#mtServerTime"),
    mtCamBar: $("#mtCamBar"), mtCameraSelect: $("#mtCameraSelect"), mtCamNote: $("#mtCamNote"),
    mtCompressEnabled: $("#mtCompressEnabled"), mtCompressTime: $("#mtCompressTime"),
    mtCompressAge: $("#mtCompressAge"), mtCompressMinMb: $("#mtCompressMinMb"),
    mtCompressHeight: $("#mtCompressHeight"), mtCompressCrf: $("#mtCompressCrf"),
    mtCompressEncoder: $("#mtCompressEncoder"),
    mtCompressState: $("#mtCompressState"), mtCompressMeta: $("#mtCompressMeta"),
    mtCompressPreview: $("#mtCompressPreview"), mtCompressRun: $("#mtCompressRun"), mtCompressPlan: $("#mtCompressPlan"),
    mtCleanupEnabled: $("#mtCleanupEnabled"), mtCleanupTime: $("#mtCleanupTime"),
    mtCleanupMode: $("#mtCleanupMode"), mtCleanupMaxGb: $("#mtCleanupMaxGb"),
    mtCleanupKeep: $("#mtCleanupKeep"), mtCleanupTrashDays: $("#mtCleanupTrashDays"),
    mtCleanupTrashMaxGb: $("#mtCleanupTrashMaxGb"), mtCleanupTrashRules: $("#mtCleanupTrashRules"),
    mtCleanupTip: $("#mtCleanupTip"),
    mtCleanupState: $("#mtCleanupState"), mtCleanupPreview: $("#mtCleanupPreview"), mtCleanupRun: $("#mtCleanupRun"),
    mtCleanupPlan: $("#mtCleanupPlan"), mtTrashMeta: $("#mtTrashMeta"), mtTrashList: $("#mtTrashList"),
    mtMigrateEnabled: $("#mtMigrateEnabled"), mtMigrateTime: $("#mtMigrateTime"),
    mtMigrateMerge: $("#mtMigrateMerge"), mtMigrateDirTpl: $("#mtMigrateDirTpl"), mtMigrateNameTpl: $("#mtMigrateNameTpl"),
    mtMigrateState: $("#mtMigrateState"), mtMigrateDest: $("#mtMigrateDest"), mtMigrateLayout: $("#mtMigrateLayout"),
    mtMigratePick: $("#mtMigratePick"), mtMigratePreview: $("#mtMigratePreview"), mtMigrateRun: $("#mtMigrateRun"),
    mtMigratePlan: $("#mtMigratePlan"), mtMigrateList: $("#mtMigrateList"),
    mtHistory: $("#mtHistory"), mtCompressedMeta: $("#mtCompressedMeta"),
    mtConfirm: $("#mtConfirm"), mtConfirmTitle: $("#mtConfirmTitle"), mtConfirmBody: $("#mtConfirmBody"),
    mtConfirmOk: $("#mtConfirmOk"), mtConfirmCancel: $("#mtConfirmCancel"),
    // 转码方式
    encBtn: $("#btnEncoder"), encBtnText: $("#encoderBtnText"),
    encPop: $("#encoderPop"), encStatus: $("#encoderStatus"),
    encOptions: $("#encoderOptions"), encWarn: $("#encoderWarn"),
    // 手机端信息面板
    miDate: $("#miDate"), miFacts: $("#miFacts"),
  };

  const S = {
    cfg: null,
    days: [],
    date: null,
    segs: [],
    idx: -1,
    origin: 0,        // 当前 src 的第 0 秒对应片段内偏移
    mode: "stream",   // stream | file
    playing: false,
    wantPlay: false,  // 最近一次操作是否希望播放（媒体出错回退时沿用）
    req: { i: -1, off: 0 },  // 最近一次请求的片段与片段内偏移
    rate: 1,
    retries: 0,
    blocks: [],
    filter: { text: "", quick: "all" },
    folder: null,     // 当前摄像头/目录名，用于 localStorage 分桶
    camCur: null,     // 当前查看的摄像头；多摄像头时主时间轴只显示它
    camChosen: false, // 本次会话是否已提示过多摄像头选择
    pending: null,    // 已定位但还没起播：{ i, off }，点播放时才真正加载
    fs: { path: "", dirs: [], selected: -1, mode: "root", onPick: null, writable: false },
    mt: { state: null, camera: "", plans: {}, timer: null, open: false, busy: false, pollBusy: false,
          previewing: null, tab: "compress", lastFinished: null, confirmResolve: null,
          prevFocus: null, msgTimer: null, globalRunning: null, globalTimer: null },
    multi: { open: false, cams: [], groups: {}, tiles: [], time: 0, playing: false,
             rate: 1, sync: true, timer: null, lastTick: 0, nextTileId: 1,
             prevFocus: null, seekTimer: null },
    cam: { open: false, data: null, loading: false, saving: false, dirty: false,
           timer: null, prevFocus: null },
    fs: { path: "", dirs: [], selected: -1, mode: "root", onPick: null, writable: false, mkdirBusy: false },
    busy: false,
    // 时间轴：view 是当前可见时间窗（秒），支持 1 分钟 ~ 24 小时缩放
    view: { s: 0, e: DAY },
    tlPos: 0,         // 游标所在绝对秒（空档处也可停留）
    gapPos: null,     // 游标停在无录像空档时的绝对秒；位于片段内时为 null
  };

  /* ----------------------------- 小工具 ----------------------------- */
  const pad = (n) => String(n).padStart(2, "0");
  const hms = (sec) => {
    sec = Math.max(0, Math.round(sec));
    return `${pad(Math.floor(sec / 3600))}:${pad(Math.floor(sec / 60) % 60)}:${pad(sec % 60)}`;
  };
  const hm = (sec) => {
    sec = Math.max(0, Math.round(sec));
    return `${pad(Math.floor(sec / 3600))}:${pad(Math.floor(sec / 60) % 60)}`;
  };
  const humanSize = (n) => {
    const u = ["B", "KB", "MB", "GB", "TB"];
    let i = 0;
    while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
    return `${n.toFixed(i >= 2 ? 1 : 0)} ${u[i]}`;
  };
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const shortTime = (sec) => {
    if (!sec) return "";
    const d = new Date(sec * 1000);
    const now = new Date();
    const y = d.getFullYear() === now.getFullYear() ? "" : `${d.getFullYear()}-`;
    return `${y}${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  };

  // 兼容根路径、飞牛统一网关子路径（/app/cam-viewer/）与小管家代理（/camera/）
  const url = (path) => new URL(String(path || "").replace(/^\.\//, "").replace(/^\/+/, ""), document.baseURI).toString();
  const api = async (path, opts) => {
    const r = await fetch(url(path), opts);
    if (!r.ok) {
      let msg = `${r.status} ${r.statusText}`;
      try { const j = await r.json(); if (j.error) msg = j.error; } catch (_) {}
      throw new Error(msg);
    }
    return r.json();
  };

  let toastTimer = null;
  function toast(text, ms = 2200) {
    el.msgText.textContent = text;
    el.msgSpin.classList.add("off");
    el.msg.classList.remove("hide");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.msg.classList.add("hide"), ms);
  }
  function loading(text) {
    el.msgText.textContent = text || "加载中…";
    el.msgSpin.classList.remove("off");
    el.msg.classList.remove("hide");
  }
  function idleHint(text) {
    el.msgSpin.classList.add("off");
    el.msgText.textContent = text || "点击 ▶ 开始回放";
    el.msg.classList.remove("hide");
  }
  function ready() { el.msg.classList.add("hide"); }

  /* ----------------------------- 初始化 ----------------------------- */
  function cameraList() {
    const st = (S.cfg && S.cfg.stats) || {};
    const list = (st.camera_stats || []).filter((c) => c && c.name && c.files > 0);
    if (list.length) return list;
    return (st.cameras || []).map((name) => ({ name, files: 0, bytes: 0, days: 0 }));
  }
  function cameraMulti() { return cameraList().length > 1; }
  function cameraStat(name) {
    return cameraList().find((c) => c.name === name) || null;
  }
  function ensureCurrentCamera(prefer = null) {
    const list = cameraList();
    const saved = localStorage.getItem("cam.camera") || "";
    let pick = prefer || S.camCur;
    if (!pick || !list.some((c) => c.name === pick)) pick = null;
    if (!pick && saved && list.some((c) => c.name === saved)) pick = saved;
    if (!pick && list.length) pick = list[0].name;
    // 只有一个有录像的摄像头时，自动作为单摄像头用户处理，不显示切换列表
    S.camCur = pick || null;
    S.folder = S.camCur || (S.cfg && S.cfg.name) || "";
    return S.camCur;
  }
  function camQ(cam) {
    const c = cam === undefined ? S.camCur : cam;
    return c ? `camera=${encodeURIComponent(c)}` : "";
  }

  async function boot() {
    try {
      S.cfg = await api("/api/config");
      ensureCurrentCamera();
      renderStats();
      pollMtGlobal();
      if (!S.mt.globalTimer) S.mt.globalTimer = setInterval(pollMtGlobal, 4000);
      if (!S.cfg.encoder.ffmpeg) {
        toast("未检测到 ffmpeg，无法转码播放", 6000);
        return;
      }
      if (S.cfg.scanning) return pollScan();
      if (!S.cfg.root) {
        idleHint("先选择一个存放录像的文件夹");
        return openFolderPicker();
      }
      if (S.cfg.stats && S.cfg.stats.files === 0) {
        idleHint("这个文件夹里没有找到录像");
        return openFolderPicker("这个目录里没有可播放的片段，换一个试试");
      }
      await loadDays();
      maybePromptCameraChoice();
    } catch (e) {
      el.msgSpin.classList.add("off");
      el.msgText.textContent = `初始化失败：${e.message}`;
    }
  }

  function renderStats() {
    const st = (S.cfg && S.cfg.stats) || {};
    const list = cameraList();
    const cams = list.map((c) => c.name);
    ensureCurrentCamera();
    const cur = cameraStat(S.camCur);
    const total = list.length <= 1;
    el.camName.textContent = S.camCur || (S.cfg && S.cfg.name) || "未选择摄像头";
    el.camName.title = cams.length ? `摄像头：${cams.join("、")}` : "";
    const cacheMb = S.cfg && S.cfg.cache ? (S.cfg.cache.bytes / 1024 / 1024).toFixed(0) : 0;
    const files = cur ? cur.files : (st.files || 0);
    const bytes = cur ? cur.bytes : (st.bytes || 0);
    const days = cur ? cur.days : (st.days || 0);
    el.sideStat.innerHTML = `
      <div><i>片段</i><br><b>${files.toLocaleString()}</b></div>
      <div><i>容量</i><br><b>${humanSize(bytes)}</b></div>
      <div><i>天数</i><br><b>${days}</b></div>
      <div><i>已缓存</i><br><b>${cacheMb} MB</b></div>`;

    const name = S.camCur || (S.cfg && S.cfg.name) || "";
    el.folderName.textContent = name || (cams.length > 1 ? "切换摄像头" : "设置绑定目录");
    el.folderName.title = cams.length > 1 ? "切换摄像头或设置绑定目录" : "设置绑定目录";
    el.folder.classList.toggle("empty", !name);
    if (el.folder2) el.folder2.textContent = cams.length > 1 ? "切换摄像头" : "设置绑定目录";
    S.folder = name;
    if (el.multiBtn) el.multiBtn.hidden = cams.length <= 1;
    renderEncoder();
  }

  function maybePromptCameraChoice() {
    if (S.camChosen) return;
    const saved = localStorage.getItem("cam.camera") || "";
    const list = cameraList();
    if (list.length > 1 && !list.some((c) => c.name === saved)) {
      S.camChosen = true;
      openCamSwitch();
    }
  }

  /* --------------------------- 扫描与轮询 --------------------------- */
  async function pollScan() {
    let last = -1;
    while (true) {
      let st;
      try {
        st = await api("/api/scan");
      } catch (e) {
        await sleep(800);
        continue;
      }
      if (st.scanning) {
        const n = (st.stats && st.stats.progress) || 0;
        if (n !== last) {
          last = n;
          loading(`正在扫描目录… 已读取 ${n.toLocaleString()} 项`);
        } else {
          loading("正在扫描目录…");
        }
        await sleep(500);
        continue;
      }
      // 扫描结束
      S.cfg = await api("/api/config");
      renderStats();
      if (st.error) {
        toast(`扫描出错：${st.error}`, 6000);
        return;
      }
      if (!st.root) {
        return openFolderPicker();
      }
      if (!st.stats || st.stats.files === 0) {
        idleHint("这个文件夹里没有找到录像");
        return openFolderPicker("这个目录里没有可播放的片段，换一个试试");
      }
      ensureCurrentCamera();
      renderStats();
      await loadDays();
      maybePromptCameraChoice();
      return;
    }
  }

  async function loadDays() {
    const camAt = S.camCur;
    const q = camQ();
    const days = await api("/api/days" + (q ? `?${q}` : ""));
    if (camAt !== S.camCur) return;  // 期间切换了摄像头，丢弃旧结果
    S.days = days;
    if (!S.days.length) {
      el.days.innerHTML = "";
      el.daysEmpty.hidden = false;
      el.filterCount.textContent = "共 0 天";
      el.msgSpin.classList.add("off");
      el.msgText.textContent = S.camCur ? `摄像头「${S.camCur}」没有找到可回放的录像` : "没有找到可回放的日期";
      el.dayLabel.textContent = "—";
      el.dayMeta.textContent = "";
      el.miDate.textContent = "—";
      el.miFacts.innerHTML = "";
      S.date = null;
      S.segs = [];
      drawTimeline();
      return;
    }
    applyFilter();

    const hash = decodeURIComponent(location.hash.slice(1));
    const key = `cam.last.${S.folder || "default"}`;
    const last = localStorage.getItem(key);
    const pick = S.days.find((d) => d.date === hash)
      || S.days.find((d) => d.date === last)
      || S.days[0];
    // 扫描完只定位到最近一天的第一段并显示首帧，不自动播放、不触发转码
    await selectDay(pick.date, { autoplay: false });
  }

  /* --------------------------- 日期筛选 ---------------------------- */
  function withinDays(dateStr, n) {
    if (!S.days.length) return true;
    const base = new Date(S.days[0].date + "T00:00:00");
    const d = new Date(dateStr + "T00:00:00");
    return (base - d) / 86400000 < n;
  }

  function filteredDays() {
    const q = S.filter.text.trim().toLowerCase();
    const quick = S.filter.quick;
    return S.days.filter((d) => {
      if (q) {
        const short = d.date.slice(5);
        const bare = d.date.replace(/-/g, "");
        if (!d.date.includes(q) && !short.includes(q) && !bare.includes(q.replace(/-/g, ""))) {
          return false;
        }
      }
      if (quick === "7" || quick === "30") return withinDays(d.date, Number(quick));
      if (quick === "long") return d.seconds >= 7200;
      return true;
    });
  }

  function applyFilter() {
    const list = filteredDays();
    renderDays(list);

    const hidden = S.days.length - list.length;
    el.filterCount.textContent = hidden > 0
      ? `显示 ${list.length} / ${S.days.length} 天`
      : `共 ${S.days.length} 天`;
    el.daysEmpty.hidden = list.length > 0;
    el.daySearchClear.hidden = !S.filter.text;
  }

  const WEEK = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
  const weekdayOf = (dateStr) => {
    const d = new Date(dateStr + "T00:00:00");
    return Number.isNaN(d.getTime()) ? "" : WEEK[d.getDay()];
  };

  function renderDays(list) {
    const maxSec = Math.max.apply(null, S.days.map((d) => d.seconds).concat([1]));
    el.days.innerHTML = "";
    let lastMonth = "";
    for (const d of list) {
      // 跨月时插一条月份分隔，长列表更适合按月份扫
      const month = d.date.slice(0, 7);
      if (month !== lastMonth) {
        lastMonth = month;
        const h = document.createElement("div");
        h.className = "day-month";
        h.textContent = month.replace("-", " 年 ") + " 月";
        el.days.appendChild(h);
      }
      const b = document.createElement("button");
      b.className = "day" + (d.date === S.date ? " on" : "");
      b.dataset.date = d.date;
      const pct = Math.max(3, (d.seconds / maxSec) * 100);
      b.innerHTML =
        `<span class="day-d">${d.date.slice(5)}<em>${weekdayOf(d.date)}</em></span>` +
        `<span class="day-bar"><i style="width:${pct.toFixed(1)}%"></i></span>` +
        `<span class="day-c">${(d.seconds / 3600).toFixed(1)}h</span>`;
      b.title = `${d.date} ${weekdayOf(d.date)} · ${d.count} 个片段 · ${humanSize(d.bytes)}`;
      b.onclick = () => selectDay(d.date);
      el.days.appendChild(b);
    }
  }

  function bindFilter() {
    let t = null;
    el.daySearch.addEventListener("input", () => {
      clearTimeout(t);
      t = setTimeout(() => {
        S.filter.text = el.daySearch.value;
        applyFilter();
      }, 120);
    });
    el.daySearchClear.onclick = () => {
      el.daySearch.value = "";
      S.filter.text = "";
      applyFilter();
      el.daySearch.focus();
    };
    el.dayChips.addEventListener("click", (e) => {
      const btn = e.target.closest(".chip");
      if (!btn) return;
      S.filter.quick = btn.dataset.f;
      el.dayChips.querySelectorAll(".chip").forEach((c) =>
        c.classList.toggle("on", c === btn));
      applyFilter();
    });
  }

  /* ------------------------------ 选日期 ---------------------------- */
  /* 选日期只定位到当天第一段（或上次位置）并显示封面：
   * 不加载视频、不触发转码，必须再点时间点或播放键才起播。 */
  async function selectDay(date, opts) {
    const autoplay = !!(opts && opts.autoplay === true);
    if (S.date === date && S.segs.length) return;
    S.date = date;
    location.hash = date;
    localStorage.setItem(`cam.last.${S.folder || "default"}`, date);
    document.querySelectorAll(".day").forEach((b) =>
      b.classList.toggle("on", b.dataset.date === date));

    loading("读取当天索引…");
    let data;
    const camAt = S.camCur;
    try {
      const q = camQ();
      data = await api(`/api/day?date=${date}${q ? `&${q}` : ""}`);
    } catch (e) {
      return toast(`读取失败：${e.message}`, 4000);
    }
    if (camAt !== S.camCur || S.date !== date) return;
    S.segs = data.segments;
    S.idx = -1;
    S.origin = 0;
    S.retries = 0;
    S.gapPos = null;
    S.tlPos = 0;
    S.view = { s: 0, e: DAY };

    const total = data.segments.reduce((a, s) => a + s.sz, 0);
    const hours = (data.seconds / 3600).toFixed(1);
    el.dayLabel.textContent = date;
    el.dayMeta.textContent =
      `${data.count} 个片段 · 共 ${hours} 小时录像 · ${humanSize(total)}`;
    el.miDate.textContent = `${date} ${weekdayOf(date)}`;
    el.miFacts.innerHTML =
      `<li>${data.count} 段</li><li>${hours} 小时</li><li>${humanSize(total)}</li>`;

    drawTimeline();
    updateZoomUi();
    if (!S.segs.length) {
      el.msgSpin.classList.add("off");
      el.msgText.textContent = "这一天没有可播放的片段";
      el.tlClock.textContent = "--:--:--";
      el.tlGap.textContent = "";
      el.cursor.hidden = true;
      return;
    }
    const posKey = `cam.pos.${S.folder || "default"}.${date}`;
    const lastPos = Number(localStorage.getItem(posKey) || 0);
    const start = lastPos > 0 && lastPos < DAY ? lastPos : S.segs[0].s;
    await seekTo(start, autoplay);
  }

  /* --------------------------- 时间段查找 --------------------------- */
  function indexAt(T) {
    let lo = 0, hi = S.segs.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const s = S.segs[mid];
      if (T < s.s) hi = mid - 1;
      else if (T >= s.s + s.t) lo = mid + 1;
      else return mid;
    }
    return -1;
  }

  function nextAfter(T) {
    let lo = 0, hi = S.segs.length - 1, res = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (S.segs[mid].s + S.segs[mid].t > T) { res = mid; hi = mid - 1; }
      else lo = mid + 1;
    }
    return res;
  }

  function gapStatus(T) {
    const j = nextAfter(T);
    if (j >= 0) {
      const gap = S.segs[j].s - T;
      const mins = gap >= 60 ? `（${Math.round(gap / 60)} 分钟后）` : "";
      return `此处无录像 · 下一段 ${hms(S.segs[j].s)}${mins}`;
    }
    let prev = null;
    for (let i = S.segs.length - 1; i >= 0; i--) {
      if (S.segs[i].s <= T) { prev = S.segs[i]; break; }
    }
    if (!prev) prev = S.segs[S.segs.length - 1];
    return prev ? `此处无录像 · 上一段结束于 ${hms(prev.s + prev.t)}` : "此处无录像";
  }

  /* 拖动 / 定位预览：只移动游标和时间文字，不触发加载与转码 */
  function previewAt(T) {
    if (!S.segs.length) return;
    T = Math.max(0, Math.min(DAY - 1, T));
    S.tlPos = T;
    el.cursor.hidden = false;
    el.tlClock.textContent = hms(T);
    el.osd.textContent = S.date ? `${S.date} ${hms(T)}` : hms(T);
    paintCursor(T);
    const i = indexAt(T);
    if (i >= 0) {
      const seg = S.segs[i];
      el.tlGap.textContent =
        `片段内 ${hms(Math.max(0, T - seg.s))} / ${hms(seg.t)}${seg.cached ? " · 已缓存" : ""}`;
    } else {
      el.tlGap.textContent = gapStatus(T);
    }
  }

  /* 落在没有录像的空档：游标停在这里并给出最近片段提示，不强行跳到别处。
   * 后续点播放 / 下一段 / 前进 10 秒时再按最近片段继续。 */
  function positionEmpty(T) {
    T = Math.max(0, Math.min(DAY - 1, T));
    S.gapPos = T;
    S.tlPos = T;
    S.wantPlay = false;
    previewAt(T);
    if (S.playing) {
      try { el.video.pause(); } catch (_) {}
      S.playing = false;
      updatePlayBtn();
    }
    el.badge.classList.remove("show");
    idleHint(gapStatus(T));
  }

  async function seekTo(T, autoplay) {
    if (!S.segs.length) return;
    T = Math.max(0, Math.min(DAY - 1, T));
    const i = indexAt(T);
    if (i >= 0) {
      S.gapPos = null;
      S.tlPos = T;
      return startSeg(i, T - S.segs[i].s, autoplay !== false);
    }
    positionEmpty(T);
  }

  /* 从空档继续播放：优先后续最近一段，否则回到最后一段 */
  function resumeFromGap() {
    if (S.gapPos == null || !S.segs.length) return false;
    const T = S.gapPos;
    const j = nextAfter(T);
    if (j >= 0) { startSeg(j, 0, true); return true; }
    const last = S.segs.length - 1;
    startSeg(last, 0, true);
    return true;
  }

  /* 冻结当前帧，避免切段时黑屏 */
  function freezeFrame() {
    const v = el.video;
    if (!v.videoWidth || v.readyState < 2) return;
    try {
      const c = document.createElement("canvas");
      c.className = "freeze";
      c.width = v.videoWidth;
      c.height = v.videoHeight;
      c.getContext("2d").drawImage(v, 0, 0);
      el.player.appendChild(c);
      setTimeout(() => c.remove(), 1200);
    } catch (_) { /* 解码异常时忽略 */ }
  }

  /* 未起播时的封面：用服务端抽帧缩略图，成本远低于转码一整段 */
  let coverToken = 0;
  let coverTimer = null;
  function showCover(seg, off, text) {
    const tok = ++coverToken;
    el.bigPlay.classList.remove("hide");
    if (text) {
      el.hint.textContent = text;
      el.hint.classList.remove("hide");
    } else {
      el.hint.classList.add("hide");
    }
    clearTimeout(coverTimer);
    // 拖动时间轴时连续触发，稍等一下再抽帧，别把 ffmpeg 打满
    coverTimer = setTimeout(() => {
      if (tok !== coverToken) return;
      el.cover.onload = () => { if (tok === coverToken) el.cover.classList.remove("hide"); };
      el.cover.onerror = () => { if (tok === coverToken) el.cover.classList.add("hide"); };
      el.cover.src = url(`/api/thumb?id=${encodeURIComponent(seg.id)}&t=${(off + 0.6).toFixed(2)}`);
    }, 180);
  }
  function hideCover() {
    coverToken++;
    clearTimeout(coverTimer);
    el.cover.classList.add("hide");
    el.bigPlay.classList.add("hide");
    el.hint.classList.add("hide");
  }

  async function startSeg(i, off, autoplay) {
    if (i < 0 || i >= S.segs.length) return;
    const seg = S.segs[i];
    off = Math.max(0, Math.min(off || 0, Math.max(0, seg.t - 0.3)));
    S.gapPos = null;
    S.tlPos = seg.s + off;
    S.req = { i, off };
    S.wantPlay = !!autoplay;

    // 只定位、不播放：不请求 /api/stream，避免为了显示一帧就启动一次转码
    if (!autoplay) {
      // 已缓存的同一段：直接 seek 到目标帧，拖动时间轴时能立刻看到画面
      const sameFile = seg.cached && i === S.idx && S.mode === "file" && el.video.currentSrc;
      S.pending = { i, off };
      S.idx = i;
      S.playing = false;
      if (sameFile) {
        S.origin = 0;
        hideCover();
        try { el.video.pause(); el.video.currentTime = off; } catch (_) {}
        idleHint(`已定位到 ${hms(seg.s + off)}，点 ▶ 继续`);
        setTimeout(updateClock, 120);
      } else {
        S.origin = off;
        S.mode = seg.cached ? "file" : "stream";
        try { el.video.pause(); el.video.removeAttribute("src"); el.video.load(); } catch (_) {}
        showCover(seg, off, `点击播放 · 从 ${hms(seg.s + off)} 开始`);
        ready();
      }
      updatePlayBtn();
      updateBadge();
      updateClock();
      return;
    }

    S.pending = null;
    hideCover();

    const cached = await checkCached(seg);

    // 已缓存且同段：直接 seek，不需要重载
    if (cached && i === S.idx && S.mode === "file" && el.video.currentSrc && !el.video.ended) {
      try {
        el.video.currentTime = off;
        S.origin = 0;
        if (autoplay) el.video.play().catch(() => {});
        return;
      } catch (_) { /* 落到重载流程 */ }
    }

    if (S.idx !== i) freezeFrame();
    S.idx = i;
    S.origin = cached ? 0 : off;
    S.mode = cached ? "file" : "stream";
    if (!cached) {
      if (autoplay) loading("转码中…");
      else idleHint();
    }

    const id = encodeURIComponent(seg.id);
    if (cached) {
      el.video.src = url(`/api/media?id=${id}`);
      const onMeta = () => {
        try { el.video.currentTime = off; } catch (_) {}
      };
      el.video.addEventListener("loadedmetadata", onMeta, { once: true });
      el.video.load();
    } else {
      el.video.src = url(`/api/stream?id=${id}&ss=${off.toFixed(2)}`);
      el.video.load();
      api(`/api/prepare?id=${id}`).then(() => { seg.cached = true; }).catch(() => {});
    }

    el.video.playbackRate = S.rate;
    if (autoplay) {
      S.playing = true;
      el.video.play().catch((err) => {
        // 媒体自身加载失败时交给 error 事件统一回退，不误报“浏览器拦截”
        if (el.video.error || err?.name === "NotSupportedError") return;
        S.playing = false;
        updatePlayBtn();
        idleHint("浏览器拦截了自动播放，点 ▶ 开始");
      });
    } else {
      S.playing = false;
      idleHint();
    }
    updatePlayBtn();
    updateBadge();
    updateClock();
  }

  async function checkCached(seg) {
    if (seg.cached) return true;
    try {
      const st = await api(`/api/status?id=${encodeURIComponent(seg.id)}`);
      seg.cached = st.cached;
      if (st.dur && Math.abs(st.dur - seg.t) > 0.5) {
        seg.t = st.dur;
        drawTimeline();
      }
      return st.cached;
    } catch (_) {
      return false;
    }
  }

  function currentAbs() {
    if (S.gapPos != null) return S.gapPos;
    if (S.idx < 0) return S.tlPos || 0;
    const seg = S.segs[S.idx];
    const local = S.origin + (el.video.currentTime || 0);
    return seg.s + Math.max(0, Math.min(local, seg.t));
  }

  async function goNext() {
    if (resumeFromGap()) return;
    if (S.idx < 0) {
      if (S.segs.length) return startSeg(0, 0, true);
      return;
    }
    if (S.idx + 1 < S.segs.length) return startSeg(S.idx + 1, 0, true);
    toast("已经是最后一段");
  }

  async function goPrev() {
    if (S.gapPos != null) {
      const T = S.gapPos;
      let prev = -1;
      for (let i = S.segs.length - 1; i >= 0; i--) {
        if (S.segs[i].s < T) { prev = i; break; }
      }
      if (prev >= 0) return startSeg(prev, 0, true);
    }
    if (S.idx < 0) {
      if (S.segs.length) return startSeg(0, 0, true);
      return;
    }
    const inSeg = (el.video.currentTime || 0) - S.origin;
    if (inSeg > 3 || S.idx === 0) return startSeg(S.idx, 0, true);
    return startSeg(S.idx - 1, 0, true);
  }

  /* ----------------------------- 播放控制 --------------------------- */
  function togglePlay() {
    if (S.gapPos != null) { resumeFromGap(); return; }
    if (S.idx < 0) {
      if (S.segs.length) startSeg(0, 0, true);
      return;
    }
    if (S.pending) {                    // 停在封面：第一次点播放才真正加载
      const p = S.pending;
      S.pending = null;
      startSeg(p.i, p.off, true);
      return;
    }
    if (el.video.error) {
      // 上一次媒体加载失败：直接按目标位置重试（缓存文件会切换为实时转码）
      const seg = S.segs[S.idx];
      if (seg) {
        if (S.mode === "file") seg.cached = false;
        S.retries = 0;
        S.pending = null;
        startSeg(S.idx, S.req.i === S.idx ? S.req.off : 0, true);
        return;
      }
    }
    if (el.video.paused) {
      S.wantPlay = true;
      el.video.play().then(() => { S.playing = true; updatePlayBtn(); })
        .catch((err) => {
          if (el.video.error || err?.name === "NotSupportedError") return;
          idleHint("浏览器阻止了播放，点一下画面");
        });
    } else {
      S.wantPlay = false;
      el.video.pause();
    }
  }

  function updatePlayBtn() {
    el.play.textContent = S.playing ? "⏸" : "▶";
    el.play.title = S.playing ? "暂停 (空格)" : "播放 (空格)";
    el.play.setAttribute("aria-label", S.playing ? "暂停" : "播放");
  }

  function updateBadge() {
    const seg = S.segs[S.idx];
    if (!seg) { el.badge.classList.remove("show"); return; }
    el.badge.classList.add("show");
    if (S.pending) {
      el.badge.innerHTML = `<span class="dot idle"></span>已定位 · 待播放`;
    } else if (S.mode === "file") {
      el.badge.innerHTML = `<span class="dot"></span>本地缓存 · 秒开`;
    } else {
      const enc = S.cfg && S.cfg.encoder;
      const accel = enc ? ` · ${encShort(enc.active)}` : "";
      el.badge.innerHTML = `<span class="dot trans"></span>实时转码 720p${esc(accel)}`;
    }
  }

  function updateClock() {
    if (S.idx < 0) return;
    const t = currentAbs();
    S.tlPos = t;
    el.tlClock.textContent = hms(t);
    el.osd.textContent = `${S.date} ${hms(t)}`;
    if (S.playing && S.gapPos == null) followCursor(t);
    el.cursor.hidden = false;
    paintCursor(t);

    const seg = S.segs[S.idx];
    const played = S.origin + (el.video.currentTime || 0);
    const left = Math.max(0, seg.t - played);
    let txt = `本段剩 ${Math.round(left)}s`;
    const nxt = S.segs[S.idx + 1];
    if (nxt) {
      const gap = nxt.s - (seg.s + seg.t);
      if (gap >= 60) txt += ` · 之后空 ${Math.round(gap / 60)} 分钟`;
      else if (gap > 5) txt += ` · 之后空 ${Math.round(gap)} 秒`;
    }
    el.tlGap.textContent = txt;
  }

  /* ------------------------------ 时间轴 ---------------------------- */
  /* 颜色从 CSS 变量读，跟随系统浅色 / 深色；时间轴支持 1 分钟 ~ 24 小时缩放 */
  const MIN_SPAN = 60;
  const ZOOM_STEPS = [DAY, 43200, 21600, 10800, 7200, 3600, 1800, 900, 300, 60];
  const TICK_STEPS = [60, 300, 900, 1800, 3600, 7200, 10800, 14400, 21600, 43200, 86400];
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

  function cssVar(name, fallback) {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  }

  function viewSpan() { return S.view.e - S.view.s; }

  function spanLabel(span) {
    if (span >= DAY - 1) return "24 小时";
    const mins = span / 60;
    if (mins >= 60) {
      const hrs = mins / 60;
      return `${Number.isInteger(hrs) ? hrs : hrs.toFixed(1)} 小时`;
    }
    return `${Math.round(mins)} 分钟`;
  }

  function pickTickStep(span) {
    for (const st of TICK_STEPS) if (span / st <= 8) return st;
    return 86400;
  }

  function tlXToSec(clientX) {
    const r = el.tl.getBoundingClientRect();
    const frac = clamp((clientX - r.left) / Math.max(1, r.width), 0, 1);
    return S.view.s + frac * viewSpan();
  }

  function setView(start, span) {
    span = clamp(span, MIN_SPAN, DAY);
    start = clamp(start, 0, DAY - span);
    S.view = { s: start, e: start + span };
    drawTimeline();
    updateZoomUi();
    paintCursor(S.tlPos || currentAbs());
  }

  function currentAnchor() {
    const t = S.gapPos != null ? S.gapPos : (S.idx >= 0 ? currentAbs() : S.tlPos);
    if (t >= S.view.s && t <= S.view.e) return t;
    return (S.view.s + S.view.e) / 2;
  }

  function zoomToSpan(targetSpan, anchor) {
    targetSpan = clamp(targetSpan, MIN_SPAN, DAY);
    if (anchor == null || !isFinite(anchor)) anchor = currentAnchor();
    const span = viewSpan();
    const ratio = clamp((anchor - S.view.s) / (span || DAY), 0, 1);
    setView(anchor - ratio * targetSpan, targetSpan);
  }

  function zoomIn(anchor) {
    const span = viewSpan();
    const next = ZOOM_STEPS.find((x) => x < span - 1);
    zoomToSpan(next || MIN_SPAN, anchor);
  }

  function zoomOut(anchor) {
    const span = viewSpan();
    const next = ZOOM_STEPS.find((x) => x > span + 1);
    zoomToSpan(next || DAY, anchor);
  }

  function fitDay() { setView(0, DAY); }

  function followCursor(t) {
    const span = viewSpan();
    if (span >= DAY - 1) return;
    const margin = span * 0.08;
    if (t >= S.view.s + margin && t <= S.view.e - margin) return;
    const s = clamp(t - span / 2, 0, DAY - span);
    S.view = { s, e: s + span };
    drawTimeline();
    updateZoomUi();
  }

  function drawOverview() {
    const cv = el.overviewCanvas;
    if (!cv || !el.overview || el.overview.hidden) return;
    const rect = el.overview.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(rect.width * dpr));
    const h = Math.max(1, Math.round(rect.height * dpr));
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    const g = cv.getContext("2d");
    g.clearRect(0, 0, w, h);
    const cTrack = cssVar("--track", "#e9e9ee");
    const cAccent = cssVar("--accent", "#007aff");
    g.fillStyle = cTrack;
    g.fillRect(0, 0, w, h);
    const per = w / DAY;
    const y = Math.round(h * 0.22);
    const bh = Math.max(2, Math.round(h * 0.56));
    for (const blk of S.blocks) {
      const x = blk.b * per;
      const bw = Math.max(1.2 * dpr, (blk.e - blk.b) * per);
      g.globalAlpha = blk.cached ? 0.9 : 0.45;
      g.fillStyle = cAccent;
      g.fillRect(x, y, bw, bh);
    }
    g.globalAlpha = 1;
    el.tlWindow.style.left = `${(S.view.s / DAY) * 100}%`;
    el.tlWindow.style.width = `${((S.view.e - S.view.s) / DAY) * 100}%`;
  }

  function renderScale() {
    if (!el.tlScale) return;
    const span = viewSpan();
    const step = pickTickStep(span);
    const first = Math.ceil(S.view.s / step) * step;
    const minGap = (el.tl.clientWidth || 800) < 520 ? 17 : 9;
    const marks = [];
    let lastPct = -999;
    for (let t = first; t <= S.view.e + 0.001; t += step) {
      if (t < 0 || t > DAY) continue;
      const pct = ((t - S.view.s) / span) * 100;
      if (pct - lastPct < minGap) continue;
      lastPct = pct;
      const cls = pct < 4 ? ' class="edge-start"' : pct > 96 ? ' class="edge-end"' : "";
      marks.push(`<span${cls} style="left:${pct.toFixed(2)}%">${hm(t)}</span>`);
    }
    el.tlScale.innerHTML = marks.join("");
  }

  function updateZoomUi() {
    const span = viewSpan();
    if (el.tlZoomLabel) el.tlZoomLabel.textContent = spanLabel(span);
    if (el.tlZoomIn) el.tlZoomIn.disabled = span <= MIN_SPAN + 0.5;
    if (el.tlZoomOut) el.tlZoomOut.disabled = span >= DAY - 0.5;
    if (el.tlFit) el.tlFit.disabled = span >= DAY - 0.5;
    if (el.overview) el.overview.hidden = span >= DAY - 0.5;
    renderScale();
    drawOverview();
  }

  function drawTimeline() {
    const cv = el.canvas;
    const rect = el.tl.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(rect.width * dpr));
    const h = Math.max(1, Math.round(rect.height * dpr));
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    const g = cv.getContext("2d");
    g.clearRect(0, 0, w, h);

    const cTrack = cssVar("--track", "#e9e9ee");
    const cLine = cssVar("--track-line", "rgba(60,60,67,.14)");
    const cAccent = cssVar("--accent", "#007aff");

    g.fillStyle = cTrack;
    g.fillRect(0, 0, w, h);

    const span = viewSpan();
    const per = w / span;
    const step = pickTickStep(span);
    const firstTick = Math.ceil(S.view.s / step) * step;
    g.strokeStyle = cLine;
    g.lineWidth = Math.max(1, dpr * 0.5);
    for (let t = firstTick; t <= S.view.e + 0.001; t += step) {
      const x = Math.round((t - S.view.s) * per) + 0.5;
      g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke();
    }
    if (!S.segs.length) { S.blocks = []; drawOverview(); return; }

    // 合并相邻片段（间隔 ≤2 秒视为连续），避免 1 分钟碎片画成一条细线。
    // 已缓存与未缓存的块用不同透明度：缓存过的更亮，一眼能看出哪些能秒开。
    const blocks = [];
    let cur = null;
    for (const s of S.segs) {
      const e = s.s + s.t;
      const cached = !!s.cached;
      if (cur && cur.cached === cached && s.s - cur.e <= 2) cur.e = Math.max(cur.e, e);
      else { cur = { b: s.s, e, cached }; blocks.push(cur); }
    }
    S.blocks = blocks;

    const y = Math.round(h * 0.24);
    const bh = Math.round(h * 0.52);
    g.fillStyle = cAccent;
    for (const blk of blocks) {
      if (blk.e < S.view.s || blk.b > S.view.e) continue;
      const x = Math.max(0, (blk.b - S.view.s) * per);
      const xe = Math.min(w, (blk.e - S.view.s) * per);
      const bw = Math.max(1.5 * dpr, xe - x);
      g.globalAlpha = blk.cached ? 0.95 : 0.42;
      g.beginPath();
      const rad = Math.min(3 * dpr, bw / 2, bh / 2);
      if (g.roundRect) g.roundRect(x, y, bw, bh, rad);
      else g.rect(x, y, bw, bh);
      g.fill();
    }
    g.globalAlpha = 1;
    drawOverview();
  }

  function paintCursor(absSec) {
    const w = el.tl.clientWidth;
    const span = viewSpan();
    if (absSec < S.view.s || absSec > S.view.e) {
      el.cursor.hidden = true;
      return;
    }
    el.cursor.hidden = false;
    const x = clamp(((absSec - S.view.s) / span) * w, 0, w);
    el.cursor.style.transform = `translateX(${x}px)`;
    el.tl.setAttribute("aria-valuenow", String(Math.round(absSec)));
  }

  /* 时间轴交互：
   * - 单击 / 拖动：游标跟随指针（空档也能定位），松手时若有录像立即播放，否则停在空档并提示；
   * - Shift 拖动 / 中键拖动：平移可见时间窗；
   * - 滚轮：以指针位置为中心缩放；触屏双指捏合同样缩放；
   * - 双击：以该点为中心放大；拖动全天概览窗口可平移。 */
  function initTimeline() {
    const active = new Map();
    let drag = null;      // { mode: "scrub" | "pan", ... }
    let pinch = null;     // { dist, span, anchor }

    function showHover(clientX) {
      const r = el.tl.getBoundingClientRect();
      const T = tlXToSec(clientX);
      const has = indexAt(T) >= 0;
      const px = clamp(clientX - r.left, 42, Math.max(42, r.width - 42));
      el.hover.style.left = `${px}px`;
      el.hover.classList.add("show");
      el.hover.innerHTML =
        `<b>${hms(T)}</b><span class="tl-hover-tag${has ? "" : " off"}">${has ? "有录像" : "无录像"}</span>`;
    }

    function commitScrub(T) {
      const i = indexAt(T);
      if (i >= 0) seekTo(T, true);
      else positionEmpty(T);
    }

    el.tl.addEventListener("pointerdown", (e) => {
      if (!S.segs.length) return;
      if (e.button === 1 || (e.button === 0 && e.shiftKey)) {
        drag = { mode: "pan", pointerId: e.pointerId, startX: e.clientX, view: { ...S.view } };
        el.tl.classList.add("panning");
        try { el.tl.setPointerCapture && el.tl.setPointerCapture(e.pointerId); } catch (_) {}
        e.preventDefault();
        return;
      }
      if (e.button !== 0) return;
      active.set(e.pointerId, e);
      if (active.size === 2) {
        const pts = [...active.values()];
        const dist = Math.hypot(pts[0].clientX - pts[1].clientX, pts[0].clientY - pts[1].clientY);
        const midX = (pts[0].clientX + pts[1].clientX) / 2;
        pinch = { dist: Math.max(10, dist), span: viewSpan(), anchor: tlXToSec(midX) };
        drag = null;
        el.tl.classList.remove("scrubbing");
        el.hover.classList.remove("show");
        return;
      }
      if (active.size > 2) return;
      const T = tlXToSec(e.clientX);
      drag = { mode: "scrub", pointerId: e.pointerId, startX: e.clientX, moved: false, T };
      el.tl.classList.add("scrubbing");
      try { el.tl.setPointerCapture && el.tl.setPointerCapture(e.pointerId); } catch (_) {}
      previewAt(T);
      showHover(e.clientX);
    });

    el.tl.addEventListener("pointermove", (e) => {
      if (!S.segs.length) return;
      if (active.has(e.pointerId)) active.set(e.pointerId, e);
      if (pinch && active.size >= 2) {
        const pts = [...active.values()];
        const dist = Math.hypot(pts[0].clientX - pts[1].clientX, pts[0].clientY - pts[1].clientY);
        zoomToSpan(pinch.span * (pinch.dist / Math.max(10, dist)), pinch.anchor);
        return;
      }
      if (!drag) {
        if (e.pointerType !== "touch") showHover(e.clientX);
        return;
      }
      if (drag.pointerId !== e.pointerId) return;
      if (drag.mode === "pan") {
        const r = el.tl.getBoundingClientRect();
        const dx = e.clientX - drag.startX;
        const shift = -(dx / Math.max(1, r.width)) * (drag.view.e - drag.view.s);
        setView(drag.view.s + shift, drag.view.e - drag.view.s);
        return;
      }
      if (Math.abs(e.clientX - drag.startX) > 3) drag.moved = true;
      drag.T = tlXToSec(e.clientX);
      previewAt(drag.T);
      showHover(e.clientX);
    });

    function endPointer(e) {
      active.delete(e.pointerId);
      if (pinch) {
        if (active.size < 2) pinch = null;
        drag = null;
        el.tl.classList.remove("scrubbing");
        return;
      }
      if (!drag || drag.pointerId !== e.pointerId) return;
      const d = drag;
      drag = null;
      el.tl.classList.remove("scrubbing", "panning");
      try { el.tl.releasePointerCapture && el.tl.releasePointerCapture(e.pointerId); } catch (_) {}
      if (e.type === "pointercancel") return;
      if (d.mode === "scrub") {
        const T = e.type === "pointerup" ? tlXToSec(e.clientX) : d.T;
        commitScrub(T);
      }
    }
    el.tl.addEventListener("pointerup", endPointer);
    el.tl.addEventListener("pointercancel", endPointer);
    el.tl.addEventListener("pointerleave", () => {
      if (!drag && !pinch) el.hover.classList.remove("show");
    });

    el.tl.addEventListener("dblclick", (e) => {
      if (!S.segs.length) return;
      e.preventDefault();
      if (viewSpan() <= MIN_SPAN + 0.5) fitDay();
      else zoomIn(tlXToSec(e.clientX));
    });

    el.tl.addEventListener("wheel", (e) => {
      if (!S.segs.length) return;
      e.preventDefault();
      const r = el.tl.getBoundingClientRect();
      if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
        const shift = (e.deltaX / Math.max(1, r.width)) * viewSpan();
        setView(S.view.s + shift, viewSpan());
        return;
      }
      const T = tlXToSec(e.clientX);
      const factor = Math.exp(clamp(e.deltaY, -240, 240) * 0.0016);
      zoomToSpan(viewSpan() * factor, T);
    }, { passive: false });

    el.tl.addEventListener("keydown", (e) => {
      if (!S.segs.length) return;
      const k = e.key;
      if (k === "+" || k === "=") { e.preventDefault(); e.stopPropagation(); zoomIn(); }
      else if (k === "-" || k === "_") { e.preventDefault(); e.stopPropagation(); zoomOut(); }
      else if (k === "0") { e.preventDefault(); e.stopPropagation(); fitDay(); }
      else if (k === "ArrowLeft" || k === "ArrowRight") {
        e.preventDefault(); e.stopPropagation();
        const dir = k === "ArrowLeft" ? -1 : 1;
        const step = e.shiftKey ? 60 : 5;
        commitScrub(clamp(currentAbs() + dir * step, 0, DAY - 1));
      }
    });

    if (el.overview) {
      let odrag = null;
      el.overview.addEventListener("pointerdown", (e) => {
        if (!S.segs.length || !(e.button === 0 || e.pointerType === "touch")) return;
        const r = el.overview.getBoundingClientRect();
        const frac = clamp((e.clientX - r.left) / Math.max(1, r.width), 0, 1);
        const t = frac * DAY;
        const span = viewSpan();
        if (t >= S.view.s && t <= S.view.e) {
          odrag = { pointerId: e.pointerId, offset: t - S.view.s };
        } else {
          odrag = null;
          setView(t - span / 2, span);
        }
        try { el.overview.setPointerCapture(e.pointerId); } catch (_) {}
        e.preventDefault();
      });
      el.overview.addEventListener("pointermove", (e) => {
        if (!odrag || odrag.pointerId !== e.pointerId) return;
        const r = el.overview.getBoundingClientRect();
        const frac = clamp((e.clientX - r.left) / Math.max(1, r.width), 0, 1);
        setView(frac * DAY - odrag.offset, viewSpan());
      });
      const endOverview = (e) => {
        if (odrag && odrag.pointerId === e.pointerId) odrag = null;
      };
      el.overview.addEventListener("pointerup", endOverview);
      el.overview.addEventListener("pointercancel", endOverview);
    }

    if (el.tlZoomIn) el.tlZoomIn.onclick = () => zoomIn();
    if (el.tlZoomOut) el.tlZoomOut.onclick = () => zoomOut();
    if (el.tlFit) el.tlFit.onclick = fitDay;
    if (el.tlZoomLabel) el.tlZoomLabel.onclick = fitDay;
    updateZoomUi();
  }

  /* --------------------------- 文件夹选择器 -------------------------- */
  function openFolderPicker(hint, opts = {}) {
    const mode = opts.mode === "dest" ? "dest" : (opts.mode === "link" ? "link" : "root");
    S.fs.mode = mode;
    S.fs.onPick = typeof opts.onPick === "function" ? opts.onPick : null;
    S.fs.path = opts.initial != null ? opts.initial : ((S.cfg && S.cfg.root) || "");
    S.fs.selected = -1;
    S.fs.writable = false;
    el.fsModal.hidden = false;
    const pickMode = mode !== "root";
    if (el.fsTitle) {
      el.fsTitle.textContent = mode === "dest" ? "选择迁移目标目录"
        : mode === "link" ? "选择要关联的录像目录" : "选择录像文件夹";
    }
    el.fsOk.textContent = mode === "dest" ? "用这个目录" : mode === "link" ? "关联这个目录" : "用这个文件夹";
    el.fsOk.disabled = false;
    const extra = el.fsModal.querySelector(".fs-extra");
    if (extra) extra.hidden = pickMode;
    if (hint) el.fsHint.textContent = hint;
    else el.fsHint.textContent = mode === "dest"
      ? "选中用于归档的新目录，点右下角确认（需有读写权限）"
      : mode === "link"
        ? "选中要合并扫描的录像目录，点右下角确认（需有读写权限）"
        : "选中包含录像的目录，点右下角确认";
    if (el.fsNote) {
      const restricted = !!(S.cfg && S.cfg.restricted);
      if (mode === "dest") {
        el.fsNote.innerHTML = "仅可选择<strong>飞牛授权且具有读写权限</strong>的目录；目标目录会按<strong>摄像头 / 日期 / 原文件名</strong>保存录像，不能与当前录像目录或已关联目录相同或互相嵌套。";
      } else if (mode === "link") {
        el.fsNote.innerHTML = "仅可选择<strong>飞牛授权且具有读写权限</strong>的目录；关联后应用会同时扫描它和当前目录，把同名顶层摄像头文件夹合并到一条时间轴。";
      } else {
        el.fsNote.innerHTML = restricted
          ? "仅列出<strong>飞牛「授权目录」</strong>中允许访问的文件夹，不能选择其他目录。"
          : "下面列的是<strong>运行服务的那台电脑</strong>上的磁盘；手机连同一网络时，选的也是这些盘。";
      }
    }

    el.fsRecent.innerHTML = "";
    const recent = (S.cfg && S.cfg.recent) || [];
    for (const p of recent.slice(0, 5)) {
      const b = document.createElement("button");
      b.textContent = p;
      b.title = p;
      b.onclick = () => fsGoto(p);
      el.fsRecent.appendChild(b);
    }
    el.fsRecent.hidden = recent.length === 0;

    fsLoadDrives();
    fsGoto(S.fs.path);
    renderLanAddresses();
    el.fsUploadState.textContent = "";
    if (el.fsMkdir) el.fsMkdir.hidden = true;
    if (el.fsMkdirBtn) el.fsMkdirBtn.hidden = true;
    if (el.fsMkdirName) el.fsMkdirName.value = "";
  }

  /* 手机访问地址：默认 0.0.0.0 监听时列出局域网地址；飞牛统一网关模式无需提示 --host */
  function renderLanAddresses() {
    if (S.cfg && S.cfg.gateway) {
      el.fsNet.innerHTML = `<span class="net-tip">已通过飞牛统一网关运行，局域网内直接用飞牛 App 或浏览器访问即可。</span>`;
      return;
    }
    const lan = (S.cfg && S.cfg.lan) || [];
    if (!lan.length) {
      el.fsNet.innerHTML = `<span class="net-tip">${S.cfg && S.cfg.local_only
        ? "当前服务只监听了本机地址，手机暂时无法访问；请用默认参数启动（默认监听 0.0.0.0）。"
        : "当前未获取到局域网访问地址。"}</span>`;
      return;
    }
    el.fsNet.innerHTML = "手机访问："
      + lan.map((u) => `<code data-url="${esc(u)}">${esc(u)}</code>`).join(" ")
      + `<span class="net-tip">同一 Wi-Fi 下用手机浏览器打开即可，点地址可复制。</span>`;
    el.fsNet.querySelectorAll("code").forEach((c) => {
      c.onclick = async () => {
        try {
          await navigator.clipboard.writeText(c.dataset.url);
          toast("地址已复制");
        } catch (_) {
          toast(c.dataset.url, 4000);
        }
      };
    });
  }

  /* ------------------------ 上传当前设备上的视频 ---------------------- */
  function batchId() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-`
      + `${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
  }

  function uploadOne(file, batch, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `/api/upload?batch=${batch}&name=${encodeURIComponent(file.name)}`);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) return resolve();
        let msg = `HTTP ${xhr.status}`;
        try { msg = JSON.parse(xhr.responseText).error || msg; } catch (_) {}
        reject(new Error(msg));
      };
      xhr.onerror = () => reject(new Error("网络中断"));
      xhr.ontimeout = () => reject(new Error("上传超时"));
      xhr.send(file);
    });
  }

  async function uploadFiles(fileList) {
    const files = Array.from(fileList || []).filter((f) => f.size > 0);
    if (!files.length) return;
    const batch = batchId();
    el.fsUploadBtn.disabled = true;
    el.fsOk.disabled = true;
    let done = 0;
    try {
      for (const f of files) {
        el.fsUploadState.textContent =
          `上传中 ${done + 1}/${files.length} · ${(f.size / 1048576).toFixed(0)}MB · 0%`;
        await uploadOne(f, batch, (pct) => {
          el.fsUploadState.textContent =
            `上传中 ${done + 1}/${files.length} · ${(f.size / 1048576).toFixed(0)}MB · ${pct}%`;
        });
        done++;
      }
      el.fsUploadState.textContent = "读取时长并建立时间轴…";
      const res = await api(`/api/upload/finish?batch=${batch}`, { method: "POST" });
      el.fsUploadState.textContent = `已上传 ${res.files} 个，约 ${Math.round(res.seconds / 60)} 分钟录像`;
      await api(`/api/fs/open?path=${encodeURIComponent(res.dir)}`);
      closeFolderPicker();
      resetPlayer();
      await pollScan();
    } catch (e) {
      el.fsUploadState.textContent = `上传失败：${e.message}`;
      toast(`上传失败：${e.message}`, 5000);
    } finally {
      el.fsUploadBtn.disabled = false;
      el.fsOk.disabled = false;
      el.fsUploadInput.value = "";
    }
  }

  function closeFolderPicker() {
    el.fsModal.hidden = true;
    if (el.fsMkdir) el.fsMkdir.hidden = true;
    if (el.fsMkdirBtn) el.fsMkdirBtn.hidden = true;
  }

  async function fsLoadDrives() {
    let drives = [];
    try {
      drives = await api("/api/fs/drives");
    } catch (_) {}
    el.fsDrives.innerHTML = "";
    if (!drives.length && S.cfg && S.cfg.restricted) {
      el.fsDrives.innerHTML = `<span class="fs-no-drive">没有可用的授权目录，请先在飞牛应用中授权文件夹</span>`;
    }
    for (const d of drives) {
      const b = document.createElement("button");
      b.className = "fs-drive";
      const kindTxt = d.kind === "network" ? "网络" : d.kind === "removable" ? "移动" : "";
      const ro = d.writable === false ? '<span class="k">只读</span>' : "";
      b.innerHTML = `${esc(d.name)}${kindTxt ? `<span class="k">${kindTxt}</span>` : ""}${ro}`;
      b.title = d.path;
      b.dataset.writable = d.writable === false ? "0" : "1";
      if (S.fs.path && S.fs.path.toUpperCase().startsWith(d.path.toUpperCase())) {
        b.classList.add("on");
      }
      b.onclick = () => fsGoto(d.path);
      el.fsDrives.appendChild(b);
    }
  }

  async function fsGoto(path) {
    S.fs.selected = -1;
    const restricted = !!(S.cfg && S.cfg.restricted);
    if (!path) {
      el.fsPath.value = "";
      el.fsList.innerHTML = `<div class="fs-empty">${restricted ? "先点上方选择「授权目录」" : "先点上方选择一个磁盘"}</div>`;
      return;
    }
    el.fsPath.value = path;
    el.fsList.innerHTML = `<div class="fs-empty">读取中…</div>`;
    let data;
    try {
      data = await api(`/api/fs/list?path=${encodeURIComponent(path)}`);
    } catch (e) {
      el.fsList.innerHTML = `<div class="fs-empty">${esc(e.message)}</div>`;
      return;
    }
    S.fs.path = data.path;
    el.fsPath.value = data.path;
    S.fs.parent = data.parent;
    S.fs.dirs = data.dirs;
    S.fs.writable = !!data.current_writable;
    const canMkdir = S.fs.mode !== "root" && S.fs.writable;
    if (el.fsMkdirBtn) el.fsMkdirBtn.hidden = !canMkdir;
    if (!canMkdir && el.fsMkdir) el.fsMkdir.hidden = true;
    if (S.fs.mode !== "root") {
      el.fsOk.disabled = !S.fs.writable;
      if (!S.fs.writable) {
        el.fsHint.textContent = "当前目录没有读写权限，不能用于迁移或关联；请选择飞牛授权且可写的文件夹";
      } else if (S.fs.mode === "dest") {
        el.fsHint.textContent = "当前目录可写，可直接确认作为迁移目标，也可点「新建文件夹」创建子文件夹";
      } else {
        el.fsHint.textContent = "当前目录可写，可直接确认关联，也可点「新建文件夹」创建子文件夹";
      }
    }

    if (!data.dirs.length) {
      el.fsList.innerHTML =
        `<div class="fs-empty">这个目录下没有子文件夹，可以直接用当前目录</div>`;
    } else {
      el.fsList.innerHTML = data.dirs.map((d, i) => `
        <button class="fs-item" data-i="${i}">
          <span class="ico">📁</span>
          <span class="nm">${esc(d.name)}</span>
          ${d.writable === false ? '<span class="tag">只读</span>' : ""}
          ${d.mtime ? `<span class="meta">${shortTime(d.mtime)}</span>` : ""}
          ${d.video ? '<span class="tag">含视频</span>' : ""}
        </button>`).join("");
      el.fsList.querySelectorAll(".fs-item").forEach((btn) => {
        btn.onclick = () => {
          const d = S.fs.dirs[Number(btn.dataset.i)];
          if (d) fsGoto(d.path);
        };
      });
    }
    // 盘符高亮跟随
    el.fsDrives.querySelectorAll(".fs-drive").forEach((b) => {
      b.classList.toggle("on", !!b.title && data.path.toUpperCase().startsWith(b.title.toUpperCase()));
    });
    el.fsUp.disabled = !data.parent;
  }

  function fsShowMkdir() {
    if (!el.fsMkdir || !S.fs.path || S.fs.mode === "root" || !S.fs.writable) return;
    el.fsMkdir.hidden = false;
    el.fsMkdirName.value = "";
    setTimeout(() => { try { el.fsMkdirName.focus(); } catch (_) {} }, 20);
  }

  function fsHideMkdir() {
    if (el.fsMkdir) el.fsMkdir.hidden = true;
    if (el.fsMkdirName) el.fsMkdirName.value = "";
  }

  async function fsCreateMkdir() {
    if (S.fs.mkdirBusy) return;
    const name = String(el.fsMkdirName.value || "").trim();
    if (!name) return toast("请填写新文件夹名称");
    if (!S.fs.path) return toast("请先进入一个有读写权限的文件夹");
    S.fs.mkdirBusy = true;
    el.fsMkdirOk.disabled = true;
    el.fsMkdirName.disabled = true;
    try {
      const res = await api("/api/fs/mkdir", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: S.fs.path, name }),
      });
      fsHideMkdir();
      toast(`已新建文件夹：${res.name}`, 2500);
      await fsGoto(res.path);
      if (S.fs.mode === "dest") el.fsHint.textContent = "已进入新建的子文件夹，可点右下角「用这个目录」确认作为迁移目标";
      else if (S.fs.mode === "link") el.fsHint.textContent = "已进入新建的子文件夹，可点右下角确认关联";
    } catch (e) {
      toast(`新建文件夹失败：${e.message}`, 4500);
    } finally {
      S.fs.mkdirBusy = false;
      el.fsMkdirOk.disabled = false;
      el.fsMkdirName.disabled = false;
      try { el.fsMkdirName.focus(); } catch (_) {}
    }
  }

  async function fsConfirm() {
    const path = S.fs.path;
    if (!path) return toast("先选一个文件夹");
    const mode = S.fs.mode;
    const onPick = S.fs.onPick;
    if (mode !== "root" && !S.fs.writable) return toast("当前目录没有读写权限，请选择可写文件夹");
    const okText = mode === "dest" ? "用这个目录" : mode === "link" ? "关联这个目录" : "用这个文件夹";
    el.fsOk.textContent = "确认中…";
    el.fsOk.disabled = true;
    try {
      if (mode === "dest" || mode === "link" || (mode === "root" && onPick)) {
        closeFolderPicker();
        if (onPick) await onPick(path);
        return;
      }
      await api(`/api/fs/open?path=${encodeURIComponent(path)}`);
      closeFolderPicker();
      resetPlayer();
      await pollScan();
    } catch (e) {
      toast(`打开失败：${e.message}`, 4000);
    } finally {
      el.fsOk.textContent = okText;
      el.fsOk.disabled = false;
      if (mode !== "root") S.fs.mode = "root";
      if (el.fsMkdirBtn) el.fsMkdirBtn.hidden = true;
      fsHideMkdir();
    }
  }

  function resetPlayer() {
    hideCover();
    S.pending = null;
    try {
      el.video.pause();
      el.video.removeAttribute("src");
      el.video.load();
    } catch (_) {}
    S.segs = [];
    S.idx = -1;
    S.origin = 0;
    S.playing = false;
    S.date = null;
    el.dayLabel.textContent = "—";
    el.dayMeta.textContent = "";
    el.miDate.textContent = "—";
    el.miFacts.innerHTML = "";
    el.days.innerHTML = "";
    el.tlClock.textContent = "--:--:--";
    el.tlGap.textContent = "";
    el.badge.classList.remove("show");
    drawTimeline();
    updatePlayBtn();
  }

  function bindFolder() {
    el.folder.onclick = onFolderNav;
    el.folder2.onclick = onFolderNav;
    el.fsCancel.onclick = closeFolderPicker;
    el.fsClose.onclick = closeFolderPicker;
    el.fsOk.onclick = fsConfirm;
    el.fsUploadBtn.onclick = () => el.fsUploadInput.click();
    el.fsUploadInput.onchange = () => uploadFiles(el.fsUploadInput.files);
    el.fsUp.onclick = () => { if (S.fs.parent) fsGoto(S.fs.parent); };
    el.fsModal.addEventListener("click", (e) => {
      if (e.target === el.fsModal) closeFolderPicker();
    });
    el.fsPath.addEventListener("keydown", (e) => {
      if (e.key === "Enter") fsGoto(el.fsPath.value.trim());
    });
    if (el.fsMkdirBtn) el.fsMkdirBtn.onclick = fsShowMkdir;
    if (el.fsMkdirOk) el.fsMkdirOk.onclick = fsCreateMkdir;
    if (el.fsMkdirCancel) el.fsMkdirCancel.onclick = () => {
      fsHideMkdir();
      try { el.fsPath.focus(); } catch (_) {}
    };
    if (el.fsMkdirName) el.fsMkdirName.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); fsCreateMkdir(); }
      else if (e.key === "Escape") { e.preventDefault(); fsHideMkdir(); }
    });
  }

  /* ----------------------------- 转码方式 --------------------------- */
  const ENC_SHORT = {
    cpu: "CPU",
    vaapi: "核显 VAAPI",
    qsv: "核显 QSV",
    nvenc: "独显 NVENC",
  };
  const ENC_DESC = {
    vaapi: "核显 / 显卡通用硬件编码",
    qsv: "Intel 核显快速同步编码",
    nvenc: "NVIDIA 独显硬件编码",
  };

  function encShort(mode) {
    return ENC_SHORT[mode] || mode || "CPU";
  }

  function encDetail(opt) {
    const detail = String(opt.detail || "");
    if (opt.value === "auto") {
      return S.cfg.encoder.fallback
        ? "当前硬件不可用，已回退到 CPU"
        : `当前实际使用：${S.cfg.encoder.activeLabel}`;
    }
    if (!opt.available) {
      if (/未检测到|不支持|未找到/.test(detail)) return `不可用：${detail}`;
      return "不可用：编码测试未通过";
    }
    if (opt.value === "cpu") return "兼容性最好，占用 CPU";
    const base = ENC_DESC[opt.value] || "可用";
    return S.cfg.encoder.hwdecodeEnabled ? `${base} · 硬件解码 + 编码` : `${base} · 仅硬件编码`;
  }

  function renderEncoder() {
    const enc = S.cfg && S.cfg.encoder;
    if (!enc || !el.encBtn) return;
    const modeLabel = (enc.options || []).find((o) => o.value === enc.mode)?.label || enc.mode;
    const btnText = enc.mode === "auto"
      ? `自动 · ${encShort(enc.active)}`
      : (enc.active === enc.mode ? encShort(enc.active) : `${encShort(enc.active)} · 回退`);
    el.encBtnText.textContent = btnText;
    const hwNote = enc.hwdecode ? " · 硬件解码 + 编码" : (enc.hardware ? " · 仅硬件编码" : "");
    const tip = `视频转码：${modeLabel} → 实际使用 ${enc.activeLabel}${hwNote}`
      + (enc.fallbackReason ? `（${enc.fallbackReason}）` : "");
    el.encBtn.title = tip;
    el.encBtn.setAttribute("aria-label", tip);
    el.encStatus.textContent = (enc.fallback
      ? `当前实际：${enc.activeLabel}`
      : (enc.mode === "auto" ? `当前实际：${enc.activeLabel}` : `已启用：${enc.activeLabel}`))
      + (enc.hwdecode ? " · 硬件解码" : "");
    el.encStatus.classList.toggle("warn", !!enc.fallback);

    const opts = Array.isArray(enc.options) ? enc.options : [];
    el.encOptions.innerHTML = opts.map((o) => {
      const checked = o.value === enc.mode;
      const dis = !o.available;
      return `
        <button class="enc-option${checked ? " on" : ""}" type="button"
                role="menuitemradio" aria-checked="${checked}" data-mode="${esc(o.value)}"
                ${dis ? "disabled" : ""} title="${esc(o.detail || "")}">
          <span class="enc-check" aria-hidden="true">✓</span>
          <span class="enc-opt-txt">
            <b>${esc(o.label)}</b>
            <small>${esc(encDetail(o))}</small>
          </span>
        </button>`;
    }).join("");
    if (el.encWarn) {
      el.encWarn.hidden = !enc.fallback;
      el.encWarn.textContent = enc.fallback ? enc.fallbackReason : "";
    }
  }

  function closeEncoderPop() {
    el.encPop.hidden = true;
    el.encBtn.setAttribute("aria-expanded", "false");
  }

  async function setEncoderMode(mode) {
    const enc = S.cfg && S.cfg.encoder;
    if (!enc) return;
    if (mode === enc.mode) return closeEncoderPop();
    const opt = (enc.options || []).find((o) => o.value === mode);
    if (opt && !opt.available) return;
    el.encOptions.querySelectorAll(".enc-option").forEach((b) => { b.disabled = true; });
    el.encPop.classList.add("busy");
    try {
      const res = await api("/api/encoder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode }),
      });
      S.cfg.encoder = res.encoder;
      renderEncoder();
      updateBadge();
      closeEncoderPop();
      const info = res.encoder;
      if (info.fallbackReason) toast(`转码方式：${info.fallbackReason}`, 5000);
      else if (info.mode === "auto") toast(`转码方式：自动 → ${info.activeLabel}`, 2600);
      else toast(`转码方式：${info.activeLabel}`, 2600);
    } catch (e) {
      renderEncoder();
      toast(`切换转码方式失败：${e.message}`, 4000);
    } finally {
      el.encPop.classList.remove("busy");
    }
  }

  function bindEncoder() {
    if (!el.encBtn || !el.encPop) return;
    el.encBtn.onclick = (e) => {
      e.stopPropagation();
      const open = el.encPop.hidden;
      el.encPop.hidden = !open;
      el.encBtn.setAttribute("aria-expanded", String(open));
      if (open) renderEncoder();
    };
    el.encOptions.onclick = (e) => {
      const b = e.target.closest(".enc-option");
      if (!b || b.disabled) return;
      setEncoderMode(b.dataset.mode);
    };
    document.addEventListener("click", (e) => {
      if (el.encPop.hidden) return;
      if (e.target instanceof Element && e.target.closest(".enc-wrap")) return;
      closeEncoderPop();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !el.encPop.hidden) closeEncoderPop();
    });
  }

  /* ------------------------------- 事件 ----------------------------- */
  function bindVideo() {
    const v = el.video;

    el.bigPlay.onclick = (e) => { e.stopPropagation(); togglePlay(); };
    el.cover.onclick = (e) => { e.stopPropagation(); togglePlay(); };

    v.addEventListener("timeupdate", () => {
      if (S.idx < 0) return;
      updateClock();
      const seg = S.segs[S.idx];
      if (S.playing && S.origin + v.currentTime >= seg.t - 0.4) {
        if (S.idx + 1 < S.segs.length) {
          S.retries = 0;
          startSeg(S.idx + 1, 0, true);
        } else {
          v.pause();
        }
      }
    });

    v.addEventListener("play", () => { S.playing = true; updatePlayBtn(); });
    v.addEventListener("pause", () => { S.playing = false; updatePlayBtn(); });
    v.addEventListener("waiting", () => {
      if (S.playing) loading(S.mode === "stream" ? "转码中…" : "缓冲中…");
    });
    v.addEventListener("playing", () => { ready(); S.retries = 0; });

    v.addEventListener("error", () => {
      if (!v.currentSrc) return;
      const seg = S.segs[S.idx];
      if (!seg) return;
      if (S.retries < 1 && S.mode === "file") {
        // 缓存文件损坏或无法解复用（例如缺少 moov），失效该缓存并回退实时转码
        seg.cached = false;
        S.retries++;
        const off = S.req.i === S.idx ? S.req.off : 0;
        return startSeg(S.idx, off, S.wantPlay);
      }
      if (S.idx + 1 < S.segs.length) {
        S.retries = 0;
        toast("片段无法播放，跳到下一段", 1500);
        startSeg(S.idx + 1, 0, S.wantPlay);
      } else {
        el.msgSpin.classList.add("off");
        el.msgText.textContent = "该片段无法播放";
        if (S.idx === 0) S.retries = 0;
      }
    });

    v.addEventListener("ended", () => { S.playing = false; S.wantPlay = false; updatePlayBtn(); });
  }

  function applyRate(r) {
    S.rate = r;
    el.video.playbackRate = r;
    el.rateSel.value = String(r);
  }

  function bindControls() {
    el.play.onclick = togglePlay;
    el.prev.onclick = goPrev;
    el.next.onclick = goNext;
    el.back10.onclick = () => seekTo(currentAbs() - 10, S.playing);
    el.fwd10.onclick = () => seekTo(currentAbs() + 10, S.playing);

    el.rateSel.addEventListener("change", () => {
      applyRate(Number(el.rateSel.value) || 1);
    });

    el.mute.onclick = () => {
      el.video.muted = !el.video.muted;
      el.mute.textContent = el.video.muted ? "已静音" : "有声";
      el.mute.classList.toggle("on", el.video.muted);
      el.mute.title = el.video.muted ? "已静音，点击开启声音 (M)" : "有声音，点击静音 (M)";
    };

    el.shot.onclick = () => {
      const v = el.video;
      if (!v.videoWidth) return toast("画面还没准备好");
      const c = document.createElement("canvas");
      c.width = v.videoWidth;
      c.height = v.videoHeight;
      c.getContext("2d").drawImage(v, 0, 0);
      const a = document.createElement("a");
      a.download = `${S.date}_${hms(currentAbs()).replace(/:/g, "")}.png`;
      a.href = c.toDataURL("image/png");
      a.click();
      toast("截图已保存");
    };

    el.full.onclick = () => {
      if (document.fullscreenElement) document.exitFullscreen();
      else if (el.player.requestFullscreen) el.player.requestFullscreen();
    };

    el.jump.addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      const t = parseTime(el.jump.value);
      if (t == null) return toast("格式：16:20 或 16:20:30");
      if (!S.segs.length) return toast("先选一个有录像的日期");
      const empty = indexAt(t) < 0;
      seekTo(t, true);
      if (empty) toast(gapStatus(t), 2600);
      el.jump.blur();
    });

    el.refresh.onclick = async () => {
      if (!S.cfg || !S.cfg.root) return openFolderPicker();
      loading("重新扫描…");
      try {
        await api("/api/reindex");
        resetPlayer();
        await pollScan();
        toast("扫描完成");
      } catch (e) {
        toast(`扫描失败：${e.message}`, 4000);
      }
    };

    el.exportBtn.onclick = openExport;

    // 独立页面打开：带上当前日期 hash，独立部署与 /camera/ 代理子路径下都能正确落到回放台
    el.standalone.onclick = () => {
      const url = new URL(location.href);
      url.hash = S.date || "";
      const a = document.createElement("a");
      a.href = url.href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.title = "独立页面打开";
      document.body.appendChild(a);
      a.click();
      a.remove();
      toast("已在新页面打开回放台", 1800);
    };

    el.sideOpen.onclick = () => el.side.classList.add("open");
    el.sideClose.onclick = () => el.side.classList.remove("open");
    el.side.addEventListener("click", (e) => {
      if (e.target.closest(".day") && window.innerWidth <= 900) {
        el.side.classList.remove("open");
      }
    });

    document.addEventListener("keydown", (e) => {
      if (el.mtConfirm && el.mtConfirm.hidden === false) {
        if (e.key === "Escape") closeMtConfirm(false);
        return;
      }
      if (el.fsModal.hidden === false) {
        if (e.key === "Escape") closeFolderPicker();
        return;
      }
      if (el.multiModal && el.multiModal.hidden === false) {
        if (e.key === "Escape") { multiClose(); return; }
        if (e.target && e.target.closest && e.target.closest("input, textarea, select")) return;
        if (e.key === " ") { e.preventDefault(); multiTogglePlay(); return; }
        if (S.multi.sync && e.key === "ArrowLeft") { multiSeekMaster(S.multi.time - 10, true); return; }
        if (S.multi.sync && e.key === "ArrowRight") { multiSeekMaster(S.multi.time + 10, true); return; }
        return;
      }
      if (el.mtModal && el.mtModal.hidden === false) {
        if (e.key === "Escape") closeMaintenance();
        return;
      }
      if (e.target && e.target.closest && e.target.closest("input, textarea, select")) return;
      const k = e.key;
      if (k === " ") { e.preventDefault(); togglePlay(); }
      else if (k === "ArrowLeft") { e.preventDefault(); goPrev(); }
      else if (k === "ArrowRight") { e.preventDefault(); goNext(); }
      else if (k === "j" || k === "J") seekTo(currentAbs() - 10, S.playing);
      else if (k === "l" || k === "L") seekTo(currentAbs() + 10, S.playing);
      else if (k === "f" || k === "F") el.full.click();
      else if (k === "m" || k === "M") el.mute.click();
      else if (/^[1-9]$/.test(k)) {
        const r = Number(k);
        if ([0.5, 1, 2, 4, 8].includes(r)) applyRate(r);
      }
    });

    let rsTimer = null;
    window.addEventListener("resize", () => {
      clearTimeout(rsTimer);
      rsTimer = setTimeout(() => { drawTimeline(); updateZoomUi(); paintCursor(currentAbs()); }, 120);
    });

    window.addEventListener("beforeunload", () => {
      if (S.date) {
        localStorage.setItem(`cam.pos.${S.folder || "default"}.${S.date}`,
          String(Math.round(currentAbs())));
      }
    });
  }

  function parseTime(text) {
    const m = String(text).trim().match(/^(\d{1,2}):?(\d{0,2}):?(\d{0,2})$/);
    if (!m) return null;
    const h = Number(m[1] || 0), mi = Number(m[2] || 0), s = Number(m[3] || 0);
    if (h > 23 || mi > 59 || s > 59) return null;
    return h * 3600 + mi * 60 + s;
  }

  /* ------------------------------- 导出 ----------------------------- */
  function openExport() {
    if (!S.segs.length) return toast("先选一个有录像的日期");
    const cur = currentAbs();
    const mask = document.createElement("div");
    mask.className = "modal-mask";
    mask.innerHTML = `
      <div class="modal">
        <h3>导出为单个 mp4</h3>
        <p class="modal-sub">把 ${esc(S.date)} 指定区间内的所有片段拼接、转码成一个文件。
        区间越大耗时越久，建议一次不超过 1 小时。</p>
        <label>开始 <input id="exFrom" value="${hms(cur)}"></label>
        <label>结束 <input id="exTo" value="${hms(Math.min(DAY - 1, cur + 600))}"></label>
        <div class="modal-act">
          <button class="pill" id="exCancel">取消</button>
          <button class="pill on" id="exGo">开始导出</button>
        </div>
      </div>`;
    document.body.appendChild(mask);

    const close = () => mask.remove();
    mask.addEventListener("click", (e) => { if (e.target === mask) close(); });
    mask.querySelector("#exCancel").onclick = close;
    mask.querySelector("#exGo").onclick = () => {
      const f = parseTime(mask.querySelector("#exFrom").value);
      const t = parseTime(mask.querySelector("#exTo").value);
      if (f == null || t == null) return toast("时间格式不对");
      if (t <= f) return toast("结束时间要晚于开始时间");
      close();
      const a = document.createElement("a");
      a.href = url(`/api/export?date=${S.date}&from=${hm(f)}&to=${hm(t)}`);
      a.download = "";
      document.body.appendChild(a);
      a.click();
      a.remove();
      toast("已开始导出，大区间需要几分钟", 4000);
    };
  }

/* ----------------------------- 录像维护 --------------------------- */
  const MT_LABEL = { compress: "压缩", cleanup: "清理", migrate: "迁移", restore: "恢复", rollback_migration: "回滚迁移" };
  const MT_STATUS = { done: "完成", failed: "失败", cancelled: "已取消" };
  const MT_PLAN_EL = { compress: null, cleanup: null, migrate: null };
  const MT_RUN_EL = { compress: null, cleanup: null, migrate: null };
  const MT_PREVIEW_EL = { compress: null, cleanup: null, migrate: null };

  function initMtEls() {
    MT_PLAN_EL.compress = el.mtCompressPlan;
    MT_PLAN_EL.cleanup = el.mtCleanupPlan;
    MT_PLAN_EL.migrate = el.mtMigratePlan;
    MT_RUN_EL.compress = el.mtCompressRun;
    MT_RUN_EL.cleanup = el.mtCleanupRun;
    MT_RUN_EL.migrate = el.mtMigrateRun;
    MT_PREVIEW_EL.compress = el.mtCompressPreview;
    MT_PREVIEW_EL.cleanup = el.mtCleanupPreview;
    MT_PREVIEW_EL.migrate = el.mtMigratePreview;
  }

  function mtCam() {
    if (S.mt.camera) return S.mt.camera;
    if (S.camCur) return S.camCur;
    return (S.mt.state && S.mt.state.camera) || "";
  }
  function mtStateUrl() {
    const cam = mtCam();
    return "/api/maintenance" + (cam ? `?camera=${encodeURIComponent(cam)}` : "");
  }
  function mtCameraNames(st) {
    const names = [];
    for (const n of ((st && st.cameras) || [])) if (n && !names.includes(n)) names.push(n);
    for (const c of cameraList()) if (c.name && !names.includes(c.name)) names.push(c.name);
    return names;
  }
  function renderMtCameraBar(st) {
    if (!el.mtCameraSelect && !el.mtCamNote) return;
    if (el.mtCamBar) el.mtCamBar.hidden = false;
    const names = mtCameraNames(st);
    const cur = (st && st.camera) || mtCam();
    if (el.mtCameraSelect) {
      el.mtCameraSelect.innerHTML = "";
      if (!names.length) el.mtCameraSelect.add(new Option("未绑定摄像头", ""));
      for (const n of names) el.mtCameraSelect.add(new Option(n, n));
      el.mtCameraSelect.value = names.includes(cur) ? cur : (names[0] || "");
      el.mtCameraSelect.disabled = !names.length;
    }
    if (el.mtCamNote) {
      el.mtCamNote.textContent = cur
        ? `当前只显示并只处理摄像头「${cur}」的录像；三个定时任务按摄像头分别保存、互不影响。`
        : "还没有绑定摄像头；任务会按全部录像处理。请先到「设置绑定目录」确认摄像头归属。";
    }
  }

  function renderMtCompressEncoders(selected) {
    const sel = el.mtCompressEncoder;
    if (!sel) return;
    const keep = selected || sel.value || "auto";
    const enc = S.cfg && S.cfg.encoder;
    const opts = (enc && Array.isArray(enc.options)) ? enc.options : [];
    sel.innerHTML = "";
    sel.add(new Option("自动（优先硬件）", "auto"));
    let seen = { auto: true };
    for (const o of opts) {
      if (!o || !o.value || seen[o.value]) continue;
      seen[o.value] = true;
      const disabled = o.available === false;
      const opt = new Option(`${o.label || o.value}${disabled ? "（不可用）" : ""}`, o.value);
      opt.disabled = disabled;
      sel.add(opt);
    }
    if (!seen.cpu) sel.add(new Option("CPU（兼容性最好，占用 CPU）", "cpu"));
    for (const v of [keep, "auto", "cpu"]) {
      if ([...sel.options].some((o) => o.value === v && !o.disabled)) { sel.value = v; break; }
    }
  }

  function updateMigrateLayout() {
    if (!el.mtMigrateLayout) return;
    const merge = el.mtMigrateMerge && el.mtMigrateMerge.value === "hourly";
    const dt = el.mtMigrateDirTpl ? (el.mtMigrateDirTpl.value.trim() || "{camera}/{date_us}") : "{camera}/{date_us}";
    const nt = el.mtMigrateNameTpl ? (el.mtMigrateNameTpl.value.trim() || "{date_us}_{time}") : "{date_us}_{time}";
    const vars = {
      camera: mtCam() || "摄像头", date: "2026-12-25", date_us: "2026_12_25",
      time: merge ? "14_00_00" : "14_30_00", hour: "14", minute: merge ? "00" : "30",
      second: "00", orig: "2026_12_25_14_30_00", start: "1798170600",
    };
    const sub = (tpl) => tpl.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m)).replace(/\/+/g, "/").replace(/^\/+|\/+$/g, "");
    const d = sub(dt), n = sub(nt);
    const dest = (S.mt.state?.config?.migrate?.dest) || "";
    el.mtMigrateLayout.textContent = `样例：${dest ? dest.replace(/[\\/]+$/, "") + "/" : "<目标>/"}${d ? d + "/" : ""}${n}.mp4`
      + (merge ? "（按小时合并：每小时一个文件）" : "（每个片段一个文件）");
  }

  function mtMsg(text, kind = "") {
    clearTimeout(S.mt.msgTimer);
    if (!text) {
      el.mtMsg.hidden = true;
      el.mtMsg.textContent = "";
      return;
    }
    el.mtMsg.hidden = false;
    el.mtMsg.textContent = text;
    el.mtMsg.className = "mt-msg" + (kind ? ` ${kind}` : "");
    if (kind === "ok") {
      const keep = text;
      S.mt.msgTimer = setTimeout(() => {
        if (el.mtMsg.textContent === keep) el.mtMsg.hidden = true;
      }, 3600);
    }
  }

  function confirmMt({ title, message, okLabel = "确认", danger = false }) {
    return new Promise((resolve) => {
      S.mt.confirmResolve = resolve;
      el.mtConfirmTitle.textContent = title;
      el.mtConfirmBody.textContent = message;
      el.mtConfirmOk.textContent = okLabel;
      el.mtConfirmOk.classList.toggle("danger-pill", !!danger);
      el.mtConfirm.hidden = false;
      setTimeout(() => el.mtConfirmCancel.focus(), 30);
    });
  }

  function closeMtConfirm(result) {
    if (el.mtConfirm.hidden) return;
    el.mtConfirm.hidden = true;
    const r = S.mt.confirmResolve;
    S.mt.confirmResolve = null;
    if (r) r(result);
  }

  function setMtTab(tab, focus = false) {
    if (!["compress", "cleanup", "migrate"].includes(tab)) tab = "compress";
    S.mt.tab = tab;
    el.mtTabs.forEach((btn) => {
      const on = btn.dataset.tab === tab;
      btn.classList.toggle("on", on);
      btn.setAttribute("aria-selected", on ? "true" : "false");
      btn.tabIndex = on ? 0 : -1;
      if (on && focus) btn.focus();
    });
    const panels = { compress: el.mtPanelCompress, cleanup: el.mtPanelCleanup, migrate: el.mtPanelMigrate };
    Object.entries(panels).forEach(([k, p]) => { p.hidden = k !== tab; });
    const body = $("#mtBody");
    if (body) body.scrollTop = 0;
  }

  function renderMtState() {
    const st = S.mt.state;
    const cfg = st && st.config;
    if (!cfg) return;
    const setState = (node, on) => {
      node.textContent = on ? "已开启" : "已关闭";
      node.classList.toggle("on", !!on);
    };
    setState(el.mtCompressState, cfg.compress.enabled);
    setState(el.mtCleanupState, cfg.cleanup.enabled);
    setState(el.mtMigrateState, cfg.migrate.enabled);
    renderMtCameraBar(st);
    el.mtMigrateDest.textContent = cfg.migrate.dest || "未选择";
    el.mtMigrateDest.title = cfg.migrate.dest || "";
    const comp = st.compressed || { count: 0, saved: 0 };
    const camTxt = st.camera ? `摄像头「${st.camera}」` : "";
    const compText = `${camTxt}已压缩记录：${comp.count} 个` + (comp.saved ? ` · 累计省下 ${humanSize(comp.saved)}` : "");
    el.mtCompressMeta.textContent = compText;
    el.mtCompressedMeta.textContent = compText;
    if (el.mtServerTime) {
      const sn = st.server_now;
      el.mtServerTime.textContent = sn
        ? `服务器本地时间：${sn.text}（${sn.tz_name || sn.tz}，${sn.tz}）· 定时任务按此时区执行`
        : "执行时间跟随 NAS 本地时间";
    }
  }

  function updateCleanupModeUi() {
    const del = el.mtCleanupMode && el.mtCleanupMode.value === "delete";
    if (el.mtCleanupTrashRules) el.mtCleanupTrashRules.hidden = del;
    if (el.mtCleanupTip) {
      el.mtCleanupTip.textContent = del
        ? "彻底删除不会进入回收站，无法恢复，但会立即释放磁盘空间；回收站里已有批次仍按上方回收站规则清除。"
        : "移入回收目录不会立即释放空间；回收站满足任意一条规则时才会彻底清除：超过回收站保留天数，或回收站总大小超过上限。";
    }
    if (el.mtCleanupRun) {
      el.mtCleanupRun.textContent = del ? "彻底删除" : "移入回收目录";
    }
  }

  function fillMtForm(st) {
    const cfg = st && st.config;
    if (!cfg) return;
    const c = cfg.compress, cl = cfg.cleanup, m = cfg.migrate;
    el.mtCompressEnabled.checked = !!c.enabled;
    el.mtCompressTime.value = c.time || "02:00";
    el.mtCompressAge.value = String(c.min_age_days);
    el.mtCompressMinMb.value = String(c.min_mb);
    el.mtCompressHeight.value = String(c.height);
    if (![...el.mtCompressHeight.options].some((o) => o.value === String(c.height))) {
      el.mtCompressHeight.add(new Option(`${c.height}p`, String(c.height)));
      el.mtCompressHeight.value = String(c.height);
    }
    el.mtCompressCrf.value = String(c.crf);
    if (![...el.mtCompressCrf.options].some((o) => o.value === String(c.crf))) {
      el.mtCompressCrf.add(new Option(`CRF ${c.crf}`, String(c.crf)));
      el.mtCompressCrf.value = String(c.crf);
    }
    const encWant = c.encoder || "auto";
    renderMtCompressEncoders(encWant);
    if (el.mtCompressEncoder) el.mtCompressEncoder.value = encWant;
    el.mtCleanupEnabled.checked = !!cl.enabled;
    el.mtCleanupTime.value = cl.time || "03:00";
    el.mtCleanupMode.value = cl.mode === "delete" ? "delete" : "recycle";
    el.mtCleanupMaxGb.value = String(Number(cl.max_gb || 0));
    el.mtCleanupKeep.value = String(cl.keep_days);
    el.mtCleanupTrashDays.value = String(cl.trash_days);
    el.mtCleanupTrashMaxGb.value = String(Number(cl.trash_max_gb || 0));
    updateCleanupModeUi();
    el.mtMigrateEnabled.checked = !!m.enabled;
    el.mtMigrateTime.value = m.time || "04:00";
    if (el.mtMigrateMerge) el.mtMigrateMerge.value = m.merge === "hourly" ? "hourly" : "none";
    if (el.mtMigrateDirTpl) el.mtMigrateDirTpl.value = m.dir_template || "{camera}/{date_us}";
    if (el.mtMigrateNameTpl) el.mtMigrateNameTpl.value = m.name_template || "{date_us}_{time}";
    updateMigrateLayout();
    renderMtState();
  }

  function readMtInt(node, label) {
    const v = Number(node.value);
    if (!Number.isFinite(v)) throw new Error(`${label}需为数字`);
    return Math.round(v);
  }

  function readMtPatch(task) {
    if (task === "compress") {
      if (!el.mtCompressTime.value) throw new Error("请填写压缩执行时间");
      return { compress: {
        enabled: el.mtCompressEnabled.checked,
        time: el.mtCompressTime.value,
        min_age_days: readMtInt(el.mtCompressAge, "保留天数阈值"),
        min_mb: readMtInt(el.mtCompressMinMb, "最小文件体积"),
        height: Number(el.mtCompressHeight.value),
        crf: readMtInt(el.mtCompressCrf, "CRF"),
        encoder: (el.mtCompressEncoder && el.mtCompressEncoder.value) || "auto",
      } };
    }
    if (task === "cleanup") {
      if (!el.mtCleanupTime.value) throw new Error("请填写清理执行时间");
      const maxGb = Number(el.mtCleanupMaxGb.value || 0);
      if (!Number.isFinite(maxGb) || maxGb < 0) throw new Error("录像库容量上限需为不小于 0 的数字");
      const trashMaxGb = Number(el.mtCleanupTrashMaxGb.value || 0);
      if (!Number.isFinite(trashMaxGb) || trashMaxGb < 0) throw new Error("回收站容量上限需为不小于 0 的数字");
      return { cleanup: {
        enabled: el.mtCleanupEnabled.checked,
        time: el.mtCleanupTime.value,
        mode: el.mtCleanupMode.value === "delete" ? "delete" : "recycle",
        max_gb: maxGb,
        keep_days: readMtInt(el.mtCleanupKeep, "保留天数"),
        trash_days: readMtInt(el.mtCleanupTrashDays, "回收站保留天数"),
        trash_max_gb: trashMaxGb,
      } };
    }
    if (!el.mtMigrateTime.value) throw new Error("请填写迁移执行时间");
    const dir_template = el.mtMigrateDirTpl ? el.mtMigrateDirTpl.value.trim() : "{camera}/{date_us}";
    const name_template = el.mtMigrateNameTpl ? el.mtMigrateNameTpl.value.trim() : "{date_us}_{time}";
    if (!dir_template) throw new Error("请填写目录模板");
    if (!name_template) throw new Error("请填写文件名模板");
    return { migrate: {
      enabled: el.mtMigrateEnabled.checked,
      time: el.mtMigrateTime.value,
      merge: (el.mtMigrateMerge && el.mtMigrateMerge.value === "hourly") ? "hourly" : "none",
      dir_template, name_template,
    } };
  }

  async function saveMtTask(task) {
    const patch = readMtPatch(task);
    const cam = mtCam();
    const body = cam ? Object.assign({ camera: cam }, patch) : patch;
    const st = await api("/api/maintenance/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    applyMtState(st);
    return st;
  }

  function applyMtState(st) {
    S.mt.state = st;
    renderMtState();
    renderTrash();
    renderMigrations();
    renderHistory();
    renderMtRunning();
    syncMtButtons();
    syncGlobalMtBtn();
  }

  function invalidateMtPlan(task, silent = false) {
    delete S.mt.plans[task];
    renderPlan(task, null);
    if (!silent) mtMsg("设置已修改，请重新预览清单", "ok");
    syncMtButtons();
  }

  async function onMtChange(task) {
    if (task === "migrate" && el.mtMigrateEnabled.checked && !(S.mt.state?.config?.migrate?.dest)) {
      el.mtMigrateEnabled.checked = false;
      mtMsg("请先选择迁移目标目录，再开启每日定时迁移", "err");
      return;
    }
    if (task === "cleanup" && el.mtCleanupEnabled.checked) {
      const del = el.mtCleanupMode.value === "delete";
      const maxGb = Number(el.mtCleanupMaxGb.value || 0);
      const rules = [`摄像头「${mtCam() || "全部"}」中早于 ${el.mtCleanupKeep.value || 30} 天的录像`];
      if (maxGb > 0) rules.push(`该摄像头录像库总大小超过 ${maxGb} GB 后最旧优先补清`);
      const trashDays = el.mtCleanupTrashDays.value || 7;
      const trashMaxGb = Number(el.mtCleanupTrashMaxGb.value || 0);
      const trashRules = [`回收站超过 ${trashDays} 天`];
      if (trashMaxGb > 0) trashRules.push(`回收站总大小超过 ${trashMaxGb} GB`);
      const action = del
        ? `直接彻底删除（不进入回收站，无法恢复，立即释放空间）`
        : `移入回收目录（可在回收站按批次恢复，不会立即释放空间），回收站满足任意一条即彻底清除：${trashRules.join(" 或 ")}`;
      const ok = await confirmMt({
        title: `开启摄像头「${mtCam() || "全部"}」的每日定时清理？`,
        message: `开启后每天 ${el.mtCleanupTime.value || "03:00"} 只清理摄像头「${mtCam() || "全部"}」的录像，满足任意一条即执行：${rules.join(" 或 ")}。\n处理方式：${action}。\n可随时关闭定时清理，不影响其他摄像头。`,
        okLabel: "开启",
        danger: true,
      });
      if (!ok) {
        fillMtForm(S.mt.state);
        return;
      }
    }
    if (task === "migrate" && el.mtMigrateEnabled.checked) {
      const dest = S.mt.state?.config?.migrate?.dest || "";
      const mergeTxt = el.mtMigrateMerge && el.mtMigrateMerge.value === "hourly" ? "按小时合并成一个文件" : "不合并，每个片段一个文件";
      const dirTpl = (el.mtMigrateDirTpl && el.mtMigrateDirTpl.value.trim()) || "{camera}/{date_us}";
      const nameTpl = (el.mtMigrateNameTpl && el.mtMigrateNameTpl.value.trim()) || "{date_us}_{time}";
      const ok = await confirmMt({
        title: `开启摄像头「${mtCam() || "全部"}」的每日定时迁移？`,
        message: `开启后每天 ${el.mtMigrateTime.value || "04:00"} 只迁移摄像头「${mtCam() || "全部"}」在活动目录里的旧录像到：\n${dest}\n目录模板：${dirTpl}\n文件名模板：${nameTpl}.mp4\n文件合并：${mergeTxt}\n逐个复制并校验 SHA-256 后才删除源文件；完成后原目录继续作为活动目录，目标目录关联进来合并显示；失败自动回滚。不影响其他摄像头。`,
        okLabel: "开启",
      });
      if (!ok) {
        fillMtForm(S.mt.state);
        return;
      }
    }
    try {
      await saveMtTask(task);
      fillMtForm(S.mt.state);
      invalidateMtPlan(task);
      mtMsg("设置已保存", "ok");
    } catch (e) {
      fillMtForm(S.mt.state);
      mtMsg(`保存失败：${e.message}`, "err");
    }
  }

  async function previewMt(task) {
    if (S.mt.previewing) return;
    mtMsg("");
    S.mt.previewing = task;
    syncMtButtons();
    try {
      await saveMtTask(task);
      const plan = await api("/api/maintenance/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ task, camera: mtCam() }),
      });
      S.mt.plans[task] = plan;
      S.mt.planCam = plan.camera || mtCam();
      renderPlan(task, plan);
      if (!plan.summary.files) mtMsg("没有符合条件的片段", "ok");
      else if (task === "migrate" && plan.summary.conflicts) mtMsg("目标路径存在冲突（同名文件或模板生成了重复文件名），请先调整", "err");
      else mtMsg("清单已生成，确认后才会执行", "ok");
    } catch (e) {
      delete S.mt.plans[task];
      renderPlan(task, null);
      mtMsg(`预览失败：${e.message}`, "err");
    } finally {
      S.mt.previewing = null;
      syncMtButtons();
    }
  }

  function planSummaryLines(task, plan) {
    const s = plan.summary || {};
    const camTxt = s.camera ? `摄像头「${s.camera}」· ` : "";
    if (task === "compress") {
      const enc = s.encoder_label || s.encoder || "";
      const est = s.est_saved_bytes > 0
        ? ` · 预计可省约 ${humanSize(s.est_saved_bytes)}（压缩率约 ${s.est_saved_pct}%，压缩后约 ${humanSize(s.est_after_bytes || 0)}）`
        : (s.files ? " · 预计压缩后体积不会明显变小" : "");
      return {
        title: `${camTxt}将压缩 ${s.files} 个未压缩片段`,
        meta: `共 ${humanSize(s.bytes || 0)}${est} · 早于 ${s.min_age_days} 天 · ${s.height}p / CRF ${s.crf} · 硬件编码：${enc}`,
      };
    }
    if (task === "cleanup") {
      const del = s.mode === "delete";
      const rules = [`早于 ${s.keep_days} 天`];
      if (s.max_gb > 0) rules.push(`当前摄像头录像库超过 ${s.max_gb} GB 时最旧优先补清`);
      const trashRule = s.trash_max_gb > 0
        ? `回收站超过 ${s.trash_days} 天或超过 ${s.trash_max_gb} GB（任一条件）`
        : `回收站超过 ${s.trash_days} 天`;
      const tail = del ? "直接彻底删除" : `移入回收目录 · ${trashRule}时彻底清除`;
      return {
        title: `${camTxt}${del ? "将彻底删除" : "将移入回收目录"} ${s.files} 个片段`,
        meta: `共 ${humanSize(s.bytes || 0)} · 满足任意一条：${rules.join(" / ")} · 清理前 ${humanSize(s.total_bytes || 0)} → 清理后 ${humanSize(s.remaining_bytes || 0)} · ${tail}`,
      };
    }
    const skipped = s.skipped_recent ? ` · 已跳过最近写入 ${s.skipped_recent} 个` : "";
    const merge = s.merge === "hourly" ? ` · 按小时合并为 ${s.outputs != null ? s.outputs : "?"} 个文件` : " · 不合并";
    const tpl = s.dir_template ? ` · 规则 ${s.dir_template}/${s.name_template}.mp4` : "";
    return { title: `${camTxt}将迁移 ${s.files} 个片段`, meta: `共 ${humanSize(s.bytes || 0)}${merge} · 目标 ${s.dest || ""}${tpl}${skipped}` };
  }

  function renderPlan(task, plan) {
    const box = MT_PLAN_EL[task];
    if (!box) return;
    const runBtn = MT_RUN_EL[task];
    if (!plan) {
      box.innerHTML = "";
      if (runBtn) runBtn.disabled = true;
      return;
    }
    const s = plan.summary || {};
    const head = planSummaryLines(task, plan);
    const trashPurge = (task === "cleanup" && s.trash_purge) || { batches: 0, files: 0, bytes: 0 };
    const hasWork = !!(s.files || (task === "cleanup" && trashPurge.batches > 0));
    let html = `<div class="mt-plan-head"><b>${esc(head.title)}</b><span>${esc(head.meta)}</span></div>`;
    if (task === "compress" && s.files > 0) {
      const enc = s.encoder_label || s.encoder || "";
      const probeNote = s.probed < s.files ? `（已探测 ${s.probed}/${s.files} 个文件，其余按常见 2304×1296 分辨率估算）` : `（已探测全部 ${s.files} 个文件）`;
      html += `<div class="mt-plan-tip mt-plan-est"><b>压缩收益预估：</b>当前 ${s.files} 个未压缩片段共 ${humanSize(s.bytes || 0)}，压缩后约 ${humanSize(s.est_after_bytes || 0)}，预计节省约 ${humanSize(s.est_saved_bytes || 0)}，压缩率约 ${s.est_saved_pct || 0}%（体积降到原来的 ${s.est_after_pct || 0}%）。编码器：${esc(enc)}${s.encoder_note ? `（${esc(s.encoder_note)}）` : ""}${probeNote}。</div>`;
      if (s.note) html += `<div class="mt-plan-note">${esc(s.note)}</div>`;
    }
    if (task === "cleanup") {
      const del = s.mode === "delete";
      if (del) {
        html += `<div class="mt-plan-warn">彻底删除不会进入回收站，删除后无法恢复，但会立即释放磁盘空间。</div>`;
      } else {
        html += `<div class="mt-plan-tip">移入回收目录不会立即释放磁盘空间；回收站超过保留天数或大小上限后才会彻底清除，清理前可在下方回收站按批次恢复。</div>`;
      }
      if (trashPurge.batches > 0) {
        html += `<div class="mt-plan-tip">本次还会彻底清除回收站中的 ${trashPurge.batches} 个批次（${trashPurge.files || 0} 个片段，${humanSize(trashPurge.bytes || 0)}）：回收站超过 ${s.trash_days} 天${s.trash_max_gb > 0 ? `或超过 ${s.trash_max_gb} GB` : ""}，满足任意一条即按最旧批次优先清除。</div>`;
      }
      const hint = s.compress_hint || {};
      if (hint.files > 0) {
        html += `<div class="mt-plan-tip mt-plan-compress">检测到 ${hint.files} 个尚未压缩的大文件（合计 ${humanSize(hint.bytes || 0)}），可先到「定时压缩」处理，通常能在少删录像的前提下腾出空间。<button class="pill" type="button" data-goto-compress>去压缩</button><span class="mt-plan-note">仅手动预览提示；定时清理不会提醒压缩。</span></div>`;
      }
    }
    if (task === "migrate" && s.skipped_recent > 0) {
      html += `<div class="mt-plan-tip">最近 2 分钟内仍在写入的 ${s.skipped_recent} 个文件已自动跳过，避免影响摄像头录像；下次迁移时会再处理。</div>`;
    }
    if (task === "migrate" && s.files > 0) {
      const layout = s.dir_template ? `${s.dir_template}/${s.name_template}.mp4` : (s.layout || "");
      html += `<div class="mt-plan-tip">归档规则：<code>${esc(layout)}</code> · ${s.merge === "hourly"
        ? `按小时合并：${s.files} 个片段将合并为 ${s.outputs != null ? s.outputs : "?"} 个文件（合并期间会核对源文件未被改写，失败回退重编码，校验可播放后才替换源文件）`
        : "不合并：每个片段生成一个文件，逐个复制并校验 SHA-256 后才删除源文件"}。</div>`;
    }
    if (task === "migrate" && s.conflicts) {
      html += `<div class="mt-plan-warn">有 ${s.conflicts} 个输出目标存在冲突：目标目录已有同名文件，或当前模板让多个片段映射到同一路径。为避免覆盖不会开始迁移，请更换目标目录或调整目录/文件名模板。</div>`;
    }
    if (!hasWork) {
      const empty = task === "compress" ? "没有待压缩的新片段（可能已压缩、未达体积阈值或还不够旧）"
        : task === "cleanup" ? "没有符合保留天数或容量上限的录像，回收站也没有需要清除的批次（最近 2 分钟内写入的文件会自动跳过）"
          : "当前活动录像目录里没有可迁移的旧片段";
      html += `<div class="mt-empty">${empty}</div>`;
    } else if (!s.files) {
      html += `<div class="mt-empty">没有需要新清理的录像，本次只清除回收站中满足规则的批次。</div>`;
    } else {
      const list = (plan.items || []).slice(0, 80).map((it) => {
        let dest = "";
        if (task === "migrate") {
          const cls = it.conflict ? " warn" : "";
          dest = `<div class="mt-item-dest${cls}">→ ${esc(it.dest_rel)}${s.merge === "hourly" ? "（按小时合并）" : ""}${it.conflict ? "（目标冲突：同名或模板重复）" : ""}</div>`;
        } else if (task === "compress" && it.est_after != null) {
          const dims = (it.width && it.height) ? `${it.width}×${it.height}` : "分辨率未探测";
          const vcodec = it.vcodec ? ` · ${esc(it.vcodec)}` : "";
          const dur = it.dur ? ` · ${Math.round(it.dur)} 秒` : "";
          const est = it.est_ratio > 0
            ? `预计压缩后 ${humanSize(it.est_after)}，省 ${humanSize(it.est_saved)}（压缩率 ${it.est_ratio}%）`
            : "预计压缩后不会更小（会保持原样）";
          dest = `<div class="mt-item-dest">${dims}${vcodec}${dur} · ${est}</div>`;
        }
        return `<div class="mt-item">
          <div class="mt-item-name" title="${esc(it.rel)}">${esc(it.rel)}</div>
          <div class="mt-item-meta">${esc(it.day)} · ${humanSize(it.size || 0)}</div>
          ${dest}
        </div>`;
      }).join("");
      html += `<div class="mt-plan-list">${list}`;
      const hidden = (s.files || 0) - Math.min(80, (plan.items || []).length);
      if (hidden > 0) {
        html += `<div class="mt-empty">还有 ${hidden} 个片段未在预览中列出</div>`;
      }
      html += `</div>`;
    }
    box.innerHTML = html;
    const goComp = box.querySelector("[data-goto-compress]");
    if (goComp) goComp.onclick = () => setMtTab("compress");
    if (runBtn) runBtn.disabled = !hasWork || (task === "migrate" && !!s.conflicts);
    syncMtButtons();
  }

  async function runMt(task) {
    const plan = S.mt.plans[task];
    if (!plan) return;
    const s = plan.summary || {};
    const trashPurge = (task === "cleanup" && s.trash_purge) || { batches: 0, files: 0, bytes: 0 };
    const hasWork = !!(s.files || (task === "cleanup" && trashPurge.batches > 0));
    if (!hasWork) return;
    if (task === "compress") {
      const estLine = s.est_saved_bytes > 0
        ? `\n预计可节省约 ${humanSize(s.est_saved_bytes)}（压缩率约 ${s.est_saved_pct}%），压缩后约 ${humanSize(s.est_after_bytes || 0)}。`
        : "";
      const ok = await confirmMt({
        title: `开始压缩摄像头「${s.camera || mtCam() || "全部"}」的录像？`,
        message: `将压缩 ${s.files} 个未压缩片段，共 ${humanSize(s.bytes || 0)}。${estLine}\n编码器：${s.encoder_label || s.encoder || "CPU"}${s.encoder_note ? `（${s.encoder_note}）` : ""}。\n压缩会先写临时文件，校验完整后替换原文件，保留原文件名与时间戳；压缩后没变小的文件保持原样；硬件编码失败时自动回退 CPU。执行期间建议暂停回放。`,
        okLabel: "开始压缩",
      });
      if (!ok) return;
    } else if (task === "cleanup") {
      const del = s.mode === "delete";
      const camLabel = s.camera || mtCam() || "全部";
      const rules = [`摄像头「${camLabel}」中早于 ${s.keep_days} 天`];
      if (s.max_gb > 0) rules.push(`该摄像头录像库总大小超过 ${s.max_gb} GB`);
      const trashRules = [`回收站超过 ${s.trash_days} 天`];
      if (s.trash_max_gb > 0) trashRules.push(`回收站总大小超过 ${s.trash_max_gb} GB`);
      const lines = [];
      if (s.files > 0 && del) {
        lines.push(`将直接彻底删除 ${s.files} 个片段（共 ${humanSize(s.bytes || 0)}），命中规则（满足任意一条）：${rules.join(" 或 ")}。`);
        lines.push("彻底删除不会进入回收站，无法恢复，但会立即释放磁盘空间。");
      } else if (s.files > 0) {
        lines.push(`将把 ${s.files} 个片段（共 ${humanSize(s.bytes || 0)}）移入回收目录，命中规则（满足任意一条）：${rules.join(" 或 ")}。`);
        lines.push(`回收目录位于 ${s.recycle || ".cam-viewer-recycle"}；移入回收目录不会立即释放磁盘空间，可在下方回收站按批次恢复。`);
      }
      if (trashPurge.batches > 0) {
        lines.push(`同时将彻底清除回收站中的 ${trashPurge.batches} 个批次（${trashPurge.files || 0} 个片段，共 ${humanSize(trashPurge.bytes || 0)}），命中回收站规则（满足任意一条）：${trashRules.join(" 或 ")}，按最旧批次优先，清除后无法恢复。`);
      }
      const ok = await confirmMt({
        title: s.files > 0 ? (del ? "彻底删除这些录像？" : "移入回收目录？") : "彻底清除回收站批次？",
        message: lines.join("\n"),
        okLabel: s.files > 0 ? (del ? "彻底删除" : "移入回收目录") : "清除回收站批次",
        danger: true,
      });
      if (!ok) return;
    } else {
      const mergeTxt = s.merge === "hourly"
        ? `按小时合并为 ${s.outputs != null ? s.outputs : "?"} 个文件`
        : "不合并，每个片段一个文件";
      const ok = await confirmMt({
        title: `开始迁移摄像头「${s.camera || mtCam() || "全部"}」的录像？`,
        message: `将把 ${s.files} 个片段（共 ${humanSize(s.bytes || 0)}）归档到：\n${s.dest || ""}\n归档规则：${s.dir_template || "{camera}/{date_us}"}/${s.name_template || "{date_us}_{time}"}.mp4\n文件合并：${mergeTxt}。\n${s.merge === "hourly"
          ? "合并期间会核对源文件未被改写，合并后校验可播放并核对源文件未变化才替换；失败或取消会自动回滚到原目录。"
          : "逐个复制并校验 SHA-256 后才删除源文件；失败或取消会自动回滚。"}\n完成后原目录继续作为活动目录，新目录关联进来合并显示。`,
        okLabel: "开始迁移",
      });
      if (!ok) return;
    }
    try {
      mtMsg("");
      const job = await api("/api/maintenance/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ task, plan_id: plan.id, confirm: true }),
      });
      delete S.mt.plans[task];
      renderPlan(task, null);
      if (S.mt.state) S.mt.state.running = job;
      renderMtRunning();
      syncMtButtons();
      toast(`已开始${MT_LABEL[task] || task}，正在后台执行，可在「录像维护」查看进度`, 4500);
      if (!S.mt.timer && S.mt.open) S.mt.timer = setInterval(pollMt, 1500);
    } catch (e) {
      mtMsg(`启动失败：${e.message}`, "err");
    }
  }

  async function cancelMt() {
    try {
      await api("/api/maintenance/cancel", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
      });
      if (S.mt.state && S.mt.state.running) {
        S.mt.state.running.cancel_requested = true;
        el.mtCancel.disabled = true;
        el.mtCancel.textContent = "取消中…";
      }
    } catch (e) {
      mtMsg(`取消失败：${e.message}`, "err");
    }
  }

  function renderMtRunning() {
    const r = S.mt.state && S.mt.state.running;
    if (!r) {
      el.mtRunning.hidden = true;
      el.mtCancel.disabled = false;
      el.mtCancel.textContent = "取消任务";
      return;
    }
    el.mtRunning.hidden = false;
    const label = MT_LABEL[r.task] || r.task;
    el.mtRunTitle.textContent = `正在${label}…`;
    let ratio = 0;
    if (r.task === "migrate" || r.task === "rollback_migration") {
      if (r.bytes_total > 0) ratio = (r.bytes_done || 0) / r.bytes_total;
      else if (r.total > 0) ratio = (r.done || 0) / r.total;
    } else if (r.total > 0) {
      ratio = (r.done || 0) / r.total;
    }
    ratio = Math.max(0, Math.min(1, ratio));
    const pct = Math.round(ratio * 100);
    el.mtRunPct.textContent = `${pct}%`;
    el.mtRunBar.style.width = `${pct}%`;
    el.mtRunProgress.setAttribute("aria-valuenow", String(pct));
    const counts = r.total ? `已处理 ${r.done || 0}/${r.total}` : "正在准备";
    let extra = "";
    if (r.saved_bytes) extra = ` · 已省下 ${humanSize(r.saved_bytes)}`;
    if (r.bytes_total && (r.task === "migrate" || r.task === "rollback_migration")) {
      extra += ` · ${humanSize(r.bytes_done || 0)} / ${humanSize(r.bytes_total)}`;
    }
    if (r.task === "cleanup" && r.bytes_total && !extra) {
      extra = ` · ${humanSize(r.bytes_done || 0)} / ${humanSize(r.bytes_total)}`;
    }
    const cur = r.current ? `正在处理 ${r.current} · ` : "";
    el.mtRunText.textContent = `${cur}${counts}${extra}` + (r.cancel_requested ? " · 正在取消…" : "");
    el.mtCancel.disabled = !!r.cancel_requested;
    el.mtCancel.textContent = r.cancel_requested ? "取消中…" : "取消任务";
    syncGlobalMtBtn();
  }

  function syncGlobalMtBtn() {
    const running = !!(S.mt.globalRunning || (S.mt.state && S.mt.state.running));
    if (el.mtBtn) {
      el.mtBtn.classList.toggle("mt-busy", running);
      el.mtBtn.title = running ? "录像维护任务执行中，点击查看进度" : "录像维护（压缩 / 清理 / 迁移）";
      el.mtBtn.setAttribute("aria-label", running ? "录像维护任务执行中" : "录像维护");
    }
    if (el.mtBtnSide) el.mtBtnSide.textContent = running ? "录像维护 · 执行中" : "录像维护";
  }

  async function pollMtGlobal() {
    if (S.mt.open || S.mt.pollBusy || S.busy) return;
    try {
      const st = await api("/api/maintenance");
      const was = !!S.mt.globalRunning;
      const now = !!st.running;
      S.mt.globalRunning = st.running;
      if (!S.mt.open) {
        S.mt.state = st;
        syncGlobalMtBtn();
      }
      if (!was && now) {
        toast(`后台正在执行${MT_LABEL[st.running.task] || "维护"}，可在「录像维护」查看进度`, 5000);
      } else if (was && !now) {
        const h = (st.history || [])[0];
        if (h && h.id !== S.mt.lastFinished) {
          S.mt.lastFinished = h.id;
          const msg = h.status === "failed"
            ? `维护失败：${h.error || "未知错误"}`
            : h.status === "cancelled" ? "维护已取消" : `维护完成：${historySummary(h)}`;
          toast(msg, 5000);
        }
      }
    } catch (_) {}
  }

  function renderTrash() {
    const st = S.mt.state;
    const tr = (st && st.trash) || { batches: [], files: 0, bytes: 0, keep_days: 7, max_gb: 0 };
    const trMax = Number(tr.max_gb || 0);
    el.mtTrashMeta.textContent = `${tr.files || 0} 个 · ${humanSize(tr.bytes || 0)} · 保留 ${tr.keep_days || 7} 天${trMax > 0 ? ` / 上限 ${trMax} GB` : ""}（满足任意一条即彻底清除）`;
    const list = tr.batches || [];
    if (!list.length) {
      el.mtTrashList.innerHTML = `<div class="mt-empty">回收站为空</div>`;
      return;
    }
    el.mtTrashList.innerHTML = list.map((b) => `
      <div class="mt-list-item">
        <div class="mt-list-main">
          <div class="mt-list-title">${esc(shortTime(b.created))} · ${b.files} 个 · ${humanSize(b.bytes || 0)}</div>
          <div class="mt-list-sub">批次 ${esc(b.id)}</div>
        </div>
        <div class="mt-list-act"><button class="pill" type="button" data-restore="${esc(b.id)}">恢复</button></div>
      </div>`).join("");
    el.mtTrashList.querySelectorAll("[data-restore]").forEach((btn) => {
      btn.onclick = () => restoreBatch(btn.dataset.restore);
    });
    syncMtButtons();
  }

  async function restoreBatch(batch) {
    const b = ((S.mt.state?.trash?.batches) || []).find((x) => x.id === batch);
    const desc = b ? `将把 ${b.files} 个片段（${humanSize(b.bytes || 0)}）从回收目录恢复回原位置。` : "恢复这个回收批次？";
    const ok = await confirmMt({
      title: "恢复回收批次？",
      message: desc + "\n若原位置已经出现同名文件，本次恢复会被拒绝，不会覆盖任何文件。",
      okLabel: "恢复",
    });
    if (!ok) return;
    try {
      mtMsg("");
      const job = await api("/api/maintenance/restore", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ batch }),
      });
      if (S.mt.state) S.mt.state.running = job;
      renderMtRunning();
      syncMtButtons();
      if (!S.mt.timer && S.mt.open) S.mt.timer = setInterval(pollMt, 1500);
    } catch (e) {
      mtMsg(`恢复失败：${e.message}`, "err");
    }
  }

  function renderMigrations() {
    const list = (S.mt.state && S.mt.state.migrations) || [];
    if (!list.length) {
      el.mtMigrateList.innerHTML = `<div class="mt-empty">还没有迁移记录</div>`;
      return;
    }
    const statusText = (s) => ({
      done: "已完成", rolled_back: "已回滚", rollback_partial: "回滚中断",
      rollback_failed: "自动回滚失败", running: "进行中", failed: "失败",
    }[s] || s);
    el.mtMigrateList.innerHTML = list.slice(0, 8).map((m) => {
      const stTxt = statusText(m.status);
      const cls = m.status === "done" ? "ok" : (m.status === "rolled_back" ? "warn" : "fail");
      const sub = `${m.files} 个 · ${humanSize(m.bytes || 0)}${m.merge === "hourly" ? " · 按小时合并" : ""}<br>${esc(m.source_root)} → ${esc(m.dest_root)}${m.error ? `<br><span class="mt-status fail">${esc(m.error)}</span>` : ""}`;
      const act = m.can_rollback
        ? `<div class="mt-list-act"><button class="pill" type="button" data-rollback="${esc(m.id)}">回滚</button></div>`
        : `<div class="mt-list-act"><span class="mt-status ${cls}">${esc(stTxt)}</span></div>`;
      return `<div class="mt-list-item">
        <div class="mt-list-main">
          <div class="mt-list-title">${esc(shortTime(m.created))}</div>
          <div class="mt-list-sub">${sub}</div>
        </div>
        ${act}
      </div>`;
    }).join("");
    el.mtMigrateList.querySelectorAll("[data-rollback]").forEach((btn) => {
      btn.onclick = () => rollbackMigration(btn.dataset.rollback);
    });
    syncMtButtons();
  }

  async function rollbackMigration(id) {
    const m = ((S.mt.state?.migrations) || []).find((x) => x.id === id);
    const ok = await confirmMt({
      title: "回滚这次迁移？",
      message: `将把 ${m ? m.files : "全部"} 个片段从“${m ? m.dest_root : "目标目录"}”复制回“${m ? m.source_root : "原目录"}”，逐个校验 SHA-256 后删除目标副本，并解除目标目录的关联。`,
      okLabel: "回滚迁移",
    });
    if (!ok) return;
    try {
      mtMsg("");
      const job = await api("/api/maintenance/rollback", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id }),
      });
      if (S.mt.state) S.mt.state.running = job;
      renderMtRunning();
      syncMtButtons();
      if (!S.mt.timer && S.mt.open) S.mt.timer = setInterval(pollMt, 1500);
    } catch (e) {
      mtMsg(`回滚失败：${e.message}`, "err");
    }
  }

  function historySummary(h) {
    const s = h.summary || {};
    if (h.task === "compress") return `压缩 ${s.compressed || 0} 个，跳过 ${s.skipped || 0} 个，失败 ${s.failed || 0} 个，省下 ${humanSize(s.saved || 0)}${s.encoder ? `（${s.encoder}）` : ""}`;
    if (h.task === "cleanup") {
      if (s.mode === "delete") return `彻底删除 ${s.deleted || 0} 个，释放 ${humanSize(s.freed || s.bytes || 0)}`;
      return `移入回收目录 ${s.moved != null ? s.moved : (s.files || 0)} 个，彻底清除过期 ${((s.purged || {}).files) || 0} 个`;
    }
    if (h.task === "migrate") return `已归档 ${s.files || 0} 个片段到 ${s.dest || "新目录"}${s.merge === "hourly" ? `（按小时合并为 ${s.outputs || 0} 个文件）` : ""}（原目录保持活动）`;
    if (h.task === "restore") return `已恢复 ${s.files || 0} 个`;
    if (h.task === "rollback_migration") return `已回滚 ${s.files || 0} 个并解除归档目录关联`;
    return `${h.files || 0} 个`;
  }

  function renderHistory() {
    const hist = (S.mt.state && S.mt.state.history) || [];
    if (!hist.length) {
      el.mtHistory.innerHTML = `<div class="mt-empty">还没有维护操作记录</div>`;
      return;
    }
    el.mtHistory.innerHTML = hist.slice(0, 8).map((h) => {
      const stTxt = MT_STATUS[h.status] || h.status;
      const cls = h.status === "done" ? "ok" : (h.status === "cancelled" ? "warn" : "fail");
      const when = shortTime(h.finished || h.started);
      const sum = h.status === "failed" && h.error ? h.error : historySummary(h);
      return `<div class="mt-list-item">
        <div class="mt-list-main">
          <div class="mt-list-title">${esc(MT_LABEL[h.task] || h.task)}${h.camera ? ` · ${esc(h.camera)}` : ""} · ${h.manual ? "手动" : "定时"} · ${when}</div>
          <div class="mt-list-sub">${esc(sum)}</div>
        </div>
        <div class="mt-list-act"><span class="mt-status ${cls}">${esc(stTxt)}</span></div>
      </div>`;
    }).join("");
  }

  function syncMtButtons() {
    if (!el.mtModal) return;
    const busy = !!(S.mt.state && S.mt.state.running) || !!S.mt.previewing;
    el.mtModal.querySelectorAll(".mt-field input, .mt-field select, .switch input, #mtMigratePick").forEach((n) => {
      n.disabled = busy;
    });
    ["compress", "cleanup", "migrate"].forEach((task) => {
      const p = MT_PREVIEW_EL[task], r = MT_RUN_EL[task];
      if (p) p.disabled = busy;
      if (r) {
        const plan = S.mt.plans[task];
        const trashOnly = task === "cleanup" && plan && plan.summary && plan.summary.trash_purge
          && plan.summary.trash_purge.batches > 0;
        const bad = !plan || !((plan.summary && plan.summary.files) || trashOnly) || (task === "migrate" && !!plan.summary.conflicts);
        r.disabled = busy || bad;
      }
    });
    el.mtTrashList.querySelectorAll("button").forEach((b) => { b.disabled = busy; });
    el.mtMigrateList.querySelectorAll("button").forEach((b) => { b.disabled = busy; });
    if (el.mtCameraSelect) el.mtCameraSelect.disabled = busy || !mtCameraNames(S.mt.state).length;
    el.mtCancel.disabled = busy ? !!(S.mt.state?.running?.cancel_requested) : false;
  }

  async function pollMt() {
    if (!S.mt.open || S.mt.pollBusy) return;
    S.mt.pollBusy = true;
    const prev = S.mt.state;
    const prevRunning = !!prev?.running;
    try {
      const st = await api(mtStateUrl());
      S.mt.globalRunning = st.running;
      const nowRunning = !!st.running;
      applyMtState(st);
      if (prevRunning && !nowRunning) {
        S.mt.plans = {};
        ["compress", "cleanup", "migrate"].forEach((t) => renderPlan(t, null));
        fillMtForm(st);
        const h = (st.history || [])[0];
        if (h && h.id !== S.mt.lastFinished) {
          S.mt.lastFinished = h.id;
          const msg = h.status === "failed"
            ? `${MT_LABEL[h.task] || h.task}失败：${h.error || "未知错误"}`
            : h.status === "cancelled"
              ? `${MT_LABEL[h.task] || h.task}已取消`
              : `${MT_LABEL[h.task] || h.task}完成：${historySummary(h)}`;
          mtMsg(msg, h.status === "failed" ? "err" : "ok");
        }
        await reloadAfterMaintenance();
      }
    } catch (e) {
      if (S.mt.open) mtMsg(`读取维护状态失败：${e.message}`, "err");
    } finally {
      S.mt.pollBusy = false;
      syncMtButtons();
    }
  }

  async function refreshMt(fillForm = false) {
    try {
      const st = await api(mtStateUrl());
      applyMtState(st);
      if (fillForm) fillMtForm(st);
      // 预览计划已不在服务端状态里；切了摄像头就丢弃旧摄像头的预览，否则保留尚未执行的预览
      if (S.mt.planCam && st.camera !== S.mt.planCam) {
        S.mt.plans = {};
        ["compress", "cleanup", "migrate"].forEach((t) => renderPlan(t, null));
      }
      S.mt.planCam = st.camera || "";
      ["compress", "cleanup", "migrate"].forEach((task) => {
        if (S.mt.plans[task]) renderPlan(task, S.mt.plans[task]);
      });
      return st;
    } catch (e) {
      mtMsg(`读取维护状态失败：${e.message}`, "err");
      return null;
    }
  }

  async function reloadAfterMaintenance() {
    try {
      S.cfg = await api("/api/config");
      renderStats();
      renderMtState();
      if (!S.cfg.root) return;
      if (S.cfg.scanning) { await pollScan(); return; }
      resetPlayer();
      await loadDays();
      if (multiActive()) await multiReloadDay();
    } catch (e) {
      toast(`刷新录像库失败：${e.message}`, 4000);
    }
  }

  /* ------------------------- 目录与摄像头设置 ------------------------ */
  function camMsg(text, kind = "") {
    clearTimeout(S.cam.msgTimer);
    if (!el.camMsg) return;
    if (!text) {
      el.camMsg.hidden = true;
      el.camMsg.textContent = "";
      return;
    }
    el.camMsg.hidden = false;
    el.camMsg.textContent = text;
    el.camMsg.className = "cam-msg" + (kind ? ` ${kind}` : "");
    if (kind === "ok") {
      const keep = text;
      S.cam.msgTimer = setTimeout(() => {
        if (el.camMsg && el.camMsg.textContent === keep) el.camMsg.hidden = true;
      }, 5000);
    }
  }

  function camBusy() {
    return !!(S.cam.loading || S.cam.saving || S.cam.scanning);
  }

  function syncCamButtons() {
    if (!el.camModal) return;
    const busy = camBusy();
    const folders = (S.cam.data && S.cam.data.folders) || [];
    if (el.camSave) el.camSave.disabled = busy || !folders.length;
    if (el.camAddRoot) el.camAddRoot.disabled = busy;
    if (el.camRescan) el.camRescan.disabled = busy;
    if (el.camCancel) el.camCancel.disabled = S.cam.saving;
    el.camFolders.querySelectorAll("input,button").forEach((n) => { n.disabled = busy; });
    el.camRoots.querySelectorAll("button").forEach((n) => { n.disabled = busy; });
    if (el.camHint) {
      el.camHint.textContent = S.cam.saving ? "正在保存并重新扫描录像库…"
        : S.cam.scanning || S.cam.loading ? "正在扫描录像目录…"
        : S.cam.dirty ? "有未保存的修改，点「保存绑定」后生效"
        : folders.length ? "检查每个文件夹的摄像头名称，确认无误后点「保存绑定」"
        : "还没有扫描到摄像头文件夹";
    }
  }

  function camRenderScanning() {
    if (el.camRoots) el.camRoots.innerHTML = `<div class="cam-empty">正在扫描已授权的录像目录…</div>`;
    if (el.camFolders) el.camFolders.innerHTML = `<div class="cam-empty">扫描完成后会列出每个含录像的文件夹，请稍候…</div>`;
    if (el.camPreview) el.camPreview.innerHTML = "";
    if (el.camSummary) el.camSummary.textContent = "扫描中…";
    syncCamButtons();
  }

  function camUpdatePreview() {
    const data = S.cam.data;
    if (!data || !el.camPreview) return;
    const groups = new Map();
    for (const f of (data.folders || [])) {
      const name = String(f.camera || "").trim() || f.detected || "default";
      if (!groups.has(name)) groups.set(name, []);
      groups.get(name).push(f);
    }
    if (el.camSummary) {
      el.camSummary.textContent = `${(data.folders || []).length} 个文件夹 · ${groups.size} 个摄像头`;
    }
    if (!groups.size) {
      el.camPreview.innerHTML = `<div class="cam-empty">保存并扫描后，这里会显示每个摄像头合并了哪些文件夹。</div>`;
      return;
    }
    el.camPreview.innerHTML = [...groups.entries()].map(([name, items]) =>
      `<span class="cam-chip${items.length > 1 ? " merged" : ""}"><b>${esc(name)}</b>${items.length > 1
        ? `合并 ${items.length} 个文件夹`
        : "1 个文件夹"}</span>`).join("");
  }

  function camRender() {
    const data = S.cam.data;
    if (!data) return;
    const roots = data.roots || [];
    el.camRoots.innerHTML = roots.length ? roots.map((r) => {
      const linked = r.kind === "linked";
      return `<div class="cam-root-item">
        <div class="cam-root-main">
          <div class="cam-path"><span>${esc(r.path)}</span><span class="cam-tag${linked ? "" : " muted"}">${linked ? "关联目录" : "活动目录"}</span></div>
          <div class="cam-meta">${linked ? "会同时扫描；可在第 ② 步把它里面的文件夹归到任意摄像头" : "整个软件当前使用的录像目录；要换一个目录来查看，点右侧「更换活动目录」"}</div>
        </div>
        ${linked
          ? `<button class="pill" type="button" data-cam-unlink="${esc(r.path)}">移除关联</button>`
          : `<button class="pill" type="button" data-cam-change-root="1">更换活动目录</button>`}
      </div>`;
    }).join("") : `<div class="cam-empty">还没有可用的录像目录</div>`;
    el.camRoots.querySelectorAll("[data-cam-unlink]").forEach((btn) => {
      btn.onclick = () => camUnlinkRoot(btn.dataset.camUnlink);
    });
    const chRoot = el.camRoots.querySelector("[data-cam-change-root]");
    if (chRoot) chRoot.onclick = camChangeRoot;

    const folders = data.folders || [];
    if (!folders.length) {
      el.camFolders.innerHTML = `<div class="cam-empty">${S.cam.scanning
        ? "正在扫描录像目录…"
        : "没有扫描到含录像的文件夹。可先关联另一个目录，或把录像放入已授权目录后点「重新扫描」。"}</div>`;
    } else {
      el.camFolders.innerHTML = folders.map((f, i) => `
        <div class="cam-folder-item">
          <div class="cam-folder-main">
            <div class="cam-path">
              <span>${esc(f.path)}</span>
              ${f.single_camera_root ? `<span class="cam-tag muted">整个目录</span>` : ""}
              ${f.bound ? `<span class="cam-tag">已手动确认</span>` : `<span class="cam-tag muted">待确认</span>`}
            </div>
            <div class="cam-meta">${f.files} 个片段 · ${humanSize(f.bytes || 0)} · ${f.days} 天 · 自动识别：${esc(f.detected)}${f.single_camera_root ? " · 目录内的日期/小时子文件夹自动归为同一摄像头" : ""}</div>
          </div>
          <div class="cam-name-wrap">
            <label for="camName${i}">归入摄像头</label>
            <input class="cam-name-input" id="camName${i}" data-cam-i="${i}" list="camNames"
                   value="${esc(f.camera || "")}" placeholder="${esc(f.detected)}"
                   autocomplete="off" spellcheck="false">
          </div>
        </div>`).join("");
      folders.forEach((f) => { f._orig = String(f.camera || "").trim(); });
      const inputs = [...el.camFolders.querySelectorAll("[data-cam-i]")];
      inputs.forEach((inp) => {
        inp.addEventListener("input", () => {
          const f = folders[Number(inp.dataset.camI)];
          if (!f) return;
          f.camera = inp.value;
          inp.classList.toggle("modified", inp.value.trim() !== String(f._orig || "").trim());
          S.cam.dirty = inputs.some((n) => {
            const ff = folders[Number(n.dataset.camI)];
            return n.value.trim() !== String((ff && ff._orig) || "").trim();
          });
          camUpdatePreview();
          syncCamButtons();
        });
      });
      S.cam.dirty = false;
    }

    const names = new Set([...(data.cameras || [])]);
    for (const f of folders) {
      if (f.camera) names.add(String(f.camera).trim());
      if (f.detected) names.add(String(f.detected).trim());
    }
    el.camNames.innerHTML = [...names].filter(Boolean).map((n) => `<option value="${esc(n)}"></option>`).join("");
    camUpdatePreview();
    syncCamButtons();
  }

  async function camLoad(keepMsg = false) {
    clearTimeout(S.cam.timer);
    S.cam.timer = null;
    if (!S.cam.open) return;
    S.cam.loading = true;
    if (!keepMsg) camMsg("");
    syncCamButtons();
    try {
      const data = await api("/api/cameras/sources");
      if (!S.cam.open) return;
      S.cam.data = data;
      S.cam.scanning = !!data.scanning;
      if (data.scanning) {
        camRenderScanning();
        if (!keepMsg) camMsg("正在扫描录像目录，完成后会自动列出摄像头文件夹…");
        S.cam.timer = setTimeout(() => { if (S.cam.open) camLoad(true); }, 900);
      } else {
        if (data.error) camMsg(`扫描出错：${data.error}`, "err");
        camRender();
      }
    } catch (e) {
      camMsg(`读取目录与摄像头失败：${e.message}`, "err");
    } finally {
      S.cam.loading = false;
      syncCamButtons();
    }
  }

  async function openCamModal() {
    if (!el.camModal) return;
    S.cam.open = true;
    S.cam.prevFocus = document.activeElement;
    S.cam.data = null;
    S.cam.dirty = false;
    S.cam.scanning = false;
    S.cam.saving = false;
    el.side.classList.remove("open");
    el.camModal.hidden = false;
    camMsg("");
    camRenderScanning();
    setTimeout(() => { try { el.camClose.focus(); } catch (_) {} }, 40);
    await camLoad();
  }

  async function closeCamModal(force = false) {
    if (!S.cam.open) return;
    if (!force && S.cam.saving) return;
    if (!force && S.cam.dirty) {
      const ok = await confirmMt({
        title: "放弃未保存的修改？",
        message: "摄像头归属有尚未保存的修改，关闭后会丢失。",
        okLabel: "放弃修改",
        danger: true,
      });
      if (!ok) return;
    }
    clearTimeout(S.cam.timer);
    S.cam.timer = null;
    S.cam.open = false;
    S.cam.dirty = false;
    S.cam.scanning = false;
    el.camModal.hidden = true;
    if (el.camMsg) camMsg("");
    if (S.cam.prevFocus && S.cam.prevFocus.focus) {
      try { S.cam.prevFocus.focus(); } catch (_) {}
    }
  }

  async function camSaveBindings() {
    if (S.cam.saving || !S.cam.data) return;
    const folders = S.cam.data.folders || [];
    if (!folders.length) return toast("没有可保存的摄像头文件夹");
    const bindings = folders.map((f) => ({ path: f.path, camera: String(f.camera || "").trim() }));
    S.cam.saving = true;
    camMsg("正在保存摄像头绑定并重新扫描录像库…");
    syncCamButtons();
    try {
      const res = await api("/api/cameras/bindings", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bindings }),
      });
      S.cam.data = res.sources || null;
      S.cam.dirty = false;
      if (S.cam.data) camRender();
      ensureCurrentCamera();
      camMsg("已保存摄像头绑定，时间轴、多画面和迁移归档已按新归属刷新", "ok");
      await reloadAfterMaintenance();
      if (S.mt.open) refreshMt(true);
      toast("摄像头绑定已保存");
    } catch (e) {
      camMsg(`保存失败：${e.message}`, "err");
      toast(`保存失败：${e.message}`, 4000);
    } finally {
      S.cam.saving = false;
      syncCamButtons();
    }
  }

  async function camUnlinkRoot(path) {
    const ok = await confirmMt({
      title: "移除关联目录？",
      message: `将不再扫描目录：\n${path}\n只移除应用内的关联关系，不会删除磁盘上的任何录像文件。`,
      okLabel: "移除关联",
    });
    if (!ok) return;
    S.cam.saving = true;
    camMsg("正在移除关联并重新扫描录像库…");
    syncCamButtons();
    try {
      await api("/api/roots/unlink", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path }),
      });
      S.cam.dirty = false;
      ensureCurrentCamera();
      await camLoad(true);
      await reloadAfterMaintenance();
      if (S.mt.open) refreshMt(true);
      camMsg("已移除关联目录，磁盘文件未改动", "ok");
    } catch (e) {
      camMsg(`移除失败：${e.message}`, "err");
      toast(`移除失败：${e.message}`, 4000);
    } finally {
      S.cam.saving = false;
      syncCamButtons();
    }
  }

  async function camLinkRoot(path) {
    S.cam.saving = true;
    camMsg("正在关联目录并重新扫描录像库…");
    syncCamButtons();
    try {
      await api("/api/roots/link", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path, camera: "" }),
      });
      S.cam.dirty = false;
      await camLoad(true);
      await reloadAfterMaintenance();
      if (S.mt.open) refreshMt(true);
      camMsg("已关联目录，请在下方确认每个文件夹归入哪个摄像头", "ok");
      toast("关联目录已生效，录像库已刷新");
    } catch (e) {
      camMsg(`关联失败：${e.message}`, "err");
      toast(`关联失败：${e.message}`, 4000);
    } finally {
      S.cam.saving = false;
      syncCamButtons();
    }
  }

  function camChangeRoot() {
    if (camBusy()) return;
    openFolderPicker("选择整个软件要使用的录像主目录（活动目录），选好后会重新扫描；已添加的关联目录会保留", {
      mode: "root",
      initial: (S.cfg && S.cfg.root) || "",
      onPick: async (path) => {
        S.cam.saving = true;
        camMsg("正在更换活动目录并重新扫描录像库…");
        syncCamButtons();
        try {
          await api(`/api/fs/open?path=${encodeURIComponent(path)}`);
          S.cam.dirty = false;
          S.camChosen = true;
          S.camCur = null;
          S.mt.camera = "";
          try { localStorage.removeItem("cam.camera"); } catch (_) {}
          resetPlayer();
          await pollScan();
          if (S.cam.open) await camLoad(true);
          await reloadAfterMaintenance();
          if (S.mt.open) refreshMt(true);
          camMsg("已更换活动目录。请在第 ② 步确认这些文件夹分别属于哪个摄像头，改完点「保存绑定」", "ok");
          toast("活动目录已更换，录像库已刷新");
        } catch (e) {
          camMsg(`更换活动目录失败：${e.message}`, "err");
          toast(`更换活动目录失败：${e.message}`, 4000);
        } finally {
          S.cam.saving = false;
          syncCamButtons();
        }
      },
    });
  }

  function camAddRoot() {
    openFolderPicker("选择要添加的关联录像目录（需飞牛授权且有读写权限，且不能与现有录像目录嵌套）", {
      mode: "link",
      initial: (S.cfg && S.cfg.root) || "",
      onPick: async (path) => { await camLinkRoot(path); },
    });
  }

  async function camRescan() {
    if (camBusy()) return;
    camMsg("正在重新扫描录像目录…");
    try {
      await api("/api/reindex");
      await camLoad(true);
    } catch (e) {
      camMsg(`重新扫描失败：${e.message}`, "err");
    }
  }

  function onFolderNav() {
    if (cameraList().length > 1) openCamSwitch();
    else if (cameraList().length === 1) openCamModal();
    else if (S.cfg && S.cfg.root) openCamModal();
    else openFolderPicker();
  }

  async function switchCamera(name) {
    if (!name) return;
    const changed = name !== S.camCur;
    S.camCur = name;
    S.camChosen = true;
    try { localStorage.setItem("cam.camera", name); } catch (_) {}
    S.folder = name;
    S.mt.camera = name;
    if (S.mt.state && S.mt.state.camera !== name) {
      S.mt.state = null;
      S.mt.plans = {};
    }
    renderStats();
    if (changed) {
      resetPlayer();
      S.date = null;
      S.segs = [];
      S.days = [];
      el.days.innerHTML = "";
      drawTimeline();
      await loadDays();
      if (multiActive()) await multiReloadDay();
      if (S.mt.open) refreshMt(true);
    }
  }

  function closeCamSwitch() {
    if (!el.camSwitchModal) return;
    el.camSwitchModal.hidden = true;
    S.camSwitchPrev = null;
  }

  function renderCamSwitch() {
    if (!el.camSwitchList) return;
    const list = cameraList().slice().sort((a, b) => a.name.localeCompare(b.name, "zh"));
    el.camSwitchList.innerHTML = "";
    for (const c of list) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "cam-switch-item" + (c.name === S.camCur ? " on" : "");
      b.dataset.cam = c.name;
      b.setAttribute("role", "option");
      b.setAttribute("aria-selected", c.name === S.camCur ? "true" : "false");
      const icon = c.name === S.camCur ? "●" : "○";
      b.innerHTML = `<span class="cam-switch-ico" aria-hidden="true">${icon}</span>
        <span class="cam-switch-main"><span class="cam-switch-name">${esc(c.name)}</span>
        <span class="cam-switch-meta">${(c.files || 0).toLocaleString()} 个片段 · ${c.days || 0} 天 · ${humanSize(c.bytes || 0)}</span></span>`;
      b.onclick = async () => {
        closeCamSwitch();
        await switchCamera(c.name);
      };
      el.camSwitchList.appendChild(b);
    }
    if (!list.length) el.camSwitchList.innerHTML = `<p class="cam-switch-empty">还没有找到摄像头，请先在「设置绑定目录」中关联录像目录并确认归属。</p>`;
  }

  function openCamSwitch() {
    if (!el.camSwitchModal) return openCamModal();
    S.camChosen = true;
    S.camSwitchPrev = document.activeElement;
    el.side.classList.remove("open");
    if (el.camModal) el.camModal.hidden = true;
    renderCamSwitch();
    el.camSwitchModal.hidden = false;
    setTimeout(() => {
      const first = el.camSwitchList && el.camSwitchList.querySelector(".cam-switch-item.on") || el.camSwitchClose;
      try { first && first.focus(); } catch (_) {}
    }, 40);
  }

  function bindCameras() {
    if (!el.camModal) return;
    el.camBtn.onclick = openCamModal;
    el.camBtnSide.onclick = () => openCamModal();
    if (el.mtOpenCameras) el.mtOpenCameras.onclick = () => { closeMaintenance(); openCamModal(); };
    el.camClose.onclick = () => closeCamModal();
    el.camCancel.onclick = () => closeCamModal();
    el.camModal.addEventListener("click", (e) => {
      if (e.target === el.camModal) closeCamModal();
    });
    el.camSave.onclick = camSaveBindings;
    el.camAddRoot.onclick = camAddRoot;
    el.camRescan.onclick = camRescan;
    if (el.camSwitchModal) {
      el.camSwitchClose.onclick = closeCamSwitch;
      el.camSwitchDone.onclick = closeCamSwitch;
      el.camSwitchModal.addEventListener("click", (e) => {
        if (e.target === el.camSwitchModal) closeCamSwitch();
      });
      el.camSwitchSetup.onclick = () => {
        closeCamSwitch();
        openCamModal();
      };
      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && el.camSwitchModal && !el.camSwitchModal.hidden) {
          e.preventDefault();
          closeCamSwitch();
        }
      });
    }
  }

  async function openMaintenance() {
    if (!el.mtModal) return;
    S.mt.prevFocus = document.activeElement;
    S.mt.open = true;
    S.mt.camera = S.camCur || S.mt.camera || "";
    el.side.classList.remove("open");
    el.mtModal.hidden = false;
    setMtTab(S.mt.tab || "compress");
    mtMsg("");
    const prevTop = S.mt.lastFinished;
    const st = await refreshMt(true);
    if (st) {
      const top = (st.history || [])[0]?.id || null;
      if (prevTop === null) S.mt.lastFinished = top;
      else if (top !== prevTop && !st.running) {
        S.mt.lastFinished = top;
        await reloadAfterMaintenance();
      }
    }
    if (!S.mt.timer) S.mt.timer = setInterval(pollMt, 1500);
    setTimeout(() => { try { el.mtClose.focus(); } catch (_) {} }, 40);
  }

  function closeMaintenance() {
    if (!S.mt.open) return;
    if (!el.mtConfirm.hidden) closeMtConfirm(false);
    S.mt.open = false;
    el.mtModal.hidden = true;
    if (S.mt.timer) { clearInterval(S.mt.timer); S.mt.timer = null; }
    if (S.mt.prevFocus && S.mt.prevFocus.focus) {
      try { S.mt.prevFocus.focus(); } catch (_) {}
    }
  }

  function setMigrateDest(path) {
    const cam = mtCam();
    const body = cam ? { camera: cam, migrate: { dest: path } } : { migrate: { dest: path } };
    return api("/api/maintenance/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((st) => {
      applyMtState(st);
      delete S.mt.plans.migrate;
      renderPlan("migrate", null);
      fillMtForm(st);
      mtMsg(`目标目录已设为：${path}`, "ok");
    }).catch((e) => {
      mtMsg(`保存目标目录失败：${e.message}`, "err");
      toast(`保存目标目录失败：${e.message}`, 4000);
    });
  }

  async function onMtCameraChange() {
    if (!el.mtCameraSelect) return;
    const name = el.mtCameraSelect.value || "";
    if (name === mtCam()) return;
    S.mt.camera = name;
    S.mt.plans = {};
    S.mt.planCam = name;
    ["compress", "cleanup", "migrate"].forEach((t) => renderPlan(t, null));
    mtMsg("");
    await refreshMt(true);
  }

  function bindMaintenance() {
    initMtEls();
    el.mtBtn.onclick = openMaintenance;
    el.mtBtnSide.onclick = openMaintenance;
    el.mtClose.onclick = closeMaintenance;
    el.mtModal.addEventListener("click", (e) => {
      if (e.target === el.mtModal) closeMaintenance();
    });
    el.mtConfirmCancel.onclick = () => closeMtConfirm(false);
    el.mtConfirmOk.onclick = () => closeMtConfirm(true);
    el.mtConfirm.addEventListener("click", (e) => {
      if (e.target === el.mtConfirm) closeMtConfirm(false);
    });

    el.mtTabs.forEach((btn, i) => {
      btn.onclick = () => setMtTab(btn.dataset.tab);
      btn.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight" && e.key !== "Home" && e.key !== "End") return;
        e.preventDefault();
        const order = ["compress", "cleanup", "migrate"];
        let idx = order.indexOf(btn.dataset.tab);
        if (e.key === "ArrowRight") idx = (idx + 1) % order.length;
        else if (e.key === "ArrowLeft") idx = (idx - 1 + order.length) % order.length;
        else if (e.key === "Home") idx = 0;
        else idx = order.length - 1;
        setMtTab(order[idx], true);
      });
    });

    const compressNodes = [el.mtCompressEnabled, el.mtCompressTime, el.mtCompressAge,
      el.mtCompressMinMb, el.mtCompressHeight, el.mtCompressCrf, el.mtCompressEncoder].filter(Boolean);
    const cleanupNodes = [el.mtCleanupEnabled, el.mtCleanupTime, el.mtCleanupMode,
      el.mtCleanupKeep, el.mtCleanupMaxGb, el.mtCleanupTrashDays, el.mtCleanupTrashMaxGb].filter(Boolean);
    const migrateNodes = [el.mtMigrateEnabled, el.mtMigrateTime, el.mtMigrateMerge,
      el.mtMigrateDirTpl, el.mtMigrateNameTpl].filter(Boolean);
    compressNodes.forEach((n) => n.addEventListener("change", () => onMtChange("compress")));
    if (el.mtCleanupMode) el.mtCleanupMode.addEventListener("change", updateCleanupModeUi);
    cleanupNodes.forEach((n) => n.addEventListener("change", () => onMtChange("cleanup")));
    migrateNodes.forEach((n) => n.addEventListener("change", () => onMtChange("migrate")));
    [el.mtMigrateMerge, el.mtMigrateDirTpl, el.mtMigrateNameTpl].filter(Boolean).forEach((n) => {
      n.addEventListener("input", updateMigrateLayout);
      n.addEventListener("change", updateMigrateLayout);
    });
    if (el.mtCameraSelect) el.mtCameraSelect.addEventListener("change", onMtCameraChange);

    el.mtCompressPreview.onclick = () => previewMt("compress");
    el.mtCleanupPreview.onclick = () => previewMt("cleanup");
    el.mtMigratePreview.onclick = () => previewMt("migrate");
    el.mtCompressRun.onclick = () => runMt("compress");
    el.mtCleanupRun.onclick = () => runMt("cleanup");
    el.mtMigrateRun.onclick = () => runMt("migrate");
    el.mtCancel.onclick = cancelMt;
    el.mtMigratePick.onclick = () => {
      const dest = (S.mt.state?.config?.migrate?.dest) || "";
      openFolderPicker("选择迁移目标目录（需在当前录像目录之外，且已获授权）", {
        mode: "dest",
        initial: dest || (S.cfg && S.cfg.root) || "",
        onPick: async (path) => { await setMigrateDest(path); },
      });
    };
  }

  /* ----------------------------- 多画面回放 -------------------------- */
  function multiActive() { return !!(S.multi && S.multi.open); }

  function multiIndexAt(list, T) {
    let lo = 0, hi = list.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const s = list[mid];
      if (T < s.s) hi = mid - 1;
      else if (T >= s.s + s.t) lo = mid + 1;
      else return mid;
    }
    return -1;
  }

  function multiNextAfter(list, T) {
    let lo = 0, hi = list.length - 1, res = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (list[mid].s > T + 0.05) { res = mid; hi = mid - 1; }
      else lo = mid + 1;
    }
    return res;
  }

  function multiBuildGroups(segs) {
    const groups = {};
    for (const s of segs || []) {
      const cam = s.cam || "默认摄像头";
      if (!groups[cam]) groups[cam] = [];
      groups[cam].push(s);
    }
    for (const cam of Object.keys(groups)) groups[cam].sort((a, b) => a.s - b.s);
    const cams = Object.keys(groups).sort((a, b) => a.localeCompare(b, "zh-Hans-CN"));
    return { cams, groups };
  }

  function multiSetOverlay(tile, text) {
    const t = String(text || "");
    if (tile.overlayText === t) return;
    tile.overlayText = t;
    tile.el.overlayText.textContent = t;
    tile.el.overlay.classList.toggle("show", !!t);
  }

  function multiSetStatus(tile, text) {
    if (tile.statusText === text) return;
    tile.statusText = text;
    tile.el.status.textContent = text;
  }

  function multiClearStream(tile) {
    const v = tile.video;
    if (v) {
      try { v.pause(); } catch (_) {}
      try { v.removeAttribute("src"); v.load(); } catch (_) {}
    }
    tile.currentSegId = null;
    tile.loadedQuality = null;
    tile.hasSrc = false;
    tile.loading = false;
    tile.wantPlay = false;
    tile.el.video.classList.remove("show");
  }

  function multiShowPoster(tile, seg, offset) {
    multiClearStream(tile);
    const key = `${seg.id}|${Number(offset).toFixed(1)}`;
    if (tile.posterKey !== key) {
      tile.posterKey = key;
      tile.el.poster.onload = () => {
        if (tile.posterKey === key) tile.el.poster.classList.add("show");
      };
      tile.el.poster.onerror = () => { tile.el.poster.classList.remove("show"); };
      tile.el.poster.src = url(`/api/thumb?id=${encodeURIComponent(seg.id)}&t=${(offset + 0.35).toFixed(2)}`);
    }
    tile.el.poster.classList.add("show");
    multiSetOverlay(tile, "");
    multiSetStatus(tile, "已暂停，点击播放");
  }

  function multiLoadTile(tile, seg, offset, desiredPlay) {
    const v = tile.video;
    tile.posterKey = null;
    tile.el.poster.classList.remove("show");
    tile.currentSegId = seg.id;
    tile.loadedQuality = tile.quality;
    tile.loadOffset = offset;
    tile.hasSrc = true;
    tile.loading = true;
    tile.wantPlay = !!desiredPlay;
    tile.retryAt = 0;
    tile.el.video.classList.add("show");
    multiSetOverlay(tile, desiredPlay ? "加载中…" : "定位中…");
    multiSetStatus(tile, "加载中…");
    v.playbackRate = S.multi.rate;
    v.src = url(`/api/stream?id=${encodeURIComponent(seg.id)}&ss=${offset.toFixed(2)}&h=${tile.quality}`);
    v.load();
    if (desiredPlay) {
      const p = v.play();
      if (p && p.catch) p.catch(() => {});
    }
  }

  function multiTileSync(tile, t, desiredPlay, force = false) {
    if (!tile.el || !tile.video) return;
    if (tile.retryAt && performance.now() < tile.retryAt) return;
    t = Math.max(0, Math.min(DAY - 1, t));
    tile.el.clock.textContent = hms(t);
    if (!S.multi.sync) {
      if (tile.el.scrub && document.activeElement !== tile.el.scrub) tile.el.scrub.value = String(Math.floor(t));
    }
    const list = tile.segList || [];
    const i = multiIndexAt(list, t);
    if (i < 0) {
      if (tile.hasSrc || tile.currentSegId) multiClearStream(tile);
      tile.posterKey = null;
      tile.el.poster.classList.remove("show");
      tile.el.video.classList.remove("show");
      const ni = multiNextAfter(list, t);
      multiSetOverlay(tile, "此摄像头在该时段无录像" + (ni >= 0 ? `\n下一段 ${hms(list[ni].s)}` : ""));
      multiSetStatus(tile, "无录像");
      return;
    }
    const seg = list[i];
    const offset = Math.max(0, Math.min(t - seg.s, Math.max(0, seg.t - 0.2)));
    const same = tile.currentSegId === seg.id && tile.loadedQuality === tile.quality && tile.hasSrc;
    if (!desiredPlay) {
      if (!same || force || tile.hasSrc) {
        multiShowPoster(tile, seg, offset);
      } else if (tile.posterKey !== `${seg.id}|${Number(offset).toFixed(1)}`) {
        multiShowPoster(tile, seg, offset);
      }
      return;
    }
    if (!same || force) {
      multiLoadTile(tile, seg, offset, true);
      return;
    }
    tile.wantPlay = true;
    if (tile.video.readyState >= 2) {
      const est = tile.loadOffset + (tile.video.currentTime || 0);
      if (Math.abs(est - t) > 6) {
        multiLoadTile(tile, seg, offset, true);
        return;
      }
    }
    if (tile.video.playbackRate !== S.multi.rate) tile.video.playbackRate = S.multi.rate;
    multiSetOverlay(tile, "");
    if (tile.video.paused && !tile.loading) {
      const p = tile.video.play();
      if (p && p.catch) p.catch(() => {});
    }
  }

  function multiUpdateTileControls(tile) {
    if (!tile.el) return;
    if (tile.el.playBtn) tile.el.playBtn.textContent = tile.playing ? "❚❚" : "▶";
    if (tile.el.scrub && document.activeElement !== tile.el.scrub) {
      tile.el.scrub.value = String(Math.floor(tile.time || 0));
    }
    tile.el.wrap.classList.toggle("playing", !!tile.playing);
  }

  function multiCreateTileEl(tile) {
    const wrap = document.createElement("div");
    wrap.className = "mv-tile";
    wrap.dataset.id = String(tile.id);
    wrap.dataset.size = tile.size;
    const camOpts = S.multi.cams.map((c) =>
      `<option value="${esc(c)}"${c === tile.cam ? " selected" : ""}>${esc(c)}</option>`).join("");
    wrap.innerHTML = `
      <div class="mv-head">
        <select class="mv-cam" aria-label="选择摄像头">${camOpts}</select>
        <select class="mv-quality" aria-label="该画面清晰度">
          <option value="360"${tile.quality === "360" ? " selected" : ""}>流畅 360p</option>
          <option value="480"${tile.quality === "480" ? " selected" : ""}>标准 480p</option>
          <option value="720"${tile.quality === "720" ? " selected" : ""}>高清 720p</option>
        </select>
        <select class="mv-size" aria-label="该画面窗口大小">
          <option value="normal"${tile.size === "normal" ? " selected" : ""}>标准大小</option>
          <option value="wide"${tile.size === "wide" ? " selected" : ""}>放大窗口</option>
        </select>
        <button class="icon-btn mv-remove" type="button" title="移除画面" aria-label="移除这个画面">✕</button>
      </div>
      <div class="mv-screen">
        <img class="mv-poster" alt="" draggable="false">
        <video class="mv-video" playsinline muted preload="metadata"></video>
        <div class="mv-overlay"><span class="mv-overlay-text">${S.multi.sync ? "点击 ▶ 开始" : "点该画面 ▶ 播放"}</span></div>
      </div>
      <div class="mv-foot">
        <span class="mv-status">等待播放</span>
        <span class="mv-tile-clock">${hms(tile.time)}</span>
        <div class="mv-indep-controls">
          <button class="pill mv-tile-play" type="button" title="播放/暂停该画面" aria-label="播放或暂停该画面">▶</button>
          <input class="mv-scrub" type="range" min="0" max="86399" step="1" value="${Math.floor(tile.time)}" aria-label="该画面时间">
        </div>
      </div>`;
    el.multiGrid.appendChild(wrap);
    tile.el = {
      wrap, video: wrap.querySelector(".mv-video"), poster: wrap.querySelector(".mv-poster"),
      overlay: wrap.querySelector(".mv-overlay"), overlayText: wrap.querySelector(".mv-overlay-text"),
      status: wrap.querySelector(".mv-status"), clock: wrap.querySelector(".mv-tile-clock"),
      playBtn: wrap.querySelector(".mv-tile-play"), scrub: wrap.querySelector(".mv-scrub"),
      cam: wrap.querySelector(".mv-cam"), quality: wrap.querySelector(".mv-quality"),
      size: wrap.querySelector(".mv-size"), remove: wrap.querySelector(".mv-remove"),
    };
    tile.video = tile.el.video;
    tile.overlayText = S.multi.sync ? "点击 ▶ 开始" : "点该画面 ▶ 播放";
    tile.el.overlayText.textContent = tile.overlayText;
    tile.el.overlay.classList.add("show");

    tile.el.cam.onchange = () => {
      tile.cam = tile.el.cam.value;
      tile.segList = S.multi.groups[tile.cam] || [];
      tile.time = S.multi.sync ? S.multi.time : tile.time;
      tile.started = false;
      tile.playing = false;
      multiClearStream(tile);
      tile.posterKey = null;
      tile.el.poster.classList.remove("show");
      multiSetOverlay(tile, S.multi.sync ? "点击 ▶ 开始" : "点该画面 ▶ 播放");
      multiSetStatus(tile, "等待播放");
      multiSetOverlay(tile, tile.overlayText);
      multiUpdateTileControls(tile);
      multiUpdateToolbar();
    };
    tile.el.quality.onchange = () => {
      tile.quality = tile.el.quality.value;
      const t = S.multi.sync ? S.multi.time : tile.time;
      tile.started = true;
      tile.posterKey = null;
      multiTileSync(tile, t, S.multi.sync ? S.multi.playing : tile.playing, true);
    };
    tile.el.size.onchange = () => {
      tile.size = tile.el.size.value;
      tile.el.wrap.dataset.size = tile.size;
    };
    tile.el.remove.onclick = () => multiRemoveTile(tile);
    tile.el.playBtn.onclick = () => {
      if (S.multi.sync) return;
      tile.playing = !tile.playing;
      tile.started = true;
      if (tile.playing) multiTileSync(tile, tile.time, true, false);
      else {
        try { tile.video.pause(); } catch (_) {}
        multiTileSync(tile, tile.time, false, false);
      }
      multiUpdateTileControls(tile);
      multiUpdateToolbar();
    };
    tile.el.scrub.oninput = () => {
      if (S.multi.sync) return;
      tile.time = Math.max(0, Math.min(DAY - 1, Number(tile.el.scrub.value) || 0));
      tile.el.clock.textContent = hms(tile.time);
    };
    tile.el.scrub.onchange = () => {
      if (S.multi.sync) return;
      tile.time = Math.max(0, Math.min(DAY - 1, Number(tile.el.scrub.value) || 0));
      tile.started = true;
      multiTileSync(tile, tile.time, tile.playing, true);
    };
    tile.video.addEventListener("loadeddata", () => {
      tile.loading = false;
      multiSetOverlay(tile, "");
      tile.el.video.classList.add("show");
      if (tile.wantPlay) {
        multiSetStatus(tile, "播放中");
        const p = tile.video.play();
        if (p && p.catch) p.catch(() => {});
      } else {
        multiSetStatus(tile, "已暂停");
      }
    });
    tile.video.addEventListener("playing", () => {
      tile.loading = false;
      multiSetOverlay(tile, "");
      multiSetStatus(tile, "播放中");
    });
    tile.video.addEventListener("waiting", () => {
      if (tile.hasSrc) multiSetStatus(tile, "缓冲中…");
    });
    tile.video.addEventListener("error", () => {
      if (!tile.hasSrc) return;
      tile.loading = false;
      tile.hasSrc = false;
      tile.currentSegId = null;
      tile.loadedQuality = null;
      tile.retryAt = performance.now() + 3000;
      multiSetStatus(tile, "加载失败，稍后重试");
      multiSetOverlay(tile, "加载失败，稍后重试");
    });
    tile.video.addEventListener("ended", () => {
      tile.loading = false;
      if (!S.multi.sync && tile.playing) {
        tile.time = Math.min(DAY - 1, tile.time + 0.05);
      }
    });
    multiUpdateTileControls(tile);
  }

  function multiAddTile(cam, quality = "360", size = "normal", fromButton = false) {
    const m = S.multi;
    const limit = Math.min(8, m.cams.length);
    if (m.tiles.length >= limit) {
      if (fromButton) toast(limit >= 8 ? "最多同时显示 8 个画面" : "所有摄像头都已在画面中");
      return null;
    }
    if (!m.cams.includes(cam)) cam = m.cams[0];
    if (!cam) return null;
    const tile = {
      id: m.nextTileId++, cam, quality: String(quality), size: size === "wide" ? "wide" : "normal",
      segList: m.groups[cam] || [], time: m.time, playing: false, started: false,
      currentSegId: null, loadedQuality: null, loadOffset: 0, hasSrc: false, loading: false,
      wantPlay: false, posterKey: null, retryAt: 0, statusText: "", overlayText: "",
    };
    m.tiles.push(tile);
    multiCreateTileEl(tile);
    multiUpdateAddBtn();
    return tile;
  }

  function multiRemoveTile(tile) {
    if (S.multi.tiles.length <= 1) return toast("至少保留一个画面");
    const i = S.multi.tiles.indexOf(tile);
    if (i < 0) return;
    if (tile.video) { try { tile.video.pause(); tile.video.removeAttribute("src"); tile.video.load(); } catch (_) {} }
    tile.el.wrap.remove();
    S.multi.tiles.splice(i, 1);
    multiUpdateAddBtn();
    multiUpdateToolbar();
  }

  function multiUpdateAddBtn() {
    if (!el.multiAdd) return;
    const m = S.multi;
    const limit = Math.min(8, m.cams.length);
    el.multiAdd.disabled = m.tiles.length >= limit;
    el.multiAdd.title = m.tiles.length >= limit
      ? (limit >= 8 ? "最多同时显示 8 个画面" : "所有摄像头都已在画面中")
      : "再添加一个摄像头画面";
  }

  function multiUpdateToolbar() {
    const m = S.multi;
    const activePlay = m.sync ? m.playing : m.tiles.some((t) => t.playing);
    if (el.multiPlay) {
      el.multiPlay.textContent = activePlay ? "❚❚" : "▶";
      el.multiPlay.setAttribute("aria-label", activePlay ? "暂停全部画面" : "播放全部画面");
      el.multiPlay.title = activePlay ? "暂停全部画面" : "播放全部画面";
    }
    if (el.multiSeek) {
      el.multiSeek.disabled = !m.sync;
      el.multiSeek.value = String(Math.floor(m.time));
    }
    if (el.multiClock) el.multiClock.textContent = m.sync ? hms(m.time) : "各自播放";
    if (el.multiMode) el.multiMode.value = m.sync ? "sync" : "indep";
    if (el.multiRate) el.multiRate.value = String(m.rate);
    if (el.multiGrid) {
      el.multiGrid.classList.toggle("indep", !m.sync);
      el.multiGrid.dataset.count = String(m.tiles.length);
    }
    if (el.multiSub) {
      el.multiSub.textContent = `${S.date || ""} · ${m.cams.length} 个摄像头 · ${S.segs.length} 个片段 · `
        + (m.sync ? "同步回放（跟随主时间轴）" : "各自独立播放（每路有独立播放键和滑条）");
    }
    m.tiles.forEach(multiUpdateTileControls);
  }

  function multiSeekMaster(t, load) {
    const m = S.multi;
    m.time = Math.max(0, Math.min(DAY - 1, t));
    el.multiClock.textContent = hms(m.time);
    if (!m.sync) return;
    m.started = true;
    if (load) {
      for (const tile of m.tiles) multiTileSync(tile, m.time, m.playing, true);
    }
  }

  function multiTogglePlay() {
    const m = S.multi;
    if (!m.tiles.length) return;
    if (m.sync) {
      if (m.playing) {
        m.playing = false;
        for (const tile of m.tiles) multiTileSync(tile, m.time, false, false);
      } else {
        m.playing = true;
        m.started = true;
        m.lastTick = performance.now();
        for (const tile of m.tiles) {
          tile.started = true;
          multiTileSync(tile, m.time, true, false);
        }
      }
    } else {
      const anyPlaying = m.tiles.some((t) => t.playing);
      for (const tile of m.tiles) {
        tile.playing = !anyPlaying;
        tile.started = true;
        if (tile.playing) multiTileSync(tile, tile.time, true, false);
        else {
          try { tile.video.pause(); } catch (_) {}
          multiTileSync(tile, tile.time, false, false);
        }
      }
    }
    m.lastTick = performance.now();
    multiUpdateToolbar();
  }

  function multiTick() {
    const m = S.multi;
    if (!m.open) return;
    const now = performance.now();
    const dt = Math.min(0.6, Math.max(0, (now - (m.lastTick || now)) / 1000));
    m.lastTick = now;
    if (m.sync) {
      if (!m.started) {
        if (el.multiClock) el.multiClock.textContent = hms(m.time);
        return;
      }
      if (m.playing) {
        m.time += dt * m.rate;
        if (m.time >= DAY - 1) {
          m.time = DAY - 1;
          m.playing = false;
        }
        for (const tile of m.tiles) multiTileSync(tile, m.time, m.playing, false);
      } else {
        for (const tile of m.tiles) multiTileSync(tile, m.time, false, false);
      }
      if (el.multiSeek) el.multiSeek.value = String(Math.floor(m.time));
      if (el.multiClock) el.multiClock.textContent = hms(m.time);
      if (m.playing === false && el.multiPlay) {
        el.multiPlay.textContent = "▶";
        el.multiPlay.setAttribute("aria-label", "播放全部画面");
        el.multiPlay.title = "播放全部画面";
      }
      return;
    }
    // 独立播放：每个窗口各自推进时间
    for (const tile of m.tiles) {
      if (!tile.started) continue;
      if (tile.playing) {
        tile.time = Math.min(DAY - 1, tile.time + dt * m.rate);
        let list = tile.segList || [];
        let i = multiIndexAt(list, tile.time);
        if (i < 0) {
          const ni = multiNextAfter(list, tile.time);
          if (ni >= 0 && list[ni].s - tile.time <= 5) {
            tile.time = list[ni].s;
            i = ni;
          } else {
            tile.playing = false;
            multiTileSync(tile, tile.time, false, false);
            multiUpdateTileControls(tile);
            continue;
          }
        }
        multiTileSync(tile, tile.time, true, false);
        multiUpdateTileControls(tile);
      } else {
        tile.el.clock.textContent = hms(tile.time);
      }
    }
    multiUpdateToolbar();
  }

  function multiDisposeAll() {
    for (const tile of S.multi.tiles) {
      if (tile.video) {
        try { tile.video.pause(); tile.video.removeAttribute("src"); tile.video.load(); } catch (_) {}
      }
      if (tile.el && tile.el.wrap) tile.el.wrap.remove();
    }
    S.multi.tiles = [];
    if (el.multiGrid) el.multiGrid.innerHTML = "";
  }

  async function multiOpen() {
    if (S.multi.open) return;
    if (!S.date) {
      toast("请先选择一个有录像的日期，再打开多画面回放", 3500);
      return;
    }
    const date = S.date;
    let allSegs = S.segs;
    if (cameraMulti()) {
      try {
        const d = await api(`/api/day?date=${date}`);
        allSegs = d.segments || [];
      } catch (e) {
        return toast(`读取多摄像头录像失败：${e.message}`, 4000);
      }
    }
    const { cams, groups } = multiBuildGroups(allSegs);
    if (!cams.length) return toast("当前日期没有摄像头录像");
    const m = S.multi;
    m.prevFocus = document.activeElement;
    m.cams = cams;
    m.groups = groups;
    m.time = Math.max(0, Math.min(DAY - 1, S.tlPos || S.segs[0].s));
    m.playing = false;
    m.rate = 1;
    m.sync = true;
    m.started = false;
    m.nextTileId = 1;
    multiDisposeAll();
    el.multiMode.value = "sync";
    el.multiRate.value = "1";
    el.multiModal.hidden = false;
    el.side.classList.remove("open");
    m.open = true;
    for (const cam of cams.slice(0, Math.min(4, cams.length))) {
      multiAddTile(cam, "360", "normal", false);
    }
    multiUpdateToolbar();
    multiUpdateAddBtn();
    m.lastTick = performance.now();
    if (m.timer) clearInterval(m.timer);
    m.timer = setInterval(multiTick, 200);
    setTimeout(() => { try { el.multiClose.focus(); } catch (_) {} }, 40);
  }

  function multiClose() {
    const m = S.multi;
    if (!m.open) return;
    m.open = false;
    if (m.timer) { clearInterval(m.timer); m.timer = null; }
    multiDisposeAll();
    el.multiModal.hidden = true;
    if (m.prevFocus && m.prevFocus.focus) {
      try { m.prevFocus.focus(); } catch (_) {}
    }
  }

  async function multiReloadDay() {
    if (!S.multi.open || !S.date) return;
    const date = S.date;
    let data;
    try { data = await api(`/api/day?date=${date}`); } catch (_) { return; }
    const allSegs = data.segments || [];
    const { cams, groups } = multiBuildGroups(allSegs);
    if (!cams.length) {
      multiClose();
      toast("该日期已没有可播放的录像", 3500);
      return;
    }
    const m = S.multi;
    const specs = m.tiles.map((t) => ({ cam: t.cam, quality: t.quality, size: t.size }));
    m.cams = cams;
    m.groups = groups;
    m.time = Math.max(0, Math.min(DAY - 1, m.time));
    m.playing = false;
    m.started = false;
    multiDisposeAll();
    for (const sp of specs) {
      multiAddTile(cams.includes(sp.cam) ? sp.cam : cams[0], sp.quality, sp.size, false);
    }
    multiUpdateToolbar();
    multiUpdateAddBtn();
  }

  function bindMulti() {
    if (!el.multiBtn) return;
    el.multiBtn.onclick = multiOpen;
    el.multiClose.onclick = multiClose;
    el.multiModal.addEventListener("click", (e) => {
      if (e.target === el.multiModal) multiClose();
    });
    el.multiPlay.onclick = multiTogglePlay;
    el.multiSeek.addEventListener("input", () => {
      if (!S.multi.sync) return;
      S.multi.time = Number(el.multiSeek.value) || 0;
      el.multiClock.textContent = hms(S.multi.time);
    });
    el.multiSeek.addEventListener("change", () => {
      if (!S.multi.sync) return;
      multiSeekMaster(Number(el.multiSeek.value) || 0, true);
    });
    el.multiMode.addEventListener("change", () => {
      const m = S.multi;
      const wantSync = el.multiMode.value === "sync";
      if (wantSync === m.sync) return;
      m.playing = false;
      m.sync = wantSync;
      for (const tile of m.tiles) {
        tile.playing = false;
        tile.started = false;
        tile.time = m.time;
        multiClearStream(tile);
        tile.posterKey = null;
        tile.el.poster.classList.remove("show");
        multiSetOverlay(tile, wantSync ? "点击 ▶ 开始" : "点该画面 ▶ 播放");
        tile.overlayText = wantSync ? "点击 ▶ 开始" : "点该画面 ▶ 播放";
        multiSetOverlay(tile, tile.overlayText);
        multiSetStatus(tile, "等待播放");
      }
      m.started = false;
      m.lastTick = performance.now();
      multiUpdateToolbar();
    });
    el.multiRate.addEventListener("change", () => {
      S.multi.rate = Number(el.multiRate.value) || 1;
      for (const tile of S.multi.tiles) {
        if (tile.video) tile.video.playbackRate = S.multi.rate;
      }
    });
    el.multiAdd.onclick = () => {
      const m = S.multi;
      const used = new Set(m.tiles.map((t) => t.cam));
      const unused = m.cams.find((c) => !used.has(c));
      if (!unused) return toast("所有摄像头都已在画面中");
      multiAddTile(unused, "360", "normal", true);
      multiUpdateToolbar();
    };
  }

  /* ------------------------------- 启动 ----------------------------- */
  bindEncoder();
  bindVideo();
  bindControls();
  bindFilter();
  bindFolder();
  bindMaintenance();
  bindCameras();
  bindMulti();
  initTimeline();
  boot();

  // 后台转码完成后刷新时间轴（缓存状态变了）
  setInterval(() => { if (S.segs.length) drawTimeline(); }, 20000);

  // 调试出口：控制台可查状态、可跳转，也方便自动化验证
  window.__cam = {
    S, seekTo, startSeg, currentAbs, selectDay, positionEmpty,
    zoomIn, zoomOut, fitDay, setView, tlXToSec,
    openFolderPicker, fsGoto, applyFilter, pollScan, setEncoderMode, openMaintenance,
  };
})();
