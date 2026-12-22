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
    refresh: $("#btnRefresh"), folder2: $("#btnFolder2"), folder: $("#btnFolder"),
    side: $("#side"), sideOpen: $("#btnSideOpen"), sideClose: $("#btnSideClose"),
    // 文件夹选择器
    fsModal: $("#fsModal"), fsDrives: $("#fsDrives"), fsPath: $("#fsPath"),
    fsList: $("#fsList"), fsUp: $("#fsUp"), fsRecent: $("#fsRecent"),
    fsNote: $("#fsNote"),
    fsHint: $("#fsHint"), fsOk: $("#fsOk"), fsCancel: $("#fsCancel"), fsClose: $("#fsClose"),
    fsUploadBtn: $("#fsUploadBtn"), fsUploadInput: $("#fsUploadInput"),
    fsUploadState: $("#fsUploadState"), fsNet: $("#fsNet"),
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
    folder: null,     // 当前录像目录名，用于 localStorage 分桶
    pending: null,    // 已定位但还没起播：{ i, off }，点播放时才真正加载
    fs: { path: "", dirs: [], selected: -1 },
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

  // 兼容根路径、飞牛统一网关子路径（/app/xiaomi-cam-viewer/）与小管家代理（/camera/）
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
  async function boot() {
    try {
      S.cfg = await api("/api/config");
      renderStats();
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
    } catch (e) {
      el.msgSpin.classList.add("off");
      el.msgText.textContent = `初始化失败：${e.message}`;
    }
  }

  function renderStats() {
    const st = (S.cfg && S.cfg.stats) || {};
    const cams = st.cameras || [];
    el.camName.textContent = cams.length ? cams[0] : (S.cfg && S.cfg.name) || "未选择目录";
    el.camName.title = cams.join("\n");
    const cacheMb = S.cfg && S.cfg.cache ? (S.cfg.cache.bytes / 1024 / 1024).toFixed(0) : 0;
    el.sideStat.innerHTML = `
      <div><i>片段</i><br><b>${(st.files || 0).toLocaleString()}</b></div>
      <div><i>容量</i><br><b>${humanSize(st.bytes || 0)}</b></div>
      <div><i>天数</i><br><b>${st.days || 0}</b></div>
      <div><i>已缓存</i><br><b>${cacheMb} MB</b></div>`;

    const name = (S.cfg && S.cfg.name) || "";
    el.folderName.textContent = name || "选择文件夹";
    el.folderName.title = (S.cfg && S.cfg.root) || "";
    el.folder.classList.toggle("empty", !name);
    S.folder = name;
    renderEncoder();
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
      return loadDays();
    }
  }

  async function loadDays() {
    S.days = await api("/api/days");
    if (!S.days.length) {
      el.msgSpin.classList.add("off");
      el.msgText.textContent = "没有找到可回放的日期";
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
    try {
      data = await api(`/api/day?date=${date}`);
    } catch (e) {
      return toast(`读取失败：${e.message}`, 4000);
    }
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
  function openFolderPicker(hint) {
    S.fs.path = (S.cfg && S.cfg.root) || "";
    S.fs.selected = -1;
    el.fsModal.hidden = false;
    if (hint) el.fsHint.textContent = hint;
    else el.fsHint.textContent = "选中包含录像的目录，点右下角确认";
    if (el.fsNote) {
      const restricted = !!(S.cfg && S.cfg.restricted);
      el.fsNote.innerHTML = restricted
        ? "仅列出<strong>飞牛「授权目录」</strong>中允许访问的文件夹，不能选择其他目录。"
        : "下面列的是<strong>运行服务的那台电脑</strong>上的磁盘；手机连同一网络时，选的也是这些盘。";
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
  }

  /* 手机访问地址：只在服务监听 0.0.0.0 时才有 */
  function renderLanAddresses() {
    const lan = (S.cfg && S.cfg.lan) || [];
    if (!lan.length) {
      el.fsNet.innerHTML = `<span class="net-tip">当前仅本机可访问。想让手机连，启动时不要加 <code>--host 127.0.0.1</code>。</span>`;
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
      b.innerHTML = `${esc(d.name)}${kindTxt ? `<span class="k">${kindTxt}</span>` : ""}`;
      b.title = d.path;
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

    if (!data.dirs.length) {
      el.fsList.innerHTML =
        `<div class="fs-empty">这个目录下没有子文件夹，可以直接用当前目录</div>`;
    } else {
      el.fsList.innerHTML = data.dirs.map((d, i) => `
        <button class="fs-item" data-i="${i}">
          <span class="ico">📁</span>
          <span class="nm">${esc(d.name)}</span>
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

  async function fsConfirm() {
    const path = S.fs.path;
    if (!path) return toast("先选一个文件夹");
    el.fsOk.textContent = "打开中…";
    el.fsOk.disabled = true;
    try {
      await api(`/api/fs/open?path=${encodeURIComponent(path)}`);
      closeFolderPicker();
      resetPlayer();
      await pollScan();
    } catch (e) {
      toast(`打开失败：${e.message}`, 4000);
    } finally {
      el.fsOk.textContent = "用这个文件夹";
      el.fsOk.disabled = false;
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
    el.folder.onclick = () => openFolderPicker();
    el.folder2.onclick = () => openFolderPicker();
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
      if (el.fsModal.hidden === false) {
        if (e.key === "Escape") closeFolderPicker();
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

  /* ------------------------------- 启动 ----------------------------- */
  bindEncoder();
  bindVideo();
  bindControls();
  bindFilter();
  bindFolder();
  initTimeline();
  boot();

  // 后台转码完成后刷新时间轴（缓存状态变了）
  setInterval(() => { if (S.segs.length) drawTimeline(); }, 20000);

  // 调试出口：控制台可查状态、可跳转，也方便自动化验证
  window.__cam = {
    S, seekTo, startSeg, currentAbs, selectDay, positionEmpty,
    zoomIn, zoomOut, fitDay, setView, tlXToSec,
    openFolderPicker, fsGoto, applyFilter, pollScan, setEncoderMode,
  };
})();
