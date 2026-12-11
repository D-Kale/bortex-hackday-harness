// REBORN — Controlador del Dashboard Principal (WebSocket + Captura Real + Impacto + 3D)

import { BIN_ORDER, NAVAN_BINS } from "../shared/schema.js?v=5";
import { NavanAudio } from "./audio.js";
import { NavanRobot3D } from "./robot3d.js?v=5";

const audio = new NavanAudio();
let robot3d = null;
let ws = null;
let reconnectTimer = null;
let latestMetrics = null;
let activeSheetBinId = null;

const el = {
  detectorDot: document.getElementById("detector-dot"),
  detectorText: document.getElementById("detector-text"),
  robotDot: document.getElementById("robot-dot"),
  robotStateText: document.getElementById("robot-state-text"),
  queueCount: document.getElementById("queue-count"),

  captureHud: document.getElementById("capture-hud"),
  captureFrame: document.getElementById("capture-frame"),
  captureImg: document.getElementById("capture-img"),
  captureSource: document.getElementById("capture-source"),
  captureLabel: document.getElementById("capture-label"),
  captureBadge: document.getElementById("capture-badge"),
  captureConfFill: document.getElementById("capture-conf-fill"),
  captureTip: document.getElementById("capture-tip"),

  qrImg: document.getElementById("qr-img"),
  modalQrImg: document.getElementById("modal-qr-img"),
  qrUrlText: document.getElementById("qr-url-text"),
  modalUrlText: document.getElementById("modal-url-text"),
  tunnelBadge: document.getElementById("tunnel-badge"),
  phonesList: document.getElementById("phones-list"),
  phonesCount: document.getElementById("phones-count"),

  kpiTotal: document.getElementById("kpi-total"),
  kpiRecovery: document.getElementById("kpi-recovery"),
  kpiCo2: document.getElementById("kpi-co2"),
  kpiWater: document.getElementById("kpi-water"),
  kpiCharges: document.getElementById("kpi-charges"),
  kpiWeight: document.getElementById("kpi-weight"),
  distBar: document.getElementById("dist-bar"),

  binsDock: document.getElementById("bins-dock"),
  historyList: document.getElementById("history-list"),

  btnSound: document.getElementById("btn-sound"),
  soundIcon: document.getElementById("sound-icon"),
  soundLabel: document.getElementById("sound-label"),
  btnQrModal: document.getElementById("btn-qr-modal"),
  btnEmptyAll: document.getElementById("btn-empty-all"),
  btnReset: document.getElementById("btn-reset"),
  qrModal: document.getElementById("qr-modal"),
  btnCloseModal: document.getElementById("btn-close-modal"),

  binModal: document.getElementById("bin-modal"),
  binSheetCard: document.getElementById("bin-sheet-card"),
  binSheetTabs: document.getElementById("bin-sheet-tabs"),
  binSheetLane: document.getElementById("bin-sheet-lane"),
  binSheetTitle: document.getElementById("bin-sheet-title"),
  binSheetFill: document.getElementById("bin-sheet-fill"),
  binSheetTooltip: document.getElementById("bin-sheet-tooltip"),
  binSheetYes: document.getElementById("bin-sheet-yes"),
  binSheetNo: document.getElementById("bin-sheet-no"),
  binSheetPrep: document.getElementById("bin-sheet-prep"),
  binSheetImpact: document.getElementById("bin-sheet-impact"),
  binSheetTransform: document.getElementById("bin-sheet-transform"),
  btnCloseBinModal: document.getElementById("btn-close-bin-modal"),
  btnOkBinModal: document.getElementById("btn-ok-bin-modal"),
};

function renderBinSheetTabs(selectedId) {
  el.binSheetTabs.innerHTML = BIN_ORDER.map((id) => {
    const spec = NAVAN_BINS[id];
    const isActive = id === selectedId;
    return `
      <button class="bin-tab-btn${isActive ? " active" : ""}" data-sheet-bin="${id}" style="--tab-color:${spec.color}">
        <span class="bin-tab-dot"></span>
        <span>${spec.shortName}</span>
      </button>
    `;
  }).join("");
}

function openBinSheet(binId) {
  const spec = NAVAN_BINS[binId];
  if (!spec) return;
  activeSheetBinId = binId;

  el.binSheetCard.style.setProperty("--sheet-color", spec.color);
  el.binSheetLane.textContent = `CARRIL ${spec.lane}`;
  el.binSheetTitle.textContent = spec.name;
  el.binSheetTooltip.textContent = spec.tooltip;
  el.binSheetYes.textContent = spec.yes;
  el.binSheetNo.textContent = spec.no;
  el.binSheetPrep.textContent = spec.prep;
  el.binSheetImpact.textContent = spec.impact;
  el.binSheetTransform.textContent = spec.transformsTo;

  const binStats = latestMetrics?.bins?.[binId];
  if (binStats) {
    el.binSheetFill.textContent = `${binStats.current}/${binStats.capacity} · ${binStats.fill_pct}%`;
  } else {
    el.binSheetFill.textContent = "0/10 · 0%";
  }

  renderBinSheetTabs(binId);
  el.binModal.classList.add("open");
}

function closeBinSheet() {
  activeSheetBinId = null;
  el.binModal.classList.remove("open");
}

function initBinsDock() {
  el.binsDock.innerHTML = "";
  BIN_ORDER.forEach((binId) => {
    const spec = NAVAN_BINS[binId];
    const card = document.createElement("div");
    card.className = "bin-card";
    card.dataset.binId = binId;
    card.title = `${spec.tooltip} (Clic para ver ficha)`;
    card.style.setProperty("--bin-color", spec.color);
    card.innerHTML = `
      <div class="bin-card-top">
        <div class="bin-name-wrap">
          <span class="bin-swatch"></span>
          <span class="bin-name">${spec.name}</span>
        </div>
        <span class="bin-count" id="bin-count-${binId}">0/10</span>
      </div>
      <div class="bin-progress">
        <div class="bin-progress-fill" id="bin-bar-${binId}"></div>
      </div>
      <div class="bin-footer">
        <span id="bin-status-${binId}">0% · Total: 0</span>
        <div class="bin-actions">
          <span class="bin-info-hint">ⓘ Ficha</span>
          <button class="bin-empty-btn" data-empty="${binId}" title="Vaciar contenedor">Vaciar</button>
        </div>
      </div>
    `;
    el.binsDock.appendChild(card);
  });

  el.binsDock.addEventListener("click", (ev) => {
    const emptyBtn = ev.target.closest("[data-empty]");
    if (emptyBtn) {
      ev.stopPropagation();
      emptyBin(emptyBtn.dataset.empty);
      return;
    }
    const card = ev.target.closest(".bin-card");
    if (card && card.dataset.binId) {
      openBinSheet(card.dataset.binId);
    }
  });
}

function initScene3D() {
  const container = document.getElementById("scene-container");
  robot3d = new NavanRobot3D(container, {
    onStateChange: (label, category) => {
      if (el.robotStateText) el.robotStateText.textContent = label;
      if (el.robotDot) el.robotDot.className = category ? "dot busy" : "dot online";
    },
    onQueueChange: (count) => {
      el.queueCount.textContent = count === 0 ? "Cola: libre" : `En proceso: ${count}`;
    },
    onScan: () => {
      audio.playScan();
    },
    onBinHighlight: (binId) => {
      document.querySelectorAll(".bin-card").forEach((c) => {
        c.classList.toggle("highlight", c.dataset.binId === binId);
      });
    },
    onBinSelect: (binId) => {
      openBinSheet(binId);
    },
    onDeposit: () => {
      audio.playDeposit();
    },
  });
}

function renderDetector(info) {
  if (!info || !el.detectorDot || !el.detectorText) return;
  if (info.status === "ready") {
    el.detectorDot.className = "dot online";
    const gpuTag = info.cuda ? info.device.replace("NVIDIA GeForce ", "") : "CPU";
    const ms = info.last_inference_ms ? ` · ${info.last_inference_ms} ms` : "";
    el.detectorText.textContent = `${gpuTag} · ${info.model}${ms}`;
  } else {
    el.detectorDot.className = "dot warn";
    el.detectorText.textContent = "Cargando YOLO en GPU...";
  }
}

function renderNetwork(network) {
  if (!network) return;
  const url = network.scanner_url || `${window.location.origin}/cam`;
  el.qrUrlText.textContent = url;
  el.modalUrlText.textContent = url;

  const statusMap = {
    active: "Cloudflare HTTPS",
    starting: "Conectando túnel...",
    disabled: "Modo local",
    unavailable: "Sin cloudflared",
    error: "Error túnel",
  };
  el.tunnelBadge.textContent = statusMap[network.tunnel_status] || network.tunnel_status;

  const qrSrc = `/api/qr?t=${Date.now()}`;
  el.qrImg.src = qrSrc;
  el.modalQrImg.src = qrSrc;
}

function renderPhones(phones, maxPhones = 6) {
  const list = phones || [];
  el.phonesCount.textContent = `${list.length} / ${maxPhones} activas`;
  if (list.length === 0) {
    el.phonesList.innerHTML = `<span class="phone-chip empty">Escanea el QR para conectar</span>`;
    return;
  }
  el.phonesList.innerHTML = list
    .map(
      (p) =>
        `<span class="phone-chip">📱 ${p.name} (${p.captures})</span>`
    )
    .join("");
}

function renderCapture(event) {
  if (!event) {
    el.captureFrame.classList.remove("has-image");
    el.captureSource.textContent = "En espera";
    el.captureLabel.textContent = "Sin capturas aún";
    el.captureBadge.textContent = "ESQUEMA A";
    el.captureBadge.style.background = "rgba(234,244,211,0.18)";
    el.captureBadge.style.color = "#EAF4D3";
    el.captureConfFill.style.width = "0%";
    el.captureTip.textContent = "Escanea el QR con tu teléfono y apunta a un residuo para clasificar con REBORN.";
    el.captureHud.style.borderColor = "rgba(234, 244, 211, 0.26)";
    return;
  }

  if (event.image_b64) {
    el.captureImg.src = event.image_b64;
    el.captureFrame.classList.add("has-image");
  }
  const pct = Math.round((event.confidence || 0) * 100);
  el.captureSource.textContent = `${event.device_name} · ${event.inference_ms} ms`;
  el.captureLabel.textContent = event.label;
  el.captureBadge.textContent = `${event.bin_short} · ${pct}%`;
  el.captureBadge.style.background = event.color;
  el.captureBadge.style.color = "#0C2214";
  el.captureConfFill.style.width = `${pct}%`;
  el.captureConfFill.style.background = event.color;
  el.captureTip.textContent = event.tip;
  el.captureHud.style.borderColor = event.color;
}

function renderMetrics(metrics) {
  if (!metrics) return;
  latestMetrics = metrics;

  el.kpiTotal.textContent = metrics.total_items;
  el.kpiRecovery.textContent = `${metrics.recovery_rate}%`;
  el.kpiCo2.textContent = `${metrics.co2_kg.toFixed(2)} kg`;
  el.kpiWater.textContent = `${Math.round(metrics.water_l)} L`;
  el.kpiCharges.textContent = `${metrics.phone_charges}`;
  el.kpiWeight.textContent = `${metrics.weight_kg.toFixed(2)} kg desv.`;

  // Barra de distribución proporcional
  const total = Math.max(1, metrics.total_items);
  el.distBar.innerHTML = BIN_ORDER.map((binId) => {
    const count = metrics.bins?.[binId]?.total || 0;
    const width = (count / total) * 100;
    const color = NAVAN_BINS[binId].color;
    return `<div class="dist-seg" style="width:${width}%;background:${color}"></div>`;
  }).join("");

  // 4 Contenedores inferiores + barras 3D
  BIN_ORDER.forEach((binId) => {
    const info = metrics.bins?.[binId];
    if (!info) return;
    const countEl = document.getElementById(`bin-count-${binId}`);
    const barEl = document.getElementById(`bin-bar-${binId}`);
    const statusEl = document.getElementById(`bin-status-${binId}`);
    if (countEl) countEl.textContent = `${info.current}/${info.capacity}`;
    if (barEl) barEl.style.width = `${info.fill_pct}%`;
    if (statusEl) {
      if (info.full) {
        statusEl.innerHTML = `<span class="bin-alert">LLENO · Recolección</span>`;
      } else if (info.alert) {
        statusEl.innerHTML = `<span class="bin-alert">${info.fill_pct}% · Casi lleno</span>`;
      } else {
        statusEl.textContent = `${info.fill_pct}% · Total: ${info.total}`;
      }
    }
  });

  if (robot3d) {
    robot3d.updateBinLevels(metrics.bins);
  }
  if (activeSheetBinId && metrics.bins?.[activeSheetBinId]) {
    const st = metrics.bins[activeSheetBinId];
    el.binSheetFill.textContent = `${st.current}/${st.capacity} · ${st.fill_pct}%`;
  }
}

function renderHistory(items) {
  if (!items || items.length === 0) {
    el.historyList.innerHTML = `<div class="history-empty">Aún no hay residuos clasificados.<br/>Escanea con un celular o presiona teclas 1-4.</div>`;
    return;
  }

  el.historyList.innerHTML = items
    .map((item) => {
      const pct = Math.round((item.confidence || 0) * 100);
      const img = item.image_b64
        ? `<img class="history-thumb" src="${item.image_b64}" alt="${item.label}" />`
        : `<div class="history-thumb"></div>`;
      return `
        <div class="history-item">
          ${img}
          <div class="history-info">
            <div class="history-title">${item.label}</div>
            <div class="history-sub">${item.timestamp} · ${item.device_name} · ${pct}%</div>
          </div>
          <span class="history-tag" style="background:${item.color}">${item.bin_short}</span>
        </div>
      `;
    })
    .join("");
}

function prependHistory(item) {
  const empty = el.historyList.querySelector(".history-empty");
  if (empty) el.historyList.innerHTML = "";
  const pct = Math.round((item.confidence || 0) * 100);
  const div = document.createElement("div");
  div.className = "history-item";
  div.innerHTML = `
    <img class="history-thumb" src="${item.image_b64 || ""}" alt="${item.label}" />
    <div class="history-info">
      <div class="history-title">${item.label}</div>
      <div class="history-sub">${item.timestamp} · ${item.device_name} · ${pct}%</div>
    </div>
    <span class="history-tag" style="background:${item.color}">${item.bin_short}</span>
  `;
  el.historyList.prepend(div);
  while (el.historyList.children.length > 14) {
    el.historyList.lastElementChild.remove();
  }
}

function applySnapshot(snapshot) {
  renderDetector(snapshot.detector);
  renderNetwork(snapshot.network);
  renderPhones(snapshot.phones, snapshot.max_phones || 6);
  renderMetrics(snapshot.metrics);
  renderCapture(snapshot.latest_capture);
  renderHistory(snapshot.history);
}

function connectWebSocket() {
  if (reconnectTimer) clearTimeout(reconnectTimer);
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${proto}//${window.location.host}/ws/dashboard`);

  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "init" || msg.type === "state_sync") {
      applySnapshot(msg.data);
    } else if (msg.type === "detector_update") {
      renderDetector(msg.detector);
    } else if (msg.type === "network_update") {
      renderNetwork(msg.network);
    } else if (msg.type === "phones_update") {
      renderPhones(msg.phones, msg.max_phones || 6);
    } else if (msg.type === "classification") {
      renderCapture(msg.event);
      renderMetrics(msg.metrics);
      renderDetector(msg.detector);
      renderPhones(msg.phones, msg.max_phones || 6);
      prependHistory(msg.event);
      if (robot3d) robot3d.enqueueClassification(msg.event);
    }
  };

  ws.onclose = () => {
    reconnectTimer = setTimeout(connectWebSocket, 1800);
  };
}

async function simulate(category) {
  try {
    await fetch(`/api/simulate/${category}`, { method: "POST" });
  } catch (err) {
    console.error("Error simulando:", err);
  }
}

async function emptyBin(binId) {
  try {
    await fetch(`/api/bins/${binId}/empty`, { method: "POST" });
  } catch (err) {
    console.error("Error vaciando contenedor:", err);
  }
}

async function resetSession() {
  try {
    await fetch("/api/reset", { method: "POST" });
  } catch (err) {
    console.error("Error reiniciando sesión:", err);
  }
}

function bindEvents() {
  document.querySelectorAll("[data-cam]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-cam]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      if (robot3d) robot3d.setCameraPreset(btn.dataset.cam);
    });
  });

  const ICON_SOUND_OFF =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon><line x1="23" y1="9" x2="17" y2="15"></line><line x1="17" y1="9" x2="23" y2="15"></line></svg>';
  const ICON_SOUND_ON =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon><path d="M15.54 8.46a5 5 0 0 1 0 7.07"></path><path d="M19.07 4.93a10 10 0 0 1 0 14.14"></path></svg>';

  el.btnSound.addEventListener("click", () => {
    const on = audio.toggle();
    el.btnSound.classList.toggle("active", on);
    el.btnSound.setAttribute("aria-pressed", String(on));
    if (el.soundIcon) el.soundIcon.innerHTML = on ? ICON_SOUND_ON : ICON_SOUND_OFF;
    if (el.soundLabel) el.soundLabel.textContent = on ? "Sonido: ON" : "Sonido: OFF";
  });

  const openModal = () => el.qrModal.classList.add("open");
  const closeModal = () => el.qrModal.classList.remove("open");

  el.btnQrModal.addEventListener("click", openModal);
  document.getElementById("qr-trigger").addEventListener("click", openModal);
  el.btnCloseModal.addEventListener("click", closeModal);
  el.qrModal.addEventListener("click", (ev) => {
    if (ev.target === el.qrModal) closeModal();
  });

  el.btnCloseBinModal.addEventListener("click", closeBinSheet);
  el.btnOkBinModal.addEventListener("click", closeBinSheet);
  el.binModal.addEventListener("click", (ev) => {
    if (ev.target === el.binModal) closeBinSheet();
  });
  el.binSheetTabs.addEventListener("click", (ev) => {
    const tab = ev.target.closest("[data-sheet-bin]");
    if (tab) openBinSheet(tab.dataset.sheetBin);
  });

  el.btnEmptyAll.addEventListener("click", () => emptyBin("all"));
  el.btnReset.addEventListener("click", resetSession);

  // Atajos discretos de respaldo para el pitch: 1 Orgánico, 2 Plástico, 3 Papel, 4 Vidrio/Otros
  window.addEventListener("keydown", (ev) => {
    if (ev.target.tagName === "INPUT" || ev.target.tagName === "TEXTAREA") return;
    if (ev.key === "1") simulate("organico");
    if (ev.key === "2") simulate("plastico");
    if (ev.key === "3") simulate("papel");
    if (ev.key === "4") simulate("vidrio_otros");
    if (ev.key === "Escape") {
      closeModal();
      closeBinSheet();
    }
  });
}

initBinsDock();
initScene3D();
bindEvents();
connectWebSocket();
