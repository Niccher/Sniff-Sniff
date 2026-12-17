(() => {
  "use strict";

  /**
   * Sniff Sniff — Single-Page Bootstrap 5 Live Dashboard Controller
   *
   * Key invariants:
   *  - Zero `innerHTML` usage (pure `createElement` + `textContent` for XSS hygiene).
   *  - Sensor cards are patched in place on live 0.3s SSE ticks so hovered Bootstrap
   *    tooltips are never orphaned; any dynamic container rebuild explicitly disposes
   *    active Tooltip instances first.
   */

  const PALETTE_DARK = ["#38bdf8", "#f59e0b", "#a78bfa", "#34d399", "#fb7185"];
  const PALETTE_LIGHT = ["#0284c7", "#d97706", "#7c3aed", "#059669", "#e11d48"];
  const MAX_POINTS = 180;
  const CUSTOM_LABELS_KEY = "sniff_custom_labels_v1";
  const ROOM_LAYOUT_KEY = "sniff_room_layout_v1";
  const THEME_KEY = "sniff_theme_v1";
  const LABEL_MODE_KEY = "sniff_label_mode_v1";

  function loadJsonStorage(key, fallback) {
    try {
      const raw = window.localStorage.getItem(key);
      const parsed = raw ? JSON.parse(raw) : fallback;
      return parsed && typeof parsed === "object" ? parsed : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function saveJsonStorage(key, value) {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch (_) {}
  }

  const state = {
    viewFilter: "all", // "all" | "laptop" | "phone"
    history: [],
    markers: [],
    events: [],
    sensorOrder: [],
    sensorStickers: {},
    latestSensors: [],
    latestById: {},
    customLabels: loadJsonStorage(CUSTOM_LABELS_KEY, {}),
    roomLayout: loadJsonStorage(ROOM_LAYOUT_KEY, {}),
    roomMapMode: "grid", // "grid" | "list"
    labelMode: "plain", // "plain" | "tech"
    deltaEnter: 2.5,
    occupancyHoldS: 120,
    draggingNodeId: null,
    logLevelFilter: "ALL",
    logPollTimer: null,
    sensorCardSignature: "",
    sensorCardRefs: new Map(),
    rfMapSignature: "",
    rfMapRefs: new Map(),
    networkCard: null,
    paused: false,
    soundEnabled: false,
    browserNotifyEnabled: false,
    lastBrowserNotifyAt: 0,
    audioCtx: null,
    replayData: null,
    replayFilename: "",
    nearbyAps: [],
    watchlist: [],
    evtSource: null,
    lanUrl: window.location.origin,
  };

  const el = {
    connDot: document.getElementById("connDot"),
    modeBadge: document.getElementById("modeBadge"),
    navVersionBadge: document.getElementById("navVersionBadge"),
    btnThemeToggle: document.getElementById("btnThemeToggle"),
    themeIcon: document.getElementById("themeIcon"),
    chipsetVerdictBanner: document.getElementById("chipsetVerdictBanner"),
    verdictBadge: document.getElementById("verdictBadge"),
    verdictHeadline: document.getElementById("verdictHeadline"),
    verdictMessage: document.getElementById("verdictMessage"),
    verdictHint: document.getElementById("verdictHint"),
    viewFilterGroup: document.getElementById("viewFilterGroup"),
    roomBanner: document.getElementById("roomBanner"),
    labelModeGroup: document.getElementById("labelModeGroup"),
    roomStateText: document.getElementById("roomStateText"),
    activeFilterNote: document.getElementById("activeFilterNote"),
    presenceTimerBadge: document.getElementById("presenceTimerBadge"),
    roomDetail: document.getElementById("roomDetail"),
    marginStatusBadge: document.getElementById("marginStatusBadge"),
    marginBar: document.getElementById("marginBar"),
    marginRatioText: document.getElementById("marginRatioText"),
    occupancyHoldSelect: document.getElementById("occupancyHoldSelect"),
    intensityValue: document.getElementById("intensityValue"),
    intensityBar: document.getElementById("intensityBar"),
    kpiUptime: document.getElementById("kpiUptime"),
    kpiEvents: document.getElementById("kpiEvents"),
    kpiActivePct: document.getElementById("kpiActivePct"),
    kpiPeakDelta: document.getElementById("kpiPeakDelta"),
    kpiAvgFloor: document.getElementById("kpiAvgFloor"),
    chartLegend: document.getElementById("chartLegend"),
    signalChart: document.getElementById("signalChart"),
    heatmapStrip: document.getElementById("heatmapStrip"),
    roomGridWrap: document.getElementById("roomGridWrap"),
    roomGridCanvas: document.getElementById("roomGridCanvas"),
    btnMapGrid: document.getElementById("btnMapGrid"),
    btnMapList: document.getElementById("btnMapList"),
    btnResetRoomLayout: document.getElementById("btnResetRoomLayout"),
    rfMapContainer: document.getElementById("rfMapContainer"),
    logsModal: document.getElementById("logsModal"),
    logLevelGroup: document.getElementById("logLevelGroup"),
    btnRefreshLogs: document.getElementById("btnRefreshLogs"),
    logsConsole: document.getElementById("logsConsole"),
    sensorGrid: document.getElementById("sensorGrid"),
    btnRecalibrate: document.getElementById("btnRecalibrate"),
    btnPause: document.getElementById("btnPause"),
    btnSound: document.getElementById("btnSound"),
    btnBrowserNotify: document.getElementById("btnBrowserNotify"),
    btnExportPng: document.getElementById("btnExportPng"),
    deltaSlider: document.getElementById("deltaSlider"),
    stdSlider: document.getElementById("stdSlider"),
    deltaVal: document.getElementById("deltaVal"),
    stdVal: document.getElementById("stdVal"),
    lanUrlInline: document.getElementById("lanUrlInline"),
    btnCopyLanInline: document.getElementById("btnCopyLanInline"),
    eventCount: document.getElementById("eventCount"),
    eventList: document.getElementById("eventList"),
    nicStickersInline: document.getElementById("nicStickersInline"),
    nicSummaryBody: document.getElementById("nicSummaryBody"),
    btnRefreshNic: document.getElementById("btnRefreshNic"),
    lanDeviceCount: document.getElementById("lanDeviceCount"),
    lanDevicesBody: document.getElementById("lanDevicesBody"),
    btnRefreshLan: document.getElementById("btnRefreshLan"),
    btnSweepLan: document.getElementById("btnSweepLan"),
    apCount: document.getElementById("apCount"),
    nearbyApsBody: document.getElementById("nearbyApsBody"),
    btnScanAps: document.getElementById("btnScanAps"),
    watchlistPanel: document.getElementById("watchlistPanel"),
    watchlistGrid: document.getElementById("watchlistGrid"),
    btnClearWatchlist: document.getElementById("btnClearWatchlist"),
    sessionsBody: document.getElementById("sessionsBody"),
    btnRefreshSessions: document.getElementById("btnRefreshSessions"),
    footerVersion: document.getElementById("footerVersion"),
    footerApiVersion: document.getElementById("footerApiVersion"),
    footerCommitHash: document.getElementById("footerCommitHash"),
    footerCommitDate: document.getElementById("footerCommitDate"),
    // Modals
    nicModalStickers: document.getElementById("nicModalStickers"),
    nicModalTableBody: document.getElementById("nicModalTableBody"),
    ufwHintCode: document.getElementById("ufwHintCode"),
    btnCopyUfw: document.getElementById("btnCopyUfw"),
    phoneQrWrap: document.getElementById("phoneQrWrap"),
    phoneUrlInput: document.getElementById("phoneUrlInput"),
    btnCopyPhoneUrl: document.getElementById("btnCopyPhoneUrl"),
    btnDiscoverPhone: document.getElementById("btnDiscoverPhone"),
    adbDeviceList: document.getElementById("adbDeviceList"),
    sensorDetailModalLabel: document.getElementById("sensorDetailModalLabel"),
    sensorDetailBody: document.getElementById("sensorDetailBody"),
    markerForm: document.getElementById("markerForm"),
    markerNoteInput: document.getElementById("markerNoteInput"),
    replayModalLabel: document.getElementById("replayModalLabel"),
    replayLegend: document.getElementById("replayLegend"),
    replayExportPngBtn: document.getElementById("replayExportPngBtn"),
    replayDownloadBtn: document.getElementById("replayDownloadBtn"),
    replayChart: document.getElementById("replayChart"),
    replayMeta: document.getElementById("replayMeta"),
    appToast: document.getElementById("appToast"),
    appToastBody: document.getElementById("appToastBody"),
  };

  let toastInstance = null;

  /** Build a Bootstrap Icons `<i>` element safely without `innerHTML`. */
  function createIcon(iconName, extraClass = "") {
    const i = document.createElement("i");
    i.className = extraClass ? `bi ${iconName} ${extraClass}` : `bi ${iconName}`;
    return i;
  }

  /** Replace a button's icon + text label cleanly without `innerHTML`. */
  function setButtonLabel(btn, iconName, text) {
    btn.textContent = "";
    btn.append(createIcon(iconName, "me-1"), document.createTextNode(text));
  }

  /** Show a brief Bootstrap toast message in the bottom-right corner. */
  function showToast(msg) {
    el.appToastBody.textContent = msg;
    if (!toastInstance && window.bootstrap) {
      toastInstance = new window.bootstrap.Toast(el.appToast, { delay: 2400 });
    }
    if (toastInstance) toastInstance.show();
  }

  /** Dispose every Bootstrap Tooltip inside `root` BEFORE replacing its children. */
  function disposeTooltips(root) {
    if (!window.bootstrap || !root) return;
    root.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((node) => {
      const inst = window.bootstrap.Tooltip.getInstance(node);
      if (inst) inst.dispose();
    });
  }

  /** Initialize Bootstrap tooltips (hover-only so clicks never pin them) and popovers. */
  function initTooltips(root = document) {
    if (!window.bootstrap || !root) return;
    root.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((node) => {
      if (!window.bootstrap.Tooltip.getInstance(node)) {
        const inst = new window.bootstrap.Tooltip(node, {
          trigger: "hover",
          boundary: "window",
        });
        node.addEventListener("click", () => inst.hide());
      }
    });
    root.querySelectorAll('[data-bs-toggle="popover"]').forEach((node) => {
      if (!window.bootstrap.Popover.getInstance(node)) {
        new window.bootstrap.Popover(node);
      }
    });
  }

  function createEmptyTableRow(colspan, message) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = colspan;
    td.className = "text-center text-secondary py-3";
    td.textContent = message;
    tr.appendChild(td);
    return tr;
  }

  function isLightTheme() {
    return document.documentElement.getAttribute("data-bs-theme") === "light";
  }

  function applyTheme(theme) {
    const normalized = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-bs-theme", normalized);
    if (el.themeIcon) {
      el.themeIcon.className = normalized === "light" ? "bi bi-moon-stars-fill" : "bi bi-sun-fill";
    }
    try {
      window.localStorage.setItem(THEME_KEY, normalized);
    } catch (_) {}
    drawChart(el.signalChart, state.history, visibleSensorIds(), state.markers);
    drawRoomGridCanvas();
    if (state.replayData) drawChart(el.replayChart, state.replayData.pts, state.replayData.sids);
  }

  function sensorColor(sensorId) {
    const palette = isLightTheme() ? PALETTE_LIGHT : PALETTE_DARK;
    const idx = Math.max(0, state.sensorOrder.indexOf(sensorId));
    return palette[idx % palette.length];
  }

  function matchesFilter(sensor) {
    if (state.viewFilter === "all") return true;
    if (state.viewFilter === "laptop") {
      return sensor.kind === "laptop" || sensor.sensor_id.toLowerCase().includes("laptop");
    }
    if (state.viewFilter === "phone") {
      return sensor.kind === "android_adb" || sensor.sensor_id.toLowerCase().includes("phone");
    }
    return true;
  }

  function visibleSensorIds() {
    const matching = state.latestSensors.filter(matchesFilter).map((s) => s.sensor_id);
    if (matching.length > 0) return matching;
    if (state.viewFilter === "all") return [...state.sensorOrder];
    return state.sensorOrder.filter((sid) =>
      state.viewFilter === "laptop"
        ? sid.toLowerCase().includes("laptop")
        : sid.toLowerCase().includes("phone")
    );
  }

  function formatVal(v, suffix = "") {
    if (v === null || v === undefined || Number.isNaN(v)) return "--";
    return `${Number(v).toFixed(1)}${suffix}`;
  }

  function formatUptime(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return m > 0 ? `${m}m ${rem}s` : `${Number(sec || 0).toFixed(1)}s`;
  }

  function displaySensorLabel(sensor) {
    return state.customLabels[sensor.sensor_id] || sensor.label;
  }

  function promptRenameSensor(sensorId, fallbackLabel) {
    const current = state.customLabels[sensorId] || fallbackLabel;
    const next = window.prompt("Assign a custom room name for this receiver (leave blank to reset):", current);
    if (next === null) return;
    const trimmed = next.trim().slice(0, 40);
    if (trimmed) {
      state.customLabels[sensorId] = trimmed;
      showToast(`Renamed receiver to "${trimmed}"`);
    } else {
      delete state.customLabels[sensorId];
      showToast("Reset receiver name to default");
    }
    saveJsonStorage(CUSTOM_LABELS_KEY, state.customLabels);
    state.sensorCardSignature = "";
    state.rfMapSignature = "";
    redrawLive();
  }

  function exportCanvasPng(canvas, filename) {
    if (!canvas) return;
    try {
      const link = document.createElement("a");
      link.download = filename;
      link.href = canvas.toDataURL("image/png");
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      showToast(`Exported ${filename}`);
    } catch (_) {
      showToast("PNG export failed");
    }
  }

  function renderPhoneQr(url) {
    if (!el.phoneQrWrap || !window.SniffQR) return;
    el.phoneQrWrap.textContent = "";
    el.phoneQrWrap.appendChild(window.SniffQR.createSvgElement(url, 176));
  }

  function sendBrowserNotification(message) {
    if (!state.browserNotifyEnabled || !("Notification" in window)) return;
    if (window.Notification.permission !== "granted") return;
    const now = Date.now();
    if (now - state.lastBrowserNotifyAt < 10000) return;
    state.lastBrowserNotifyAt = now;
    try {
      new window.Notification("Sniff Sniff — RF Motion Detected", { body: message });
    } catch (_) {}
  }

  function renderRfLinkMap(sensors) {
    if (!el.rfMapContainer) return;
    const visible = (sensors || []).filter(matchesFilter);
    const sig =
      visible.map((s) => `${s.sensor_id}:${displaySensorLabel(s)}`).join("|") + `::${state.viewFilter}`;

    if (sig !== state.rfMapSignature) {
      state.rfMapSignature = sig;
      state.rfMapRefs.clear();
      disposeTooltips(el.rfMapContainer);
      el.rfMapContainer.textContent = "";

      if (visible.length === 0) {
        const empty = document.createElement("div");
        empty.className = "text-secondary small";
        empty.textContent = "No active receivers matching the current filter.";
        el.rfMapContainer.appendChild(empty);
        drawRoomGridCanvas();
        return;
      }

      for (const s of visible) {
        const row = document.createElement("div");
        row.className = "rf-link-row";

        const routerNode = document.createElement("div");
        routerNode.className = "rf-node";
        const rLeft = document.createElement("div");
        rLeft.className = "d-flex align-items-center gap-2 text-truncate";
        const rText = document.createElement("span");
        rText.className = "small fw-semibold text-truncate";
        rText.textContent = s.ssid || state.networkCard?.ssid || "Wi-Fi Router";
        rLeft.append(createIcon("bi-router", "text-primary"), rText);
        routerNode.appendChild(rLeft);

        const linkLine = document.createElement("div");
        linkLine.className = "rf-link-line";
        const pill = document.createElement("span");
        pill.className = "rf-link-pill font-monospace";
        pill.textContent = "-- dBm";
        linkLine.appendChild(pill);

        const rxNode = document.createElement("div");
        rxNode.className = "rf-node";
        const rxLeft = document.createElement("div");
        rxLeft.className = "d-flex align-items-center gap-2 text-truncate";
        const isPhone = s.kind === "android_adb" || s.sensor_id.includes("phone");
        const rxName = document.createElement("span");
        rxName.className = "small fw-semibold text-truncate";
        rxName.textContent = displaySensorLabel(s);
        rxLeft.append(
          createIcon(isPhone ? "bi-phone" : "bi-laptop", isPhone ? "text-warning" : "text-info"),
          rxName
        );

        const renameBtn = document.createElement("button");
        renameBtn.type = "button";
        renameBtn.className = "btn btn-sm btn-link text-secondary p-0";
        renameBtn.setAttribute("data-bs-toggle", "tooltip");
        renameBtn.setAttribute("data-bs-title", "Rename room label");
        renameBtn.appendChild(createIcon("bi-pencil"));
        renameBtn.addEventListener("click", () => promptRenameSensor(s.sensor_id, s.label));

        rxNode.append(rxLeft, renameBtn);
        row.append(routerNode, linkLine, rxNode);
        el.rfMapContainer.appendChild(row);
        state.rfMapRefs.set(s.sensor_id, { rText, linkLine, pill, rxName });
      }
      initTooltips(el.rfMapContainer);
    }

    for (const s of visible) {
      const ref = state.rfMapRefs.get(s.sensor_id);
      if (!ref) continue;
      if (s.ssid) ref.rText.textContent = s.ssid;
      ref.rxName.textContent = displaySensorLabel(s);
      ref.pill.textContent = `${formatVal(s.rssi, " dBm")} · Δ${formatVal(s.delta, " dB")}`;
      ref.linkLine.className =
        s.state === "MOTION"
          ? "rf-link-line rf-motion"
          : s.state === "STILL"
          ? "rf-link-line rf-still"
          : s.state === "CALIBRATING"
          ? "rf-link-line rf-calibrating"
          : "rf-link-line";
    }
    drawRoomGridCanvas();
  }

  function getRoomNodes() {
    const visible = (state.latestSensors || []).filter(matchesFilter);
    const routerSsid =
      (visible.find((s) => s.ssid)?.ssid) || state.networkCard?.ssid || "Wi-Fi Router";
    const routerLabel = state.customLabels.router || routerSsid;

    const defaults = {
      router: { x: 0.5, y: 0.19 },
      laptop: { x: 0.25, y: 0.74 },
      phone: { x: 0.75, y: 0.74 },
      esp32_csi: { x: 0.5, y: 0.8 },
    };

    const nodes = [
      {
        id: "router",
        kind: "router",
        label: routerLabel,
        defaultLabel: routerSsid,
        sub: state.networkCard?.band
          ? `${state.networkCard.band}${state.networkCard.channel ? ` · Ch ${state.networkCard.channel}` : ""}`
          : "AP",
        x: state.roomLayout.router?.x ?? defaults.router.x,
        y: state.roomLayout.router?.y ?? defaults.router.y,
        state: "ROUTER",
        intensity: 0,
      },
    ];

    visible.forEach((s, idx) => {
      const fallback = defaults[s.sensor_id] || {
        x: Math.min(0.85, 0.22 + idx * 0.26),
        y: 0.74,
      };
      const pos = state.roomLayout[s.sensor_id] || fallback;
      nodes.push({
        id: s.sensor_id,
        kind: s.kind,
        label: displaySensorLabel(s),
        defaultLabel: s.label,
        sub: `${formatVal(s.rssi, " dBm")} · Δ${formatVal(s.delta, " dB")}`,
        x: pos.x,
        y: pos.y,
        state: s.state,
        intensity: s.intensity || 0,
      });
    });

    (state.watchlist || []).slice(0, 4).forEach((w, idx) => {
      const wid = `watch_${w.bssid}`;
      const pos = state.roomLayout[wid] || {
        x: idx % 2 === 0 ? 0.1 : 0.9,
        y: 0.34 + Math.floor(idx / 2) * 0.26,
      };
      const fallbackName = w.ssid || w.bssid;
      nodes.push({
        id: wid,
        kind: "watch",
        label: state.customLabels[wid] || fallbackName,
        defaultLabel: fallbackName,
        sub: `${formatVal(w.rssi, " dBm")} · ${w.state}`,
        x: pos.x,
        y: pos.y,
        state: w.state,
        intensity: w.state === "MOTION" ? 85 : 10,
      });
    });

    return nodes;
  }

  function drawRoomGridCanvas() {
    const canvas = el.roomGridCanvas;
    if (!canvas || state.roomMapMode !== "grid") return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);

    const W = rect.width;
    const H = rect.height;
    const light = isLightTheme();

    // Background + subtle architectural floorplan grid
    ctx.fillStyle = light ? "#f8fafc" : "#070c18";
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = light ? "rgba(15, 23, 42, 0.06)" : "rgba(148, 163, 184, 0.08)";
    ctx.lineWidth = 1;
    const step = 28;
    for (let x = step; x < W; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, H);
      ctx.stroke();
    }
    for (let y = step; y < H; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(W, y);
      ctx.stroke();
    }

    const nodes = getRoomNodes();
    const router = nodes[0];
    // Physically, unconnected Watched Neighbor APs are sensed by the Laptop receiver (not the Router)
    const laptopAnchor = nodes.find((n) => n.kind === "laptop" || n.id === "laptop") || router;

    // Draw Fresnel-zone ellipses between each link's true RF anchor and receiver
    for (const node of nodes.slice(1)) {
      const anchor = node.kind === "watch" ? laptopAnchor : router;
      const rx = anchor.x * W;
      const ry = anchor.y * H;
      const nx = node.x * W;
      const ny = node.y * H;
      const mx = (rx + nx) / 2;
      const my = (ry + ny) / 2;
      const dist = Math.hypot(nx - rx, ny - ry);
      const angle = Math.atan2(ny - ry, nx - rx);
      const isMotion = node.state === "MOTION";
      const isStill = node.state === "STILL";
      const isCal = node.state === "CALIBRATING";

      const fillCol = isMotion
        ? `rgba(239, 68, 68, ${0.18 + Math.min(0.28, (node.intensity / 100) * 0.25)})`
        : isStill
        ? "rgba(16, 185, 129, 0.12)"
        : isCal
        ? "rgba(234, 179, 8, 0.12)"
        : "rgba(100, 116, 139, 0.10)";
      const strokeCol = isMotion
        ? "#ef4444"
        : isStill
        ? "#10b981"
        : isCal
        ? "#eab308"
        : "#64748b";

      // Translucent Fresnel ellipse
      ctx.save();
      ctx.translate(mx, my);
      ctx.rotate(angle);
      ctx.beginPath();
      ctx.ellipse(0, 0, Math.max(12, dist * 0.48), Math.max(12, Math.min(34, dist * 0.18)), 0, 0, Math.PI * 2);
      ctx.fillStyle = fillCol;
      ctx.fill();
      ctx.strokeStyle = strokeCol;
      ctx.lineWidth = isMotion ? 2.2 : 1.2;
      ctx.setLineDash(node.kind === "watch" ? [4, 4] : []);
      ctx.stroke();
      ctx.restore();

      // Center line
      ctx.save();
      ctx.strokeStyle = strokeCol;
      ctx.globalAlpha = 0.65;
      ctx.lineWidth = isMotion ? 2.4 : 1.4;
      ctx.beginPath();
      ctx.moveTo(rx, ry);
      ctx.lineTo(nx, ny);
      ctx.stroke();
      ctx.restore();
    }

    // Draw draggable device nodes
    for (const node of nodes) {
      const nx = node.x * W;
      const ny = node.y * H;
      const isRouter = node.id === "router";
      const color = isRouter
        ? "#0ea5e9"
        : node.kind === "watch"
        ? "#a78bfa"
        : sensorColor(node.id);

      ctx.save();
      ctx.beginPath();
      ctx.arc(nx, ny, isRouter ? 16 : 14, 0, Math.PI * 2);
      ctx.fillStyle = light ? "#ffffff" : "#111827";
      ctx.fill();
      ctx.lineWidth = node.state === "MOTION" ? 3 : 2.2;
      ctx.strokeStyle = node.state === "MOTION" ? "#ef4444" : color;
      ctx.stroke();

      // Inner glyph dot
      ctx.beginPath();
      ctx.arc(nx, ny, 5, 0, Math.PI * 2);
      ctx.fillStyle = node.state === "MOTION" ? "#ef4444" : color;
      ctx.fill();

      // Labels
      ctx.font = "600 11px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif";
      ctx.textAlign = "center";
      ctx.fillStyle = light ? "#0f172a" : "#f1f5f9";
      ctx.fillText(node.label.slice(0, 22), nx, ny + 29);

      ctx.font = "10px ui-monospace, SFMono-Regular, Menlo, monospace";
      ctx.fillStyle = light ? "#475569" : "#94a3b8";
      ctx.fillText(node.sub, nx, ny + 42);
      ctx.restore();
    }
  }

  async function loadSystemLogs() {
    if (!el.logsConsole) return;
    try {
      const res = await fetch(`/api/logs?level=${encodeURIComponent(state.logLevelFilter)}&limit=150`);
      const data = await res.json();
      const logs = data.logs || [];
      el.logsConsole.textContent = "";
      if (logs.length === 0) {
        const empty = document.createElement("div");
        empty.className = "text-secondary p-2";
        empty.textContent = `No ${state.logLevelFilter} log entries recorded yet.`;
        el.logsConsole.appendChild(empty);
        return;
      }

      const levelColor = {
        DEBUG: "text-secondary",
        INFO: "text-info",
        MOTION: "text-danger fw-bold",
        WARNING: "text-warning",
        ERROR: "text-danger fw-bold",
      };

      for (const entry of logs.slice().reverse()) {
        const row = document.createElement("div");
        row.className = "log-line";
        const ts = document.createElement("span");
        ts.className = "text-secondary me-2";
        ts.textContent = entry.ts;
        const lvl = document.createElement("span");
        lvl.className = `${levelColor[entry.level] || "text-info"} me-2`;
        lvl.textContent = `[${entry.level}]`;
        const comp = document.createElement("span");
        comp.className = "text-secondary me-2";
        comp.textContent = `${entry.component}:`;
        const msg = document.createElement("span");
        msg.textContent = entry.message;
        row.append(ts, lvl, comp, msg);
        el.logsConsole.appendChild(row);
      }
    } catch (_) {
      // Ignore transient log fetch errors
    }
  }

  function playAlertBeep() {
    if (!state.soundEnabled) return;
    try {
      const AudioCtor = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtor) return;
      if (!state.audioCtx) state.audioCtx = new AudioCtor();
      if (state.audioCtx.state === "suspended") state.audioCtx.resume();
      const osc = state.audioCtx.createOscillator();
      const gain = state.audioCtx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(780, state.audioCtx.currentTime);
      gain.gain.setValueAtTime(0.08, state.audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, state.audioCtx.currentTime + 0.16);
      osc.connect(gain);
      gain.connect(state.audioCtx.destination);
      osc.start();
      osc.stop(state.audioCtx.currentTime + 0.16);
    } catch (_) {
      // Ignore browser autoplay restrictions
    }
  }

  function createStickerBadge(sticker) {
    const badge = document.createElement("span");
    const variant = sticker.variant || "secondary";
    badge.className = `badge rounded-pill text-bg-${variant} sticker-badge`;
    badge.setAttribute("data-bs-toggle", "tooltip");
    badge.setAttribute("data-bs-title", sticker.tooltip || sticker.text);
    badge.append(createIcon(sticker.icon || "bi-tag", "me-1"), document.createTextNode(sticker.text));
    return badge;
  }

  function stateBadgeClass(st) {
    if (st === "MOTION") return "badge text-bg-danger";
    if (st === "STILL") return "badge text-bg-success";
    if (st === "CALIBRATING") return "badge text-bg-warning";
    return "badge text-bg-secondary";
  }

  function renderBuildMeta(build) {
    if (!build) return;
    if (el.navVersionBadge) el.navVersionBadge.textContent = `v${build.version}`;
    if (el.footerVersion) el.footerVersion.textContent = `v${build.version}`;
    if (el.footerApiVersion) el.footerApiVersion.textContent = `API v${build.api_version}`;
    if (el.footerCommitHash) el.footerCommitHash.textContent = build.commit_hash;
    if (el.footerCommitDate) el.footerCommitDate.textContent = build.commit_date;
  }

  function renderKpis(kpis) {
    if (!kpis) return;
    el.kpiUptime.textContent = formatUptime(kpis.uptime_s);
    el.kpiEvents.textContent = String(kpis.total_motion_events ?? 0);
    el.kpiActivePct.textContent = `${Number(kpis.active_time_pct ?? 0).toFixed(1)}%`;
    el.kpiPeakDelta.textContent = `${Number(kpis.peak_delta_db ?? 0).toFixed(1)} dB`;
    el.kpiAvgFloor.textContent =
      kpis.avg_signal_dbm === null || kpis.avg_signal_dbm === undefined
        ? "-- dBm"
        : `${Number(kpis.avg_signal_dbm).toFixed(1)} dBm`;
  }

  function renderSensitivityMargin(filteredSensors) {
    if (!el.marginBar || !el.marginRatioText || !el.marginStatusBadge) return;
    const trigger = Math.max(0.5, Number(state.deltaEnter || 2.5));
    const validDeltas = (filteredSensors || [])
      .map((s) => (typeof s.delta === "number" ? Math.abs(s.delta) : null))
      .filter((v) => v !== null);
    if (validDeltas.length === 0) {
      el.marginBar.style.width = "0%";
      el.marginBar.className = "progress-bar bg-secondary";
      el.marginStatusBadge.className = "badge text-bg-secondary";
      el.marginStatusBadge.textContent = "Waiting";
      el.marginRatioText.textContent = `Live Δ -- / ${trigger.toFixed(1)} dB trigger`;
      return;
    }

    const maxDelta = Math.max(...validDeltas);
    const ratioPct = Math.min(100, Math.round((maxDelta / trigger) * 100));
    el.marginBar.style.width = `${ratioPct}%`;
    el.marginRatioText.textContent = `Live Δ ${maxDelta.toFixed(1)} dB / ${trigger.toFixed(1)} dB trigger`;

    if (maxDelta >= trigger) {
      el.marginBar.className = "progress-bar bg-danger";
      el.marginStatusBadge.className = "badge text-bg-danger";
      el.marginStatusBadge.textContent = "Triggered";
    } else if (ratioPct >= 70) {
      el.marginBar.className = "progress-bar bg-warning";
      el.marginStatusBadge.className = "badge text-bg-warning";
      el.marginStatusBadge.textContent = "Near Trigger";
    } else {
      el.marginBar.className = "progress-bar bg-success";
      el.marginStatusBadge.className = "badge text-bg-success";
      el.marginStatusBadge.textContent = `${Math.max(0, 100 - ratioPct)}% Quiet Margin`;
    }
  }

  function renderBanner(tick) {
    if (!tick) return;
    const filtered = (tick.sensors || []).filter(matchesFilter);
    const motionPaths = filtered.filter((s) => s.state === "MOTION").map((s) => displaySensorLabel(s));
    const calibrating = filtered.some((s) => s.state === "CALIBRATING");
    const stillAny = filtered.some((s) => s.state === "STILL");
    const intensity = filtered.reduce((acc, s) => Math.max(acc, s.intensity || 0), 0);

    let roomState = "OFFLINE";
    if (motionPaths.length >= 2) roomState = "MULTI_PATH_MOTION";
    else if (motionPaths.length === 1) roomState = "MOTION";
    else if (calibrating) roomState = "CALIBRATING";
    else if (stillAny) roomState = "STILL";

    const quietFor = typeof tick.quiet_for_s === "number" ? tick.quiet_for_s : null;
    const holdS = typeof tick.occupancy_hold_s === "number" ? tick.occupancy_hold_s : state.occupancyHoldS;
    const isOccupiedQuiet =
      roomState === "STILL" &&
      (tick.presence_state === "OCCUPIED_QUIET" ||
        (quietFor !== null && tick.presence_state !== "CLEAR_EMPTY" && quietFor < holdS));

    const plainMap = {
      MULTI_PATH_MOTION: "Active Movement (All Zones)",
      MOTION: motionPaths.length === 1 ? `Motion · ${motionPaths[0]}` : "Motion Detected",
      CALIBRATING: "Learning Room…",
      STILL: isOccupiedQuiet ? "Occupied / Quiet" : "Clear / Likely Empty",
      OFFLINE: "No Signal",
    };

    el.roomStateText.textContent =
      state.labelMode === "plain" ? plainMap[roomState] || roomState : roomState.replaceAll("_", " ");
    el.activeFilterNote.textContent =
      state.viewFilter === "all"
        ? "All Receivers"
        : state.viewFilter === "laptop"
        ? "Laptop Only View"
        : "Phone Only View";

    if (el.presenceTimerBadge) {
      if (roomState === "STILL" && quietFor !== null) {
        el.presenceTimerBadge.classList.remove("d-none");
        el.presenceTimerBadge.textContent = isOccupiedQuiet
          ? `Settled ${formatUptime(quietFor)} ago`
          : `Quiet ${formatUptime(quietFor)}`;
      } else {
        el.presenceTimerBadge.classList.add("d-none");
      }
    }

    el.intensityValue.textContent = `${intensity}%`;
    el.intensityBar.style.width = `${Math.min(100, Math.max(0, intensity))}%`;

    el.roomBanner.className = "card sniff-banner mb-3";
    if (roomState === "MOTION" || roomState === "MULTI_PATH_MOTION") {
      el.roomBanner.classList.add("state-motion");
      el.roomDetail.textContent = `Disturbance detected on: ${motionPaths.join(" + ")}`;
    } else if (roomState === "STILL" && isOccupiedQuiet) {
      el.roomBanner.classList.add("state-occupied");
      el.roomDetail.textContent = `Recent movement settled (${formatUptime(quietFor || 0)} ago) — holding Occupied until quiet for ${formatUptime(holdS)}.`;
    } else if (roomState === "STILL") {
      el.roomBanner.classList.add("state-still");
      el.roomDetail.textContent =
        "Active RF path(s) are steady. Walk between your router and receiver to test motion.";
    } else if (roomState === "CALIBRATING") {
      el.roomBanner.classList.add("state-calibrating");
      el.roomDetail.textContent = "Calibrating resting RSSI baseline… keep still for a few seconds.";
    } else {
      el.roomBanner.classList.add("state-offline");
      el.roomDetail.textContent =
        filtered.length === 0
          ? `No ${state.viewFilter} sensor is active in this session.`
          : "Waiting for fresh RF signal samples…";
    }
    renderSensitivityMargin(filtered);
  }

  function renderHeatmap() {
    el.heatmapStrip.textContent = "";
    const slice = state.history.slice(-90);
    const sids = visibleSensorIds();
    for (const pt of slice) {
      const cell = document.createElement("span");
      let cls = "heat-offline";
      const states = sids.map((id) => pt.byId[id]?.state).filter(Boolean);
      if (states.includes("MOTION")) cls = "heat-motion";
      else if (states.includes("CALIBRATING")) cls = "heat-calibrating";
      else if (states.includes("STILL")) cls = "heat-still";
      cell.className = `heat-cell ${cls}`;
      el.heatmapStrip.appendChild(cell);
    }
  }

  function openSensorDetailModal(sensorId) {
    const sensor = state.latestById[sensorId];
    if (!sensor) return;
    el.sensorDetailModalLabel.textContent = `${sensor.label} — Deep Telemetry`;
    disposeTooltips(el.sensorDetailBody);
    el.sensorDetailBody.textContent = "";

    const stickers = state.sensorStickers[sensor.sensor_id] || [];
    if (stickers.length > 0) {
      const wrap = document.createElement("div");
      wrap.className = "mb-3";
      for (const st of stickers) {
        const row = document.createElement("div");
        row.className = "d-flex align-items-start gap-2 mb-2 small";
        row.appendChild(createStickerBadge(st));
        const desc = document.createElement("span");
        desc.className = "text-secondary";
        desc.textContent = st.tooltip || "";
        row.appendChild(desc);
        wrap.appendChild(row);
      }
      el.sensorDetailBody.appendChild(wrap);
    }

    const table = document.createElement("table");
    table.className = "table table-sm table-striped small mb-0";
    const tbody = document.createElement("tbody");
    const rows = [
      ["Sensor ID", sensor.sensor_id],
      ["Kind", sensor.kind],
      ["State", sensor.state],
      ["Live RSSI", formatVal(sensor.rssi, " dBm")],
      ["Adaptive Baseline", formatVal(sensor.baseline, " dBm")],
      ["Delta (Δ)", formatVal(sensor.delta, " dB")],
      ["Peak Delta (Session)", formatVal(sensor.max_delta, " dB")],
      ["Jitter (σ)", formatVal(sensor.std, " dB")],
      ["Average Signal Floor", formatVal(sensor.avg_rssi, " dBm")],
      ["SSID / BSSID", `${sensor.ssid || "--"} (${sensor.bssid || "--"})`],
      ["Frequency", sensor.freq_mhz ? `${sensor.freq_mhz} MHz` : "--"],
      ["Link Bitrate (TX / RX)", `${sensor.tx_mbps ?? "--"} / ${sensor.rx_mbps ?? "--"} Mbps`],
      ["Samples Seen", String(sensor.samples_seen)],
      ["Motion Triggers", String(sensor.motion_count)],
      ["Auto-Recalibrations", String(sensor.recalibrated_count)],
    ];
    for (const [k, v] of rows) {
      const tr = document.createElement("tr");
      const td1 = document.createElement("td");
      td1.className = "text-secondary";
      td1.textContent = k;
      const td2 = document.createElement("td");
      td2.className = "font-monospace text-end";
      td2.textContent = v;
      tr.append(td1, td2);
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    el.sensorDetailBody.appendChild(table);
    initTooltips(el.sensorDetailBody);

    if (window.bootstrap) {
      window.bootstrap.Modal.getOrCreateInstance(document.getElementById("sensorDetailModal")).show();
    }
  }

  function buildSensorCardElement(sensor, colClass) {
    const col = document.createElement("div");
    col.className = colClass;

    const card = document.createElement("div");
    card.className = "card sensor-card h-100";

    const body = document.createElement("div");
    body.className = "card-body";

    const head = document.createElement("div");
    head.className = "d-flex justify-content-between align-items-center gap-2 mb-2";

    const titleWrap = document.createElement("div");
    titleWrap.className = "d-flex align-items-center gap-2 fw-bold";
    const isPhone = sensor.kind === "android_adb" || sensor.sensor_id.includes("phone");
    const icon = createIcon(isPhone ? "bi-phone" : "bi-laptop", isPhone ? "fs-5 text-warning" : "fs-5 text-info");
    const titleText = document.createElement("span");
    titleText.textContent = sensor.label;
    titleWrap.append(icon, titleText);

    const rightWrap = document.createElement("div");
    rightWrap.className = "d-flex align-items-center gap-2";
    const badge = document.createElement("span");
    badge.className = stateBadgeClass(sensor.state);
    badge.textContent = sensor.state;

    const detailBtn = document.createElement("button");
    detailBtn.type = "button";
    detailBtn.className = "btn btn-sm btn-outline-secondary py-0 px-2";
    detailBtn.setAttribute("data-bs-toggle", "tooltip");
    detailBtn.setAttribute("data-bs-title", "Open deep telemetry modal");
    detailBtn.appendChild(createIcon("bi-arrows-fullscreen"));
    detailBtn.addEventListener("click", () => openSensorDetailModal(sensor.sensor_id));

    rightWrap.append(badge, detailBtn);
    head.append(titleWrap, rightWrap);
    body.appendChild(head);

    const stickers = state.sensorStickers[sensor.sensor_id] || [];
    if (stickers.length > 0) {
      const stickerRow = document.createElement("div");
      stickerRow.className = "d-flex flex-wrap gap-1 mb-3";
      for (const st of stickers) {
        stickerRow.appendChild(createStickerBadge(st));
      }
      body.appendChild(stickerRow);
    }

    const mRow = document.createElement("div");
    mRow.className = "row g-2 mb-2";
    const metricEls = {};
    for (const [key, label] of [
      ["rssi", "RSSI"],
      ["baseline", "Baseline"],
      ["delta", "Delta Δ"],
      ["std", "Jitter σ"],
    ]) {
      const mc = document.createElement("div");
      mc.className = "col-6 col-sm-3";
      const box = document.createElement("div");
      box.className = "metric-box";
      const lb = document.createElement("span");
      lb.className = "label";
      lb.textContent = label;
      const vl = document.createElement("span");
      vl.className = "val font-monospace";
      vl.textContent = "--";
      box.append(lb, vl);
      mc.appendChild(box);
      mRow.appendChild(mc);
      metricEls[key] = vl;
    }
    body.appendChild(mRow);

    const foot = document.createElement("div");
    foot.className = "small text-secondary";
    body.appendChild(foot);

    const errBox = document.createElement("div");
    errBox.className = "alert alert-danger py-1 px-2 small mt-2 mb-0 d-none";
    body.appendChild(errBox);

    card.appendChild(body);
    col.appendChild(card);

    return { col, card, titleText, badge, metricEls, foot, errBox };
  }

  function patchSensorCard(ref, s) {
    ref.card.classList.toggle("is-motion", s.state === "MOTION");
    ref.titleText.textContent = displaySensorLabel(s);
    ref.badge.className = stateBadgeClass(s.state);
    ref.badge.textContent = s.state;
    ref.metricEls.rssi.textContent = formatVal(s.rssi, " dB");
    ref.metricEls.baseline.textContent = formatVal(s.baseline, " dB");
    ref.metricEls.delta.textContent = formatVal(s.delta, " dB");
    ref.metricEls.std.textContent = formatVal(s.std, " dB");

    const parts = [];
    if (s.ssid) parts.push(`SSID: ${s.ssid}`);
    if (s.tx_mbps || s.rx_mbps) parts.push(`Link: ${s.tx_mbps ?? "--"}/${s.rx_mbps ?? "--"} Mbps`);
    parts.push(`Samples: ${s.samples_seen}`);
    parts.push(`Triggers: ${s.motion_count}`);
    if (s.recalibrated_count > 0) parts.push(`Auto-settle: ${s.recalibrated_count}`);
    ref.foot.textContent = parts.join(" · ");

    if (s.error) {
      ref.errBox.textContent = s.error;
      ref.errBox.classList.remove("d-none");
    } else {
      ref.errBox.classList.add("d-none");
    }
  }

  /**
   * Render or patch sensor cards in place.
   * Only rebuilds the DOM when the visible sensor set or stickers change, preventing
   * Bootstrap tooltips from being destroyed and orphaned during live 0.3s SSE updates.
   */
  function renderSensors(sensors) {
    state.latestSensors = sensors || [];
    state.latestById = {};
    for (const s of state.latestSensors) state.latestById[s.sensor_id] = s;

    const visible = state.latestSensors.filter(matchesFilter);
    const sig =
      visible
        .map((s) => `${s.sensor_id}:${(state.sensorStickers[s.sensor_id] || []).length}`)
        .join("|") + `::${state.viewFilter}`;

    if (sig !== state.sensorCardSignature) {
      state.sensorCardSignature = sig;
      state.sensorCardRefs.clear();

      el.chartLegend.textContent = "";
      for (const s of visible) {
        const item = document.createElement("span");
        item.className = "small d-inline-flex align-items-center";
        const sw = document.createElement("span");
        sw.className = "legend-swatch";
        sw.style.backgroundColor = sensorColor(s.sensor_id);
        item.append(sw, document.createTextNode(displaySensorLabel(s)));
        el.chartLegend.appendChild(item);
      }

      disposeTooltips(el.sensorGrid);
      el.sensorGrid.textContent = "";

      if (visible.length === 0) {
        const col = document.createElement("div");
        col.className = "col-12";
        const alert = document.createElement("div");
        alert.className = "alert alert-secondary small mb-0";
        alert.textContent = `No active ${state.viewFilter} sensor in this session. Switch view filter to "All" or connect a device.`;
        col.appendChild(alert);
        el.sensorGrid.appendChild(col);
        return;
      }

      const colClass = visible.length === 1 ? "col-12" : "col-12 col-lg-6";
      for (const s of visible) {
        const ref = buildSensorCardElement(s, colClass);
        state.sensorCardRefs.set(s.sensor_id, ref);
        el.sensorGrid.appendChild(ref.col);
      }
      initTooltips(el.sensorGrid);
    }

    // Fast in-place patch of live metrics without touching tooltips
    for (const s of visible) {
      const ref = state.sensorCardRefs.get(s.sensor_id);
      if (ref) patchSensorCard(ref, s);
    }
  }

  function renderEvents() {
    el.eventCount.textContent = `${state.events.length} events`;
    el.eventList.textContent = "";
    if (state.events.length === 0) {
      const li = document.createElement("li");
      li.className = "list-group-item bg-transparent text-secondary small";
      li.textContent = "No events yet. Walk across the Wi-Fi path to trigger motion.";
      el.eventList.appendChild(li);
      return;
    }

    const iconMap = {
      MOTION_START: ["bi-exclamation-triangle-fill", "text-danger"],
      MOTION_END: ["bi-check-circle-fill", "text-success"],
      RECALIBRATED: ["bi-arrow-repeat", "text-info"],
      BSSID_ROAM: ["bi-router-fill", "text-warning"],
      MARKER: ["bi-bookmark-star-fill", "text-primary"],
    };

    for (const ev of state.events.slice(-50).reverse()) {
      const li = document.createElement("li");
      li.className =
        "list-group-item bg-transparent border-secondary-subtle py-2 px-2 small d-flex align-items-start gap-2";
      const [ic, color] = iconMap[ev.kind] || ["bi-dot", "text-secondary"];
      const body = document.createElement("div");
      const tm = document.createElement("span");
      tm.className = "text-secondary font-monospace me-2";
      tm.textContent = (ev.timestamp || "").split("T")[1] || `${ev.elapsed_s}s`;
      const txt = document.createElement("span");
      txt.textContent = ev.message;
      body.append(tm, txt);
      li.append(createIcon(ic, `${color} mt-1`), body);
      el.eventList.appendChild(li);
    }
  }

  function drawChart(canvas, points, seriesIds, markers = []) {
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);

    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);

    const W = rect.width;
    const H = rect.height;
    const pad = { left: 48, right: 16, top: 18, bottom: 26 };
    const plotW = Math.max(10, W - pad.left - pad.right);
    const plotH = Math.max(10, H - pad.top - pad.bottom);

    const light = isLightTheme();
    ctx.fillStyle = light ? "#f8fafc" : "#070c18";
    ctx.fillRect(0, 0, W, H);

    let yMin = Infinity;
    let yMax = -Infinity;
    for (const pt of points) {
      for (const sid of seriesIds) {
        const s = pt.byId[sid];
        if (!s) continue;
        if (typeof s.rssi === "number") {
          yMin = Math.min(yMin, s.rssi);
          yMax = Math.max(yMax, s.rssi);
        }
        if (typeof s.baseline === "number") {
          yMin = Math.min(yMin, s.baseline);
          yMax = Math.max(yMax, s.baseline);
        }
      }
    }

    if (!Number.isFinite(yMin) || !Number.isFinite(yMax)) {
      yMin = -75;
      yMax = -35;
    } else {
      const span = Math.max(14, yMax - yMin + 6);
      const mid = (yMax + yMin) / 2;
      yMin = Math.floor((mid - span / 2) / 5) * 5;
      yMax = Math.ceil((mid + span / 2) / 5) * 5;
    }

    const toX = (i) =>
      points.length <= 1 ? pad.left + plotW : pad.left + (i / (points.length - 1)) * plotW;
    const toY = (v) => pad.top + ((yMax - v) / Math.max(1, yMax - yMin)) * plotH;

    ctx.strokeStyle = light ? "rgba(15, 23, 42, 0.10)" : "rgba(148, 163, 184, 0.14)";
    ctx.fillStyle = light ? "#475569" : "#94a3b8";
    ctx.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.lineWidth = 1;
    for (let k = 0; k <= 4; k++) {
      const val = yMax - (k / 4) * (yMax - yMin);
      const y = pad.top + (k / 4) * plotH;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(pad.left + plotW, y);
      ctx.stroke();
      ctx.fillText(`${Math.round(val)}`, 8, y + 4);
    }

    if (points.length === 0 || seriesIds.length === 0) {
      ctx.fillStyle = "#64748b";
      ctx.fillText("Waiting for selected sensor samples…", pad.left + 12, pad.top + 24);
      return;
    }

    const colW = points.length > 1 ? plotW / (points.length - 1) : 6;
    ctx.fillStyle = "rgba(239, 68, 68, 0.16)";
    for (let i = 0; i < points.length; i++) {
      if (seriesIds.some((sid) => points[i].byId[sid]?.state === "MOTION")) {
        ctx.fillRect(Math.max(pad.left, toX(i) - colW / 2), pad.top, Math.max(2, colW + 1), plotH);
      }
    }

    const firstElapsed = points[0].elapsed_s;
    const lastElapsed = points[points.length - 1].elapsed_s;
    if (
      markers.length > 0 &&
      typeof firstElapsed === "number" &&
      typeof lastElapsed === "number" &&
      lastElapsed > firstElapsed
    ) {
      for (const mk of markers) {
        if (mk.elapsed_s < firstElapsed || mk.elapsed_s > lastElapsed) continue;
        const frac = (mk.elapsed_s - firstElapsed) / (lastElapsed - firstElapsed);
        const mx = pad.left + frac * plotW;
        ctx.save();
        ctx.strokeStyle = "#a78bfa";
        ctx.setLineDash([4, 3]);
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(mx, pad.top);
        ctx.lineTo(mx, pad.top + plotH);
        ctx.stroke();
        ctx.fillStyle = "#c4b5fd";
        ctx.fillText(mk.note.slice(0, 18), Math.min(mx + 4, pad.left + plotW - 90), pad.top + 12);
        ctx.restore();
      }
    }

    for (const sid of seriesIds) {
      const color = sensorColor(sid);

      ctx.save();
      ctx.strokeStyle = color;
      ctx.globalAlpha = 0.45;
      ctx.lineWidth = 1.4;
      ctx.setLineDash([5, 5]);
      ctx.beginPath();
      let started = false;
      for (let i = 0; i < points.length; i++) {
        const b = points[i].byId[sid]?.baseline;
        if (typeof b !== "number") {
          started = false;
          continue;
        }
        const x = toX(i);
        const y = toY(b);
        if (!started) {
          ctx.moveTo(x, y);
          started = true;
        } else {
          ctx.lineTo(x, y);
        }
      }
      ctx.stroke();
      ctx.restore();

      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineWidth = 2.3;
      ctx.lineJoin = "round";
      ctx.beginPath();
      started = false;
      for (let i = 0; i < points.length; i++) {
        const r = points[i].byId[sid]?.rssi;
        if (typeof r !== "number") {
          started = false;
          continue;
        }
        const x = toX(i);
        const y = toY(r);
        if (!started) {
          ctx.moveTo(x, y);
          started = true;
        } else {
          ctx.lineTo(x, y);
        }
      }
      ctx.stroke();
      ctx.restore();
    }

    if (typeof firstElapsed === "number" && typeof lastElapsed === "number") {
      ctx.fillStyle = "#94a3b8";
      ctx.fillText(`${firstElapsed.toFixed(0)}s`, pad.left, H - 7);
      ctx.fillText(`${((firstElapsed + lastElapsed) / 2).toFixed(0)}s`, pad.left + plotW / 2 - 12, H - 7);
      ctx.fillText(`${lastElapsed.toFixed(0)}s`, pad.left + plotW - 28, H - 7);
    }
  }

  function renderChipsetVerdict(verdict) {
    if (!verdict || !el.chipsetVerdictBanner) return;
    const variant = verdict.alert_variant || "info";
    el.chipsetVerdictBanner.className = `alert alert-${variant} alert-dismissible fade show mb-3 py-2 px-3 small`;
    el.verdictBadge.className = `badge text-bg-${variant} me-2`;
    el.verdictBadge.textContent = verdict.badge_text || "Hardware Status";
    el.verdictHeadline.textContent = verdict.headline || "";
    el.verdictMessage.textContent = verdict.message || "";
    el.verdictHint.textContent = verdict.upgrade_hint ? `Tip: ${verdict.upgrade_hint}` : "";
  }

  function renderNetworkCard(card) {
    if (!card) return;
    state.networkCard = card;
    if (card.verdict) renderChipsetVerdict(card.verdict);

    disposeTooltips(el.nicStickersInline);
    disposeTooltips(el.nicModalStickers);
    el.nicStickersInline.textContent = "";
    el.nicModalStickers.textContent = "";
    for (const st of card.stickers || []) {
      el.nicStickersInline.appendChild(createStickerBadge(st));
      el.nicModalStickers.appendChild(createStickerBadge(st));
    }

    const summaryRows = [
      ["Interface / MAC", `${card.interface || "--"} · ${card.mac_address || "--"}`],
      ["IPv4 / Gateway", `${card.ipv4 || "--"} → ${card.gateway_ip || "--"}`],
      ["SSID / Band", `${card.ssid || "--"} (${card.band || "--"}${card.channel ? ` · Ch ${card.channel}` : ""})`],
      ["TX / RX Bitrate", `${card.tx_bitrate_mbps ?? "--"} / ${card.rx_bitrate_mbps ?? "--"} Mbps`],
      ["TX Retries / Failed", `${card.tx_retries ?? "--"} / ${card.tx_failed ?? "--"}`],
    ];
    el.nicSummaryBody.textContent = "";
    for (const [k, v] of summaryRows) {
      const tr = document.createElement("tr");
      const td1 = document.createElement("td");
      td1.className = "text-secondary";
      td1.textContent = k;
      const td2 = document.createElement("td");
      td2.className = "font-monospace text-end";
      td2.textContent = v;
      tr.append(td1, td2);
      el.nicSummaryBody.appendChild(tr);
    }

    const fullRows = [
      ["Chipset", card.chipset || "--"],
      ["PCI ID", card.pci_id || "--"],
      ["Kernel Driver", card.driver || "--"],
      ["Interface", card.interface || "--"],
      ["MAC Address", card.mac_address || "--"],
      ["IPv4 / Subnet", `${card.ipv4 || "--"} (${card.subnet_cidr || "--"})`],
      ["Default Gateway", card.gateway_ip || "--"],
      ["Connected SSID", card.ssid || "--"],
      ["Connected BSSID", card.bssid || "--"],
      ["Frequency / Channel", `${card.freq_mhz ? `${card.freq_mhz} MHz` : "--"} · Ch ${card.channel ?? "--"} ${card.channel_width || ""}`],
      ["TX Power", card.tx_power_dbm !== null && card.tx_power_dbm !== undefined ? `${card.tx_power_dbm} dBm` : "--"],
      ["TX / RX Bitrate", `${card.tx_bitrate_mbps ?? "--"} / ${card.rx_bitrate_mbps ?? "--"} Mbps`],
      ["TX Retries / Failed", `${card.tx_retries ?? "--"} / ${card.tx_failed ?? "--"}`],
      ["Supported Modes", (card.supported_modes || []).join(", ") || "--"],
      ["Monitor Mode", card.monitor_mode_supported ? "Supported (passive capture)" : "Not reported"],
      ["Raw CSI Extraction", card.csi_capable ? "Potentially supported" : "Not exposed by stock driver (RSSI tier)"],
    ];
    el.nicModalTableBody.textContent = "";
    for (const [k, v] of fullRows) {
      const tr = document.createElement("tr");
      const td1 = document.createElement("td");
      td1.className = "text-secondary";
      td1.textContent = k;
      const td2 = document.createElement("td");
      td2.className = "font-monospace text-end";
      td2.textContent = v;
      tr.append(td1, td2);
      el.nicModalTableBody.appendChild(tr);
    }

    if (card.subnet_cidr) {
      const port = window.location.port || "8765";
      el.ufwHintCode.textContent = `sudo ufw allow from ${card.subnet_cidr} to any port ${port} proto tcp`;
    }

    initTooltips(el.nicStickersInline);
    initTooltips(el.nicModalStickers);
  }

  function renderLanDevices(devices) {
    const list = devices || [];
    el.lanDeviceCount.textContent = String(list.length);
    el.lanDevicesBody.textContent = "";

    if (list.length === 0) {
      el.lanDevicesBody.appendChild(
        createEmptyTableRow(5, "No LAN hosts in neighbor table yet. Click Scan Subnet.")
      );
      return;
    }

    for (const d of list) {
      const tr = document.createElement("tr");
      const roleTd = document.createElement("td");
      const roleBadge = document.createElement("span");
      const roleVariant = d.is_gateway
        ? "primary"
        : d.is_local
        ? "info"
        : d.is_adb_phone
        ? "warning"
        : "secondary";
      const roleIcon = d.is_gateway
        ? "bi-router"
        : d.is_local
        ? "bi-laptop"
        : d.is_adb_phone
        ? "bi-phone"
        : "bi-pc-display";
      roleBadge.className = `badge text-bg-${roleVariant}`;
      roleBadge.append(createIcon(roleIcon, "me-1"), document.createTextNode(d.role));
      roleTd.appendChild(roleBadge);

      const ipTd = document.createElement("td");
      ipTd.className = "font-monospace";
      ipTd.textContent = d.ip;

      const macTd = document.createElement("td");
      macTd.className = "font-monospace text-secondary";
      macTd.textContent = d.mac;

      const ifTd = document.createElement("td");
      ifTd.className = "font-monospace text-secondary";
      ifTd.textContent = d.interface;

      const stTd = document.createElement("td");
      const stBadge = document.createElement("span");
      stBadge.className =
        d.state === "REACHABLE" || d.state === "LOCAL"
          ? "badge text-bg-success"
          : "badge text-bg-secondary";
      stBadge.textContent = d.state;
      stTd.appendChild(stBadge);

      tr.append(roleTd, ipTd, macTd, ifTd, stTd);
      el.lanDevicesBody.appendChild(tr);
    }
  }

  function renderAdbDevicesModal(devs) {
    el.adbDeviceList.textContent = "";
    const list = devs || [];
    if (list.length === 0) {
      const li = document.createElement("li");
      li.className = "list-group-item bg-transparent text-secondary";
      li.textContent = "No online ADB devices detected right now.";
      el.adbDeviceList.appendChild(li);
      return;
    }
    for (const d of list) {
      const li = document.createElement("li");
      li.className = "list-group-item bg-transparent d-flex justify-content-between align-items-center";
      const left = document.createElement("span");
      left.className = "font-monospace";
      left.textContent = d.serial;
      const right = document.createElement("span");
      right.className = d.transport === "tcp" ? "badge text-bg-info" : "badge text-bg-success";
      right.textContent = `${d.transport.toUpperCase()}${d.model ? ` · ${d.model.replaceAll("_", " ")}` : ""}`;
      li.append(left, right);
      el.adbDeviceList.appendChild(li);
    }
  }

  function renderWatchlist(items) {
    state.watchlist = items || [];
    if (!el.watchlistPanel || !el.watchlistGrid) return;
    disposeTooltips(el.watchlistGrid);
    el.watchlistGrid.textContent = "";

    if (state.watchlist.length === 0) {
      el.watchlistPanel.classList.add("d-none");
      drawRoomGridCanvas();
      return;
    }

    el.watchlistPanel.classList.remove("d-none");
    for (const item of state.watchlist) {
      const col = document.createElement("div");
      col.className = "col-12 col-sm-6";

      const chip = document.createElement("div");
      chip.className = `watch-chip d-flex justify-content-between align-items-center gap-2${
        item.state === "MOTION" ? " is-motion" : ""
      }`;

      const left = document.createElement("div");
      left.className = "min-w-0";
      const title = document.createElement("div");
      title.className = "small fw-semibold text-truncate";
      title.textContent = item.ssid || item.bssid;
      const meta = document.createElement("div");
      meta.className = "font-monospace text-secondary";
      meta.style.fontSize = "0.73rem";
      meta.textContent = `${formatVal(item.rssi, " dBm")} · base ${formatVal(item.baseline)} · Δ${formatVal(item.delta, " dB")}`;
      left.append(title, meta);

      const right = document.createElement("div");
      right.className = "d-flex align-items-center gap-1 flex-shrink-0";
      const badge = document.createElement("span");
      badge.className = stateBadgeClass(item.state);
      badge.textContent = item.state;

      const rmBtn = document.createElement("button");
      rmBtn.type = "button";
      rmBtn.className = "btn btn-sm btn-link text-secondary p-0 ms-1";
      rmBtn.setAttribute("data-bs-toggle", "tooltip");
      rmBtn.setAttribute("data-bs-title", "Stop watching this AP");
      rmBtn.appendChild(createIcon("bi-x-lg"));
      rmBtn.addEventListener("click", () => toggleWatchAp(item.bssid, item.ssid, true));

      right.append(badge, rmBtn);
      chip.append(left, right);
      col.appendChild(chip);
      el.watchlistGrid.appendChild(col);
    }
    initTooltips(el.watchlistGrid);
    drawRoomGridCanvas();
  }

  async function toggleWatchAp(bssid, ssid, currentlyWatched) {
    try {
      const res = await fetch("/api/watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: currentlyWatched ? "remove" : "add",
          bssid,
          ssid,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Watchlist update failed");
        return;
      }
      renderWatchlist(data.watchlist);
      renderNearbyAps(state.nearbyAps);
      showToast(currentlyWatched ? `Stopped watching ${ssid}` : `Watching unconnected AP: ${ssid}`);
    } catch (_) {
      showToast("Watchlist request failed");
    }
  }

  async function discoverAndAttachPhone() {
    if (!el.btnDiscoverPhone) return;
    el.btnDiscoverPhone.disabled = true;
    setButtonLabel(el.btnDiscoverPhone, "bi-hourglass-split", "Scanning /24…");
    try {
      const res = await fetch("/api/adb/discover", { method: "POST" });
      const data = await res.json();
      renderAdbDevicesModal(data.adb_devices || []);
      if (data.attached && data.attached.length > 0) {
        const names = data.attached.map((a) => a.label).join(", ");
        showToast(`Attached live: ${names}`);
      } else if (data.adb_devices && data.adb_devices.length > 0) {
        showToast("ADB phone(s) already attached");
      } else {
        showToast(`No ADB phones found on ${data.probed_subnet || "LAN"}`);
      }
    } catch (_) {
      showToast("LAN ADB discovery failed");
    } finally {
      el.btnDiscoverPhone.disabled = false;
      setButtonLabel(el.btnDiscoverPhone, "bi-search", "Scan LAN & Attach Phone");
    }
  }

  function renderNearbyAps(aps) {
    const list = aps || [];
    state.nearbyAps = list;
    el.apCount.textContent = String(list.length);
    disposeTooltips(el.nearbyApsBody);
    el.nearbyApsBody.textContent = "";

    if (list.length === 0) {
      el.nearbyApsBody.appendChild(
        createEmptyTableRow(6, "No APs returned. Click Scan Nearby APs to run a fresh scan.")
      );
      return;
    }

    const watchedSet = new Set(state.watchlist.map((w) => (w.bssid || "").toLowerCase()));

    for (const ap of list) {
      const tr = document.createElement("tr");
      const ssidTd = document.createElement("td");
      ssidTd.textContent = ap.ssid;
      if (ap.co_channel) {
        const warn = document.createElement("span");
        warn.className = "badge text-bg-warning ms-2";
        warn.setAttribute("data-bs-toggle", "tooltip");
        warn.setAttribute("data-bs-title", "Shares the exact same frequency/channel as your active Wi-Fi link");
        warn.textContent = "Co-Channel";
        ssidTd.appendChild(warn);
      }

      const sigTd = document.createElement("td");
      sigTd.className = "font-monospace";
      const pct = Math.max(5, Math.min(100, Math.round(((ap.rssi_dbm + 100) / 60) * 100)));
      sigTd.textContent = `${ap.rssi_dbm} dBm`;
      const bar = document.createElement("div");
      bar.className = "progress mt-1";
      bar.style.height = "4px";
      const fill = document.createElement("div");
      fill.className =
        pct > 60 ? "progress-bar bg-success" : pct > 35 ? "progress-bar bg-warning" : "progress-bar bg-danger";
      fill.style.width = `${pct}%`;
      bar.appendChild(fill);
      sigTd.appendChild(bar);

      const freqTd = document.createElement("td");
      freqTd.className = "font-monospace";
      freqTd.textContent = `${ap.freq_mhz} MHz`;

      const srcTd = document.createElement("td");
      srcTd.className = "text-secondary";
      srcTd.textContent = ap.source;

      const bssidTd = document.createElement("td");
      bssidTd.className = "font-monospace text-secondary";
      bssidTd.textContent = ap.bssid;

      const watchTd = document.createElement("td");
      watchTd.className = "text-end";
      const isWatched = watchedSet.has((ap.bssid || "").toLowerCase());
      const wBtn = document.createElement("button");
      wBtn.type = "button";
      wBtn.className = isWatched ? "btn btn-sm btn-info py-0 px-2" : "btn btn-sm btn-outline-secondary py-0 px-2";
      wBtn.setAttribute("data-bs-toggle", "tooltip");
      wBtn.setAttribute(
        "data-bs-title",
        isWatched ? "Stop tracking this unconnected router" : "Track RSSI shifts on this unconnected router"
      );
      wBtn.append(
        createIcon(isWatched ? "bi-eye-fill" : "bi-eye", "me-1"),
        document.createTextNode(isWatched ? "Watching" : "Watch")
      );
      wBtn.addEventListener("click", () => toggleWatchAp(ap.bssid, ap.ssid, isWatched));
      watchTd.appendChild(wBtn);

      tr.append(ssidTd, sigTd, freqTd, srcTd, bssidTd, watchTd);
      el.nearbyApsBody.appendChild(tr);
    }
    initTooltips(el.nearbyApsBody);
  }

  async function refreshNetworkInventory(sweep = false) {
    try {
      const res = await fetch(`/api/network?sweep=${sweep ? "1" : "0"}`);
      const data = await res.json();
      renderNetworkCard(data.network_card);
      renderLanDevices(data.lan_devices);
      renderAdbDevicesModal(data.adb_devices);
      if (sweep) showToast(`LAN scan complete: ${data.lan_devices.length} host(s) found`);
    } catch (_) {
      showToast("Failed to refresh network inventory");
    }
  }

  async function scanNearbyAps() {
    el.btnScanAps.disabled = true;
    try {
      const res = await fetch("/api/scan");
      const data = await res.json();
      renderNearbyAps(data.aps);
      showToast(`Found ${(data.aps || []).length} nearby Wi-Fi AP(s)`);
    } catch (_) {
      showToast("Nearby AP scan failed");
    } finally {
      el.btnScanAps.disabled = false;
    }
  }

  async function loadSessions() {
    try {
      const res = await fetch("/api/sessions");
      const data = await res.json();
      const sessions = data.sessions || [];
      disposeTooltips(el.sessionsBody);
      el.sessionsBody.textContent = "";

      if (sessions.length === 0) {
        el.sessionsBody.appendChild(createEmptyTableRow(3, "No CSV logs saved yet."));
        return;
      }

      for (const s of sessions) {
        const tr = document.createElement("tr");
        const nameTd = document.createElement("td");
        const nm = document.createElement("div");
        nm.className = "font-monospace";
        nm.textContent = s.filename;
        const sub = document.createElement("small");
        sub.className = "text-secondary";
        sub.textContent = `${Math.max(1, Math.round(s.size_bytes / 1024))} KB · ${s.modified_iso.replace("T", " ")}`;
        nameTd.append(nm, sub);

        const sensTd = document.createElement("td");
        for (const sid of s.sensor_ids || []) {
          const b = document.createElement("span");
          b.className = "badge text-bg-secondary me-1";
          b.textContent = sid;
          sensTd.appendChild(b);
        }

        const actTd = document.createElement("td");
        actTd.className = "text-end text-nowrap";
        const inspectBtn = document.createElement("button");
        inspectBtn.type = "button";
        inspectBtn.className = "btn btn-sm btn-outline-info me-1";
        inspectBtn.appendChild(createIcon("bi-graph-up"));
        inspectBtn.setAttribute("data-bs-toggle", "tooltip");
        inspectBtn.setAttribute("data-bs-title", "Open recorded waveform in modal");
        inspectBtn.addEventListener("click", () => openReplayModal(s.filename));

        const dlLink = document.createElement("a");
        dlLink.className = "btn btn-sm btn-outline-secondary";
        dlLink.href = `/api/sessions/${encodeURIComponent(s.filename)}/download`;
        dlLink.download = s.filename;
        dlLink.appendChild(createIcon("bi-download"));
        dlLink.setAttribute("data-bs-toggle", "tooltip");
        dlLink.setAttribute("data-bs-title", "Download raw CSV");

        actTd.append(inspectBtn, dlLink);
        tr.append(nameTd, sensTd, actTd);
        el.sessionsBody.appendChild(tr);
      }
      initTooltips(el.sessionsBody);
    } catch (_) {
      // Ignore transient errors
    }
  }

  async function openReplayModal(filename) {
    state.replayFilename = filename;
    el.replayModalLabel.textContent = `Session Replay — ${filename}`;
    el.replayDownloadBtn.href = `/api/sessions/${encodeURIComponent(filename)}/download`;
    el.replayDownloadBtn.download = filename;

    const modalEl = document.getElementById("replayModal");
    const modal = window.bootstrap ? window.bootstrap.Modal.getOrCreateInstance(modalEl) : null;
    if (modal) modal.show();

    const res = await fetch(`/api/sessions/${encodeURIComponent(filename)}`);
    const data = await res.json();
    const pts = (data.points || []).map((p) => ({
      elapsed_s: p.elapsed_s,
      byId: p.sensors || {},
    }));
    const sids = data.sensor_ids || [];
    for (const sid of sids) {
      if (!state.sensorOrder.includes(sid)) state.sensorOrder.push(sid);
    }
    state.replayData = { pts, sids };

    el.replayLegend.textContent = "";
    for (const sid of sids) {
      const chip = document.createElement("span");
      chip.className = "small d-inline-flex align-items-center";
      const sw = document.createElement("span");
      sw.className = "legend-swatch";
      sw.style.backgroundColor = sensorColor(sid);
      chip.append(sw, document.createTextNode(sid));
      el.replayLegend.appendChild(chip);
    }
    el.replayMeta.textContent = `Plotted ${pts.length} samples (${data.total_rows} total rows) from ${data.filename}`;
    setTimeout(() => drawChart(el.replayChart, pts, sids), 180);
  }

  function normalizeTick(tick) {
    const byId = {};
    for (const s of tick.sensors || []) {
      byId[s.sensor_id] = s;
      if (!state.sensorOrder.includes(s.sensor_id)) state.sensorOrder.push(s.sensor_id);
    }
    return { elapsed_s: tick.elapsed_s, byId, raw: tick };
  }

  function redrawLive() {
    if (state.history.length > 0) {
      const latest = state.history[state.history.length - 1].raw;
      renderBanner(latest);
      renderSensors(latest.sensors);
      renderRfLinkMap(latest.sensors);
    } else {
      drawRoomGridCanvas();
    }
    drawChart(el.signalChart, state.history, visibleSensorIds(), state.markers);
    renderHeatmap();
  }

  function handleTick(tick) {
    if (tick.latest_event) {
      state.events.push(tick.latest_event);
      if (state.events.length > 120) state.events.shift();
      if (tick.latest_event.kind === "MOTION_START") {
        playAlertBeep();
        sendBrowserNotification(tick.latest_event.message);
      }
      renderEvents();
    }
    if (tick.kpis) renderKpis(tick.kpis);
    if (!state.paused) {
      state.history.push(normalizeTick(tick));
      if (state.history.length > MAX_POINTS) state.history.shift();
      redrawLive();
    }
  }

  function applyInit(status) {
    el.modeBadge.textContent = `${(status.mode || "auto").toUpperCase()} MODE`;
    state.sensorStickers = status.sensor_stickers || {};
    state.markers = status.markers || [];
    state.events = (status.events || []).slice(-120);
    if (status.build) renderBuildMeta(status.build);

    const lanUrl = status.lan_ip
      ? `http://${status.lan_ip}:${status.port}`
      : window.location.origin;
    state.lanUrl = lanUrl;
    el.lanUrlInline.textContent = lanUrl;
    el.phoneUrlInput.value = lanUrl;
    renderPhoneQr(lanUrl);

    if (status.thresholds) {
      state.deltaEnter = Number(status.thresholds.delta_enter);
      el.deltaSlider.value = String(status.thresholds.delta_enter);
      el.deltaVal.textContent = `${state.deltaEnter.toFixed(1)} dB`;
      el.stdSlider.value = String(status.thresholds.std_enter);
      el.stdVal.textContent = `${Number(status.thresholds.std_enter).toFixed(1)} dB`;
      if (typeof status.thresholds.occupancy_hold_s === "number") {
        state.occupancyHoldS = status.thresholds.occupancy_hold_s;
        if (el.occupancyHoldSelect) {
          el.occupancyHoldSelect.value = String(Math.round(state.occupancyHoldS));
        }
      }
    }

    if (status.kpis) renderKpis(status.kpis);
    if (status.network_card) renderNetworkCard(status.network_card);
    if (status.lan_devices && status.lan_devices.length > 0) renderLanDevices(status.lan_devices);
    if (status.watchlist) renderWatchlist(status.watchlist);
    if (status.nearby_aps && status.nearby_aps.length > 0) renderNearbyAps(status.nearby_aps);

    state.history = (status.history || []).slice(-MAX_POINTS).map(normalizeTick);
    renderEvents();
    if (status.latest) {
      renderBanner(status.latest);
      renderSensors(status.latest.sensors);
      renderRfLinkMap(status.latest.sensors);
    } else {
      drawRoomGridCanvas();
    }
    drawChart(el.signalChart, state.history, visibleSensorIds(), state.markers);
    renderHeatmap();
  }

  function connectStream() {
    if (state.evtSource) state.evtSource.close();
    const es = new EventSource("/api/events");
    state.evtSource = es;

    es.onopen = () => {
      el.connDot.className = "conn-dot connected";
    };
    es.onerror = () => {
      el.connDot.className = "conn-dot error";
    };
    es.addEventListener("init", (e) => {
      try {
        applyInit(JSON.parse(e.data));
      } catch (_) {}
    });
    es.addEventListener("tick", (e) => {
      try {
        handleTick(JSON.parse(e.data));
      } catch (_) {}
    });
    es.addEventListener("marker", (e) => {
      try {
        const mk = JSON.parse(e.data);
        state.markers.push(mk);
        if (mk.event) {
          state.events.push(mk.event);
          renderEvents();
        }
        drawChart(el.signalChart, state.history, visibleSensorIds(), state.markers);
      } catch (_) {}
    });
    es.addEventListener("topology", (e) => {
      try {
        const topo = JSON.parse(e.data);
        if (topo.mode) el.modeBadge.textContent = `${String(topo.mode).toUpperCase()} MODE`;
        if (topo.sensor_stickers) {
          state.sensorStickers = topo.sensor_stickers;
          state.sensorCardSignature = "";
          state.rfMapSignature = "";
        }
        if (topo.attached_label) showToast(`Hot-attached: ${topo.attached_label}`);
      } catch (_) {}
    });
    es.addEventListener("watchlist", (e) => {
      try {
        renderWatchlist(JSON.parse(e.data));
        if (state.nearbyAps.length > 0) renderNearbyAps(state.nearbyAps);
      } catch (_) {}
    });
  }

  async function postConfig() {
    const delta = parseFloat(el.deltaSlider.value);
    const std = parseFloat(el.stdSlider.value);
    const hold = el.occupancyHoldSelect ? parseFloat(el.occupancyHoldSelect.value) : state.occupancyHoldS;
    state.deltaEnter = delta;
    state.occupancyHoldS = hold;
    el.deltaVal.textContent = `${delta.toFixed(1)} dB`;
    el.stdVal.textContent = `${std.toFixed(1)} dB`;
    await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ delta_enter: delta, std_enter: std, occupancy_hold_s: hold }),
    });
    redrawLive();
    showToast(`Thresholds updated (Δ ${delta.toFixed(1)} dB, σ ${std.toFixed(1)} dB)`);
  }

  async function submitMarker(note) {
    await fetch("/api/marker", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ note }),
    });
    showToast(`Marker added: ${note}`);
  }

  async function copyText(text, label) {
    try {
      await navigator.clipboard.writeText(text);
      showToast(`Copied ${label}`);
    } catch (_) {
      showToast(text);
    }
  }

  // Bind UI controls
  el.viewFilterGroup.querySelectorAll("button[data-view]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.viewFilter = btn.getAttribute("data-view") || "all";
      el.viewFilterGroup.querySelectorAll("button").forEach((b) => {
        const isMe = b === btn;
        b.classList.toggle("btn-primary", isMe);
        b.classList.toggle("active", isMe);
        b.classList.toggle("btn-outline-secondary", !isMe);
      });
      redrawLive();
    });
  });

  el.btnRecalibrate.addEventListener("click", async () => {
    await fetch("/api/recalibrate", { method: "POST" });
    showToast("Recalibrating resting baselines…");
  });

  el.btnPause.addEventListener("click", () => {
    state.paused = !state.paused;
    setButtonLabel(
      el.btnPause,
      state.paused ? "bi-play-fill" : "bi-pause-fill",
      state.paused ? "Resume" : "Pause"
    );
  });

  el.btnSound.addEventListener("click", () => {
    state.soundEnabled = !state.soundEnabled;
    el.btnSound.className = state.soundEnabled ? "btn btn-sm btn-danger" : "btn btn-sm btn-outline-secondary";
    setButtonLabel(
      el.btnSound,
      state.soundEnabled ? "bi-volume-up-fill" : "bi-volume-mute",
      state.soundEnabled ? "Alert: ON" : "Alert: OFF"
    );
    if (state.soundEnabled) playAlertBeep();
  });

  el.btnBrowserNotify.addEventListener("click", async () => {
    if (!("Notification" in window)) {
      showToast("Browser notifications are not supported on this device");
      return;
    }
    if (!state.browserNotifyEnabled && window.Notification.permission !== "granted") {
      const perm = await window.Notification.requestPermission();
      if (perm !== "granted") {
        showToast("Notification permission denied");
        return;
      }
    }
    state.browserNotifyEnabled = !state.browserNotifyEnabled;
    el.btnBrowserNotify.className = state.browserNotifyEnabled
      ? "btn btn-sm btn-warning"
      : "btn btn-sm btn-outline-secondary";
    setButtonLabel(
      el.btnBrowserNotify,
      state.browserNotifyEnabled ? "bi-bell-fill" : "bi-bell-slash",
      state.browserNotifyEnabled ? "Notify: ON" : "Notify: OFF"
    );
    showToast(state.browserNotifyEnabled ? "Browser motion alerts ON" : "Browser motion alerts OFF");
  });

  el.btnExportPng.addEventListener("click", () => {
    const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
    exportCanvasPng(el.signalChart, `sniff_live_${stamp}.png`);
  });

  el.replayExportPngBtn.addEventListener("click", () => {
    const base = (state.replayFilename || "session").replace(/\.csv$/i, "");
    exportCanvasPng(el.replayChart, `sniff_replay_${base}.png`);
  });

  el.deltaSlider.addEventListener("input", () => {
    el.deltaVal.textContent = `${parseFloat(el.deltaSlider.value).toFixed(1)} dB`;
  });
  el.deltaSlider.addEventListener("change", postConfig);

  el.stdSlider.addEventListener("input", () => {
    el.stdVal.textContent = `${parseFloat(el.stdSlider.value).toFixed(1)} dB`;
  });
  el.stdSlider.addEventListener("change", postConfig);

  document.querySelectorAll(".quick-marker").forEach((btn) => {
    btn.addEventListener("click", () => submitMarker(btn.getAttribute("data-note") || "Marker"));
  });

  el.markerForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const note = el.markerNoteInput.value.trim();
    if (!note) return;
    await submitMarker(note);
    el.markerNoteInput.value = "";
    if (window.bootstrap) {
      window.bootstrap.Modal.getOrCreateInstance(document.getElementById("markerModal")).hide();
    }
  });

  el.btnCopyLanInline.addEventListener("click", () => copyText(state.lanUrl, "Phone LAN URL"));
  el.btnCopyPhoneUrl.addEventListener("click", () => copyText(el.phoneUrlInput.value, "Phone LAN URL"));
  el.btnCopyUfw.addEventListener("click", () => copyText(el.ufwHintCode.textContent, "UFW command"));

  el.btnRefreshNic.addEventListener("click", () => refreshNetworkInventory(false));
  el.btnRefreshLan.addEventListener("click", () => refreshNetworkInventory(false));
  el.btnSweepLan.addEventListener("click", () => refreshNetworkInventory(true));
  el.btnScanAps.addEventListener("click", scanNearbyAps);
  el.btnRefreshSessions.addEventListener("click", loadSessions);
  if (el.btnDiscoverPhone) el.btnDiscoverPhone.addEventListener("click", discoverAndAttachPhone);
  if (el.btnClearWatchlist) {
    el.btnClearWatchlist.addEventListener("click", async () => {
      const res = await fetch("/api/watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "clear" }),
      });
      const data = await res.json();
      renderWatchlist(data.watchlist || []);
      renderNearbyAps(state.nearbyAps);
      showToast("Cleared unconnected AP watchlist");
    });
  }

  document.getElementById("replayModal").addEventListener("shown.bs.modal", () => {
    if (state.replayData) {
      drawChart(el.replayChart, state.replayData.pts, state.replayData.sids);
    }
  });

  window.addEventListener("resize", () => {
    drawChart(el.signalChart, state.history, visibleSensorIds(), state.markers);
    drawRoomGridCanvas();
    if (state.replayData) drawChart(el.replayChart, state.replayData.pts, state.replayData.sids);
  });

  function setRoomMapMode(mode) {
    state.roomMapMode = mode === "list" ? "list" : "grid";
    const isGrid = state.roomMapMode === "grid";
    if (el.roomGridWrap) el.roomGridWrap.classList.toggle("d-none", !isGrid);
    if (el.rfMapContainer) el.rfMapContainer.classList.toggle("d-none", isGrid);
    if (el.btnMapGrid) {
      el.btnMapGrid.classList.toggle("btn-primary", isGrid);
      el.btnMapGrid.classList.toggle("active", isGrid);
      el.btnMapGrid.classList.toggle("btn-outline-secondary", !isGrid);
    }
    if (el.btnMapList) {
      el.btnMapList.classList.toggle("btn-primary", !isGrid);
      el.btnMapList.classList.toggle("active", !isGrid);
      el.btnMapList.classList.toggle("btn-outline-secondary", isGrid);
    }
    if (isGrid) drawRoomGridCanvas();
  }

  if (el.btnMapGrid) el.btnMapGrid.addEventListener("click", () => setRoomMapMode("grid"));
  if (el.btnMapList) el.btnMapList.addEventListener("click", () => setRoomMapMode("list"));
  if (el.btnResetRoomLayout) {
    el.btnResetRoomLayout.addEventListener("click", () => {
      state.roomLayout = {};
      saveJsonStorage(ROOM_LAYOUT_KEY, state.roomLayout);
      drawRoomGridCanvas();
      showToast("Reset 2D room floorplan layout");
    });
  }

  if (el.roomGridCanvas) {
    const canvasCoords = (evt) => {
      const rect = el.roomGridCanvas.getBoundingClientRect();
      return {
        x: evt.clientX - rect.left,
        y: evt.clientY - rect.top,
        w: rect.width || 1,
        h: rect.height || 1,
      };
    };

    el.roomGridCanvas.addEventListener("pointerdown", (evt) => {
      const pt = canvasCoords(evt);
      const nodes = getRoomNodes();
      let hit = null;
      for (const n of nodes) {
        const dist = Math.hypot(pt.x - n.x * pt.w, pt.y - n.y * pt.h);
        if (dist <= 24) {
          hit = n;
          break;
        }
      }
      if (!hit) return;
      state.draggingNodeId = hit.id;
      el.roomGridCanvas.classList.add("is-dragging");
      try {
        el.roomGridCanvas.setPointerCapture(evt.pointerId);
      } catch (_) {}
    });

    el.roomGridCanvas.addEventListener("pointermove", (evt) => {
      if (!state.draggingNodeId) return;
      const pt = canvasCoords(evt);
      const nx = Math.max(0.06, Math.min(0.94, pt.x / pt.w));
      const ny = Math.max(0.10, Math.min(0.84, pt.y / pt.h));
      state.roomLayout[state.draggingNodeId] = { x: nx, y: ny };
      drawRoomGridCanvas();
    });

    const endDrag = (evt) => {
      if (!state.draggingNodeId) return;
      state.draggingNodeId = null;
      el.roomGridCanvas.classList.remove("is-dragging");
      saveJsonStorage(ROOM_LAYOUT_KEY, state.roomLayout);
      try {
        el.roomGridCanvas.releasePointerCapture(evt.pointerId);
      } catch (_) {}
    };
    el.roomGridCanvas.addEventListener("pointerup", endDrag);
    el.roomGridCanvas.addEventListener("pointercancel", endDrag);
    el.roomGridCanvas.addEventListener("dblclick", (evt) => {
      const pt = canvasCoords(evt);
      const nodes = getRoomNodes();
      for (const n of nodes) {
        if (Math.hypot(pt.x - n.x * pt.w, pt.y - n.y * pt.h) <= 26) {
          promptRenameSensor(n.id, n.defaultLabel || n.label);
          break;
        }
      }
    });
  }

  function applyLabelMode(mode) {
    state.labelMode = mode === "tech" ? "tech" : "plain";
    try {
      window.localStorage.setItem(LABEL_MODE_KEY, state.labelMode);
    } catch (_) {}
    if (el.labelModeGroup) {
      el.labelModeGroup.querySelectorAll("button[data-label-mode]").forEach((btn) => {
        const active = btn.getAttribute("data-label-mode") === state.labelMode;
        btn.classList.toggle("btn-primary", active);
        btn.classList.toggle("active", active);
        btn.classList.toggle("btn-outline-secondary", !active);
      });
    }
    redrawLive();
  }

  if (el.labelModeGroup) {
    el.labelModeGroup.querySelectorAll("button[data-label-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        applyLabelMode(btn.getAttribute("data-label-mode") || "plain");
      });
    });
  }
  if (el.occupancyHoldSelect) {
    el.occupancyHoldSelect.addEventListener("change", postConfig);
  }

  if (el.logLevelGroup) {
    el.logLevelGroup.querySelectorAll("button[data-log-level]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.logLevelFilter = btn.getAttribute("data-log-level") || "ALL";
        el.logLevelGroup.querySelectorAll("button").forEach((b) => {
          const active = b === btn;
          b.classList.toggle("btn-primary", active);
          b.classList.toggle("active", active);
          b.classList.toggle("btn-outline-secondary", !active);
        });
        loadSystemLogs();
      });
    });
  }
  if (el.btnRefreshLogs) el.btnRefreshLogs.addEventListener("click", loadSystemLogs);
  if (el.logsModal) {
    el.logsModal.addEventListener("shown.bs.modal", () => {
      loadSystemLogs();
      if (state.logPollTimer) window.clearInterval(state.logPollTimer);
      state.logPollTimer = window.setInterval(loadSystemLogs, 2500);
    });
    el.logsModal.addEventListener("hidden.bs.modal", () => {
      if (state.logPollTimer) {
        window.clearInterval(state.logPollTimer);
        state.logPollTimer = null;
      }
    });
  }

  if (el.btnThemeToggle) {
    el.btnThemeToggle.addEventListener("click", () => {
      const next = isLightTheme() ? "dark" : "light";
      applyTheme(next);
      showToast(`Switched to ${next} theme`);
    });
  }

  // Boot
  try {
    const savedTheme = window.localStorage.getItem(THEME_KEY);
    if (savedTheme === "light" || savedTheme === "dark") applyTheme(savedTheme);
    const savedLabelMode = window.localStorage.getItem(LABEL_MODE_KEY);
    if (savedLabelMode === "plain" || savedLabelMode === "tech") applyLabelMode(savedLabelMode);
  } catch (_) {}
  initTooltips(document);
  connectStream();
  refreshNetworkInventory(false);
  loadSessions();
})();
