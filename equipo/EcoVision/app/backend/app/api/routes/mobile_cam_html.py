from __future__ import annotations

import html
import json


def render_mobile_cam_live_html(
    camera_id: str,
    camera_label: str,
    token: str,
) -> str:
    """
    Self-contained, 100% offline mobile webcam page served directly by FastAPI on the
    exact same HTTPS (:8443) or HTTP (:8000) origin as /ws/camera/ingest/{camera_id}.
    Eliminates mixed-origin certificate issues so Android Chrome and iOS Safari allow
    continuous getUserMedia video over Wi-Fi/Hotspot after a single cert approval.
    """
    safe_cam_id = html.escape(camera_id)
    safe_label = html.escape(camera_label)
    cfg_json = json.dumps(
        {"cameraId": camera_id, "token": token},
        ensure_ascii=False,
    ).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
  <title>EcoVision Webcam Móvil · {safe_label}</title>
  <style>
    :root {{ color-scheme: dark; }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; }}
    body {{ background: radial-gradient(circle at top, #0c261f 0%, #050c0a 70%); color: #f1f5f9; min-height: 100vh; padding: 16px; }}
    .wrap {{ max-width: 500px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px; }}
    .card {{ background: rgba(15, 23, 42, 0.78); border: 1px solid rgba(52, 211, 153, 0.3); border-radius: 20px; padding: 16px; backdrop-filter: blur(8px); }}
    .eyebrow {{ font-family: ui-monospace, monospace; font-size: 11px; font-weight: 800; letter-spacing: 0.08em; text-transform: uppercase; color: #34d399; }}
    .row {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; }}
    h1 {{ font-size: 19px; font-weight: 900; margin-top: 4px; color: #fff; }}
    .badge {{ font-size: 12px; font-weight: 800; padding: 5px 11px; border-radius: 999px; border: 1px solid rgba(255,255,255,0.2); background: rgba(255,255,255,0.08); }}
    .badge.live {{ border-color: rgba(52,211,153,0.6); background: rgba(16,185,129,0.22); color: #a7f3d0; }}
    .badge.err {{ border-color: rgba(251,113,133,0.6); background: rgba(244,63,94,0.2); color: #fecdd3; }}
    .note {{ font-size: 13px; color: #cbd5e1; margin-top: 8px; line-height: 1.4; }}
    .stage {{ position: relative; width: 100%; aspect-ratio: 4/3; background: #020617; border-radius: 20px; overflow: hidden; border: 1px solid rgba(255,255,255,0.16); }}
    video {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .overlay {{ position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; padding: 20px; background: rgba(2,6,23,0.72); gap: 6px; }}
    .overlay.hidden {{ display: none; }}
    .hud {{ position: absolute; top: 10px; left: 10px; padding: 5px 11px; border-radius: 999px; background: rgba(2,6,23,0.82); border: 1px solid rgba(52,211,153,0.5); font-size: 12px; font-weight: 700; color: #a7f3d0; display: none; }}
    .hud.show {{ display: inline-flex; align-items: center; gap: 6px; }}
    .dot {{ width: 8px; height: 8px; border-radius: 50%; background: #34d399; }}
    .controls {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    button, .file-btn {{ border: none; border-radius: 14px; padding: 13px 16px; font-size: 14px; font-weight: 800; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 8px; }}
    .btn-primary {{ flex: 1; background: #10b981; color: #022c22; }}
    .btn-stop {{ flex: 1; background: #f43f5e; color: #fff; }}
    .btn-sec {{ background: rgba(255,255,255,0.1); color: #f8fafc; border: 1px solid rgba(255,255,255,0.18); }}
    .fps-group {{ display: inline-flex; background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.14); border-radius: 12px; padding: 3px; gap: 3px; }}
    .fps-btn {{ padding: 6px 10px; font-size: 12px; border-radius: 9px; background: transparent; color: #cbd5e1; }}
    .fps-btn.active {{ background: #10b981; color: #022c22; }}
    .file-btn {{ width: 100%; background: rgba(16,185,129,0.2); color: #d1fae5; border: 1px solid rgba(52,211,153,0.45); }}
    input[type=file] {{ display: none; }}
    .small {{ font-size: 12px; color: #94a3b8; }}
  </style>
</head>
<body>
  <main class="wrap">
    <header class="card">
      <div class="row">
        <div>
          <div class="eyebrow">EcoVision · Webcam Móvil 100% Local</div>
          <h1>{safe_label} <span class="small">({safe_cam_id})</span></h1>
        </div>
        <span id="badge" class="badge">En espera</span>
      </div>
      <p id="statusNote" class="note">Pulsa Iniciar para transmitir video en vivo al detector Edge AI local.</p>
    </header>

    <section class="stage">
      <video id="video" playsinline muted autoplay></video>
      <div id="overlay" class="overlay">
        <strong id="overlayTitle">Listo para abrir la cámara</strong>
        <span class="small">640×480 recorte central 4:3 · Sin internet</span>
      </div>
      <div id="hud" class="hud"><span class="dot"></span><span id="hudText">0 frames</span></div>
    </section>

    <section id="liveCard" class="card" style="display:flex;flex-direction:column;gap:12px;">
      <div class="controls">
        <button id="toggleBtn" type="button" class="btn-primary">Iniciar transmisión en vivo</button>
        <button id="flipBtn" type="button" class="btn-sec">Trasera</button>
      </div>
      <div class="row">
        <span class="small" style="font-weight:700;color:#cbd5e1;">Velocidad de envío (CPU-safe):</span>
        <div class="fps-group">
          <button type="button" class="fps-btn" data-fps="4">4 FPS</button>
          <button type="button" class="fps-btn active" data-fps="6">6 FPS</button>
          <button type="button" class="fps-btn" data-fps="8">8 FPS</button>
        </div>
      </div>
    </section>

    <section class="card" style="display:flex;flex-direction:column;gap:10px;">
      <strong style="font-size:14px;">Captura instantánea (alternativa foto)</strong>
      <label class="file-btn">
        <span id="photoBtnText">Tomar foto y analizar en Kiosco</span>
        <input id="photoInput" type="file" accept="image/*" capture="environment" />
      </label>
      <p id="photoFeedback" class="small"></p>
    </section>
  </main>

  <script>
  (function() {{
    const CFG = {cfg_json};
    const video = document.getElementById("video");
    const overlay = document.getElementById("overlay");
    const overlayTitle = document.getElementById("overlayTitle");
    const hud = document.getElementById("hud");
    const hudText = document.getElementById("hudText");
    const badge = document.getElementById("badge");
    const statusNote = document.getElementById("statusNote");
    const toggleBtn = document.getElementById("toggleBtn");
    const flipBtn = document.getElementById("flipBtn");
    const photoInput = document.getElementById("photoInput");
    const photoBtnText = document.getElementById("photoBtnText");
    const photoFeedback = document.getElementById("photoFeedback");
    const fpsBtns = Array.from(document.querySelectorAll(".fps-btn"));

    const canvas = document.createElement("canvas");
    canvas.width = 640;
    canvas.height = 480;
    const ctx = canvas.getContext("2d");

    let facingMode = "environment";
    let targetFps = 6;
    let stream = null;
    let ws = null;
    let timer = null;
    let inFlight = false;
    let inFlightSince = 0;
    let framesSent = 0;
    let serverFps = 0;
    let serverState = "idle";
    let streaming = false;

    function setBadge(text, cls) {{
      badge.textContent = text;
      badge.className = "badge" + (cls ? " " + cls : "");
    }}

    function drawCenterCrop4x3(source, srcW, srcH, quality) {{
      return new Promise((resolve) => {{
        const srcRatio = srcW / Math.max(1, srcH);
        const dstRatio = 640 / 480;
        let sx = 0, sy = 0, sw = srcW, sh = srcH;
        if (srcRatio > dstRatio) {{
          sw = srcH * dstRatio;
          sx = (srcW - sw) / 2;
        }} else if (srcRatio < dstRatio) {{
          sh = srcW / dstRatio;
          sy = (srcH - sh) / 2;
        }}
        ctx.drawImage(source, sx, sy, sw, sh, 0, 0, 640, 480);
        canvas.toBlob((blob) => resolve(blob), "image/jpeg", quality);
      }});
    }}

    function restartSendLoop() {{
      if (timer) clearInterval(timer);
      if (!streaming) return;
      const ms = Math.max(110, Math.round(1000 / targetFps));
      timer = setInterval(async () => {{
        if (!ws || ws.readyState !== WebSocket.OPEN || video.readyState < 2) return;
        const now = Date.now();
        if (inFlight && now - inFlightSince < 1200) return;
        inFlight = true;
        inFlightSince = now;
        try {{
          const blob = await drawCenterCrop4x3(video, video.videoWidth || 640, video.videoHeight || 480, 0.72);
          if (!blob || !ws || ws.readyState !== WebSocket.OPEN) {{ inFlight = false; return; }}
          const buf = await blob.arrayBuffer();
          if (ws && ws.readyState === WebSocket.OPEN) {{
            ws.send(buf);
            framesSent += 1;
            hudText.textContent = framesSent + " frames · " + serverFps.toFixed(1) + " FPS · " + serverState;
          }} else {{
            inFlight = false;
          }}
        }} catch (_e) {{
          inFlight = false;
        }}
      }}, ms);
    }}

    function stopAll(noteText) {{
      streaming = false;
      if (timer) {{ clearInterval(timer); timer = null; }}
      if (ws) {{ const s = ws; ws = null; try {{ s.close(); }} catch (_e) {{}} }}
      if (stream) {{
        for (const t of stream.getTracks()) t.stop();
        stream = null;
      }}
      video.srcObject = null;
      inFlight = false;
      overlay.classList.remove("hidden");
      hud.classList.remove("show");
      toggleBtn.textContent = "Iniciar transmisión en vivo";
      toggleBtn.className = "btn-primary";
      if (noteText) statusNote.textContent = noteText;
    }}

    async function startLive() {{
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {{
        setBadge("Requiere HTTPS", "err");
        statusNote.textContent = "Este navegador requiere HTTPS para video continuo. Abre la URL https:// del QR o usa el botón de foto abajo.";
        overlayTitle.textContent = "Usa el enlace HTTPS (:8443) o captura foto";
        return;
      }}
      stopAll();
      setBadge("Conectando", "");
      statusNote.textContent = "Soliciando permiso de cámara y conectando al Kiosco...";
      try {{
        stream = await navigator.mediaDevices.getUserMedia({{
          video: {{ facingMode: {{ ideal: facingMode }}, width: {{ ideal: 640 }}, height: {{ ideal: 480 }} }},
          audio: false
        }});
        video.srcObject = stream;
        await video.play();

        const wsProto = window.location.protocol === "https:" ? "wss:" : "ws:";
        const wsUrl = wsProto + "//" + window.location.host + "/ws/camera/ingest/" + encodeURIComponent(CFG.cameraId) + "?token=" + encodeURIComponent(CFG.token);
        ws = new WebSocket(wsUrl);
        ws.binaryType = "arraybuffer";

        ws.onopen = () => {{
          streaming = true;
          setBadge("En vivo", "live");
          statusNote.textContent = "Transmitiendo en tiempo real al motor Edge AI del Kiosco.";
          overlay.classList.add("hidden");
          hud.classList.add("show");
          toggleBtn.textContent = "Detener transmisión";
          toggleBtn.className = "btn-stop";
          restartSendLoop();
        }};
        ws.onmessage = (ev) => {{
          inFlight = false;
          try {{
            const msg = JSON.parse(String(ev.data));
            if (msg.type === "ack") {{
              if (typeof msg.fps === "number") serverFps = msg.fps;
              if (typeof msg.state === "string") serverState = msg.state;
              hudText.textContent = framesSent + " frames · " + serverFps.toFixed(1) + " FPS · " + serverState;
            }} else if (msg.type === "error" && msg.detail) {{
              statusNote.textContent = msg.detail;
            }}
          }} catch (_e) {{}}
        }};
        ws.onerror = () => {{
          setBadge("Error", "err");
          stopAll("Error de conexión WebSocket con EcoVision.");
        }};
        ws.onclose = (ev) => {{
          if (!ws) return;
          ws = null;
          if (ev.code === 4403) {{
            setBadge("Token inválido", "err");
            stopAll("Cámara eliminada o token vencido. Genera un nuevo QR en el Kiosco.");
          }} else if (ev.code === 4409) {{
            setBadge("Pausada", "err");
            stopAll("La cámara fue pausada desde el Kiosco.");
          }} else {{
            setBadge("Desconectado", "");
            stopAll("Conexión cerrada por el Kiosco.");
          }}
        }};
      }} catch (err) {{
        setBadge("Error", "err");
        stopAll("No se pudo abrir la cámara: " + (err && err.message ? err.message : "permiso denegado"));
      }}
    }}

    toggleBtn.addEventListener("click", () => {{
      if (streaming || ws) {{
        setBadge("En espera", "");
        stopAll("Transmisión detenida.");
      }} else {{
        startLive();
      }}
    }});

    flipBtn.addEventListener("click", () => {{
      facingMode = facingMode === "environment" ? "user" : "environment";
      flipBtn.textContent = facingMode === "environment" ? "Trasera" : "Frontal";
      if (streaming) startLive();
    }});

    fpsBtns.forEach((btn) => {{
      btn.addEventListener("click", () => {{
        targetFps = Number(btn.dataset.fps) || 6;
        fpsBtns.forEach((b) => b.classList.toggle("active", b === btn));
        if (streaming) restartSendLoop();
      }});
    }});

    photoInput.addEventListener("change", async (ev) => {{
      const file = ev.target.files && ev.target.files[0];
      ev.target.value = "";
      if (!file) return;
      photoBtnText.textContent = "Enviando al Kiosco...";
      photoFeedback.textContent = "";
      try {{
        const bmp = await createImageBitmap(file);
        const blob = await drawCenterCrop4x3(bmp, bmp.width, bmp.height, 0.78);
        bmp.close();
        const url = "/api/vision/cameras/" + encodeURIComponent(CFG.cameraId) + "/frame?token=" + encodeURIComponent(CFG.token);
        const res = await fetch(url, {{ method: "POST", headers: {{ "Content-Type": "image/jpeg" }}, body: blob }});
        if (!res.ok) throw new Error("HTTP " + res.status);
        framesSent += 1;
        photoFeedback.textContent = "Foto enviada y analizada en el Kiosco (#" + framesSent + ").";
      }} catch (err) {{
        photoFeedback.textContent = "Error al enviar foto: " + (err && err.message ? err.message : "sin conexión");
      }} finally {{
        photoBtnText.textContent = "Tomar foto y analizar en Kiosco";
      }}
    }});

    window.addEventListener("pagehide", () => stopAll());
  }})();
  </script>
</body>
</html>"""
