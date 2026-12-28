/* 摄像头回放台 — 前端
 * 把"一天"当成一条连续时间轴，把碎片 mp4 串成可拖动、可连播的回放。
 */
(() => {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const DAY = 86400;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  const el = {
    video: $("#video"), player: $("#player"), stage: $("#stage"),
    cover: $("#playerCover"), bigPlay: $("#playerBigPlay"), hint: $("#playerHint"),
    msg: $("#playerMsg"), msgText: $("#msgText"), msgSpin: $("#msgSpin"),
    badge: $("#playerBadge"), osd: $("#osd"),
    days: $("#days"), daysEmpty: $("#daysEmpty"), sideStat: $("#sideStat"),
    camName: $("#camName"), camCount: $("#camCount"), camSwitchHint: $("#camSwitchHint"),
    camSwitchBtn: $("#btnCameraSwitch"),
    dayLabel: $("#dayLabel"), dayMeta: $("#dayMeta"),
    daySearch: $("#daySearch"), daySearchClear: $("#daySearchClear"),
    dayChips: $("#dayChips"), filterCount: $("#filterCount"),
    tl: $("#timeline"), canvas: $("#tlCanvas"), overview: $("#tlOverview"),
    overviewCanvas: $("#tlOverviewCanvas"), tlWindow: $("#tlWindow"),
    cursor: $("#tlCursor"), hover: $("#tlHover"),
    tlClock: $("#tlClock"), tlGap: $("#tlGap"), tlScale: $("#tlScale"),
    tlWrap: $("#timelineWrap"), tlResize: $("#tlResize"), tlCollapse: $("#tlCollapse"),
    tlZoomIn: $("#tlZoomIn"), tlZoomOut: $("#tlZoomOut"),
    tlZoomLabel: $("#tlZoomLabel"), tlFit: $("#tlFit"),
    jump: $("#jumpTime"), jumpBottom: $("#jumpTimeBottom"),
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
    multiBtn: $("#btnMulti"), multiStage: $("#multiStage"), multiMsg: $("#multiMsg"),
    multiClose: $("#multiClose"), multiSub: $("#multiSub"), multiFollowAll: $("#multiFollowAll"),
    multiAdd: $("#multiAdd"), multiGrid: $("#multiGrid"),
    refresh: $("#btnRefresh"),
    side: $("#side"), sideOpen: $("#btnSideOpen"), sideClose: $("#btnSideClose"),
    appVersion: $("#appVersion"),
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
    // 定时任务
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
    // 配置与日志
    stBtn: $("#btnSettings"), stBtnSide: $("#btnSettingsSide"),
    stModal: $("#settingsModal"), stClose: $("#stClose"), stDone: $("#stDone"),
    stBody: $("#stBody"), stMsg: $("#stMsg"), stWarn: $("#stWarn"),
    stTabs: Array.from(document.querySelectorAll(".st-tab")),
    stTabConfig: $("#stTabConfig"), stTabLogs: $("#stTabLogs"),
    stPanelConfig: $("#stPanelConfig"), stPanelLogs: $("#stPanelLogs"),
    stConfigSummary: $("#stConfigSummary"),
    stExportCard: $("#stExportCard"), stExportKeepLabel: $("#stExportKeepLabel"),
    stExportKeepDays: $("#stExportKeepDays"), stExportKeepSave: $("#stExportKeepSave"),
    stExportSummary: $("#stExportSummary"), stExportKeepNote: $("#stExportKeepNote"),
    stOpenExports: $("#stOpenExports"),
    stExportConfig: $("#stExportConfig"), stImportConfig: $("#stImportConfig"),
    stImportInput: $("#stImportInput"), stResetConfig: $("#stResetConfig"),
    stLogNotice: $("#stLogNotice"), stLogsRefresh: $("#stLogsRefresh"),
    stLogsExport: $("#stLogsExport"), stLogsDiag: $("#stLogsDiag"),
    stLogsMeta: $("#stLogsMeta"), stLogSearch: $("#stLogSearch"),
    stLogLayout: $("#stLogLayout"), stLogList: $("#stLogList"), stLogEmpty: $("#stLogEmpty"),
    stLogDetailPane: $("#stLogDetailPane"), stLogDetail: $("#stLogDetail"),
    stLogDetailMeta: $("#stLogDetailMeta"), stLogBack: $("#stLogBack"), stLogCopy: $("#stLogCopy"),
    // 导出视频
    exModal: $("#exportModal"), exClose: $("#exClose"), exDone: $("#exDone"),
    exOpenConfig: $("#exOpenConfig"), exKeepDaysText: $("#exKeepDaysText"),
    exCamNote: $("#exCamNote"), exStart: $("#exStart"), exEnd: $("#exEnd"),
    exHint: $("#exHint"), exFormMsg: $("#exFormMsg"), exCreate: $("#exCreate"),
    exSummary: $("#exSummary"), exRefresh: $("#exRefresh"), exRecords: $("#exRecords"),
    // 使用帮助
    helpModal: $("#helpModal"), helpClose: $("#helpClose"), helpDone: $("#helpDone"),
    helpBody: $("#helpBody"), helpNav: Array.from(document.querySelectorAll(".help-nav-btn")),
    helpPanels: Array.from(document.querySelectorAll(".help-panel")),
    helpBtn: $("#btnHelp"), helpBtnSide: $("#btnHelpSide"),
    mtHelpBtn: $("#mtHelpBtn"), stHelpBtn: $("#stHelpBtn"),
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
    multi: { open: false, cams: [], groups: {}, allSegs: [], tiles: [], time: 0, playing: false,
             started: false, rate: 1, timer: null, lastTick: 0, nextTileId: 1 },
    cam: { open: false, data: null, loading: false, saving: false, dirty: false,
           timer: null, prevFocus: null },
    settings: { open: false, busy: false, logsLoading: false, logsLoaded: false, tab: "config",
                prevFocus: null, msgTimer: null, warnings: [],
                logEntries: [], logFilter: "all", logQuery: "", logSelected: -1, logData: null },
    ex: { open: false, prevFocus: null, timer: null, loading: false, busy: false, state: null },
    help: { open: false, prevFocus: null, active: "help-start", autoUntil: 0 },
    fs: { path: "", dirs: [], selected: -1, mode: "root", onPick: null, writable: false, mkdirBusy: false },
    busy: false,
    // 时间轴：view 是当前可见时间窗（秒），支持 1 分钟 ~ 24 小时缩放
    view: { s: 0, e: DAY },
    tlPos: 0,         // 游标所在绝对秒（空档处也可停留）
    gapPos: null,     // 游标停在无录像空档时的绝对秒；位于片段内时为 null
    tlCollapsed: false, tlHeight: null, // 时间轴是否收起 / 用户拖动后的高度（px）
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
  let multiToastTimer = null;
  function toast(text, ms = 2200) {
    if (multiActive() && el.multiMsg) {
      el.multiMsg.textContent = text;
      el.multiMsg.hidden = false;
      clearTimeout(multiToastTimer);
      multiToastTimer = setTimeout(() => { el.multiMsg.hidden = true; }, ms);
      return;
    }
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
    if (el.appVersion) {
      el.appVersion.textContent = S.cfg && S.cfg.version ? `版本 ${S.cfg.version}` : "版本 —";
      if (S.cfg && S.cfg.version) el.appVersion.title = `摄像头回放台 v${S.cfg.version}`;
    }
    const list = cameraList();
    const cams = list.map((c) => c.name);
    ensureCurrentCamera();
    const cur = cameraStat(S.camCur);
    const total = list.length <= 1;
    const scanning = !!(S.cfg && S.cfg.scanning && !(st.files));
    const curName = S.camCur || (S.cfg && S.cfg.name) || "未选择摄像头";
    el.camName.textContent = curName;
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
    const n = list.length;
    const hint = scanning
      ? "正在扫描录像目录…"
      : (n > 1 ? "点击切换摄像头" : (n === 1 ? "设置目录与摄像头" : "选择录像目录"));
    const hintFull = scanning
      ? hint
      : (n > 1 ? "点击切换摄像头" : (n === 1 ? "点击设置目录与摄像头" : "点击选择录像目录"));
    if (el.camCount) el.camCount.textContent = scanning ? "扫描中…" : `${n} 个摄像头`;
    if (el.camSwitchHint) el.camSwitchHint.textContent = hint;
    if (el.camSwitchBtn) {
      const label = `摄像头：${curName}，检测到 ${n} 个摄像头，${hintFull}`;
      el.camSwitchBtn.title = hintFull;
      el.camSwitchBtn.setAttribute("aria-label", label);
      el.camSwitchBtn.classList.toggle("empty", !name && !n);
    }
    S.folder = name;
    if (el.multiBtn) {
      el.multiBtn.hidden = cams.length <= 1;
      const on = multiActive();
      el.multiBtn.textContent = on ? "退出多画面" : "多画面";
      el.multiBtn.classList.toggle("on", on);
    }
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
    if (multiActive()) { await multiReloadDay(false); return; }
    await seekTo(start, autoplay);
  }

  /* --------------------------- 时间段查找 --------------------------- */
  // 单摄像头时是当前摄像头片段；多画面时是各摄像头片段的并集，底部时间轴统一控制所有画面。
  function tlSegs() {
    return (S.multi && S.multi.open) ? S.multi.allSegs : S.segs;
  }

  function indexAt(T) {
    const segs = tlSegs();
    let lo = 0, hi = segs.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const s = segs[mid];
      if (T < s.s) hi = mid - 1;
      else if (T >= s.s + s.t) lo = mid + 1;
      else return mid;
    }
    return -1;
  }

  function nextAfter(T, list) {
    const segs = list || tlSegs();
    let lo = 0, hi = segs.length - 1, res = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (segs[mid].s + segs[mid].t > T) { res = mid; hi = mid - 1; }
      else lo = mid + 1;
    }
    return res;
  }

  function gapStatus(T) {
    const segs = tlSegs();
    const j = nextAfter(T, segs);
    if (j >= 0) {
      const gap = segs[j].s - T;
      const mins = gap >= 60 ? `（${Math.round(gap / 60)} 分钟后）` : "";
      return `此处无录像 · 下一段 ${hms(segs[j].s)}${mins}`;
    }
    let prev = null;
    for (let i = segs.length - 1; i >= 0; i--) {
      if (segs[i].s <= T) { prev = segs[i]; break; }
    }
    if (!prev) prev = segs[segs.length - 1];
    return prev ? `此处无录像 · 上一段结束于 ${hms(prev.s + prev.t)}` : "此处无录像";
  }

  /* 拖动 / 定位预览：只移动游标和时间文字，不触发加载与转码 */
  function previewAt(T) {
    const segs = tlSegs();
    if (!segs.length) return;
    T = Math.max(0, Math.min(DAY - 1, T));
    S.tlPos = T;
    el.cursor.hidden = false;
    el.tlClock.textContent = hms(T);
    el.osd.textContent = S.date ? `${S.date} ${hms(T)}` : hms(T);
    paintCursor(T);
    const i = indexAt(T);
    if (i >= 0) {
      const seg = segs[i];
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
    if (multiActive()) {
      multiSeekFromBottom(T, autoplay !== false);
      return;
    }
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
    if (multiActive()) return S.multi.time;
    if (S.gapPos != null) return S.gapPos;
    if (S.idx < 0) return S.tlPos || 0;
    const seg = S.segs[S.idx];
    const local = S.origin + (el.video.currentTime || 0);
    return seg.s + Math.max(0, Math.min(local, seg.t));
  }

  async function goNext() {
    if (multiActive()) return multiMasterStep(1);
    if (resumeFromGap()) return;
    if (S.idx < 0) {
      if (S.segs.length) return startSeg(0, 0, true);
      return;
    }
    if (S.idx + 1 < S.segs.length) return startSeg(S.idx + 1, 0, true);
    toast("已经是最后一段");
  }

  async function goPrev() {
    if (multiActive()) return multiMasterStep(-1);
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
    if (multiActive()) { multiMasterToggle(); return; }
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
    const playing = multiActive() ? S.multi.playing : S.playing;
    el.play.textContent = playing ? "⏸" : "▶";
    el.play.title = playing ? "暂停 (空格)" : "播放 (空格)";
    el.play.setAttribute("aria-label", playing ? "暂停" : "播放");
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
    if (multiActive()) return;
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

  const TL_MIN_H = 44, TL_MAX_H = 360, TL_DEFAULT_H = 64;
  const TL_FONT = "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'PingFang SC', 'Microsoft YaHei UI', system-ui, sans-serif";
  const TL_CURSOR_COLOR = "#ffd60a";

  function tlHasData() {
    return multiActive() ? S.multi.allSegs.length > 0 : S.segs.length > 0;
  }

  // 多画面底部时间轴左侧留出摄像头名标签区，窄屏收窄
  function tlLanePad(width) {
    if (!multiActive()) return 0;
    return width < 520 ? 58 : 72;
  }

  function tlXToSec(clientX) {
    const r = el.tl.getBoundingClientRect();
    const pad = S.tlCollapsed ? 0 : tlLanePad(r.width);
    const frac = clamp((clientX - r.left - pad) / Math.max(1, r.width - pad), 0, 1);
    return S.view.s + frac * viewSpan();
  }

  function tlSecToXY(T) {
    const width = el.tl.clientWidth || 1;
    const pad = S.tlCollapsed ? 0 : tlLanePad(width);
    const trackW = Math.max(1, width - pad);
    const frac = clamp((T - S.view.s) / viewSpan(), 0, 1);
    return { x: pad + frac * trackW, pad, trackW, width };
  }

  function setView(start, span) {
    span = clamp(span, MIN_SPAN, DAY);
    start = clamp(start, 0, DAY - span);
    S.view = { s: start, e: start + span };
    drawTimeline();
    updateZoomUi();
    paintCursor(multiActive() ? S.multi.time : (S.tlPos || currentAbs()));
  }

  function currentAnchor() {
    const t = S.gapPos != null ? S.gapPos : (S.idx >= 0 ? currentAbs() : S.tlPos);
    if (t >= S.view.s && t <= S.view.e) return t;
    return (S.view.s + S.view.e) / 2;
  }

  function zoomToSpan(targetSpan, anchor) {
    targetSpan = clamp(targetSpan, MIN_SPAN, DAY);
    if (anchor == null || !isFinite(anchor)) anchor = multiActive() ? S.multi.time : currentAnchor();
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
    if (S.tlCollapsed) return;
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
    const width = el.tl.clientWidth || 800;
    const pad = multiActive() ? tlLanePad(width) : 0;
    const trackW = Math.max(1, width - pad);
    const step = pickTickStep(span);
    const first = Math.ceil(S.view.s / step) * step;
    const narrow = width < 520;
    const labelW = narrow ? 30 : 36, gap = narrow ? 6 : 8;
    const marks = [];
    let lastRight = -Infinity;
    for (let t = first; t <= S.view.e + 0.001; t += step) {
      if (t < 0 || t > DAY) continue;
      const px = pad + ((t - S.view.s) / span) * trackW;
      const edgeStart = px < pad + 22;
      const edgeEnd = px > width - 22;
      let left, right, cls = "";
      if (edgeStart) { left = px; right = px + labelW; cls = ' class="edge-start"'; }
      else if (edgeEnd) { left = px - labelW; right = px; cls = ' class="edge-end"'; }
      else { left = px - labelW / 2; right = px + labelW / 2; }
      if (left < lastRight + gap) {
        if (!edgeEnd) continue;
        // 最右侧的整点标签优先保留：与上一刻度重叠时先去掉上一刻度
        while (marks.length && !marks[marks.length - 1].edgeStart && marks[marks.length - 1].right + gap > left) marks.pop();
        lastRight = marks.length ? marks[marks.length - 1].right : -Infinity;
        if (left < lastRight + gap) continue;
      }
      const pct = (px / width) * 100;
      marks.push({ left, right, edgeStart, html: `<span${cls} style="left:${pct.toFixed(2)}%">${hm(t)}</span>` });
      lastRight = right;
    }
    el.tlScale.innerHTML = marks.map((m) => m.html).join("");
  }

  function updateZoomUi() {
    const span = viewSpan();
    if (el.tlZoomLabel) el.tlZoomLabel.textContent = spanLabel(span);
    if (el.tlZoomIn) el.tlZoomIn.disabled = span <= MIN_SPAN + 0.5;
    if (el.tlZoomOut) el.tlZoomOut.disabled = span >= DAY - 0.5;
    if (el.tlFit) el.tlFit.disabled = span >= DAY - 0.5;
    if (el.overview) el.overview.hidden = S.tlCollapsed || span >= DAY - 0.5;
    renderScale();
    drawOverview();
  }

  // 合并相邻片段（间隔 ≤2 秒视为连续），缓存与未缓存分开，缓存过的更亮
  function mergeTlBlocks(segs) {
    const blocks = [];
    let cur = null;
    for (const s of segs) {
      const e = s.s + s.t;
      const cached = !!s.cached;
      if (cur && cur.cached === cached && s.s - cur.e <= 2) cur.e = Math.max(cur.e, e);
      else { cur = { b: s.s, e, cached }; blocks.push(cur); }
    }
    return blocks;
  }

  function drawTimeline() {
    if (S.tlCollapsed) return;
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
    const cText = cssVar("--txt-dim", "#3c3c43");

    const multi = multiActive();
    const lanes = multi ? multiLanes() : null;
    const padCss = multi ? tlLanePad(rect.width) : 0;
    const pad = Math.round(padCss * dpr);
    const trackW = Math.max(1, w - pad);

    g.fillStyle = cTrack;
    g.fillRect(0, 0, w, h);

    const span = viewSpan();
    const per = trackW / span;
    const step = pickTickStep(span);
    const firstTick = Math.ceil(S.view.s / step) * step;
    g.strokeStyle = cLine;
    g.lineWidth = Math.max(1, dpr * 0.5);
    for (let t = firstTick; t <= S.view.e + 0.001; t += step) {
      const x = Math.round(pad + (t - S.view.s) * per) + 0.5;
      g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke();
    }

    const segs = tlSegs();
    if (multi) S.blocks = mergeTlBlocks(S.multi.allSegs);
    else S.blocks = segs.length ? mergeTlBlocks(segs) : [];

    if (multi && lanes.length) {
      // 多画面：每个摄像头一条泳道，共享缩放与时间窗，方便比对哪路在哪个时段有录像
      const padY = Math.max(3 * dpr, Math.round(h * 0.06));
      const laneH = (h - padY * 2) / lanes.length;
      lanes.forEach((lane, li) => {
        const y0 = padY + li * laneH;
        if (li > 0) {
          g.strokeStyle = cLine;
          g.beginPath(); g.moveTo(0, Math.round(y0) + 0.5); g.lineTo(w, Math.round(y0) + 0.5); g.stroke();
        }
        // 左侧摄像头名标签
        const fs = Math.max(9, Math.min(12, (laneH / dpr) * 0.62)) * dpr;
        g.font = `600 ${fs.toFixed(1)}px ${TL_FONT}`;
        g.fillStyle = cText;
        g.textAlign = "left";
        g.textBaseline = "middle";
        let label = String(lane.cam || "");
        const maxLabelW = Math.max(12 * dpr, pad - 12 * dpr);
        if (g.measureText(label).width > maxLabelW) {
          while (label.length > 1 && g.measureText(label + "…").width > maxLabelW) label = label.slice(0, -1);
          label += "…";
        }
        g.fillText(label, 8 * dpr, y0 + laneH / 2);
        // 录像块
        const blocks = mergeTlBlocks(lane.segs);
        const bh = Math.max(4 * dpr, Math.min(laneH * 0.58, 15 * dpr));
        const y = y0 + (laneH - bh) / 2;
        for (const blk of blocks) {
          if (blk.e < S.view.s || blk.b > S.view.e) continue;
          const x = Math.max(pad, pad + (blk.b - S.view.s) * per);
          const xe = Math.min(w, pad + (blk.e - S.view.s) * per);
          const bw = Math.max(2.5 * dpr, xe - x);
          g.fillStyle = cAccent;
          g.globalAlpha = blk.cached ? 0.95 : 0.45;
          g.beginPath();
          const rad = Math.min(3 * dpr, bw / 2, bh / 2);
          if (g.roundRect) g.roundRect(x, y, bw, bh, rad);
          else g.rect(x, y, bw, bh);
          g.fill();
        }
        g.globalAlpha = 1;
      });
      drawOverview();
      multiDrawAllMinis();
      return;
    }

    if (!segs.length) { drawOverview(); return; }

    const y = Math.round(h * 0.24);
    const bh = Math.round(h * 0.52);
    g.fillStyle = cAccent;
    for (const blk of S.blocks) {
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
    if (S.tlCollapsed) { el.cursor.hidden = true; return; }
    const span = viewSpan();
    if (absSec < S.view.s || absSec > S.view.e) {
      el.cursor.hidden = true;
      return;
    }
    el.cursor.hidden = false;
    const { x } = tlSecToXY(absSec);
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
      const pad = multiActive() ? tlLanePad(r.width) : 0;
      const frac = clamp((T - S.view.s) / viewSpan(), 0, 1);
      const px = pad + frac * Math.max(1, r.width - pad);
      const minX = Math.min(pad + 46, r.width / 2);
      const maxX = Math.max(r.width - 46, r.width / 2);
      el.hover.style.left = `${clamp(px, minX, maxX)}px`;
      el.hover.classList.add("show");
      if (multiActive()) {
        const lanes = multiLanes();
        const avail = lanes.map((l) => ({ cam: l.cam, ok: multiIndexAt(l.segs, T) >= 0 }));
        const has = avail.some((a) => a.ok);
        const shown = avail.slice(0, 3).map((a) => `${esc(a.cam)}${a.ok ? " 有" : " 无"}`).join(" · ")
          + (avail.length > 3 ? ` · +${avail.length - 3}` : "");
        el.hover.innerHTML = `<b>${hms(T)}</b><span class="tl-hover-tag${has ? "" : " off"}">${shown}</span>`;
      } else {
        const has = indexAt(T) >= 0;
        el.hover.innerHTML =
          `<b>${hms(T)}</b><span class="tl-hover-tag${has ? "" : " off"}">${has ? "有录像" : "无录像"}</span>`;
      }
    }

    function commitScrub(T) {
      if (multiActive()) { multiSeekFromBottom(T, true); return; }
      const i = indexAt(T);
      if (i >= 0) seekTo(T, true);
      else positionEmpty(T);
    }

    el.tl.addEventListener("pointerdown", (e) => {
      if (!tlHasData()) return;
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
      if (!tlHasData()) return;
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
        const pad = multiActive() ? tlLanePad(r.width) : 0;
        const dx = e.clientX - drag.startX;
        const shift = -(dx / Math.max(1, r.width - pad)) * (drag.view.e - drag.view.s);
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
      if (!tlHasData()) return;
      e.preventDefault();
      if (viewSpan() <= MIN_SPAN + 0.5) fitDay();
      else zoomIn(tlXToSec(e.clientX));
    });

    el.tl.addEventListener("wheel", (e) => {
      if (!tlHasData()) return;
      e.preventDefault();
      const r = el.tl.getBoundingClientRect();
      if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
        const pad = multiActive() ? tlLanePad(r.width) : 0;
        const shift = (e.deltaX / Math.max(1, r.width - pad)) * viewSpan();
        setView(S.view.s + shift, viewSpan());
        return;
      }
      const T = tlXToSec(e.clientX);
      const factor = Math.exp(clamp(e.deltaY, -240, 240) * 0.0016);
      zoomToSpan(viewSpan() * factor, T);
    }, { passive: false });

    el.tl.addEventListener("keydown", (e) => {
      if (!tlHasData()) return;
      const k = e.key;
      if (k === "+" || k === "=") { e.preventDefault(); e.stopPropagation(); zoomIn(); }
      else if (k === "-" || k === "_") { e.preventDefault(); e.stopPropagation(); zoomOut(); }
      else if (k === "0") { e.preventDefault(); e.stopPropagation(); fitDay(); }
      else if (k === "ArrowLeft" || k === "ArrowRight") {
        e.preventDefault(); e.stopPropagation();
        const dir = k === "ArrowLeft" ? -1 : 1;
        const step = e.shiftKey ? 60 : 5;
        const base = multiActive() ? S.multi.time : currentAbs();
        commitScrub(clamp(base + dir * step, 0, DAY - 1));
      }
    });

    if (el.overview) {
      let odrag = null;
      el.overview.addEventListener("pointerdown", (e) => {
        if (!tlHasData() || !(e.button === 0 || e.pointerType === "touch")) return;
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
    initTimelineChrome();
    updateZoomUi();
  }

  /* 时间轴高度（拖动顶部细条）与折叠（tl-head 右侧按钮），按单画面 / 多画面分别记住 */
  function tlReadSaved(key) {
    try {
      const v = Number(localStorage.getItem(key));
      return isFinite(v) && v > 0 ? v : 0;
    } catch (_) { return 0; }
  }
  function tlWriteSaved(key, value) {
    try {
      if (value == null) localStorage.removeItem(key);
      else localStorage.setItem(key, String(value));
    } catch (_) {}
  }
  function multiDefaultTlHeight() {
    const lanes = Math.max(1, multiLanes().length);
    return clamp(22 + lanes * 30, 96, 260);
  }
  function applyTlHeight(height, persist) {
    const h = clamp(Math.round(Number(height) || TL_DEFAULT_H), TL_MIN_H, TL_MAX_H);
    S.tlHeight = h;
    if (el.tlWrap) el.tlWrap.style.setProperty("--tl-h", `${h}px`);
    if (el.tlResize) el.tlResize.setAttribute("aria-valuenow", String(h));
    if (persist) tlWriteSaved(multiActive() ? "cam.tlHeight.multi" : "cam.tlHeight.single", h);
    if (S.tlCollapsed) return;
    drawTimeline();
    updateZoomUi();
    paintCursor(multiActive() ? S.multi.time : (S.tlPos || currentAbs()));
  }
  function enterMultiTimeline() {
    const saved = tlReadSaved("cam.tlHeight.multi");
    applyTlHeight(saved > 0 ? saved : multiDefaultTlHeight(), false);
  }
  function syncMultiTimelineHeight() {
    if (!multiActive()) return;
    if (!tlReadSaved("cam.tlHeight.multi")) applyTlHeight(multiDefaultTlHeight(), false);
  }
  function leaveMultiTimeline() {
    const saved = tlReadSaved("cam.tlHeight.single");
    if (saved > 0) applyTlHeight(saved, false);
    else {
      if (el.tlWrap) el.tlWrap.style.removeProperty("--tl-h");
      const cssH = parseFloat(getComputedStyle(el.tlWrap).getPropertyValue("--tl-h"));
      S.tlHeight = isFinite(cssH) && cssH > 0 ? cssH : TL_DEFAULT_H;
      if (el.tlResize) el.tlResize.setAttribute("aria-valuenow", String(Math.round(S.tlHeight)));
    }
  }
  function setTlCollapsed(collapsed, persist = true) {
    S.tlCollapsed = !!collapsed;
    if (el.tlWrap) el.tlWrap.classList.toggle("collapsed", S.tlCollapsed);
    if (el.tlCollapse) {
      el.tlCollapse.setAttribute("aria-expanded", S.tlCollapsed ? "false" : "true");
      const label = S.tlCollapsed ? "展开时间轴" : "收起时间轴";
      el.tlCollapse.title = label;
      el.tlCollapse.setAttribute("aria-label", label);
    }
    if (persist) tlWriteSaved("cam.tlCollapsed", S.tlCollapsed ? "1" : "0");
    if (S.tlCollapsed) {
      if (el.hover) el.hover.classList.remove("show");
      if (el.cursor) el.cursor.hidden = true;
      return;
    }
    drawTimeline();
    updateZoomUi();
    paintCursor(multiActive() ? S.multi.time : (S.tlPos || currentAbs()));
  }
  function initTimelineChrome() {
    const savedSingle = tlReadSaved("cam.tlHeight.single");
    if (savedSingle > 0) {
      const h = clamp(savedSingle, TL_MIN_H, TL_MAX_H);
      S.tlHeight = h;
      if (el.tlWrap) el.tlWrap.style.setProperty("--tl-h", `${h}px`);
      if (el.tlResize) el.tlResize.setAttribute("aria-valuenow", String(h));
    } else {
      const cssH = parseFloat(getComputedStyle(el.tlWrap).getPropertyValue("--tl-h"));
      S.tlHeight = isFinite(cssH) && cssH > 0 ? cssH : TL_DEFAULT_H;
    }
    setTlCollapsed(tlReadSaved("cam.tlCollapsed") === 1, false);

    if (el.tlCollapse) {
      el.tlCollapse.addEventListener("click", () => setTlCollapsed(!S.tlCollapsed, true));
    }
    if (!el.tlResize) return;
    let rdrag = null;
    const currentH = () => {
      const v = parseFloat(el.tlWrap.style.getPropertyValue("--tl-h"));
      return isFinite(v) && v > 0 ? v : S.tlHeight;
    };
    const resetHeight = () => {
      if (multiActive()) {
        if (tlReadSaved("cam.tlHeight.multi")) tlWriteSaved("cam.tlHeight.multi", null);
        applyTlHeight(multiDefaultTlHeight(), false);
      } else {
        tlWriteSaved("cam.tlHeight.single", null);
        if (el.tlWrap) el.tlWrap.style.removeProperty("--tl-h");
        const cssH = parseFloat(getComputedStyle(el.tlWrap).getPropertyValue("--tl-h"));
        S.tlHeight = isFinite(cssH) && cssH > 0 ? cssH : TL_DEFAULT_H;
        el.tlResize.setAttribute("aria-valuenow", String(Math.round(S.tlHeight)));
        if (!S.tlCollapsed) { drawTimeline(); updateZoomUi(); paintCursor(S.tlPos || currentAbs()); }
      }
    };
    const moveResize = (clientY) => {
      const h = clamp(rdrag.startH + (rdrag.startY - clientY), TL_MIN_H, TL_MAX_H);
      applyTlHeight(h, false);
    };
    el.tlResize.addEventListener("pointerdown", (e) => {
      if (S.tlCollapsed || e.button !== 0) return;
      rdrag = { pointerId: e.pointerId, startY: e.clientY, startH: currentH(), moved: false };
      el.tlResize.classList.add("dragging");
      try { el.tlResize.setPointerCapture(e.pointerId); } catch (_) {}
      e.preventDefault();
      e.stopPropagation();
    });
    el.tlResize.addEventListener("pointermove", (e) => {
      if (!rdrag || rdrag.pointerId !== e.pointerId) return;
      if (Math.abs(e.clientY - rdrag.startY) > 2) rdrag.moved = true;
      moveResize(e.clientY);
    });
    const endResize = (e) => {
      if (!rdrag || rdrag.pointerId !== e.pointerId) return;
      const moved = rdrag.moved;
      rdrag = null;
      el.tlResize.classList.remove("dragging");
      try { el.tlResize.releasePointerCapture(e.pointerId); } catch (_) {}
      if (moved && e.type === "pointerup") {
        tlWriteSaved(multiActive() ? "cam.tlHeight.multi" : "cam.tlHeight.single", S.tlHeight);
      }
    };
    el.tlResize.addEventListener("pointerup", endResize);
    el.tlResize.addEventListener("pointercancel", endResize);
    el.tlResize.addEventListener("dblclick", (e) => {
      e.preventDefault();
      resetHeight();
    });
    el.tlResize.addEventListener("keydown", (e) => {
      const k = e.key;
      if (k === "ArrowUp" || k === "ArrowDown") {
        e.preventDefault();
        e.stopPropagation();
        const next = clamp(currentH() + (k === "ArrowUp" ? 16 : -16), TL_MIN_H, TL_MAX_H);
        applyTlHeight(next, true);
      } else if (k === "Home" || k === "0") {
        e.preventDefault();
        e.stopPropagation();
        resetHeight();
      } else if (k === "End") {
        e.preventDefault();
        e.stopPropagation();
        applyTlHeight(TL_MAX_H, true);
      }
    });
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
      el.fsTitle.textContent = mode === "dest" ? "选择整理合并目标目录"
        : mode === "link" ? "添加活动录像目录" : "选择录像文件夹";
    }
    el.fsOk.textContent = mode === "dest" ? "用这个目录" : mode === "link" ? "添加这个目录" : "用这个文件夹";
    el.fsOk.disabled = false;
    const extra = el.fsModal.querySelector(".fs-extra");
    if (extra) extra.hidden = pickMode;
    if (hint) el.fsHint.textContent = hint;
    else el.fsHint.textContent = mode === "dest"
      ? "选中用于归档的新目录，点右下角确认（需有读写权限）"
      : mode === "link"
        ? "选中要添加的录像目录，点右下角确认（可添加多个，查看目录可只读）"
        : "选中包含录像的目录，点右下角确认";
    if (el.fsNote) {
      const restricted = !!(S.cfg && S.cfg.restricted);
      if (mode === "dest") {
        el.fsNote.innerHTML = "仅可选择<strong>飞牛授权且具有读写权限</strong>的目录；目标目录不能与摄像头实际录像文件夹（如 客厅、xiaomi_camera_videos）相同或互相嵌套，但可以与查看录像总目录下的摄像头文件夹同级（例如总目录里的归档文件夹）。";
      } else if (mode === "link") {
        el.fsNote.innerHTML = "仅可选择<strong>飞牛授权目录</strong>中的文件夹；可添加多个活动目录（直接添加某个摄像头文件夹也可以），应用会一起扫描并把同名摄像头文件夹合并到一条时间轴；查看目录可只读，整理合并目标才需要写入权限。";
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
        el.fsHint.textContent = "当前目录没有读写权限，不能用于整理合并或关联；请选择飞牛授权且可写的文件夹";
      } else if (S.fs.mode === "dest") {
        el.fsHint.textContent = "当前目录可写，可直接确认作为整理合并目标，也可点「新建文件夹」创建子文件夹";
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
      if (S.fs.mode === "dest") el.fsHint.textContent = "已进入新建的子文件夹，可点右下角「用这个目录」确认作为整理合并目标";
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
    if (el.camSwitchBtn) el.camSwitchBtn.onclick = onFolderNav;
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
    if (multiActive()) {
      S.multi.rate = r;
      for (const t of S.multi.tiles) { if (t.video) t.video.playbackRate = r; }
      el.rateSel.value = String(r);
      multiUpdateStageBar();
      return;
    }
    S.rate = r;
    el.video.playbackRate = r;
    el.rateSel.value = String(r);
  }

  function bindControls() {
    el.play.onclick = togglePlay;
    el.prev.onclick = goPrev;
    el.next.onclick = goNext;
    el.back10.onclick = () => seekTo(currentAbs() - 10, multiActive() ? S.multi.playing : S.playing);
    el.fwd10.onclick = () => seekTo(currentAbs() + 10, multiActive() ? S.multi.playing : S.playing);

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
      if (multiActive()) return toast("多画面下暂不支持截图，切回单摄像头后可以截图", 2400);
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
      else {
        const target = multiActive() ? el.stage : el.player;
        if (target && target.requestFullscreen) target.requestFullscreen();
      }
    };

    [[el.jump, el.jumpBottom], [el.jumpBottom, el.jump]].forEach(([input, other]) => {
      if (!input) return;
      input.addEventListener("keydown", (e) => {
        if (e.key !== "Enter") return;
        const t = parseTime(input.value);
        if (t == null) return toast("格式：16:20 或 16:20:30");
        if (!S.segs.length) return toast("先选一个有录像的日期");
        const empty = indexAt(t) < 0;
        seekTo(t, true);
        if (empty) toast(gapStatus(t), 2600);
        if (other) other.value = input.value.trim();
        input.blur();
      });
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
      if (el.helpModal && el.helpModal.hidden === false) {
        if (e.key === "Escape") closeHelp();
        return;
      }
      if (el.mtConfirm && el.mtConfirm.hidden === false) {
        if (e.key === "Escape") closeMtConfirm(false);
        return;
      }
      if (el.exModal && el.exModal.hidden === false) {
        if (e.key === "Escape") closeExport();
        return;
      }
      if (el.stModal && el.stModal.hidden === false) {
        if (e.key === "Escape") closeSettings();
        return;
      }
      if (el.fsModal.hidden === false) {
        if (e.key === "Escape") closeFolderPicker();
        return;
      }
      if (multiActive()) {
        if (e.key === "Escape") { multiClose(); return; }
        if (e.target && e.target.closest && e.target.closest("input, textarea, select")) return;
        if (e.key === " ") { e.preventDefault(); togglePlay(); return; }
        if (e.key === "ArrowLeft") { e.preventDefault(); multiSeekFromBottom(S.multi.time - 10, S.multi.playing); return; }
        if (e.key === "ArrowRight") { e.preventDefault(); multiSeekFromBottom(S.multi.time + 10, S.multi.playing); return; }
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
      else if (k === "j" || k === "J") seekTo(currentAbs() - 10, multiActive() ? S.multi.playing : S.playing);
      else if (k === "l" || k === "L") seekTo(currentAbs() + 10, multiActive() ? S.multi.playing : S.playing);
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
      rsTimer = setTimeout(() => {
        const t = multiActive() ? S.multi.time : (S.tlPos || currentAbs());
        drawTimeline();
        updateZoomUi();
        paintCursor(t);
      }, 120);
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
  /* ----------------------------- 导出视频 --------------------------- */
  const EX_STATUS = {
    queued: "排队中", running: "正在合并", done: "已完成",
    error: "失败", expired: "已过期", deleted: "已删除",
  };
  const EX_ACTIVE = new Set(["queued", "running"]);

  function exPad2(n) { return String(n).padStart(2, "0"); }
  function exLocalInput(d) {
    return `${d.getFullYear()}-${exPad2(d.getMonth() + 1)}-${exPad2(d.getDate())}T` +
      `${exPad2(d.getHours())}:${exPad2(d.getMinutes())}:${exPad2(d.getSeconds())}`;
  }
  function exDefaultRange() {
    const now = new Date();
    const fallbackDay = `${now.getFullYear()}-${exPad2(now.getMonth() + 1)}-${exPad2(now.getDate())}`;
    const day = S.date || ((S.days[0] && S.days[0].date) || fallbackDay);
    let sec = 0;
    if (S.date && S.segs.length) {
      sec = Math.round(multiActive() ? S.multi.time : (S.tlPos || currentAbs() || 0));
    }
    sec = Math.max(0, Math.min(DAY - 1, sec));
    const start = new Date(`${day}T00:00:00`);
    if (isNaN(start.getTime())) start.setTime(now.getTime());
    start.setSeconds(sec, 0);
    const end = new Date(start.getTime() + 10 * 60 * 1000);
    return { start: exLocalInput(start), end: exLocalInput(end) };
  }

  function exSetMsg(text, kind = "") {
    if (!el.exFormMsg) return;
    el.exFormMsg.textContent = text || "";
    el.exFormMsg.className = "ex-form-msg" + (kind ? ` ${kind}` : "");
  }

  function exApplyState(data) {
    S.ex.state = data || null;
    const cfg = (data && data.config) || {};
    const keep = Number(cfg.keep_days || (S.cfg && S.cfg.export_keep_days) || 3);
    if (el.exKeepDaysText) el.exKeepDaysText.textContent = String(keep);
    const summary = (data && data.summary) || {};
    const active = Number(summary.active || 0);
    const done = Number(summary.done || 0);
    const doneBytes = Number(summary.done_bytes || 0);
    if (el.exSummary) {
      el.exSummary.textContent = `${active ? `进行中 ${active} · ` : ""}已完成 ${done} 个` +
        (done ? `（${humanSize(doneBytes)}）` : "") + ` · 保留 ${keep} 天`;
    }
    const maxRange = Number(cfg.max_range_days || 7);
    if (el.exHint) {
      el.exHint.textContent = `可自由选择起止日期与时间（支持跨天，单次最长 ${maxRange} 天）。` +
        "会合并当前摄像头在该时段内的录像片段；先在 NAS 上无损合并，失败时自动转码合并，完成后从下方记录下载。";
    }
    exRenderRecords((data && data.records) || []);
    stRenderExportState(data);
    if (S.ex.open) {
      const hasActive = ((data && data.records) || []).some((r) => EX_ACTIVE.has(r.status));
      if (hasActive) exStartPolling(); else exStopPolling();
    }
  }

  function exRenderRecords(records) {
    if (!el.exRecords) return;
    if (!records.length) {
      el.exRecords.innerHTML = `<div class="ex-empty">还没有导出记录。选择时间范围后点「开始合并」，任务完成后会在这里提供下载。</div>`;
      return;
    }
    el.exRecords.innerHTML = records.map((r) => {
      const status = r.status || "error";
      const label = EX_STATUS[status] || status;
      const pct = Math.max(0, Math.min(100, Number(r.progress || 0)));
      const active = EX_ACTIVE.has(status);
      const canDel = status === "done" && r.downloadable;
      const parts = [];
      if (r.created_ts) parts.push(`创建 ${esc(shortTime(r.created_ts))}`);
      if (r.segments) parts.push(`${Number(r.segments).toLocaleString()} 个片段`);
      if (r.size) parts.push(humanSize(Number(r.size)));
      if (r.expires_ts && status === "done") parts.push(`保留至 ${esc(shortTime(r.expires_ts))}`);
      if (r.finished_ts && status === "error") parts.push(`失败于 ${esc(shortTime(r.finished_ts))}`);
      const idAttr = esc(r.id || "");
      const dl = r.downloadable
        ? `<a class="pill on ex-download" href="${esc(url(`/api/exports/download?id=${encodeURIComponent(r.id)}`))}" download="${esc(r.filename || "")}">下载视频</a>`
        : "";
      const del = canDel
        ? `<button class="pill ex-del" type="button" data-id="${idAttr}" data-name="${esc(r.filename || "")}">删除文件</button>`
        : "";
      const retry = status === "error"
        ? `<button class="pill on ex-retry" type="button" data-id="${idAttr}">重试</button>`
        : "";
      return `<article class="ex-rec ex-rec-${esc(status)}" data-id="${idAttr}">
        <div class="ex-rec-head">
          <div class="ex-rec-title">
            <b>${esc(r.camera || "全部摄像头")}</b>
            <span class="ex-rec-range">${esc(r.start_text || "")} → ${esc(r.end_text || "")}</span>
          </div>
          <span class="ex-badge ex-badge-${esc(status)}">${esc(label)}</span>
        </div>
        ${active ? `<div class="ex-progress" role="progressbar" aria-label="导出进度" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}"><i style="width:${pct}%"></i></div>
          <p class="ex-rec-msg">${esc(r.message || "正在处理…")}${status === "running" ? ` ${pct}%` : ""}</p>` : ""}
        <div class="ex-rec-meta">${parts.map((t) => `<span>${t}</span>`).join("")}</div>
        ${status === "error" && r.error ? `<p class="ex-rec-err">${esc(r.error)}</p>` : ""}
        ${(!active && (status === "expired" || status === "deleted")) ? `<p class="ex-rec-msg">${esc(r.message || label)}</p>` : ""}
        <div class="ex-rec-actions">${retry}${dl}${del}${retry || dl || del ? "" : `<span class="ex-rec-msg">${status === "done" ? (r.message || "文件不可用") : ""}</span>`}</div>
      </article>`;
    }).join("");
    el.exRecords.querySelectorAll(".ex-retry").forEach((btn) => {
      btn.onclick = async () => {
        if (!btn.dataset.id) return;
        btn.disabled = true;
        exSetMsg("正在重新排队导出任务…");
        try {
          const res = await api("/api/exports/retry", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: btn.dataset.id }),
          });
          if (res && res.state) exApplyState(res.state);
          exSetMsg("已重新排队导出任务，正在 NAS 本地合并；完成后可在下方记录下载。", "ok");
          await exLoad(true);
          exStartPolling();
        } catch (e) {
          exSetMsg(`重试失败：${e.message}`, "err");
          btn.disabled = false;
        }
      };
    });
    el.exRecords.querySelectorAll(".ex-del").forEach((btn) => {
      btn.onclick = async () => {
        if (!btn.dataset.id) return;
        const ok = await confirmMt({
          title: "删除导出文件？",
          message: `将删除 NAS 本地的导出文件「${btn.dataset.name || "导出视频"}」，记录会标记为已删除，无法恢复。`,
          okLabel: "删除文件", danger: true,
        });
        if (!ok) return;
        btn.disabled = true;
        try {
          const res = await api("/api/exports/delete", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: btn.dataset.id }),
          });
          if (res && res.state) exApplyState(res.state);
          exSetMsg("已删除导出文件。", "ok");
        } catch (e) {
          exSetMsg(`删除失败：${e.message}`, "err");
          btn.disabled = false;
        }
      };
    });
  }

  function exStopPolling() {
    if (S.ex.timer) {
      clearInterval(S.ex.timer);
      S.ex.timer = null;
    }
  }
  function exStartPolling() {
    if (S.ex.timer) return;
    S.ex.timer = setInterval(() => {
      if (S.ex.open && !S.ex.loading) exLoad(true);
    }, 2000);
  }

  async function exLoad(silent = false) {
    if (!el.exModal || S.ex.loading) return;
    S.ex.loading = true;
    try {
      const data = await api("/api/exports");
      exApplyState(data);
    } catch (e) {
      if (!silent) exSetMsg(`读取导出记录失败：${e.message}`, "err");
      if (!silent && el.exSummary) el.exSummary.textContent = "读取导出记录失败";
    } finally {
      S.ex.loading = false;
    }
  }

  function openExport() {
    if (!el.exModal || S.ex.open) return;
    S.ex.open = true;
    S.ex.prevFocus = document.activeElement;
    el.side.classList.remove("open");
    const range = exDefaultRange();
    if (el.exStart) el.exStart.value = range.start;
    if (el.exEnd) el.exEnd.value = range.end;
    if (el.exCamNote) {
      el.exCamNote.textContent = S.camCur
        ? `当前摄像头：${S.camCur}`
        : ((S.cfg && S.cfg.root) ? "当前摄像头：全部摄像头" : "尚未选择录像目录");
    }
    exSetMsg("");
    el.exModal.hidden = false;
    exLoad(false);
    setTimeout(() => { try { el.exStart && el.exStart.focus(); } catch (_) {} }, 40);
  }

  function closeExport() {
    if (!S.ex.open || !el.exModal) return;
    S.ex.open = false;
    exStopPolling();
    el.exModal.hidden = true;
    const f = S.ex.prevFocus;
    S.ex.prevFocus = null;
    if (f && f.focus) { try { f.focus({ preventScroll: true }); } catch (_) {} }
  }

  async function exCreateJob() {
    if (S.ex.busy) return;
    const start = el.exStart ? el.exStart.value : "";
    const end = el.exEnd ? el.exEnd.value : "";
    if (!start || !end) return exSetMsg("请选择开始时间和结束时间。", "err");
    const ds = new Date(start), de = new Date(end);
    if (isNaN(ds.getTime()) || isNaN(de.getTime())) return exSetMsg("时间格式不正确。", "err");
    if (de <= ds) return exSetMsg("结束时间需晚于开始时间。", "err");
    const maxDays = Number(S.ex.state?.config?.max_range_days || 7);
    if ((de - ds) / 1000 > maxDays * 86400) {
      return exSetMsg(`单次导出最长 ${maxDays} 天，请缩短时间范围。`, "err");
    }
    S.ex.busy = true;
    if (el.exCreate) el.exCreate.disabled = true;
    exSetMsg("正在创建导出任务…");
    try {
      const res = await api("/api/exports", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ camera: S.camCur || "", start, end }),
      });
      exSetMsg("已创建导出任务，正在 NAS 本地合并；完成后可在下方记录下载。", "ok");
      if (res && res.state) exApplyState(res.state);
      await exLoad(true);
      exStartPolling();
    } catch (e) {
      exSetMsg(`创建失败：${e.message}`, "err");
    } finally {
      S.ex.busy = false;
      if (el.exCreate) el.exCreate.disabled = false;
    }
  }

  function bindExport() {
    if (!el.exModal) return;
    if (el.exClose) el.exClose.onclick = closeExport;
    if (el.exDone) el.exDone.onclick = closeExport;
    el.exModal.addEventListener("click", (e) => { if (e.target === el.exModal) closeExport(); });
    if (el.exCreate) el.exCreate.onclick = exCreateJob;
    if (el.exRefresh) el.exRefresh.onclick = () => exLoad(false);
    if (el.exOpenConfig) el.exOpenConfig.onclick = () => {
      closeExport();
      openSettings("config", true);
    };
    if (el.exStart) el.exStart.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); el.exEnd && el.exEnd.focus(); }
    });
    if (el.exEnd) el.exEnd.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); exCreateJob(); }
    });
    if (el.exRecords) el.exRecords.addEventListener("click", (e) => {
      const a = e.target && e.target.closest ? e.target.closest(".ex-download") : null;
      if (a) exSetMsg("正在从 NAS 下载导出文件…", "ok");
    });
  }

/* ----------------------------- 定时任务 --------------------------- */
  const MT_LABEL = { compress: "转码压缩", cleanup: "清理删除", migrate: "整理合并", restore: "恢复", rollback_migration: "回滚整理合并" };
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
        ? `当前仅显示并处理「${cur}」；三个任务按摄像头分别保存`
        : "还没有绑定摄像头；任务会按全部录像处理。请先到「目录与摄像头」确认归属。";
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

  function confirmMt({ title, message, okLabel = "确认", danger = false, hideCancel = false }) {
    return new Promise((resolve) => {
      S.mt.confirmResolve = resolve;
      el.mtConfirmTitle.textContent = title;
      el.mtConfirmBody.textContent = message;
      el.mtConfirmOk.textContent = okLabel;
      el.mtConfirmOk.classList.toggle("danger-pill", !!danger);
      el.mtConfirmCancel.hidden = !!hideCancel;
      el.mtConfirm.hidden = false;
      setTimeout(() => (hideCancel ? el.mtConfirmOk : el.mtConfirmCancel).focus(), 30);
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
    const compText = `${camTxt}已转码记录：${comp.count} 个` + (comp.saved ? ` · 累计省下 ${humanSize(comp.saved)}` : "");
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
    if (!el.mtMigrateTime.value) throw new Error("请填写整理合并执行时间");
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
      mtMsg("请先选择整理合并目标目录，再开启每日整理合并", "err");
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
        title: `开启摄像头「${mtCam() || "全部"}」的每日清理删除？`,
        message: `开启后每天 ${el.mtCleanupTime.value || "03:00"} 只清理摄像头「${mtCam() || "全部"}」的录像，满足任意一条即执行：${rules.join(" 或 ")}。\n处理方式：${action}。\n可随时关闭清理删除，不影响其他摄像头。`,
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
        title: `开启摄像头「${mtCam() || "全部"}」的每日整理合并？`,
        message: `开启后每天 ${el.mtMigrateTime.value || "04:00"} 只整理合并摄像头「${mtCam() || "全部"}」在活动目录里的旧录像到：\n${dest}\n目录模板：${dirTpl}\n文件名模板：${nameTpl}.mp4\n文件合并：${mergeTxt}\n逐个复制并校验 SHA-256 后才删除源文件；完成后原目录继续作为活动目录，新目录会自动关联为归档目录并自动合并到当前摄像头，无需手动绑定；失败自动回滚。不影响其他摄像头。`,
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
    return { title: `${camTxt}将整理合并 ${s.files} 个片段`, meta: `共 ${humanSize(s.bytes || 0)}${merge} · 目标 ${s.dest || ""}${tpl}${skipped}` };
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
        html += `<div class="mt-plan-tip mt-plan-compress">检测到 ${hint.files} 个尚未压缩的大文件（合计 ${humanSize(hint.bytes || 0)}），可先到「转码压缩」处理，通常能在少删录像的前提下腾出空间。<button class="pill" type="button" data-goto-compress>去转码压缩</button><span class="mt-plan-note">仅手动预览提示；清理删除不会提醒压缩。</span></div>`;
      }
    }
    if (task === "migrate" && s.skipped_recent > 0) {
      html += `<div class="mt-plan-tip">最近 2 分钟内仍在写入的 ${s.skipped_recent} 个文件已自动跳过，避免影响摄像头录像；下次整理合并时会再处理。</div>`;
    }
    if (task === "migrate" && s.files > 0) {
      const layout = s.dir_template ? `${s.dir_template}/${s.name_template}.mp4` : (s.layout || "");
      html += `<div class="mt-plan-tip">归档规则：<code>${esc(layout)}</code> · ${s.merge === "hourly"
        ? `按小时合并：${s.files} 个片段将合并为 ${s.outputs != null ? s.outputs : "?"} 个文件（合并期间会核对源文件未被改写，失败回退重编码，校验可播放后才替换源文件）`
        : "不合并：每个片段生成一个文件，逐个复制并校验 SHA-256 后才删除源文件"}。</div>`;
    }
    if (task === "migrate" && s.conflicts) {
      html += `<div class="mt-plan-warn">有 ${s.conflicts} 个输出目标存在冲突：目标目录已有同名文件，或当前模板让多个片段映射到同一路径。为避免覆盖不会开始整理合并，请更换目标目录或调整目录/文件名模板。</div>`;
    }
    if (!hasWork) {
      const empty = task === "compress" ? "没有待压缩的新片段（可能已压缩、未达体积阈值或还不够旧）"
        : task === "cleanup" ? "没有符合保留天数或容量上限的录像，回收站也没有需要清除的批次（最近 2 分钟内写入的文件会自动跳过）"
          : "当前活动录像目录里没有可整理合并的旧片段";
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
        title: `开始转码压缩摄像头「${s.camera || mtCam() || "全部"}」的录像？`,
        message: `将压缩 ${s.files} 个未压缩片段，共 ${humanSize(s.bytes || 0)}。${estLine}\n编码器：${s.encoder_label || s.encoder || "CPU"}${s.encoder_note ? `（${s.encoder_note}）` : ""}。\n压缩会先写临时文件，校验完整后替换原文件，保留原文件名与时间戳；压缩后没变小的文件保持原样；硬件编码失败时自动回退 CPU。执行期间建议暂停回放。`,
        okLabel: "开始转码",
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
        title: `开始整理合并摄像头「${s.camera || mtCam() || "全部"}」的录像？`,
        message: `将把 ${s.files} 个片段（共 ${humanSize(s.bytes || 0)}）归档到：\n${s.dest || ""}\n归档规则：${s.dir_template || "{camera}/{date_us}"}/${s.name_template || "{date_us}_{time}"}.mp4\n文件合并：${mergeTxt}。\n${s.merge === "hourly"
          ? "合并期间会核对源文件未被改写，合并后校验可播放并核对源文件未变化才替换；失败或取消会自动回滚到原目录。"
          : "逐个复制并校验 SHA-256 后才删除源文件；失败或取消会自动回滚。"}\n完成后原目录继续作为活动目录，新目录会自动关联为归档目录并自动合并到当前摄像头，无需手动绑定。`,
        okLabel: "开始整理合并",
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
      toast(`已开始${MT_LABEL[task] || task}，正在后台执行，可在「定时任务」查看进度`, 4500);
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
      el.mtBtn.title = running ? "定时任务执行中，点击查看进度" : "定时任务（转码压缩 / 清理删除 / 整理合并）";
      el.mtBtn.setAttribute("aria-label", running ? "定时任务任务执行中" : "定时任务");
    }
    if (el.mtBtnSide) el.mtBtnSide.textContent = running ? "定时任务 · 执行中" : "定时任务";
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
        toast(`后台正在执行${MT_LABEL[st.running.task] || "任务"}，可在「定时任务」查看进度`, 5000);
      } else if (was && !now) {
        const h = (st.history || [])[0];
        if (h && h.id !== S.mt.lastFinished) {
          S.mt.lastFinished = h.id;
          const msg = h.status === "failed"
            ? `定时任务失败：${h.error || "未知错误"}`
            : h.status === "cancelled" ? "定时任务已取消" : `定时任务完成：${historySummary(h)}`;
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
      el.mtMigrateList.innerHTML = `<div class="mt-empty">还没有整理合并记录</div>`;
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
      title: "回滚这次整理合并？",
      message: `将把 ${m ? m.files : "全部"} 个片段从“${m ? m.dest_root : "目标目录"}”复制回“${m ? m.source_root : "原目录"}”，逐个校验 SHA-256 后删除目标副本，并解除目标目录的关联。`,
      okLabel: "回滚整理合并",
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
    if (h.task === "migrate") return `已归档 ${s.files || 0} 个片段到 ${s.dest || "新目录"}${s.merge === "hourly" ? `（按小时合并为 ${s.outputs || 0} 个文件）` : ""}（原目录保持活动，新目录已自动合并到当前摄像头）`;
    if (h.task === "restore") return `已恢复 ${s.files || 0} 个`;
    if (h.task === "rollback_migration") return `已回滚 ${s.files || 0} 个并解除归档目录关联`;
    return `${h.files || 0} 个`;
  }

  function renderHistory() {
    const hist = (S.mt.state && S.mt.state.history) || [];
    if (!hist.length) {
      el.mtHistory.innerHTML = `<div class="mt-empty">还没有定时任务记录</div>`;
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
      if (S.mt.open) mtMsg(`读取定时任务状态失败：${e.message}`, "err");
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
      mtMsg(`读取定时任务状态失败：${e.message}`, "err");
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
      // selectDay 结尾已根据 multiActive() 刷新多画面，这里不再重复请求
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
    if (el.camAddRoot) {
      el.camAddRoot.textContent = S.cfg && S.cfg.root ? "＋ 添加活动目录" : "选择录像目录";
    }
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
    if (el.camAddRoot) {
      el.camAddRoot.textContent = roots.length ? "＋ 添加活动目录" : "选择录像目录";
    }
    el.camRoots.innerHTML = roots.length ? roots.map((r) => {
      const linked = r.kind === "linked";
      const archive = linked && !!r.archive;
      const activeCount = roots.filter((x) => !(x.kind === "linked" && x.archive)).length;
      const tag = archive ? "归档目录" : "活动目录";
      const meta = archive
        ? "整理合并生成的归档目录：只读参与查看，不会再次被整理合并；整理合并完成后自动合并到同一摄像头时间轴"
        : linked
          ? "附加活动目录：与主目录一起扫描，也会一起参与当前摄像头的转码压缩 / 清理 / 整理合并"
          : `主活动目录（当前共 ${activeCount} 个活动目录）：可只读；要换主目录点右侧，更多目录点下方「添加活动目录」`;
      return `<div class="cam-root-item">
        <div class="cam-root-main">
          <div class="cam-path"><span>${esc(r.path)}</span><span class="cam-tag${archive ? " muted" : ""}">${tag}</span></div>
          <div class="cam-meta">${meta}</div>
        </div>
        ${linked
          ? `<button class="pill" type="button" data-cam-unlink="${esc(r.path)}">移除目录</button>`
          : `<button class="pill" type="button" data-cam-change-root="1">更换主目录</button>`}
      </div>`;
    }).join("") : `<div class="cam-empty">还没有可用的录像目录，请点下方「选择录像目录」；添加后可继续添加更多活动目录</div>`;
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
      camMsg("已保存摄像头绑定，时间轴、多画面和整理合并归档已按新归属刷新", "ok");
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
      title: "移除这个录像目录？",
      message: `将不再扫描目录：\n${path}\n只移除应用内的目录配置，不会删除磁盘上的任何录像文件。归档目录移除后仍保留在磁盘，可随时重新添加。`,
      okLabel: "移除目录",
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
      camMsg("已移除录像目录，磁盘文件未改动", "ok");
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
    camMsg("正在添加活动目录并重新扫描录像库…");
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
      camMsg("已添加活动目录，请在下方确认每个文件夹归入哪个摄像头；可继续点「添加活动目录」添加更多", "ok");
      toast("活动目录已添加，录像库已刷新");
    } catch (e) {
      camMsg(`添加活动目录失败：${e.message}`, "err");
      toast(`添加活动目录失败：${e.message}`, 4000);
    } finally {
      S.cam.saving = false;
      syncCamButtons();
    }
  }

  function camChangeRoot() {
    if (camBusy()) return;
    const hadRoot = !!(S.cfg && S.cfg.root);
    openFolderPicker(hadRoot
      ? "选择整个软件要使用的录像主目录（主活动目录），选好后会重新扫描；已添加的其他活动目录和归档目录会保留"
      : "选择整个软件要使用的录像目录，选好后会作为主活动目录并重新扫描", {
      mode: "root",
      initial: (S.cfg && S.cfg.root) || "",
      onPick: async (path) => {
        S.cam.saving = true;
        camMsg(hadRoot ? "正在更换活动目录并重新扫描录像库…" : "正在设置录像目录并重新扫描录像库…");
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
          camMsg(hadRoot
            ? "已更换活动目录。请在第 ② 步确认这些文件夹分别属于哪个摄像头，改完点「保存绑定」"
            : "已选择录像目录。请在第 ② 步确认这些文件夹分别属于哪个摄像头，改完点「保存绑定」", "ok");
          toast(hadRoot ? "活动目录已更换，录像库已刷新" : "录像目录已选择，录像库已刷新");
        } catch (e) {
          camMsg(`${hadRoot ? "更换活动目录" : "选择录像目录"}失败：${e.message}`, "err");
          toast(`${hadRoot ? "更换活动目录" : "选择录像目录"}失败：${e.message}`, 4000);
        } finally {
          S.cam.saving = false;
          syncCamButtons();
        }
      },
    });
  }

  function camAddRoot() {
    if (!(S.cfg && S.cfg.root)) {
      camChangeRoot();
      return;
    }
    openFolderPicker("选择要添加的活动录像目录（可添加多个；可以直接选某个摄像头文件夹，也可以选总目录下的归档文件夹；查看目录可只读）", {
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
    if (changed && multiActive()) multiClose();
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
    if (!list.length) el.camSwitchList.innerHTML = `<p class="cam-switch-empty">还没有找到摄像头，请先在左上角「摄像头」区域（或「目录与摄像头」）关联录像目录并确认归属。</p>`;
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
      openFolderPicker("选择整理合并目标目录（需在当前录像目录之外，且已获授权）", {
        mode: "dest",
        initial: dest || (S.cfg && S.cfg.root) || "",
        onPick: async (path) => { await setMigrateDest(path); },
      });
    };
  }

  /* ----------------------------- 配置与日志 -------------------------- */
  /* Apple HIG：低频全局配置集中在独立模态窗口，拆成「配置」「日志」两个 tab；
   * 日志 tab 采用左侧筛选列表 + 右侧详情（深色代码区），窄屏可返回列表；
   * 导出/重置/诊断包等操作给出即时状态，破坏性操作使用 alertdialog 确认。 */
  const ST_LOG_LIMIT = 1000;

  function stMsg(text, kind = "") {
    if (!el.stMsg) return;
    clearTimeout(S.settings.msgTimer);
    if (!text) {
      el.stMsg.hidden = true;
      el.stMsg.textContent = "";
      return;
    }
    el.stMsg.hidden = false;
    el.stMsg.textContent = text;
    el.stMsg.className = "st-msg" + (kind ? ` ${kind}` : "");
  }

  function stWarnRender(items) {
    S.settings.warnings = Array.isArray(items) ? items.slice() : [];
    if (!el.stWarn) return;
    el.stWarn.textContent = "";
    if (!S.settings.warnings.length) {
      el.stWarn.hidden = true;
      return;
    }
    el.stWarn.hidden = false;
    const title = document.createElement("b");
    title.textContent = `导入提示（${S.settings.warnings.length}）`;
    const list = document.createElement("ul");
    S.settings.warnings.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = String(item);
      list.appendChild(li);
    });
    el.stWarn.appendChild(title);
    el.stWarn.appendChild(list);
  }

  function stSetBusy(busy) {
    S.settings.busy = !!busy;
    [el.stExportConfig, el.stImportConfig, el.stResetConfig, el.stLogsExport,
      el.stLogsDiag, el.stExportKeepSave, el.stClose, el.stDone].forEach((node) => {
      if (node) node.disabled = S.settings.busy;
    });
    if (el.stLogsRefresh) el.stLogsRefresh.disabled = S.settings.busy || S.settings.logsLoading;
    if (el.stExportKeepDays) el.stExportKeepDays.disabled = S.settings.busy;
    if (el.stOpenExports) el.stOpenExports.disabled = S.settings.busy;
  }

  function stRenderSummary() {
    if (!el.stConfigSummary || !S.cfg) return;
    if (!S.cfg.root) {
      el.stConfigSummary.textContent = "当前尚未选择录像目录。";
      return;
    }
    const enc = S.cfg.encoder || {};
    const mode = enc.mode || "auto";
    const modeLabel = mode === "auto"
      ? "自动"
      : ((enc.options || []).find((o) => o.value === mode)?.label || encShort(mode));
    const stats = S.cfg.stats || {};
    const linkedCount = (S.cfg.linked_roots || []).length;
    const camCount = (stats.cameras || []).length;
    el.stConfigSummary.textContent = `当前录像目录「${S.cfg.name || "已选择"}」 · 活动目录 ${linkedCount} 个 · 摄像头 ${camCount} 个 · 视频转码 ${modeLabel}`;
  }

  function stExportNote(text, kind = "") {
    if (!el.stExportKeepNote) return;
    clearTimeout(S.settings.exportNoteTimer);
    if (!text) {
      el.stExportKeepNote.hidden = true;
      el.stExportKeepNote.textContent = "";
      el.stExportKeepNote.className = "st-log-meta";
      return;
    }
    el.stExportKeepNote.hidden = false;
    el.stExportKeepNote.textContent = text;
    el.stExportKeepNote.className = "st-log-meta" + (kind ? ` ${kind}` : "");
  }

  function stRenderExportState(data) {
    if (!el.stExportSummary) return;
    const cfg = (data && data.config) || {};
    const keep = Number(cfg.keep_days || (S.cfg && S.cfg.export_keep_days) || 3);
    if (el.stExportKeepLabel) el.stExportKeepLabel.textContent = String(keep);
    if (el.stExportKeepDays && document.activeElement !== el.stExportKeepDays) {
      el.stExportKeepDays.value = String(keep);
    }
    const sm = (data && data.summary) || {};
    const stg = (data && data.storage) || {};
    const active = Number(sm.active || 0);
    const done = Number(sm.done || 0);
    const doneBytes = Number(sm.done_bytes || 0);
    const total = Number(sm.total || 0);
    const free = Number(stg.free_bytes || 0);
    el.stExportSummary.textContent = `导出记录 ${total} 条 · 进行中 ${active} 个 · 已完成 ${done} 个` +
      (done ? `（${humanSize(doneBytes)}）` : "") +
      (free ? ` · NAS 可用 ${humanSize(free)}` : "");
  }

  async function stLoadExportState() {
    try {
      const data = await api("/api/exports");
      if (S.cfg && data && data.config) S.cfg.export_keep_days = Number(data.config.keep_days || 3);
      stRenderExportState(data);
    } catch (e) {
      if (el.stExportSummary) el.stExportSummary.textContent = `读取导出记录失败：${e.message}`;
    }
  }

  async function stSaveExportKeep() {
    if (S.settings.busy) return;
    if (!el.stExportKeepDays) return;
    const n = Number(el.stExportKeepDays.value);
    if (!Number.isInteger(n) || n < 1 || n > 30) {
      stExportNote("保留天数需为 1–30 的整数。", "err");
      try { el.stExportKeepDays.focus(); } catch (_) {}
      return;
    }
    S.settings.busy = true;
    stSetBusy(true);
    stExportNote("正在保存…");
    try {
      const res = await api("/api/exports/config", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ keep_days: n }),
      });
      if (S.cfg) S.cfg.export_keep_days = n;
      if (res && res.state) stRenderExportState(res.state);
      if (el.stExportKeepDays) el.stExportKeepDays.value = String(n);
      stExportNote(`已保存：导出文件保留 ${n} 天，现有导出文件的到期时间已更新。`, "ok");
      stMsg(`导出视频保留天数已保存为 ${n} 天。`, "ok");
    } catch (e) {
      stExportNote(`保存失败：${e.message}`, "err");
    } finally {
      S.settings.busy = false;
      stSetBusy(false);
    }
  }

  function stFilename(resp, fallback) {
    const cd = resp.headers.get("Content-Disposition") || resp.headers.get("content-disposition") || "";
    const m = /filename\*=UTF-8''([^;]+)/i.exec(cd) || /filename="?([^";]+)"?/i.exec(cd);
    if (!m) return fallback;
    try { return decodeURIComponent(m[1].trim()); } catch (_) { return m[1].trim() || fallback; }
  }

  function stDownloadBlob(blob, filename) {
    const a = document.createElement("a");
    const href = URL.createObjectURL(blob);
    a.href = href;
    a.download = filename;
    a.style.display = "none";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => { try { URL.revokeObjectURL(href); } catch (_) {} }, 1000);
  }

  async function stDownload(path, fallbackName) {
    const r = await fetch(url(path));
    if (!r.ok) {
      let msg = `${r.status} ${r.statusText}`;
      try { const j = await r.json(); if (j.error) msg = j.error; } catch (_) {}
      throw new Error(msg);
    }
    const blob = await r.blob();
    stDownloadBlob(blob, stFilename(r, fallbackName));
  }

  /* ---------------------------- 日志 tab：解析与列表/详情 ------------------ */
  function stParseLogEntries(lines) {
    const entries = [];
    const re = /^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\] \[([A-Z]+)\] ?(.*)$/;
    for (const raw of lines || []) {
      const line = String(raw);
      const m = re.exec(line);
      if (m) {
        entries.push({ time: m[1], level: m[2].toUpperCase(), msg: m[3], raw: line });
      } else if (entries.length) {
        const last = entries[entries.length - 1];
        last.msg += `\n${line}`;
        last.raw += `\n${line}`;
      } else if (line.trim()) {
        entries.push({ time: "", level: "INFO", msg: line, raw: line });
      }
    }
    return entries;
  }

  function stLogLevel(lvl) {
    const u = String(lvl || "INFO").toUpperCase();
    if (u === "ERROR" || u === "CRITICAL" || u === "FATAL") return "error";
    if (u === "WARN" || u === "WARNING") return "warn";
    return "info";
  }

  function stLogFiltered() {
    const q = String(S.settings.logQuery || "").trim().toLowerCase();
    const f = S.settings.logFilter || "all";
    const out = [];
    S.settings.logEntries.forEach((e, i) => {
      if (f !== "all" && stLogLevel(e.level) !== f) return;
      if (q && !e.raw.toLowerCase().includes(q)) return;
      out.push({ e, i });
    });
    return out.reverse(); // 最新在前
  }

  function stRenderLogDetail() {
    if (!el.stLogDetail) return;
    const idx = S.settings.logSelected;
    const e = idx >= 0 ? S.settings.logEntries[idx] : null;
    if (!e) {
      if (el.stLogDetailMeta) el.stLogDetailMeta.textContent = "从左侧选择一条日志查看完整内容";
      el.stLogDetail.textContent = "";
      el.stLogDetail.classList.add("empty");
      if (el.stLogCopy) el.stLogCopy.disabled = true;
      return;
    }
    el.stLogDetail.classList.remove("empty");
    const lvl = stLogLevel(e.level);
    const lines = String(e.raw || "").split("\n");
    if (el.stLogDetailMeta) {
      el.stLogDetailMeta.innerHTML = `<span class="log-detail-lvl lvl-${lvl}">${esc(e.level)}</span>` +
        `<span>${esc(e.time || "无时间戳")}</span><span>${lines.length > 1 ? `${lines.length} 行` : "单行"}</span>`;
    }
    el.stLogDetail.textContent = e.raw || "";
    if (el.stLogCopy) el.stLogCopy.disabled = false;
  }

  function stSelectLog(index, openDetail = false) {
    S.settings.logSelected = index;
    if (el.stLogList) {
      el.stLogList.querySelectorAll(".log-item").forEach((node) => {
        const on = Number(node.dataset.logIndex) === index;
        node.classList.toggle("on", on);
        node.setAttribute("aria-selected", on ? "true" : "false");
      });
    }
    stRenderLogDetail();
    if (openDetail && el.stLogLayout && window.innerWidth <= 760) {
      el.stLogLayout.classList.add("show-detail");
    }
  }

  function stRenderLogList(resetSelection = true) {
    if (!el.stLogList) return;
    const rows = stLogFiltered();
    const visible = new Set(rows.map((r) => r.i));
    if (!visible.has(S.settings.logSelected)) {
      S.settings.logSelected = rows.length ? rows[0].i : -1;
    }
    if (resetSelection && el.stLogLayout) el.stLogLayout.classList.remove("show-detail");
    if (!rows.length) {
      el.stLogList.innerHTML = `<div class="log-empty-inline">${S.settings.logEntries.length ? "没有符合筛选条件的日志" : "暂无日志。执行扫描、播放或定时任务后再点「刷新日志」。"}</div>`;
    } else {
      el.stLogList.innerHTML = rows.map(({ e, i }) => {
        const lvl = stLogLevel(e.level);
        const firstLine = String(e.msg || "").split("\n")[0] || "(空)";
        const on = i === S.settings.logSelected;
        const shortT = e.time ? e.time.slice(5, 16) : "--";
        return `<button class="log-item${on ? " on" : ""}" type="button" role="option" data-log-index="${i}" aria-selected="${on ? "true" : "false"}">
          <span class="log-item-top"><span class="log-lvl lvl-${lvl}">${esc(e.level)}</span><span class="log-item-time">${esc(shortT)}</span></span>
          <span class="log-item-msg">${esc(firstLine)}</span>
        </button>`;
      }).join("");
    }
    stRenderLogDetail();
  }

  async function stLoadLogs() {
    if (!el.stLogList || S.settings.logsLoading) return;
    S.settings.logsLoading = true;
    if (el.stLogsRefresh) el.stLogsRefresh.disabled = true;
    if (!S.settings.logsLoaded && el.stLogsMeta) el.stLogsMeta.textContent = "正在读取日志…";
    try {
      const data = await api(`/api/logs?limit=${ST_LOG_LIMIT}`);
      const lines = Array.isArray(data.lines) ? data.lines : [];
      const entries = stParseLogEntries(lines);
      S.settings.logEntries = entries;
      S.settings.logData = data;
      if (S.settings.logSelected < 0 || S.settings.logSelected >= entries.length) S.settings.logSelected = -1;
      const size = humanSize(data.file_size || 0);
      const maxB = data.max_bytes ? humanSize(data.max_bytes) : "2 MB";
      if (el.stLogsMeta) {
        el.stLogsMeta.textContent = `已脱敏 · ${entries.length} 条日志 / ${lines.length} 行 · 当前日志文件 ${size}` +
          ` · 普通导出最多约 5000 行 / ${maxB}；诊断包可导出原始日志与完整配置`;
      }
      S.settings.logsLoaded = true;
      stRenderLogList();
    } catch (e) {
      S.settings.logEntries = [];
      S.settings.logSelected = -1;
      S.settings.logsLoaded = false;
      if (el.stLogsMeta) el.stLogsMeta.textContent = "未能读取日志";
      if (el.stLogList) el.stLogList.innerHTML = `<div class="log-empty-inline">读取日志失败：${esc(e.message)}</div>`;
      stRenderLogDetail();
    } finally {
      S.settings.logsLoading = false;
      if (el.stLogsRefresh) el.stLogsRefresh.disabled = S.settings.busy;
    }
  }

  async function stCopyLog() {
    const idx = S.settings.logSelected;
    const e = idx >= 0 ? S.settings.logEntries[idx] : null;
    if (!e) return;
    const text = e.raw || "";
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
      }
      stMsg("已复制当前日志详情。", "ok");
    } catch (e2) {
      stMsg(`复制失败：${e2.message}`, "err");
    }
  }

  /* ---------------------------- 配置操作与导入导出 ------------------------ */
  async function stExportConfig() {
    if (S.settings.busy) return;
    stSetBusy(true);
    stMsg("正在生成配置文件…");
    try {
      await stDownload("/api/config/export", "cam-viewer-config.json");
      stMsg("已导出配置文件。文件内含本地文件夹路径，请妥善保管。", "ok");
    } catch (e) {
      stMsg(`导出配置失败：${e.message}`, "err");
    } finally {
      stSetBusy(false);
    }
  }

  async function stExportLogs() {
    if (S.settings.busy) return;
    stSetBusy(true);
    stMsg("正在导出脱敏日志…");
    try {
      await stDownload("/api/logs/export", "cam-viewer-logs.txt");
      stMsg("已导出脱敏日志；如需分析问题，建议改用「导出诊断包（含配置）」。", "ok");
    } catch (e) {
      stMsg(`导出日志失败：${e.message}`, "err");
    } finally {
      stSetBusy(false);
      if (S.settings.open && S.settings.tab === "logs") stLoadLogs();
    }
  }

  async function stExportDiagnostics() {
    if (S.settings.busy) return;
    stSetBusy(true);
    stMsg("正在生成诊断包（含配置与详细日志）…");
    try {
      await stDownload("/api/diagnostics/export", "cam-viewer-diagnostics.json");
      stMsg("已导出诊断包：包含完整配置、运行环境、ffmpeg 硬件解码器列表与原始日志，仅隐藏令牌/密码等密钥字段；仍含本地路径等。如问题仍存在，请到 GitHub Issues 反馈并附上诊断包（上传前请确认可公开或自行打码）。", "ok");
    } catch (e) {
      stMsg(`导出诊断包失败：${e.message}`, "err");
    } finally {
      stSetBusy(false);
      if (S.settings.open && S.settings.tab === "logs") stLoadLogs();
    }
  }

  function stResetLibraryView(text) {
    resetPlayer();
    S.days = [];
    S.blocks = [];
    S.gapPos = null;
    S.tlPos = 0;
    el.days.innerHTML = "";
    el.daysEmpty.hidden = true;
    el.filterCount.textContent = "共 0 天";
    el.tlClock.textContent = "--:--:--";
    el.tlGap.textContent = "";
    idleHint(text || "点击 ▶ 开始回放");
  }

  async function stWaitScanAndLoad() {
    let last = -1;
    while (true) {
      let st;
      try {
        st = await api("/api/scan");
      } catch (_) {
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
      break;
    }
    try {
      S.cfg = await api("/api/config");
    } catch (e) {
      toast(`读取配置失败：${e.message}`, 4000);
      return;
    }
    ensureCurrentCamera();
    renderStats();
    await stLoadLibraryFromCfg();
  }

  async function stLoadLibraryFromCfg() {
    if (!S.cfg.root) {
      stResetLibraryView("当前未选择录像目录，请点左上角摄像头区域选择录像文件夹。");
      return;
    }
    const stats = S.cfg.stats || {};
    if (!stats.files) {
      stResetLibraryView("这个文件夹里没有找到录像");
      return;
    }
    resetPlayer();
    await loadDays();
    if (!S.settings.open) maybePromptCameraChoice();
  }

  async function stReloadAfterConfig() {
    try { if (multiActive()) multiClose(); } catch (_) {}
    S.camCur = null;
    S.mt.camera = "";
    S.mt.plans = {};
    try {
      S.cfg = await api("/api/config");
      ensureCurrentCamera();
      renderStats();
      if (S.cfg.scanning) {
        stResetLibraryView("正在扫描录像目录…");
        await stWaitScanAndLoad();
      } else {
        await stLoadLibraryFromCfg();
      }
    } catch (e) {
      toast(`刷新界面失败：${e.message}`, 4000);
    } finally {
      stRenderSummary();
      await stLoadExportState();
      if (S.ex.open) exLoad(true);
      if (S.settings.open && S.settings.tab === "logs") stLoadLogs();
    }
  }

  async function stOnImportFile(e) {
    const input = e.target;
    const file = input.files && input.files[0];
    input.value = "";
    if (!file || S.settings.busy) return;
    if (file.size > 1024 * 1024) {
      stMsg("导入失败：配置文件不能超过 1 MB。", "err");
      return;
    }
    let payload;
    try {
      payload = JSON.parse(await file.text());
    } catch (_) {
      stMsg("导入失败：文件不是有效的 JSON 配置文件。", "err");
      return;
    }
    if (!payload || typeof payload !== "object" || Array.isArray(payload) ||
        payload.app !== "cam-viewer" || payload.type !== "config" ||
        !payload.config || typeof payload.config !== "object") {
      stMsg("导入失败：文件内容不是摄像头回放台配置文件。", "err");
      return;
    }
    const ok = await confirmMt({
      title: "导入配置？",
      message: "导入会覆盖当前的录像目录、活动目录、摄像头绑定、转码方式、定时任务设置与导出视频保留天数。\n\n磁盘上的录像、播放缓存、日志、定时任务历史与已生成的导出文件不会被删除。",
      okLabel: "导入配置",
    });
    if (!ok) return;
    stSetBusy(true);
    stMsg("正在导入配置并应用…");
    try {
      const res = await api("/api/config/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const warnings = Array.isArray(res.warnings) ? res.warnings : [];
      stWarnRender(warnings);
      const wc = warnings.length;
      stMsg(wc ? `已导入配置，有 ${wc} 条提示；正在刷新录像库…` : "已导入配置，正在刷新录像库…");
      await stReloadAfterConfig();
      if (S.settings.open) {
        if (res.scanning) {
          stMsg(wc ? `已导入配置，${wc} 条提示已列在上方；录像库已刷新。` : "已导入配置，录像库已刷新。", wc ? "" : "ok");
        } else {
          stMsg(wc ? `已导入配置，${wc} 条提示已列在上方。` : "已导入配置。", wc ? "" : "ok");
        }
      }
    } catch (err) {
      stMsg(`导入失败：${err.message}`, "err");
    } finally {
      stSetBusy(false);
    }
  }

  async function stResetConfig() {
    if (S.settings.busy) return;
    const ok = await confirmMt({
      title: "重置配置？",
      message: "将清空录像目录、最近目录、活动目录和摄像头绑定，转码方式恢复为「自动」，定时任务恢复默认关闭，导出文件保留天数恢复为 3 天。\n\n磁盘上的录像、播放缓存、日志、定时任务历史、压缩统计与已生成的导出文件都会保留。",
      okLabel: "重置配置",
      danger: true,
    });
    if (!ok) return;
    stSetBusy(true);
    stMsg("正在重置配置…");
    try {
      await api("/api/config/reset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ confirm: true }),
      });
      stWarnRender([]);
      stMsg("正在刷新录像库…");
      await stReloadAfterConfig();
      if (S.settings.open) stMsg("配置已重置为默认值；录像文件、日志、定时任务历史与导出文件未受影响。", "ok");
      if (S.mt.open) refreshMt(true);
    } catch (e) {
      stMsg(`重置失败：${e.message}`, "err");
    } finally {
      stSetBusy(false);
    }
  }

  function setSettingsTab(tab, focus = false) {
    if (!["config", "logs"].includes(tab)) tab = "config";
    S.settings.tab = tab;
    if (el.stTabs) {
      el.stTabs.forEach((btn) => {
        const on = btn.dataset.stTab === tab;
        btn.classList.toggle("on", on);
        btn.setAttribute("aria-selected", on ? "true" : "false");
        btn.tabIndex = on ? 0 : -1;
        if (on && focus) {
          try { btn.focus(); } catch (_) {}
        }
      });
    }
    if (el.stPanelConfig) el.stPanelConfig.hidden = tab !== "config";
    if (el.stPanelLogs) el.stPanelLogs.hidden = tab !== "logs";
    if (tab === "logs" && !S.settings.logsLoaded && !S.settings.logsLoading) stLoadLogs();
  }

  async function openSettings(tab = "config", focusExport = false) {
    if (!el.stModal || S.settings.open) return;
    if (S.ex.open) closeExport();
    tab = tab === "logs" ? "logs" : "config";
    S.settings.open = true;
    S.settings.prevFocus = document.activeElement;
    S.settings.logsLoaded = false;
    S.settings.logsLoading = false;
    S.settings.logEntries = [];
    S.settings.logSelected = -1;
    S.settings.logFilter = "all";
    S.settings.logQuery = "";
    el.side.classList.remove("open");
    el.stModal.hidden = false;
    stMsg("");
    stWarnRender([]);
    stExportNote("");
    stSetBusy(false);
    stRenderSummary();
    if (el.stLogSearch) el.stLogSearch.value = "";
    document.querySelectorAll(".log-fbtn").forEach((b) => {
      b.classList.toggle("on", (b.dataset.logLevel || "all") === "all");
    });
    if (el.stLogList) el.stLogList.innerHTML = "";
    if (el.stLogLayout) el.stLogLayout.classList.remove("show-detail");
    if (el.stLogsMeta) el.stLogsMeta.textContent = "正在读取日志…";
    stRenderLogDetail();
    if (el.stExportKeepDays && S.cfg && S.cfg.export_keep_days) {
      el.stExportKeepDays.value = String(S.cfg.export_keep_days);
    }
    setSettingsTab(tab, false);
    if (tab === "config") await stLoadExportState();
    // 若直接打开日志 tab，setSettingsTab 已触发加载；未触发时补一次
    if (tab === "logs" && !S.settings.logsLoading && !S.settings.logsLoaded) await stLoadLogs();
    setTimeout(() => {
      if (focusExport && el.stExportCard) {
        try { el.stExportCard.scrollIntoView({ block: "center" }); } catch (_) {}
        try { el.stExportKeepDays && el.stExportKeepDays.focus(); } catch (_) {}
      } else {
        try { el.stClose.focus(); } catch (_) {}
      }
    }, 50);
  }

  function closeSettings() {
    if (!S.settings.open || S.settings.busy) return;
    S.settings.open = false;
    clearTimeout(S.settings.msgTimer);
    clearTimeout(S.settings.exportNoteTimer);
    el.stModal.hidden = true;
    if (S.settings.prevFocus && S.settings.prevFocus.focus) {
      try { S.settings.prevFocus.focus(); } catch (_) {}
    }
  }

  function bindSettings() {
    if (!el.stModal) return;
    el.stBtn.onclick = () => openSettings("config");
    el.stBtnSide.onclick = () => openSettings("config");
    el.stClose.onclick = closeSettings;
    el.stDone.onclick = closeSettings;
    el.stModal.addEventListener("click", (e) => {
      if (e.target === el.stModal) closeSettings();
    });
    if (el.stTabs) {
      el.stTabs.forEach((btn) => {
        btn.onclick = () => setSettingsTab(btn.dataset.stTab, false);
        btn.addEventListener("keydown", (e) => {
          const order = ["config", "logs"];
          const cur = order.indexOf(btn.dataset.stTab);
          let next = cur;
          if (e.key === "ArrowRight" || e.key === "ArrowDown") next = (cur + 1) % order.length;
          else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = (cur - 1 + order.length) % order.length;
          else if (e.key === "Home") next = 0;
          else if (e.key === "End") next = order.length - 1;
          else return;
          e.preventDefault();
          setSettingsTab(order[next], true);
        });
      });
    }
    el.stExportConfig.onclick = stExportConfig;
    el.stImportConfig.onclick = () => {
      if (S.settings.busy) return;
      el.stImportInput.value = "";
      el.stImportInput.click();
    };
    el.stImportInput.addEventListener("change", stOnImportFile);
    el.stResetConfig.onclick = stResetConfig;
    if (el.stExportKeepSave) el.stExportKeepSave.onclick = stSaveExportKeep;
    if (el.stExportKeepDays) el.stExportKeepDays.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); stSaveExportKeep(); }
    });
    if (el.stOpenExports) el.stOpenExports.onclick = () => {
      if (S.settings.busy) return;
      closeSettings();
      openExport();
    };
    el.stLogsRefresh.onclick = () => stLoadLogs();
    el.stLogsExport.onclick = stExportLogs;
    if (el.stLogsDiag) el.stLogsDiag.onclick = stExportDiagnostics;
    const logFilters = Array.from(document.querySelectorAll(".log-fbtn"));
    logFilters.forEach((btn) => {
      btn.onclick = () => {
        S.settings.logFilter = btn.dataset.logLevel || "all";
        logFilters.forEach((b) => b.classList.toggle("on", b === btn));
        if (el.stLogLayout) el.stLogLayout.classList.remove("show-detail");
        stRenderLogList(true);
      };
    });
    if (el.stLogSearch) el.stLogSearch.addEventListener("input", () => {
      S.settings.logQuery = el.stLogSearch.value || "";
      stRenderLogList(true);
    });
    if (el.stLogList) el.stLogList.addEventListener("click", (e) => {
      const item = e.target && e.target.closest ? e.target.closest(".log-item") : null;
      if (!item) return;
      stSelectLog(Number(item.dataset.logIndex), true);
    });
    if (el.stLogBack) el.stLogBack.onclick = () => {
      if (el.stLogLayout) el.stLogLayout.classList.remove("show-detail");
    };
    if (el.stLogCopy) el.stLogCopy.onclick = stCopyLog;
  }

  /* ----------------------------- 使用帮助 --------------------------- */
  function helpSetActive(id) {
    S.help.active = id;
    el.helpNav.forEach((b) => {
      const on = b.dataset.helpNav === id;
      b.classList.toggle("on", on);
      if (on) b.setAttribute("aria-current", "true");
      else b.removeAttribute("aria-current");
    });
  }

  function scrollHelpPanel(id, smooth = true) {
    const panel = document.getElementById(id);
    if (!panel || !el.helpBody) return;
    const top = panel.getBoundingClientRect().top - el.helpBody.getBoundingClientRect().top + el.helpBody.scrollTop - 16;
    const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    S.help.active = id;
    S.help.autoUntil = Date.now() + (smooth && !reduce ? 1400 : 400);
    el.helpBody.scrollTo({ top: Math.max(0, top), behavior: smooth && !reduce ? "smooth" : "auto" });
    helpSetActive(id);
  }

  function openHelp(section) {
    if (!el.helpModal || !el.helpBody) return;
    if (!S.help.open) {
      S.help.open = true;
      S.help.prevFocus = document.activeElement;
      el.side.classList.remove("open");
      el.helpModal.hidden = false;
    }
    let id = String(section || "").trim();
    if (id && !id.startsWith("help-")) id = `help-${id}`;
    if (!id || !document.getElementById(id) || !el.helpPanels.some((p) => p.id === id)) id = "help-start";
    S.help.active = id;
    // 等待弹窗完成布局后再定位
    requestAnimationFrame(() => scrollHelpPanel(id, false));
    setTimeout(() => { try { el.helpClose.focus({ preventScroll: true }); } catch (_) {} }, 40);
  }

  function closeHelp() {
    if (!S.help.open || !el.helpModal) return;
    S.help.open = false;
    el.helpModal.hidden = true;
    const f = S.help.prevFocus;
    S.help.prevFocus = null;
    if (f && f.focus) {
      try { f.focus({ preventScroll: true }); } catch (_) {}
    }
  }

  function bindHelp() {
    if (!el.helpModal) return;
    if (el.helpBtn) el.helpBtn.onclick = () => openHelp("help-start");
    if (el.helpBtnSide) el.helpBtnSide.onclick = () => openHelp("help-start");
    if (el.mtHelpBtn) el.mtHelpBtn.onclick = () => openHelp(`help-${S.mt.tab || "compress"}`);
    if (el.stHelpBtn) el.stHelpBtn.onclick = () => openHelp("help-settings");
    if (el.helpClose) el.helpClose.onclick = closeHelp;
    if (el.helpDone) el.helpDone.onclick = closeHelp;
    el.helpModal.addEventListener("click", (e) => {
      if (e.target === el.helpModal) closeHelp();
    });
    el.helpNav.forEach((b) => {
      b.onclick = () => scrollHelpPanel(b.dataset.helpNav, true);
    });
    document.addEventListener("click", (e) => {
      const link = e.target && e.target.closest ? e.target.closest("[data-help]") : null;
      if (link) openHelp(link.dataset.help);
    });
    let raf = null;
    el.helpBody.addEventListener("scroll", () => {
      if (!S.help.open || raf || Date.now() < S.help.autoUntil) return;
      raf = requestAnimationFrame(() => {
        raf = null;
        const bodyTop = el.helpBody.getBoundingClientRect().top;
        let cur = el.helpPanels[0] ? el.helpPanels[0].id : "help-start";
        for (const p of el.helpPanels) {
          if (p.getBoundingClientRect().top - bodyTop <= 48) cur = p.id;
        }
        if (cur !== S.help.active) helpSetActive(cur);
      });
    }, { passive: true });
    helpSetActive("help-start");
  }

  /* ----------------------------- 多画面回放 -------------------------- */
  /* 主播放区直接切分成多个摄像头画面（同一页面，不是弹窗/新窗口）：
   * - 底部主时间轴及底部播放、前后段、±10 秒、倍速统一控制所有画面；
   * - 鼠标移到（或键盘聚焦）某个画面上，底部浮出该画面独立控制条：播放/暂停 + 独立时间轴 + 跟随底部；
   * - 一旦操作某个画面的独立控制条，该画面进入「独立」状态，不再跟随底部；点「跟随底部」或再操作
   *   底部时间轴即可让它重新同步。 */
  function multiActive() { return !!(S.multi && S.multi.open); }

  const MULTI_QUALITY = {
    "360": { label: "流畅 360p", h: 360 },
    "480": { label: "标准 480p", h: 480 },
    "720": { label: "高清 720p", h: 720 },
  };
  const MULTI_SIZE = { normal: "标准大小", wide: "窗口放大" };
  const MULTI_MAX = 8;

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

  function multiFindCamSeg(list, T) {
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

  function multiBuildDay(segments) {
    const groups = {};
    for (const s of segments || []) {
      const cam = s.cam || s.camera || "未命名";
      if (!groups[cam]) groups[cam] = [];
      groups[cam].push(s);
    }
    const cams = Object.keys(groups).sort((a, b) => a.localeCompare(b, "zh"));
    for (const c of cams) groups[c].sort((a, b) => a.s - b.s);
    // 所有摄像头录像的并集，作为底部统一时间轴的控制范围
    const raw = [];
    for (const c of cams) for (const s of groups[c]) raw.push({ s: s.s, e: s.s + s.t });
    raw.sort((a, b) => a.s - b.s);
    const all = [];
    for (const r of raw) {
      const last = all[all.length - 1];
      if (last && r.s <= last.s + last.t + 2) {
        last.t = Math.max(last.s + last.t, r.e) - last.s;
      } else {
        all.push({ s: r.s, t: r.e - r.s, cached: false, union: true });
      }
    }
    return { cams, groups, allSegs: all };
  }

  // 多画面时间轴的泳道：按画面里出现的摄像头去重，保持画面顺序
  function multiLanes() {
    const m = S.multi;
    const seen = new Set(), lanes = [];
    for (const t of m.tiles || []) {
      if (seen.has(t.cam)) continue;
      seen.add(t.cam);
      lanes.push({ cam: t.cam, segs: t.segList || [] });
    }
    return lanes;
  }

  function multiMiniXToSec(box, clientX) {
    const r = box.getBoundingClientRect();
    const frac = clamp((clientX - r.left) / Math.max(1, r.width), 0, 1);
    return S.view.s + frac * viewSpan();
  }

  function multiMiniTime(tile) {
    return tile.dragging ? tile.time : (tile.indep ? tile.time : S.multi.time);
  }

  // 悬浮控制条里的独立小时间轴：与底部同款录像块 + 网格 + 游标，仅绘制这一路的记录
  function multiDrawMini(tile) {
    if (!tile || !tile.miniCanvas || !tile.miniTl) return;
    const box = tile.miniTl, cv = tile.miniCanvas;
    const rect = box.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return;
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

    const blocks = mergeTlBlocks(tile.segList || []);
    const bh = Math.round(h * 0.52);
    const y = Math.round(h * 0.24);
    g.fillStyle = cAccent;
    for (const blk of blocks) {
      if (blk.e < S.view.s || blk.b > S.view.e) continue;
      const x = Math.max(0, (blk.b - S.view.s) * per);
      const xe = Math.min(w, (blk.e - S.view.s) * per);
      const bw = Math.max(2.5 * dpr, xe - x);
      g.globalAlpha = blk.cached ? 0.95 : 0.45;
      g.beginPath();
      const rad = Math.min(3 * dpr, bw / 2, bh / 2);
      if (g.roundRect) g.roundRect(x, y, bw, bh, rad);
      else g.rect(x, y, bw, bh);
      g.fill();
    }
    g.globalAlpha = 1;

    const T = clamp(multiMiniTime(tile), 0, DAY - 1);
    if (T >= S.view.s && T <= S.view.e) {
      const xCss = clamp(((T - S.view.s) / span) * rect.width, 0, rect.width);
      if (tile.miniCursor) {
        tile.miniCursor.hidden = false;
        tile.miniCursor.style.transform = `translateX(${xCss}px)`;
      }
      const x = xCss * dpr;
      g.fillStyle = TL_CURSOR_COLOR;
      g.fillRect(Math.max(0, x - 1 * dpr), 0, 2 * dpr, h);
    } else if (tile.miniCursor) {
      tile.miniCursor.hidden = true;
    }

    if (tile.miniRange) {
      const full = viewSpan() >= DAY - 0.5;
      const label = full ? "全天录像" : `${hm(S.view.s)}–${hm(S.view.e)}`;
      if (tile.miniRange.textContent !== label) tile.miniRange.textContent = label;
    }
    box.setAttribute("aria-valuenow", String(Math.round(T)));
    box.setAttribute("aria-valuetext", `${hms(T)}，${tile.cam}`);
  }

  function multiDrawAllMinis() {
    if (!multiActive()) return;
    for (const tile of S.multi.tiles || []) multiDrawMini(tile);
  }

  function multiSetStatus(tile, text) {
    if (tile.statusText && tile.statusText.textContent !== text) tile.statusText.textContent = text;
  }

  function multiSetOverlay(tile, text) {
    if (!tile.overlay) return;
    const ov = tile.overlay;
    ov.classList.remove("norec");
    if (tile.popIcon) tile.popIcon.hidden = true;
    if (tile.popTitle) tile.popTitle.hidden = true;
    if (tile.popSub) tile.popSub.hidden = true;
    if (tile.popAction) tile.popAction.hidden = true;
    tile.noRecNext = null;
    if (tile.overlayText) tile.overlayText.textContent = text || "";
    ov.classList.toggle("show", !!text);
  }

  // 没有录像时用居中弹窗卡片，给出摄像头名与下一段录像入口
  function multiSetNoRec(tile, nextSeg) {
    if (!tile.overlay) return;
    const ov = tile.overlay;
    ov.classList.add("show", "norec");
    if (tile.popIcon) tile.popIcon.hidden = false;
    if (tile.popTitle) { tile.popTitle.hidden = false; tile.popTitle.textContent = "这个时段没有录像"; }
    if (tile.overlayText) tile.overlayText.textContent = `${tile.cam} 在这个时间点没有录像`;
    if (tile.popSub) {
      tile.popSub.hidden = false;
      tile.popSub.textContent = nextSeg
        ? `下一段录像 ${hms(nextSeg.s)} 开始`
        : "这之后当天没有更多录像了，可以往前拖动时间轴查找";
    }
    tile.noRecNext = nextSeg || null;
    if (tile.popAction) {
      tile.popAction.hidden = !nextSeg;
      if (nextSeg) {
        tile.popAction.textContent = `跳到下一段录像（${hms(nextSeg.s)}）`;
        tile.popAction.setAttribute("aria-label", `跳到 ${tile.cam} 的下一段录像 ${hms(nextSeg.s)}`);
      }
    }
  }

  function multiUpdateTileIndep(tile) {
    if (!tile || !tile.wrap) return;
    tile.wrap.classList.toggle("indep", !!tile.indep);
    tile.follow.classList.toggle("on", !!tile.indep);
    tile.follow.textContent = tile.indep ? "跟随底部" : "跟随中";
    tile.follow.title = tile.indep ? "让这个画面重新跟随底部时间轴" : "这个画面正在跟随底部时间轴";
  }

  function multiUpdateTileUI(tile) {
    if (!tile || !tile.clock) return;
    const t = clamp(tile.dragging ? tile.time : (tile.indep ? tile.time : S.multi.time), 0, DAY - 1);
    const txt = hms(t);
    if (tile.clock.textContent !== txt) tile.clock.textContent = txt;
    const icon = tile.playing ? "❚❚" : "▶";
    if (tile.playBtn.textContent !== icon) tile.playBtn.textContent = icon;
    tile.playBtn.setAttribute("aria-label", tile.playing ? "暂停这个画面" : "播放这个画面");
    tile.playBtn.title = tile.playing ? "暂停这个画面（独立控制）" : "播放这个画面（独立控制）";
    tile.wrap.classList.toggle("playing", !!tile.playing);
    multiDrawMini(tile);
  }

  function multiClearStream(tile) {
    if (!tile || !tile.video) return;
    tile.wantPlay = false;
    try { tile.video.pause(); } catch (_) {}
    tile.video.removeAttribute("src");
    try { tile.video.load(); } catch (_) {}
    tile.video.classList.remove("show");
    tile.currentSegId = null;
    tile.loadedQuality = null;
    tile.loadOffset = 0;
    tile.hasSrc = false;
    tile.loading = false;
    tile.posterKey = null;
    tile.retryAt = 0;
  }

  function multiShowPoster(tile, seg, offset) {
    if (tile.hasSrc || tile.currentSegId) multiClearStream(tile);
    tile.wantPlay = false;
    tile.playing = false;
    tile.video.classList.remove("show");
    const key = `${seg.id}|${offset.toFixed(1)}`;
    if (tile.posterKey !== key) {
      const tok = (tile.posterTok = (tile.posterTok || 0) + 1);
      tile.posterKey = key;
      tile.poster.classList.remove("show");
      multiSetOverlay(tile, "正在准备画面…");
      tile.poster.onload = () => {
        if (tile.posterTok === tok && !tile.wantPlay) {
          tile.poster.classList.add("show");
          multiSetOverlay(tile, "");
        }
      };
      tile.poster.onerror = () => {
        if (tile.posterTok === tok) {
          tile.poster.classList.remove("show");
          multiSetOverlay(tile, "暂无缩略图\n点击播放即可从这一刻查看画面");
        }
      };
      tile.poster.src = url(`/api/thumb?id=${encodeURIComponent(seg.id)}&t=${(offset + 0.6).toFixed(2)}`);
    } else {
      if (tile.poster.complete && tile.poster.naturalWidth) {
        multiSetOverlay(tile, "");
        tile.poster.classList.add("show");
      } else if (!tile.poster.complete) {
        multiSetOverlay(tile, "正在准备画面…");
      }
    }
    multiSetStatus(tile, tile.indep ? "独立控制 · 已定位" : "已定位 · 可播放");
  }

  function multiLoadTile(tile, seg, offset) {
    const m = S.multi;
    const q = MULTI_QUALITY[tile.quality] || MULTI_QUALITY["360"];
    tile.currentSegId = seg.id;
    tile.loadedQuality = tile.quality;
    tile.loadOffset = offset;
    tile.hasSrc = true;
    tile.loading = true;
    tile.wantPlay = true;
    tile.retryAt = 0;
    tile.lastReloadAt = performance.now();
    tile.video.playbackRate = m.rate;
    multiSetOverlay(tile, "加载中…");
    multiSetStatus(tile, tile.indep ? "独立控制 · 加载中…" : "加载中…");
    tile.video.src = url(`/api/stream?id=${encodeURIComponent(seg.id)}&ss=${offset.toFixed(2)}&h=${q.h}`);
    tile.video.load();
    const p = tile.video.play();
    if (p && p.catch) p.catch(() => {});
  }

  function multiTileSync(tile, t, desiredPlay, force = false) {
    if (!S.multi.open || !tile || !tile.video) return;
    if (tile.dragging) return;
    const now = performance.now();
    if (tile.retryAt && now < tile.retryAt) return;
    t = clamp(t, 0, DAY - 1);
    const list = tile.segList || [];
    const i = multiFindCamSeg(list, t);
    if (i < 0) {
      if (tile.hasSrc || tile.currentSegId) multiClearStream(tile);
      tile.poster.classList.remove("show");
      tile.video.classList.remove("show");
      multiSetStatus(tile, "无录像");
      const j = nextAfter(t, list);
      multiSetNoRec(tile, j >= 0 ? list[j] : null);
      return;
    }
    const seg = list[i];
    const offset = clamp(t - seg.s, 0, Math.max(0, seg.t - 0.25));
    const same = tile.hasSrc && tile.currentSegId === seg.id && tile.loadedQuality === tile.quality;
    if (!desiredPlay) {
      tile.time = t;
      tile.playing = false;
      tile.wantPlay = false;
      // 暂停时保留当前视频帧（不重载、不黑屏），只有换段/拖动/切换清晰度才回退到缩略图
      if (!force && same && !tile.loading && tile.video.readyState >= 2) {
        try { tile.video.pause(); } catch (_) {}
        tile.video.classList.add("show");
        tile.poster.classList.remove("show");
        multiSetOverlay(tile, "");
        multiSetStatus(tile, tile.indep ? "独立控制 · 已暂停" : "已暂停");
        return;
      }
      multiShowPoster(tile, seg, offset);
      return;
    }
    if (!same || force) {
      multiLoadTile(tile, seg, offset);
      return;
    }
    tile.wantPlay = true;
    tile.playing = true;
    const v = tile.video;
    v.playbackRate = S.multi.rate;
    multiSetOverlay(tile, "");
    // 只有画面确实在顺畅播放时才纠正明显漂移；缓冲/加载中不重载，避免一直「缓冲中」闪烁
    if (!tile.loading && !v.ended && now - (tile.lastReloadAt || 0) > 8000 && v.readyState >= 3 && !v.seeking) {
      const est = seg.s + tile.loadOffset + (v.currentTime || 0);
      if (Math.abs(est - t) > 10) {
        tile.lastReloadAt = now;
        multiLoadTile(tile, seg, offset);
        return;
      }
    }
    if (!tile.loading && v.paused && !v.ended && v.readyState >= 2) {
      const p = v.play();
      if (p && p.catch) p.catch(() => {});
    }
  }

  function multiCreateTile(cam, quality, size) {
    const m = S.multi;
    const id = m.nextTileId++;
    const wrap = document.createElement("div");
    wrap.className = "mv-tile";
    wrap.dataset.tile = String(id);
    wrap.dataset.size = MULTI_SIZE[size] ? size : "normal";
    const camOpts = m.cams.map((c) =>
      `<option value="${esc(c)}"${c === cam ? " selected" : ""}>${esc(c)}</option>`).join("");
    const qOpts = Object.entries(MULTI_QUALITY).map(([k, v]) =>
      `<option value="${k}"${k === quality ? " selected" : ""}>${esc(v.label)}</option>`).join("");
    const sOpts = Object.entries(MULTI_SIZE).map(([k, v]) =>
      `<option value="${k}"${k === size ? " selected" : ""}>${esc(v)}</option>`).join("");
    wrap.innerHTML =
      `<div class="mv-head">
        <select class="mv-cam" aria-label="选择这个画面的摄像头">${camOpts}</select>
        <select class="mv-quality" aria-label="画面清晰度">${qOpts}</select>
        <select class="mv-size" aria-label="窗口大小">${sOpts}</select>
        <button class="icon-btn mv-remove" type="button" title="移除这个画面" aria-label="移除这个画面">✕</button>
      </div>
      <div class="mv-screen">
        <img class="mv-poster" alt="" draggable="false">
        <video class="mv-video" muted playsinline preload="auto"></video>
        <div class="mv-overlay">
          <div class="mv-pop">
            <span class="mv-pop-icon" hidden>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4M9 15l6 4M15 15l-6 4"/></svg>
            </span>
            <div class="mv-pop-title" hidden></div>
            <div class="mv-overlay-text mv-pop-text"></div>
            <div class="mv-pop-sub" hidden></div>
            <button class="mv-pop-action" type="button" hidden></button>
          </div>
        </div>
        <div class="mv-status"><span class="mv-status-dot"></span><span class="mv-status-text">等待播放</span></div>
        <div class="mv-float" role="group" aria-label="这个画面的独立控制">
          <div class="mv-float-row">
            <button class="mv-play" type="button" title="独立播放这个画面" aria-label="独立播放或暂停这个画面">▶</button>
            <span class="mv-clock">00:00:00</span>
            <span class="mv-tl-range">全天录像</span>
            <span class="mv-float-spacer"></span>
            <button class="mv-follow" type="button" title="这个画面正在跟随底部时间轴">跟随中</button>
          </div>
          <div class="mv-tl" tabindex="0" role="slider" aria-label="这个画面的独立时间轴（显示当天录像分布）"
               aria-valuemin="0" aria-valuemax="${DAY - 1}" aria-valuenow="0" title="拖动定位；滚轮缩放；双击放大；方向键微调">
            <canvas class="mv-tl-canvas"></canvas>
            <span class="mv-tl-cursor" hidden></span>
          </div>
        </div>
      </div>`;
    const tile = {
      id, cam, quality: MULTI_QUALITY[quality] ? quality : "360", size: MULTI_SIZE[size] ? size : "normal",
      indep: false, time: m.time, playing: false, started: m.started, dragging: false,
      segList: m.groups[cam] || [], currentSegId: null, loadedQuality: null, loadOffset: 0,
      hasSrc: false, loading: false, wantPlay: false, posterKey: null, posterTok: 0,
      retryAt: 0, lastReloadAt: 0, dragTimer: null, dragPointer: null, noRecNext: null,
      wrap,
      camSel: wrap.querySelector(".mv-cam"), qualitySel: wrap.querySelector(".mv-quality"),
      sizeSel: wrap.querySelector(".mv-size"), removeBtn: wrap.querySelector(".mv-remove"),
      poster: wrap.querySelector(".mv-poster"), video: wrap.querySelector(".mv-video"),
      overlay: wrap.querySelector(".mv-overlay"), overlayText: wrap.querySelector(".mv-overlay-text"),
      popIcon: wrap.querySelector(".mv-pop-icon"), popTitle: wrap.querySelector(".mv-pop-title"),
      popSub: wrap.querySelector(".mv-pop-sub"), popAction: wrap.querySelector(".mv-pop-action"),
      statusText: wrap.querySelector(".mv-status-text"), playBtn: wrap.querySelector(".mv-play"),
      clock: wrap.querySelector(".mv-clock"), follow: wrap.querySelector(".mv-follow"),
      miniTl: wrap.querySelector(".mv-tl"), miniCanvas: wrap.querySelector(".mv-tl-canvas"),
      miniCursor: wrap.querySelector(".mv-tl-cursor"), miniRange: wrap.querySelector(".mv-tl-range"),
    };
    const v = tile.video;
    tile.camSel.onchange = () => {
      tile.cam = tile.camSel.value;
      tile.segList = m.groups[tile.cam] || [];
      tile.indep = false;
      tile.time = m.time; tile.playing = m.playing; tile.started = m.started; tile.dragging = false;
      clearTimeout(tile.dragTimer);
      multiClearStream(tile);
      tile.posterKey = null;
      tile.poster.removeAttribute("src");
      tile.poster.classList.remove("show");
      multiUpdateTileIndep(tile);
      multiUpdateTileUI(tile);
      syncMultiTimelineHeight();
      drawTimeline();
      updateZoomUi();
      if (m.started && m.playing) multiTileSync(tile, m.time, true, true);
      else multiTileSync(tile, m.time, false, true);
      multiUpdateStageBar();
    };
    tile.qualitySel.onchange = () => {
      tile.quality = MULTI_QUALITY[tile.qualitySel.value] ? tile.qualitySel.value : "360";
      tile.currentSegId = null; tile.loadedQuality = null; tile.hasSrc = false; tile.loading = false; tile.wantPlay = false;
      tile.posterKey = null;
      const t = tile.indep ? tile.time : m.time;
      const want = tile.indep ? tile.playing : (m.started && m.playing);
      if (want) multiTileSync(tile, t, true, true);
      else multiTileSync(tile, t, false, true);
      multiUpdateTileUI(tile);
    };
    tile.sizeSel.onchange = () => {
      tile.size = MULTI_SIZE[tile.sizeSel.value] ? tile.sizeSel.value : "normal";
      wrap.dataset.size = tile.size;
    };
    tile.removeBtn.onclick = () => multiRemoveTile(tile);
    tile.playBtn.onclick = () => multiToggleTilePlay(tile);
    tile.follow.onclick = () => multiFollowTile(tile);
    tile.popAction.onclick = () => {
      const seg = tile.noRecNext;
      if (!seg) return;
      if (!tile.indep) multiDetachTile(tile);
      tile.started = true;
      tile.time = clamp(seg.s, 0, DAY - 1);
      tile.playing = tile.indep ? tile.playing : m.playing;
      multiTileSync(tile, tile.time, tile.playing, true);
      multiUpdateTileUI(tile);
      multiUpdateStageBar();
      multiUpdateBottomClock();
    };

    // 悬浮控制条内的独立时间轴（canvas）：拖动 scrub、滚轮缩放共享时间窗、方向键微调
    const seekTileFromMini = (e, commit) => {
      const T = clamp(multiMiniXToSec(tile.miniTl, e.clientX), 0, DAY - 1);
      tile.time = T;
      tile.clock.textContent = hms(T);
      multiDrawMini(tile);
      if (commit) {
        tile.started = true;
        multiTileSync(tile, tile.time, tile.playing, true);
        multiUpdateTileUI(tile);
        multiUpdateStageBar();
        multiUpdateBottomClock();
      }
    };
    tile.miniTl.addEventListener("pointerdown", (e) => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();
      if (!tile.indep) multiDetachTile(tile);
      tile.dragging = true;
      tile.dragPointer = e.pointerId;
      clearTimeout(tile.dragTimer);
      try { tile.miniTl.setPointerCapture(e.pointerId); } catch (_) {}
      seekTileFromMini(e, false);
    });
    tile.miniTl.addEventListener("pointermove", (e) => {
      if (!tile.dragging || tile.dragPointer !== e.pointerId) return;
      e.preventDefault();
      seekTileFromMini(e, false);
    });
    const endMiniDrag = (e) => {
      if (!tile.dragging || tile.dragPointer !== e.pointerId) return;
      tile.dragging = false;
      tile.dragPointer = null;
      try { tile.miniTl.releasePointerCapture(e.pointerId); } catch (_) {}
      if (e.type === "pointercancel") { multiUpdateTileUI(tile); return; }
      seekTileFromMini(e, true);
    };
    tile.miniTl.addEventListener("pointerup", endMiniDrag);
    tile.miniTl.addEventListener("pointercancel", endMiniDrag);
    tile.miniTl.addEventListener("wheel", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const span = viewSpan();
      const r = tile.miniTl.getBoundingClientRect();
      if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
        setView(S.view.s + (e.deltaX / Math.max(1, r.width)) * span, span);
        return;
      }
      const T = multiMiniXToSec(tile.miniTl, e.clientX);
      zoomToSpan(span * Math.exp(clamp(e.deltaY, -240, 240) * 0.0016), T);
    }, { passive: false });
    tile.miniTl.addEventListener("dblclick", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const T = multiMiniXToSec(tile.miniTl, e.clientX);
      if (viewSpan() <= MIN_SPAN + 0.5) fitDay();
      else zoomToSpan(viewSpan() / 2, T);
    });
    tile.miniTl.addEventListener("keydown", (e) => {
      const k = e.key;
      if (k === "ArrowLeft" || k === "ArrowRight") {
        e.preventDefault(); e.stopPropagation();
        const dir = k === "ArrowLeft" ? -1 : 1;
        const step = e.shiftKey ? 60 : 5;
        if (!tile.indep) multiDetachTile(tile);
        tile.started = true;
        tile.time = clamp(multiMiniTime(tile) + dir * step, 0, DAY - 1);
        multiTileSync(tile, tile.time, tile.playing, true);
        multiUpdateTileUI(tile);
        multiUpdateStageBar();
        multiUpdateBottomClock();
      } else if (k === "+" || k === "=") {
        e.preventDefault(); e.stopPropagation();
        zoomToSpan(ZOOM_STEPS.find((x) => x < viewSpan() - 1) || MIN_SPAN, multiMiniTime(tile));
      } else if (k === "-" || k === "_") {
        e.preventDefault(); e.stopPropagation();
        zoomToSpan(ZOOM_STEPS.find((x) => x > viewSpan() + 1) || DAY, multiMiniTime(tile));
      } else if (k === "0") {
        e.preventDefault(); e.stopPropagation();
        fitDay();
      }
    });
    v.addEventListener("loadeddata", () => {
      if (!tile.hasSrc) return;
      tile.loading = false;
      multiSetOverlay(tile, "");
      tile.poster.classList.remove("show");
      v.classList.add("show");
      if (tile.wantPlay) {
        multiSetStatus(tile, tile.indep ? "独立控制 · 播放中" : "播放中");
        v.playbackRate = m.rate;
        const p = v.play();
        if (p && p.catch) p.catch(() => {});
      } else {
        multiSetStatus(tile, tile.indep ? "独立控制 · 已暂停" : "已暂停");
      }
    });
    v.addEventListener("playing", () => {
      if (!tile.hasSrc) return;
      tile.loading = false;
      multiSetOverlay(tile, "");
      tile.poster.classList.remove("show");
      v.classList.add("show");
      multiSetStatus(tile, tile.indep ? "独立控制 · 播放中" : "播放中");
    });
    v.addEventListener("waiting", () => {
      if (tile.wantPlay && tile.hasSrc) multiSetStatus(tile, "缓冲中…");
    });
    v.addEventListener("error", () => {
      if (!tile.hasSrc) return;
      tile.loading = false;
      tile.hasSrc = false; tile.currentSegId = null; tile.loadedQuality = null;
      tile.retryAt = performance.now() + 5000;
      v.classList.remove("show");
      multiSetStatus(tile, "加载失败");
      multiSetOverlay(tile, "这一路加载失败，稍后自动重试");
    });
    v.addEventListener("ended", () => {
      tile.loading = false;
      if (tile.wantPlay) multiSetStatus(tile, "等待下一段");
      else multiSetStatus(tile, "已暂停");
    });
    return tile;
  }

  function multiUpdateStageBar() {
    const m = S.multi;
    if (!el.multiSub) return;
    const indep = m.tiles.filter((t) => t.indep).length;
    el.multiSub.textContent = `${m.cams.length} 个摄像头 · 底部时间轴统一控制 · 悬停画面可独立控制`;
    el.multiSub.title = el.multiSub.textContent;
    const canAdd = m.tiles.length < Math.min(MULTI_MAX, m.cams.length);
    if (el.multiAdd) {
      el.multiAdd.disabled = !canAdd;
      el.multiAdd.title = canAdd ? "再添加一个摄像头画面"
        : (m.tiles.length >= MULTI_MAX ? "最多同时显示 8 个画面" : "所有摄像头都已在画面中");
    }
    if (el.multiFollowAll) {
      el.multiFollowAll.disabled = indep === 0;
      el.multiFollowAll.textContent = indep ? `全部跟随底部 (${indep})` : "全部跟随底部";
    }
    if (el.multiGrid) el.multiGrid.dataset.count = String(m.tiles.length);
    if (el.multiBtn) {
      el.multiBtn.textContent = "退出多画面";
      el.multiBtn.classList.add("on");
      el.multiBtn.hidden = false;
    }
    if (el.rateSel) el.rateSel.value = String(m.rate);
  }

  function multiUpdateBottomClock() {
    const m = S.multi;
    if (!m.open) return;
    S.tlPos = m.time;
    el.tlClock.textContent = hms(m.time);
    el.osd.textContent = S.date ? `${S.date} ${hms(m.time)}` : hms(m.time);
    el.cursor.hidden = false;
    paintCursor(m.time);
    if (m.playing) followCursor(m.time);
    const indep = m.tiles.filter((t) => t.indep).length;
    if (indep) el.tlGap.textContent = `多画面 · ${indep} 个画面独立控制，${m.tiles.length - indep} 个跟随底部时间轴`;
    else el.tlGap.textContent = `多画面 · ${m.tiles.length} 个画面统一跟随底部时间轴`;
  }

  function multiDisposeAll() {
    const m = S.multi;
    for (const tile of m.tiles) {
      clearTimeout(tile.dragTimer);
      try { tile.video.pause(); } catch (_) {}
      tile.video.removeAttribute("src");
      try { tile.video.load(); } catch (_) {}
    }
    m.tiles = [];
    if (el.multiGrid) el.multiGrid.innerHTML = "";
  }

  function multiAddTile(cam, quality = "360", size = "normal", announce = false, sync = true) {
    const m = S.multi;
    if (!cam || !m.cams.includes(cam)) return null;
    if (m.tiles.length >= Math.min(MULTI_MAX, m.cams.length)) {
      if (announce) {
        toast(m.tiles.length >= MULTI_MAX ? "最多同时显示 8 个画面" : "所有摄像头都已在画面中");
      }
      return null;
    }
    const tile = multiCreateTile(cam, quality, size);
    m.tiles.push(tile);
    el.multiGrid.appendChild(tile.wrap);
    multiUpdateTileIndep(tile);
    multiUpdateTileUI(tile);
    if (sync) {
      if (m.started && m.playing) multiTileSync(tile, m.time, true, true);
      else multiTileSync(tile, m.time, false, true);
    }
    multiUpdateStageBar();
    if (m.open) {
      syncMultiTimelineHeight();
      drawTimeline();
      updateZoomUi();
      paintCursor(m.time);
    }
    return tile;
  }

  function multiRemoveTile(tile) {
    const m = S.multi;
    if (m.tiles.length <= 1) {
      toast("至少保留一个画面，可点「退出多画面」回到单画面");
      return;
    }
    const idx = m.tiles.indexOf(tile);
    if (idx < 0) return;
    m.tiles.splice(idx, 1);
    clearTimeout(tile.dragTimer);
    try { tile.video.pause(); } catch (_) {}
    tile.video.removeAttribute("src");
    try { tile.video.load(); } catch (_) {}
    tile.wrap.remove();
    multiUpdateStageBar();
    syncMultiTimelineHeight();
    drawTimeline();
    updateZoomUi();
    paintCursor(m.time);
  }

  function multiDetachTile(tile) {
    const m = S.multi;
    if (!tile || tile.indep) return;
    tile.indep = true;
    tile.time = m.time;
    tile.playing = m.playing;
    tile.started = true;
    multiUpdateTileIndep(tile);
    multiUpdateStageBar();
  }

  function multiFollowTile(tile) {
    const m = S.multi;
    if (!tile || !tile.indep) return;
    tile.indep = false;
    tile.time = m.time; tile.playing = m.playing; tile.started = m.started;
    tile.dragging = false;
    clearTimeout(tile.dragTimer);
    multiUpdateTileIndep(tile);
    multiTileSync(tile, m.time, m.started && m.playing, true);
    multiUpdateTileUI(tile);
    multiUpdateStageBar();
    multiUpdateBottomClock();
  }

  function multiToggleTilePlay(tile) {
    const m = S.multi;
    if (!tile) return;
    if (!tile.indep) {
      tile.indep = true;
      tile.time = m.time;
      tile.playing = m.playing;
      tile.started = true;
      multiUpdateTileIndep(tile);
    }
    tile.started = true;
    tile.dragging = false;
    clearTimeout(tile.dragTimer);
    tile.playing = !tile.playing;
    if (tile.playing) {
      // 停在空档时点播放：跳到自己下一段有录像的位置
      if (multiIndexAt(tile.segList || [], tile.time) < 0) {
        const j = nextAfter(tile.time, tile.segList || []);
        if (j < 0) {
          tile.playing = false;
          multiUpdateTileUI(tile);
          multiUpdateStageBar();
          multiUpdateBottomClock();
          toast(`${tile.cam} 在这个时间之后没有录像了`, 2400);
          return;
        }
        tile.time = tile.segList[j].s;
      }
      multiTileSync(tile, tile.time, true, false);
    } else {
      tile.wantPlay = false;
      try { tile.video.pause(); } catch (_) {}
      multiTileSync(tile, tile.time, false, false);
    }
    multiUpdateTileUI(tile);
    multiUpdateStageBar();
    multiUpdateBottomClock();
  }

  function multiUnifyAll(t) {
    const m = S.multi;
    let changed = false;
    for (const tile of m.tiles) {
      if (tile.indep) { tile.indep = false; changed = true; multiUpdateTileIndep(tile); }
      tile.time = t;
      tile.playing = m.playing;
      tile.started = m.started;
      tile.dragging = false;
      clearTimeout(tile.dragTimer);
    }
    if (changed) multiUpdateStageBar();
  }

  /* 底部主时间轴 / 底部播放 / ±10 秒 / 前后段：统一控制所有画面并让独立画面重新跟随底部 */
  function multiSeekFromBottom(T, play) {
    const m = S.multi;
    if (!m.open) return;
    T = clamp(T, 0, DAY - 1);
    const has = multiIndexAt(m.allSegs, T) >= 0;
    m.started = true;
    m.time = T;
    m.playing = has ? !!play : false;
    m.lastTick = performance.now();
    multiUnifyAll(T);
    for (const tile of m.tiles) {
      tile.time = T; tile.playing = m.playing; tile.started = true;
      multiTileSync(tile, T, m.playing, true);
      multiUpdateTileUI(tile);
    }
    updatePlayBtn();
    multiUpdateBottomClock();
    multiUpdateStageBar();
    if (!has) toast(gapStatus(T), 2600);
  }

  function multiMasterToggle() {
    const m = S.multi;
    if (!m.open) return;
    const want = !m.playing;
    if (want && multiIndexAt(m.allSegs, m.time) < 0) {
      const j = nextAfter(m.time, m.allSegs);
      if (j < 0) { toast("已经是最后一段，可以点上一段或拖动时间轴"); return; }
      m.time = m.allSegs[j].s;
    }
    m.started = true;
    m.playing = want;
    m.lastTick = performance.now();
    multiUnifyAll(m.time);
    for (const tile of m.tiles) {
      tile.time = m.time; tile.playing = want; tile.started = true;
      // 暂停时原地保留画面帧；播放时从当前位置加载/继续
      multiTileSync(tile, m.time, want, false);
      multiUpdateTileUI(tile);
    }
    updatePlayBtn();
    multiUpdateBottomClock();
    multiUpdateStageBar();
  }

  function multiMasterStep(dir) {
    const m = S.multi;
    if (!m.open || !m.allSegs.length) return;
    const list = m.allSegs;
    const T = m.time;
    const i = multiIndexAt(list, T);
    let target;
    if (dir > 0) {
      if (i >= 0) target = i + 1;
      else target = nextAfter(T, list);
      if (target < 0 || target >= list.length) { toast("已经是最后一段"); return; }
    } else {
      if (i >= 0) target = (T - list[i].s > 3 || i === 0) ? i : i - 1;
      else {
        const j = nextAfter(T, list);
        target = j < 0 ? list.length - 1 : Math.max(0, j - 1);
      }
    }
    multiSeekFromBottom(list[target].s, true);
  }

  function multiTick() {
    const m = S.multi;
    if (!m.open) return;
    const now = performance.now();
    const dt = Math.min(0.75, Math.max(0, (now - (m.lastTick || now)) / 1000));
    m.lastTick = now;
    if (m.started && m.playing) {
      let nextT = m.time + dt * m.rate;
      const i = multiIndexAt(m.allSegs, m.time);
      let jumpedTo = -1;
      if (i >= 0) {
        const seg = m.allSegs[i];
        if (nextT >= seg.s + seg.t - 0.15) {
          if (i + 1 < m.allSegs.length) {
            jumpedTo = m.allSegs[i + 1].s;
            nextT = jumpedTo;
          } else {
            // 已是当天最后一段：播到段尾停下，保留最后一帧
            nextT = Math.min(DAY - 1, Math.max(seg.s, seg.s + seg.t - 0.05));
            m.time = nextT;
            m.playing = false;
          }
        }
      }
      if (jumpedTo >= 0) {
        // 主时间轴自动跳下一段：只带动跟随底部的画面，独立控制的画面保持自己的播放进度
        m.time = jumpedTo;
        for (const tile of m.tiles) {
          if (tile.indep) { multiUpdateTileUI(tile); continue; }
          tile.time = m.time;
          tile.playing = true;
          tile.started = true;
          multiTileSync(tile, m.time, true, true);
          multiUpdateTileUI(tile);
        }
        updatePlayBtn();
        multiUpdateBottomClock();
        return;
      }
      if (m.playing) m.time = clamp(nextT, 0, DAY - 1);
      if (m.time >= DAY - 1) m.playing = false;
    }
    for (const tile of m.tiles) {
      if (tile.dragging) { multiUpdateTileUI(tile); continue; }
      if (tile.indep) {
        if (tile.started && tile.playing) {
          let nt = clamp(tile.time + dt * m.rate, 0, DAY - 1);
          const i = multiIndexAt(tile.segList || [], tile.time);
          if (i >= 0) {
            const seg = tile.segList[i];
            if (nt >= seg.s + seg.t - 0.15) {
              if (i + 1 < tile.segList.length) {
                // 独立画面播到段尾：自动跳到这个摄像头的下一段录像
                tile.time = tile.segList[i + 1].s;
                multiTileSync(tile, tile.time, true, true);
                multiUpdateTileUI(tile);
                continue;
              }
              tile.time = Math.min(DAY - 1, Math.max(seg.s, seg.s + seg.t - 0.05));
              tile.playing = false;
              multiTileSync(tile, tile.time, false, false);
              multiUpdateTileUI(tile);
              continue;
            }
          }
          tile.time = nt;
          multiTileSync(tile, tile.time, true, false);
        } else {
          multiTileSync(tile, tile.time, false, false);
        }
      } else {
        tile.time = m.time;
        tile.playing = m.playing;
        tile.started = m.started;
        multiTileSync(tile, m.time, m.started && m.playing, false);
      }
      multiUpdateTileUI(tile);
    }
    updatePlayBtn();
    multiUpdateBottomClock();
  }

  function multiDisposeAllSafe() {
    if (S.multi.timer) { clearInterval(S.multi.timer); S.multi.timer = null; }
    multiDisposeAll();
  }

  async function multiOpen() {
    if (multiActive()) return;
    if (!S.date) {
      await confirmMt({
        title: "还不能打开多画面",
        message: "请先在左侧选择一个有录像的日期，再打开多画面回放。",
        okLabel: "知道了", hideCancel: true,
      });
      return;
    }
    let data;
    try { data = await api(`/api/day?date=${encodeURIComponent(S.date)}`); }
    catch (e) { toast(`读取多画面录像失败：${e.message}`, 4000); return; }
    if (multiActive()) return;
    const built = multiBuildDay(data.segments || []);
    if (built.cams.length < 2) {
      const only = built.cams.length === 1 ? `只有「${built.cams[0]}」有录像` : "没有摄像头有录像";
      await confirmMt({
        title: "没有可用的多画面",
        message: `当前日期 ${S.date} ${only}，至少需要两个摄像头在这一天有录像才能打开多画面回放。`,
        okLabel: "知道了", hideCancel: true,
      });
      return;
    }
    const m = S.multi;
    const startT = clamp(S.tlPos != null ? S.tlPos : currentAbs(), 0, DAY - 1);
    // 暂停并隐藏单画面播放器，把解码资源让给多画面
    S.playing = false; S.wantPlay = false;
    try { el.video.pause(); } catch (_) {}
    S.gapPos = null;
    S.tlPos = startT;
    m.open = true;
    m.cams = built.cams; m.groups = built.groups; m.allSegs = built.allSegs;
    m.time = multiIndexAt(m.allSegs, startT) >= 0 ? startT : (m.allSegs[0]?.s || 0);
    m.playing = false; m.started = false;
    m.rate = Number(el.rateSel.value) || S.rate || 1;
    m.lastTick = performance.now();
    m.nextTileId = 1;
    m.tiles = [];
    if (el.multiGrid) el.multiGrid.innerHTML = "";
    document.body.classList.add("multi-mode");
    el.multiStage.hidden = false;
    el.side.classList.remove("open");
    const defs = m.cams.slice(0, Math.min(4, MULTI_MAX));
    defs.sort((a, b) => (a === S.camCur ? -1 : 0) - (b === S.camCur ? -1 : 0));
    for (const c of defs) multiAddTile(c, "360", "normal", false, false);
    enterMultiTimeline();
    drawTimeline();
    updateZoomUi();
    for (const tile of m.tiles) {
      multiUpdateTileIndep(tile);
      multiUpdateTileUI(tile);
      multiTileSync(tile, m.time, false, true);
    }
    updatePlayBtn();
    multiUpdateBottomClock();
    multiUpdateStageBar();
    if (!m.timer) m.timer = setInterval(multiTick, 200);
  }

  function multiClose() {
    const m = S.multi;
    if (!m.open) return;
    const endT = clamp(m.time, 0, DAY - 1);
    multiDisposeAllSafe();
    m.open = false;
    m.playing = false; m.started = false;
    document.body.classList.remove("multi-mode");
    if (el.multiStage) el.multiStage.hidden = true;
    if (el.multiMsg) el.multiMsg.hidden = true;
    if (document.fullscreenElement && document.fullscreenElement === el.stage) {
      try { document.exitFullscreen(); } catch (_) {}
    }
    // 底部倍速沿用多画面设置
    S.rate = m.rate || S.rate || 1;
    el.video.playbackRate = S.rate;
    el.rateSel.value = String(S.rate);
    if (el.multiBtn) { el.multiBtn.textContent = "多画面"; el.multiBtn.classList.remove("on"); }
    S.playing = false; S.wantPlay = false; S.gapPos = null; S.pending = null;
    S.idx = -1;
    leaveMultiTimeline();
    drawTimeline();
    updateZoomUi();
    paintCursor(S.tlPos != null ? S.tlPos : endT);
    if (S.segs.length) {
      if (indexAt(endT) >= 0) { S.gapPos = null; S.tlPos = endT; seekTo(endT, false); }
      else positionEmpty(endT);
    } else {
      resetPlayer();
    }
    updatePlayBtn();
  }

  async function multiReloadDay(keep = true) {
    if (!multiActive()) return;
    if (!S.date) { multiClose(); return; }
    let data;
    try { data = await api(`/api/day?date=${encodeURIComponent(S.date)}`); }
    catch (e) { toast(`刷新多画面失败：${e.message}`, 3500); return; }
    if (!multiActive()) return;
    const built = multiBuildDay(data.segments || []);
    if (built.cams.length < 2) {
      multiClose();
      toast("当前日期有录像的摄像头不足两个，已退出多画面", 2800);
      return;
    }
    const m = S.multi;
    const specs = m.tiles.map((t) => ({
      cam: t.cam, quality: t.quality, size: t.size,
      indep: keep ? t.indep : false, time: keep ? t.time : 0,
    }));
    const prevPlaying = m.playing;
    m.cams = built.cams; m.groups = built.groups; m.allSegs = built.allSegs;
    multiDisposeAll();
    m.nextTileId = 1;
    if (!keep) {
      m.time = built.allSegs[0]?.s || 0;
      m.playing = false; m.started = false;
    } else {
      m.time = clamp(m.time, 0, DAY - 1);
      m.playing = prevPlaying;
    }
    const chosen = specs.length ? specs
      : built.cams.slice(0, Math.min(4, MULTI_MAX)).map((c) => ({ cam: c, quality: "360", size: "normal", indep: false }));
    for (const sp of chosen) {
      const cam = built.cams.includes(sp.cam) ? sp.cam : built.cams[0];
      const tile = multiAddTile(cam, sp.quality, sp.size, false, false);
      if (!tile) continue;
      if (keep && sp.indep) {
        tile.indep = true;
        tile.time = clamp(sp.time, 0, DAY - 1);
        tile.playing = false; tile.started = true;
        multiUpdateTileIndep(tile);
        multiTileSync(tile, tile.time, false, true);
      } else {
        tile.indep = false;
        tile.time = m.time; tile.playing = m.playing; tile.started = m.started;
        multiUpdateTileIndep(tile);
        multiTileSync(tile, m.time, m.started && m.playing, true);
      }
      multiUpdateTileUI(tile);
    }
    syncMultiTimelineHeight();
    drawTimeline();
    updateZoomUi();
    updatePlayBtn();
    multiUpdateStageBar();
    multiUpdateBottomClock();
  }

  function bindMulti() {
    if (!el.multiBtn) return;
    el.multiBtn.onclick = () => { if (multiActive()) multiClose(); else multiOpen(); };
    if (el.multiClose) el.multiClose.onclick = multiClose;
    if (el.multiAdd) el.multiAdd.onclick = () => {
      const m = S.multi;
      if (!m.open) return;
      const used = new Set(m.tiles.map((t) => t.cam));
      const cam = m.cams.find((c) => !used.has(c));
      if (!cam) return toast(m.tiles.length >= MULTI_MAX ? "最多同时显示 8 个画面" : "所有摄像头都已在画面中");
      multiAddTile(cam, "360", "normal", true, true);
    };
    if (el.multiFollowAll) el.multiFollowAll.onclick = () => {
      const m = S.multi;
      if (!m.open) return;
      let any = false;
      for (const tile of [...m.tiles]) {
        if (tile.indep) { multiFollowTile(tile); any = true; }
      }
      if (any) toast("全部画面已重新跟随底部时间轴", 1600);
    };
  }

  /* ------------------------------- 启动 ----------------------------- */
  bindEncoder();
  bindVideo();
  bindControls();
  bindFilter();
  bindFolder();
  bindMaintenance();
  bindSettings();
  bindExport();
  bindCameras();
  bindHelp();
  bindMulti();
  initTimeline();
  boot();

  // 后台转码完成后刷新时间轴（缓存状态变了）
  setInterval(() => { if (S.segs.length || multiActive()) drawTimeline(); }, 20000);

  // 调试出口：控制台可查状态、可跳转，也方便自动化验证
  window.__cam = {
    S, seekTo, startSeg, currentAbs, selectDay, positionEmpty,
    zoomIn, zoomOut, fitDay, setView, tlXToSec,
    openFolderPicker, fsGoto, applyFilter, pollScan, setEncoderMode, openMaintenance,
    openSettings, stLoadLogs, stResetConfig, stReloadAfterConfig, setSettingsTab,
    openExport, closeExport, exLoad, exCreateJob,
    openHelp, closeHelp,
  };
})();
