(() => {
  "use strict";

  const PALETTE = ["#38bdf8", "#f59e0b", "#a78bfa", "#34d399", "#fb7185"];
  const MAX_POINTS = 180;

  const state = {
    history: [],
    events: [],
    sensorOrder: [],
    paused: false,
    soundEnabled: false,
    audioCtx: null,
    replayData: null,
    evtSource: null,
  };

  const el = {
    connDot: document.getElementById("connDot"),
    modeSubtitle: document.getElementById("modeSubtitle"),
    tabLive: document.getElementById("tabLive"),
    tabReplay: document.getElementById("tabReplay"),
    liveView: document.getElementById("liveView"),
    replayView: document.getElementById("replayView"),
    roomBanner: document.getElementById("roomBanner"),
    roomStateText: document.getElementById("roomStateText"),
    roomDetail: document.getElementById("roomDetail"),
    intensityValue: document.getElementById("intensityValue"),
    intensityBar: document.getElementById("intensityBar"),
    chartLegend: document.getElementById("chartLegend"),
    signalChart: document.getElementById("signalChart"),
    sensorGrid: document.getElementById("sensorGrid"),
    btnRecalibrate: document.getElementById("btnRecalibrate"),
    btnPause: document.getElementById("btnPause"),
    btnSound: document.getElementById("btnSound"),
    deltaSlider: document.getElementById("deltaSlider"),
    stdSlider: document.getElementById("stdSlider"),
    deltaVal: document.getElementById("deltaVal"),
    stdVal: document.getElementById("stdVal"),
    lanHint: document.getElementById("lanHint"),
    eventCount: document.getElementById("eventCount"),
    eventList: document.getElementById("eventList"),
    btnRefreshSessions: document.getElementById("btnRefreshSessions"),
    sessionSelect: document.getElementById("sessionSelect"),
    btnDownloadCsv: document.getElementById("btnDownloadCsv"),
    replayChart: document.getElementById("replayChart"),
    replayLegend: document.getElementById("replayLegend"),
    replayMeta: document.getElementById("replayMeta"),
  };

  function sensorColor(index) {
    return PALETTE[index % PALETTE.length];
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
      osc.frequency.setValueAtTime(760, state.audioCtx.currentTime);
      gain.gain.setValueAtTime(0.08, state.audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, state.audioCtx.currentTime + 0.16);
      osc.connect(gain);
      gain.connect(state.audioCtx.destination);
      osc.start();
      osc.stop(state.audioCtx.currentTime + 0.16);
    } catch (_) {
      // Ignore Web Audio autoplay blocks
    }
  }

  function updateSensorOrder(sensors) {
    for (const s of sensors || []) {
      if (!state.sensorOrder.includes(s.sensor_id)) {
        state.sensorOrder.push(s.sensor_id);
      }
    }
  }

  function formatVal(v, suffix = "") {
    if (v === null || v === undefined || Number.isNaN(v)) return "--";
    return `${Number(v).toFixed(1)}${suffix}`;
  }

  function pillClass(st) {
    if (st === "MOTION") return "pill pill-motion";
    if (st === "STILL") return "pill pill-still";
    if (st === "CALIBRATING") return "pill pill-calibrating";
    return "pill pill-offline";
  }

  function renderBanner(tick) {
    if (!tick) return;
    const rs = tick.room_state || "OFFLINE";
    el.roomStateText.textContent = rs.replaceAll("_", " ");
    el.intensityValue.textContent = `${tick.intensity || 0}%`;
    el.intensityBar.style.width = `${Math.min(100, Math.max(0, tick.intensity || 0))}%`;

    el.roomBanner.className = "room-banner";
    if (rs === "MOTION" || rs === "MULTI_PATH_MOTION") {
      el.roomBanner.classList.add("state-motion");
      const paths = (tick.active_motion_paths || []).join(" + ");
      el.roomDetail.textContent = `Disturbance on: ${paths || "active RF path"}`;
    } else if (rs === "STILL") {
      el.roomBanner.classList.add("state-still");
      el.roomDetail.textContent = "All active RF paths are steady. Walk between the router and a receiver to test.";
    } else if (rs === "CALIBRATING") {
      el.roomBanner.classList.add("state-calibrating");
      el.roomDetail.textContent = "Learning resting baseline… keep still for a few seconds.";
    } else {
      el.roomBanner.classList.add("state-offline");
      el.roomDetail.textContent = "Waiting for live signal from sensors…";
    }
  }

  function renderSensors(sensors) {
    el.sensorGrid.textContent = "";
    el.chartLegend.textContent = "";
    if (!sensors || sensors.length === 0) return;

    sensors.forEach((s) => {
      const idx = Math.max(0, state.sensorOrder.indexOf(s.sensor_id));
      const color = sensorColor(idx);

      // Legend chip
      const chip = document.createElement("span");
      chip.className = "legend-item";
      const swatch = document.createElement("span");
      swatch.className = "legend-swatch";
      swatch.style.background = color;
      const lbl = document.createElement("span");
      lbl.textContent = s.label;
      chip.append(swatch, lbl);
      el.chartLegend.appendChild(chip);

      // Card
      const card = document.createElement("article");
      card.className = `sensor-card${s.state === "MOTION" ? " motion" : ""}`;

      const top = document.createElement("div");
      top.className = "sensor-top";
      const title = document.createElement("div");
      title.className = "sensor-title";
      const dot = document.createElement("span");
      dot.className = "legend-swatch";
      dot.style.background = color;
      dot.style.height = "10px";
      dot.style.width = "10px";
      dot.style.borderRadius = "50%";
      const titleText = document.createElement("span");
      titleText.textContent = s.label;
      title.append(dot, titleText);

      const badge = document.createElement("span");
      badge.className = pillClass(s.state);
      badge.textContent = s.state;
      top.append(title, badge);

      const grid = document.createElement("div");
      grid.className = "metrics-row";
      const metrics = [
        ["RSSI", formatVal(s.rssi, " dB")],
        ["Baseline", formatVal(s.baseline, " dB")],
        ["Delta Δ", formatVal(s.delta, " dB")],
        ["Jitter σ", formatVal(s.std, " dB")],
      ];
      for (const [k, v] of metrics) {
        const cell = document.createElement("div");
        cell.className = "metric-cell";
        const sp = document.createElement("span");
        sp.textContent = k;
        const st = document.createElement("strong");
        st.textContent = v;
        cell.append(sp, st);
        grid.appendChild(cell);
      }

      const meta = document.createElement("div");
      meta.className = "sensor-meta";
      const parts = [];
      if (s.ssid) parts.push(`SSID: ${s.ssid}`);
      if (s.freq_mhz) parts.push(`${s.freq_mhz} MHz`);
      parts.push(`Samples: ${s.samples_seen}`);
      parts.push(`Triggers: ${s.motion_count}`);
      if (s.recalibrated_count > 0) parts.push(`Auto-settle: ${s.recalibrated_count}`);
      meta.textContent = parts.join(" · ");

      card.append(top, grid, meta);

      if (s.error) {
        const errEl = document.createElement("div");
        errEl.className = "sensor-error";
        errEl.textContent = s.error;
        card.appendChild(errEl);
      }

      el.sensorGrid.appendChild(card);
    });
  }

  function renderEvents() {
    el.eventCount.textContent = `${state.events.length} events`;
    el.eventList.textContent = "";
    if (state.events.length === 0) {
      const li = document.createElement("li");
      li.className = "event-empty";
      li.textContent = "No events yet. Walk across the Wi-Fi path to trigger motion.";
      el.eventList.appendChild(li);
      return;
    }

    const recent = state.events.slice(-40).reverse();
    for (const ev of recent) {
      const li = document.createElement("li");
      li.className = `event-item ${ev.kind}`;
      const tm = document.createElement("span");
      tm.className = "event-time";
      tm.textContent = (ev.timestamp || "").split("T")[1] || `${ev.elapsed_s}s`;
      const msg = document.createElement("span");
      msg.textContent = ev.message;
      li.append(tm, msg);
      el.eventList.appendChild(li);
    }
  }

  function drawChart(canvas, points, seriesIds) {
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
    const pad = { left: 48, right: 14, top: 16, bottom: 26 };
    const plotW = Math.max(10, W - pad.left - pad.right);
    const plotH = Math.max(10, H - pad.top - pad.bottom);

    ctx.clearRect(0, 0, W, H);

    // Compute Y bounds across all points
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

    // Gridlines + Y-axis labels
    ctx.strokeStyle = "rgba(148, 163, 184, 0.14)";
    ctx.fillStyle = "#94a3b8";
    ctx.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.lineWidth = 1;
    const steps = 4;
    for (let k = 0; k <= steps; k++) {
      const val = yMax - (k / steps) * (yMax - yMin);
      const y = pad.top + (k / steps) * plotH;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(pad.left + plotW, y);
      ctx.stroke();
      ctx.fillText(`${Math.round(val)}`, 8, y + 4);
    }

    if (points.length === 0) {
      ctx.fillStyle = "#64748b";
      ctx.fillText("Waiting for samples…", pad.left + 12, pad.top + 24);
      return;
    }

    // Translucent red bands whenever any sensor is in MOTION
    const colW = points.length > 1 ? plotW / (points.length - 1) : 6;
    ctx.fillStyle = "rgba(239, 68, 68, 0.16)";
    for (let i = 0; i < points.length; i++) {
      const hasMotion = seriesIds.some((sid) => points[i].byId[sid]?.state === "MOTION");
      if (hasMotion) {
        const x = toX(i) - colW / 2;
        ctx.fillRect(Math.max(pad.left, x), pad.top, Math.max(2, colW + 1), plotH);
      }
    }

    // Draw baseline (dashed) then live RSSI (solid) per sensor
    seriesIds.forEach((sid, idx) => {
      const color = sensorColor(idx);

      // Dashed baseline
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

      // Solid RSSI waveform
      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineWidth = 2.2;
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
    });

    // X-axis elapsed timestamps (start, mid, end)
    ctx.fillStyle = "#94a3b8";
    const first = points[0];
    const last = points[points.length - 1];
    if (typeof first.elapsed_s === "number" && typeof last.elapsed_s === "number") {
      ctx.fillText(`${first.elapsed_s.toFixed(0)}s`, pad.left, H - 7);
      const midTxt = `${((first.elapsed_s + last.elapsed_s) / 2).toFixed(0)}s`;
      ctx.fillText(midTxt, pad.left + plotW / 2 - 12, H - 7);
      const endTxt = `${last.elapsed_s.toFixed(0)}s`;
      ctx.fillText(endTxt, pad.left + plotW - 28, H - 7);
    }
  }

  function normalizeLiveTick(tick) {
    const byId = {};
    for (const s of tick.sensors || []) {
      byId[s.sensor_id] = s;
    }
    return { elapsed_s: tick.elapsed_s, byId, raw: tick };
  }

  function handleTick(tick) {
    updateSensorOrder(tick.sensors);
    if (tick.latest_event) {
      state.events.push(tick.latest_event);
      if (state.events.length > 100) state.events.shift();
      if (tick.latest_event.kind === "MOTION_START") {
        playAlertBeep();
      }
      renderEvents();
    }
    if (!state.paused) {
      state.history.push(normalizeLiveTick(tick));
      if (state.history.length > MAX_POINTS) state.history.shift();
      renderBanner(tick);
      renderSensors(tick.sensors);
      drawChart(el.signalChart, state.history, state.sensorOrder);
    }
  }

  function applyInit(status) {
    const modeLabel = (status.mode || "auto").toUpperCase();
    el.modeSubtitle.textContent = `${modeLabel} mode · ${status.log_file ? `logging to ${status.log_file}` : "logging disabled"}`;
    if (status.lan_ip) {
      el.lanHint.textContent = `Phone LAN URL: http://${status.lan_ip}:${status.port}`;
    }

    if (status.thresholds) {
      el.deltaSlider.value = String(status.thresholds.delta_enter);
      el.deltaVal.textContent = `${Number(status.thresholds.delta_enter).toFixed(1)} dB`;
      el.stdSlider.value = String(status.thresholds.std_enter);
      el.stdVal.textContent = `${Number(status.thresholds.std_enter).toFixed(1)} dB`;
    }

    state.history = [];
    for (const tick of (status.history || []).slice(-MAX_POINTS)) {
      updateSensorOrder(tick.sensors);
      state.history.push(normalizeLiveTick(tick));
    }
    state.events = (status.events || []).slice(-100);
    renderEvents();

    if (status.latest) {
      renderBanner(status.latest);
      renderSensors(status.latest.sensors);
    }
    drawChart(el.signalChart, state.history, state.sensorOrder);
  }

  function connectStream() {
    if (state.evtSource) state.evtSource.close();
    const es = new EventSource("/api/events");
    state.evtSource = es;

    es.onopen = () => {
      el.connDot.className = "brand-dot connected";
    };

    es.onerror = () => {
      el.connDot.className = "brand-dot error";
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
  }

  async function postConfig() {
    const delta = parseFloat(el.deltaSlider.value);
    const std = parseFloat(el.stdSlider.value);
    el.deltaVal.textContent = `${delta.toFixed(1)} dB`;
    el.stdVal.textContent = `${std.toFixed(1)} dB`;
    await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ delta_enter: delta, std_enter: std }),
    });
  }

  async function loadSessionList() {
    const res = await fetch("/api/sessions");
    const data = await res.json();
    const sessions = data.sessions || [];
    el.sessionSelect.textContent = "";

    if (sessions.length === 0) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "No CSV logs recorded yet";
      el.sessionSelect.appendChild(opt);
      el.btnDownloadCsv.href = "#";
      el.replayMeta.textContent = "Run a live capture first to generate logs.";
      return;
    }

    for (const s of sessions) {
      const opt = document.createElement("option");
      opt.value = s.filename;
      opt.textContent = `${s.filename} (${Math.round(s.size_bytes / 1024)} KB · ${s.sensor_ids.join(", ")})`;
      el.sessionSelect.appendChild(opt);
    }
    await loadReplaySession(sessions[0].filename);
  }

  async function loadReplaySession(filename) {
    if (!filename) return;
    el.btnDownloadCsv.href = `/api/sessions/${encodeURIComponent(filename)}/download`;
    el.btnDownloadCsv.download = filename;

    const res = await fetch(`/api/sessions/${encodeURIComponent(filename)}`);
    const data = await res.json();
    const pts = (data.points || []).map((p) => ({
      elapsed_s: p.elapsed_s,
      byId: p.sensors || {},
    }));
    const sids = data.sensor_ids || [];
    state.replayData = { pts, sids };

    el.replayLegend.textContent = "";
    sids.forEach((sid, idx) => {
      const chip = document.createElement("span");
      chip.className = "legend-item";
      const sw = document.createElement("span");
      sw.className = "legend-swatch";
      sw.style.background = sensorColor(idx);
      const tx = document.createElement("span");
      tx.textContent = sid;
      chip.append(sw, tx);
      el.replayLegend.appendChild(chip);
    });

    el.replayMeta.textContent = `Showing ${pts.length} plotted points (${data.total_rows} total rows) from ${data.filename}`;
    drawChart(el.replayChart, pts, sids);
  }

  // Event bindings
  el.btnRecalibrate.addEventListener("click", async () => {
    await fetch("/api/recalibrate", { method: "POST" });
  });

  el.btnPause.addEventListener("click", () => {
    state.paused = !state.paused;
    el.btnPause.textContent = state.paused ? "Resume Graph" : "Pause Graph";
  });

  el.btnSound.addEventListener("click", () => {
    state.soundEnabled = !state.soundEnabled;
    el.btnSound.textContent = state.soundEnabled ? "Sound Alert: ON" : "Sound Alert: OFF";
    el.btnSound.classList.toggle("btn-active-alert", state.soundEnabled);
    if (state.soundEnabled) playAlertBeep();
  });

  el.deltaSlider.addEventListener("input", () => {
    el.deltaVal.textContent = `${parseFloat(el.deltaSlider.value).toFixed(1)} dB`;
  });
  el.deltaSlider.addEventListener("change", postConfig);

  el.stdSlider.addEventListener("input", () => {
    el.stdVal.textContent = `${parseFloat(el.stdSlider.value).toFixed(1)} dB`;
  });
  el.stdSlider.addEventListener("change", postConfig);

  el.tabLive.addEventListener("click", () => {
    el.tabLive.classList.add("active");
    el.tabReplay.classList.remove("active");
    el.liveView.classList.remove("hidden");
    el.replayView.classList.add("hidden");
    drawChart(el.signalChart, state.history, state.sensorOrder);
  });

  el.tabReplay.addEventListener("click", async () => {
    el.tabReplay.classList.add("active");
    el.tabLive.classList.remove("active");
    el.replayView.classList.remove("hidden");
    el.liveView.classList.add("hidden");
    await loadSessionList();
  });

  el.btnRefreshSessions.addEventListener("click", loadSessionList);
  el.sessionSelect.addEventListener("change", (e) => loadReplaySession(e.target.value));

  window.addEventListener("resize", () => {
    if (!el.liveView.classList.contains("hidden")) {
      drawChart(el.signalChart, state.history, state.sensorOrder);
    } else if (state.replayData) {
      drawChart(el.replayChart, state.replayData.pts, state.replayData.sids);
    }
  });

  connectStream();
})();
