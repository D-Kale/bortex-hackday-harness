// REBORN — App Móvil Escáner (Cámara trasera + WebSocket + Overlay IA + Háptica)

const deviceId = "cam-" + Math.random().toString(36).slice(2, 8);

const el = {
  startOverlay: document.getElementById("start-overlay"),
  btnStart: document.getElementById("btn-start"),
  errorBox: document.getElementById("error-box"),
  video: document.getElementById("video"),
  overlay: document.getElementById("overlay"),
  flashBorder: document.getElementById("flash-border"),
  reticle: document.getElementById("reticle"),
  reticleProgress: document.getElementById("reticle-progress"),

  connDot: document.getElementById("conn-dot"),
  connText: document.getElementById("conn-text"),
  camSub: document.getElementById("cam-sub"),

  toast: document.getElementById("result-toast"),
  toastBin: document.getElementById("toast-bin"),
  toastConf: document.getElementById("toast-conf"),
  toastItem: document.getElementById("toast-item"),
  toastTip: document.getElementById("toast-tip"),

  liveDot: document.getElementById("live-dot"),
  liveName: document.getElementById("live-name"),
  liveBin: document.getElementById("live-bin"),
  liveConf: document.getElementById("live-conf"),

  btnModeManual: document.getElementById("mode-manual"),
  btnModeAuto: document.getElementById("mode-auto"),
  btnCapture: document.getElementById("btn-capture"),
};

const offscreen = document.createElement("canvas");
const offCtx = offscreen.getContext("2d");
const ovCtx = el.overlay.getContext("2d");

let ws = null;
let mode = "manual"; // "manual" | "auto"
let running = false;
let inFlight = false;
let inFlightWatchdog = null;
let frameIntervalMs = 110;
let reconnectDisabled = false;
let pendingManualCapture = false;
let latestTop = null;
let toastTimer = null;
let flashTimer = null;

function showError(msg) {
  el.errorBox.textContent = msg;
  el.errorBox.classList.add("show");
}

function setConnectionUI(state, label) {
  el.connDot.className = "conn-dot" + (state === "ok" ? " ok" : state === "err" ? " err" : "");
  el.connText.textContent = label;
}

function connectWS() {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${proto}//${window.location.host}/ws/phone/${deviceId}`);

  ws.onopen = () => {
    reconnectDisabled = false;
    setConnectionUI("ok", "Conectado");
    if (running && !inFlight) {
      sendNextFrame();
    }
  };

  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "rejected") {
      reconnectDisabled = true;
      running = false;
      inFlight = false;
      if (inFlightWatchdog) clearTimeout(inFlightWatchdog);
      setConnectionUI("err", "Lleno (6/6)");
      el.startOverlay.classList.remove("hidden");
      showError(msg.reason || "Capacidad máxima alcanzada (6/6 dispositivos).");
      return;
    }

    if (msg.type === "connected") {
      if (msg.next_interval_ms) frameIntervalMs = msg.next_interval_ms;
      const slots = msg.max_phones ? `${msg.active_phones || 1}/${msg.max_phones}` : "GPU";
      el.camSub.textContent = `${msg.device_name} · ${slots} activos`;
      return;
    }

    if (msg.type === "inference") {
      inFlight = false;
      if (inFlightWatchdog) {
        clearTimeout(inFlightWatchdog);
        inFlightWatchdog = null;
      }
      if (msg.next_interval_ms) {
        frameIntervalMs = msg.next_interval_ms;
      }
      if (msg.max_phones && msg.active_phones) {
        const baseName = (el.camSub.textContent || "REBORN").split(" · ")[0];
        el.camSub.textContent = `${baseName} · ${msg.active_phones}/${msg.max_phones} activos`;
      }
      handleInference(msg);
      if (running) {
        // Ritmo adaptativo (85–180 ms) para soportar hasta 6 teléfonos fluidos por el túnel
        setTimeout(() => {
          if (running && !inFlight) sendNextFrame();
        }, frameIntervalMs);
      }
    }
  };

  ws.onclose = () => {
    inFlight = false;
    if (inFlightWatchdog) {
      clearTimeout(inFlightWatchdog);
      inFlightWatchdog = null;
    }
    if (reconnectDisabled) return;
    setConnectionUI("err", "Reconectando...");
    setTimeout(connectWS, 1500);
  };

  ws.onerror = () => {
    setConnectionUI("err", "Error de red");
  };
}

async function startCamera() {
  el.errorBox.classList.remove("show");
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showError("Tu navegador bloqueó la cámara. Abre este enlace con HTTPS (Cloudflare Tunnel).");
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: {
        facingMode: { ideal: "environment" },
        width: { ideal: 640 },
        height: { ideal: 480 },
      },
      audio: false,
    });
    el.video.srcObject = stream;
    await el.video.play();

    running = true;
    el.startOverlay.classList.add("hidden");
    resizeOverlay();
    connectWS();
  } catch (err) {
    showError("No se pudo acceder a la cámara: " + (err.message || "permiso denegado"));
  }
}

function resizeOverlay() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = el.overlay.clientWidth;
  const h = el.overlay.clientHeight;
  if (!w || !h) return;
  el.overlay.width = Math.round(w * dpr);
  el.overlay.height = Math.round(h * dpr);
  ovCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

function sendNextFrame() {
  if (!ws || ws.readyState !== WebSocket.OPEN || !running) return;
  if (!el.video.videoWidth || !el.video.videoHeight) {
    setTimeout(sendNextFrame, 150);
    return;
  }

  // 384px + JPEG 0.52 reduce ~3x el ancho de banda para soportar 6 teléfonos simultáneos sin lag
  const targetW = 384;
  const ratio = el.video.videoHeight / el.video.videoWidth;
  const targetH = Math.round(targetW * ratio);
  if (offscreen.width !== targetW || offscreen.height !== targetH) {
    offscreen.width = targetW;
    offscreen.height = targetH;
  }

  offCtx.drawImage(el.video, 0, 0, targetW, targetH);
  const jpegB64 = offscreen.toDataURL("image/jpeg", 0.52);

  const captureNow = pendingManualCapture;
  pendingManualCapture = false;
  inFlight = true;

  // Watchdog anti-bloqueo: si un paquete se retrasa o pierde en red móvil, libera y continúa
  if (inFlightWatchdog) clearTimeout(inFlightWatchdog);
  inFlightWatchdog = setTimeout(() => {
    if (!inFlight) return;
    inFlight = false;
    if (running && ws && ws.readyState === WebSocket.OPEN) {
      sendNextFrame();
    }
  }, 3500);

  ws.send(
    JSON.stringify({
      type: "frame",
      image: jpegB64,
      mode,
      capture: captureNow,
    })
  );
}

function drawBoxes(boxes) {
  const cw = el.overlay.clientWidth;
  const ch = el.overlay.clientHeight;
  ovCtx.clearRect(0, 0, cw, ch);

  const vw = el.video.videoWidth;
  const vh = el.video.videoHeight;
  if (!vw || !vh || !boxes || boxes.length === 0) return;

  // Mapeo exacto para video con object-fit: cover
  const scale = Math.max(cw / vw, ch / vh);
  const drawW = vw * scale;
  const drawH = vh * scale;
  const offsetX = (cw - drawW) / 2;
  const offsetY = (ch - drawH) / 2;

  boxes.forEach((b, idx) => {
    const x1 = offsetX + b.x1 * drawW;
    const y1 = offsetY + b.y1 * drawH;
    const x2 = offsetX + b.x2 * drawW;
    const y2 = offsetY + b.y2 * drawH;
    const bw = x2 - x1;
    const bh = y2 - y1;
    const color = b.color || "#A9F32B";

    ovCtx.save();
    ovCtx.strokeStyle = color;
    ovCtx.lineWidth = idx === 0 ? 3 : 2;
    ovCtx.fillStyle = color + "22";
    ovCtx.fillRect(x1, y1, bw, bh);
    ovCtx.strokeRect(x1, y1, bw, bh);

    // Esquinas resaltadas
    const c = Math.max(12, Math.min(24, bw * 0.22, bh * 0.22));
    ovCtx.lineWidth = 4;
    ovCtx.beginPath();
    ovCtx.moveTo(x1, y1 + c); ovCtx.lineTo(x1, y1); ovCtx.lineTo(x1 + c, y1);
    ovCtx.moveTo(x2 - c, y1); ovCtx.lineTo(x2, y1); ovCtx.lineTo(x2, y1 + c);
    ovCtx.moveTo(x1, y2 - c); ovCtx.lineTo(x1, y2); ovCtx.lineTo(x1 + c, y2);
    ovCtx.moveTo(x2 - c, y2); ovCtx.lineTo(x2, y2); ovCtx.lineTo(x2, y2 - c);
    ovCtx.stroke();

    // Etiqueta superior
    const pct = Math.round(b.confidence * 100);
    const label = `${b.bin_short} · ${b.label} ${pct}%`;
    ovCtx.font = "700 12px 'Bricolage Grotesque', 'Plus Jakarta Sans', sans-serif";
    const textW = ovCtx.measureText(label).width;
    const pillX = Math.max(8, Math.min(cw - textW - 22, x1));
    const pillY = Math.max(66, y1 - 26);

    ovCtx.fillStyle = color;
    ovCtx.beginPath();
    ovCtx.roundRect(pillX, pillY, textW + 14, 22, 6);
    ovCtx.fill();

    ovCtx.fillStyle = "#0C2214";
    ovCtx.fillText(label, pillX + 7, pillY + 15);
    ovCtx.restore();
  });
}

function triggerFeedback(event) {
  if (navigator.vibrate) {
    navigator.vibrate([45, 30, 75]);
  }

  el.flashBorder.style.setProperty("--flash-color", event.color);
  el.flashBorder.classList.add("active");
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => el.flashBorder.classList.remove("active"), 700);

  el.toast.style.setProperty("--toast-color", event.color);
  el.toastBin.textContent = `✓ ${event.bin_name.toUpperCase()}`;
  el.toastConf.textContent = `${Math.round(event.confidence * 100)}%`;
  el.toastItem.textContent = `${event.label} → Enviado a banda REBORN`;
  el.toastTip.textContent = event.tip;
  el.toast.classList.add("show");

  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.toast.classList.remove("show"), 3200);
}

function handleInference(msg) {
  if (msg.inference_ms) {
    setConnectionUI("ok", `${Math.round(msg.inference_ms)} ms`);
  }

  drawBoxes(msg.boxes);
  latestTop = msg.top || null;

  // Anillo de progreso en modo automático
  const circumference = 201;
  const progress = mode === "auto" ? Math.max(0, Math.min(1, msg.stability || 0)) : 0;
  el.reticle.style.opacity = mode === "auto" ? "0.9" : "0.25";
  el.reticleProgress.style.strokeDashoffset = String(circumference * (1 - progress));
  if (latestTop) {
    el.reticleProgress.style.stroke = latestTop.color;
  }

  if (latestTop) {
    const pct = Math.round(latestTop.confidence * 100);
    el.liveDot.style.background = latestTop.color;
    el.liveName.textContent = latestTop.label;
    el.liveBin.textContent = `Contenedor: ${latestTop.bin_name}`;
    el.liveConf.textContent = `${pct}%`;

    el.btnCapture.classList.add("ready");
    el.btnCapture.style.setProperty("--active-bin-color", latestTop.color);
    el.btnCapture.textContent =
      mode === "auto" ? "Enviar ahora" : `Clasificar → ${latestTop.bin_short}`;
  } else {
    el.liveDot.style.background = "#64748b";
    el.liveName.textContent = "Apunta a un residuo...";
    el.liveBin.textContent =
      msg.cooldown > 0 ? `Listo en ${msg.cooldown.toFixed(1)} s` : "Buscando objeto con YOLO";
    el.liveConf.textContent = "--";

    el.btnCapture.classList.remove("ready");
    el.btnCapture.textContent = "Sin residuo detectado";
  }

  if (msg.triggered && msg.triggered_event) {
    triggerFeedback(msg.triggered_event);
  }
}

function setMode(newMode) {
  mode = newMode;
  el.btnModeManual.classList.toggle("active", mode === "manual");
  el.btnModeAuto.classList.toggle("active", mode === "auto");
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "mode", mode }));
  }
}

el.btnStart.addEventListener("click", startCamera);
el.btnModeManual.addEventListener("click", () => setMode("manual"));
el.btnModeAuto.addEventListener("click", () => setMode("auto"));

el.btnCapture.addEventListener("click", () => {
  if (!latestTop) return;
  pendingManualCapture = true;
  if (!inFlight) {
    sendNextFrame();
  }
});

window.addEventListener("resize", resizeOverlay);
