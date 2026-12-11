"use client";

import { useEffect, useRef, useState } from "react";
import {
  Camera,
  CameraOff,
  CheckCircle2,
  Globe,
  RefreshCw,
  ScanLine,
  Smartphone,
  Usb,
  WifiOff,
} from "lucide-react";

import { getVisionStreamUrl } from "@/lib/api";
import type { SocketConnectionStatus } from "@/lib/ws";
import type {
  BinShape,
  CameraSourceType,
  ConfirmationFlash,
  DetectionState,
  RoiBox,
  ScanMode,
  TrackedDetection,
  WasteCategoryId,
  WasteCategoryRule,
} from "@/types/ecovision";

interface VideoOverlayCanvasProps {
  detections: TrackedDetection[];
  state: DetectionState;
  categoryMap: Partial<Record<WasteCategoryId, WasteCategoryRule>>;
  connectionStatus?: SocketConnectionStatus;
  usingHttpFallback?: boolean;
  fps?: number;
  roiBox?: RoiBox | null;
  scanMode?: ScanMode;
  confirmationFlash?: ConfirmationFlash | null;
  cameraId?: string | null;
  cameraLabel?: string | null;
  sourceType?: CameraSourceType;
  compact?: boolean;
  isSelected?: boolean;
  onSelect?: () => void;
}

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return `rgba(15, 23, 42, ${alpha})`;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function drawShapeGlyph(
  ctx: CanvasRenderingContext2D,
  shape: BinShape,
  cx: number,
  cy: number,
  r: number,
  strokeColor: string
) {
  ctx.save();
  ctx.strokeStyle = strokeColor;
  ctx.lineWidth = 2;
  ctx.beginPath();
  if (shape === "circle") {
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.stroke();
  } else if (shape === "triangle") {
    ctx.moveTo(cx, cy - r);
    ctx.lineTo(cx + r, cy + r);
    ctx.lineTo(cx - r, cy + r);
    ctx.closePath();
    ctx.stroke();
  } else if (shape === "square") {
    ctx.strokeRect(cx - r, cy - r, r * 2, r * 2);
  } else if (shape === "hexagon") {
    for (let i = 0; i < 6; i++) {
      const angle = (Math.PI / 3) * i - Math.PI / 2;
      const px = cx + r * Math.cos(angle);
      const py = cy + r * Math.sin(angle);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.stroke();
  } else if (shape === "diamond") {
    ctx.moveTo(cx, cy - r);
    ctx.lineTo(cx + r, cy);
    ctx.lineTo(cx, cy + r);
    ctx.lineTo(cx - r, cy);
    ctx.closePath();
    ctx.stroke();
  }
  ctx.restore();
}

function drawCornerBrackets(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  color: string
) {
  const len = Math.max(10, Math.min(24, w * 0.22, h * 0.22));
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = 5;
  ctx.lineCap = "round";
  ctx.beginPath();
  // Top-left
  ctx.moveTo(x, y + len);
  ctx.lineTo(x, y);
  ctx.lineTo(x + len, y);
  // Top-right
  ctx.moveTo(x + w - len, y);
  ctx.lineTo(x + w, y);
  ctx.lineTo(x + w, y + len);
  // Bottom-right
  ctx.moveTo(x + w, y + h - len);
  ctx.lineTo(x + w, y + h);
  ctx.lineTo(x + w - len, y + h);
  // Bottom-left
  ctx.moveTo(x + len, y + h);
  ctx.lineTo(x, y + h);
  ctx.lineTo(x, y + h - len);
  ctx.stroke();
  ctx.restore();
}

export function VideoOverlayCanvas({
  detections,
  state,
  categoryMap,
  connectionStatus = "connected",
  usingHttpFallback = false,
  fps = 0,
  roiBox = null,
  scanMode = "single",
  confirmationFlash = null,
  cameraId = null,
  cameraLabel = null,
  sourceType,
  compact = false,
  isSelected = false,
  onSelect,
}: VideoOverlayCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [streamNonce, setStreamNonce] = useState<number>(0);
  const [streamFailed, setStreamFailed] = useState<boolean>(false);
  const [size, setSize] = useState<{ width: number; height: number }>({
    width: 640,
    height: 480,
  });

  useEffect(() => {
    const node = containerRef.current;
    if (!node) return;
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      const { width, height } = entry.contentRect;
      if (width > 0 && height > 0) {
        setSize({ width, height });
      }
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!streamFailed) return;
    const timer = setTimeout(() => {
      setStreamFailed(false);
      setStreamNonce((n) => n + 1);
    }, 3000);
    return () => clearTimeout(timer);
  }, [streamFailed]);

  // Resize backing canvas buffer ONLY when container layout changes (avoids GPU/CPU reallocation per frame)
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.round(size.width));
    const height = Math.max(1, Math.round(size.height));
    const targetW = Math.round(width * dpr);
    const targetH = Math.round(height * dpr);
    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }
  }, [size]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.round(size.width));
    const height = Math.max(1, Math.round(size.height));

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    // Draw Active Scan Zone (ROI) reticle + soft dimmed periphery
    if (roiBox) {
      const rx1 = Math.round(roiBox[0] * width);
      const ry1 = Math.round(roiBox[1] * height);
      const rx2 = Math.round(roiBox[2] * width);
      const ry2 = Math.round(roiBox[3] * height);
      const rw = Math.max(12, rx2 - rx1);
      const rh = Math.max(12, ry2 - ry1);

      ctx.save();
      ctx.fillStyle = "rgba(9, 14, 23, 0.42)";
      ctx.fillRect(0, 0, width, ry1);
      ctx.fillRect(0, ry2, width, Math.max(0, height - ry2));
      ctx.fillRect(0, ry1, rx1, rh);
      ctx.fillRect(rx2, ry1, Math.max(0, width - rx2), rh);

      const roiActive = detections.length > 0 || confirmationFlash !== null;
      const roiColor =
        confirmationFlash !== null
          ? "#10B981"
          : roiActive
            ? "rgba(52, 211, 153, 0.85)"
            : "rgba(226, 232, 240, 0.55)";

      ctx.strokeStyle = "rgba(255, 255, 255, 0.22)";
      ctx.lineWidth = 1.25;
      ctx.setLineDash([6, 6]);
      ctx.strokeRect(rx1, ry1, rw, rh);
      ctx.setLineDash([]);

      // Reticle corner ticks on the Scan Zone
      const tick = Math.min(26, rw * 0.12, rh * 0.12);
      ctx.strokeStyle = roiColor;
      ctx.lineWidth = 3;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(rx1, ry1 + tick);
      ctx.lineTo(rx1, ry1);
      ctx.lineTo(rx1 + tick, ry1);
      ctx.moveTo(rx2 - tick, ry1);
      ctx.lineTo(rx2, ry1);
      ctx.lineTo(rx2, ry1 + tick);
      ctx.moveTo(rx2, ry2 - tick);
      ctx.lineTo(rx2, ry2);
      ctx.lineTo(rx2 - tick, ry2);
      ctx.moveTo(rx1 + tick, ry2);
      ctx.lineTo(rx1, ry2);
      ctx.lineTo(rx1, ry2 - tick);
      ctx.stroke();

      // Compact ROI label tag at bottom-right inside scan zone
      const zoneLabel =
        scanMode === "single"
          ? "ZONA DE ESCANEO · 1 OBJETO"
          : "ZONA DE ESCANEO · MULTI-OBJETO";
      ctx.font = '700 10px ui-monospace, SFMono-Regular, Menlo, monospace';
      const zW = ctx.measureText(zoneLabel).width + 16;
      const zH = 20;
      const zX = Math.max(rx1 + 8, rx2 - zW - 8);
      const zY = Math.max(ry1 + 6, ry2 - zH - 8);
      ctx.fillStyle = "rgba(9, 14, 23, 0.72)";
      ctx.beginPath();
      ctx.roundRect(zX, zY, zW, zH, 6);
      ctx.fill();
      ctx.fillStyle = roiActive ? "#6EE7B7" : "#CBD5E1";
      ctx.textBaseline = "middle";
      ctx.fillText(zoneLabel, zX + 8, zY + zH / 2 + 0.5);
      ctx.restore();
    }

    const placedPills: Array<{ x1: number; y1: number; x2: number; y2: number }> = [];

    for (const det of detections) {
      const rule = categoryMap[det.category_id];
      const strokeHex = det.is_low_confidence
        ? "#D97706"
        : (rule?.accessibility.color_hex ?? "#0F172A");
      const textOnColor = det.is_low_confidence
        ? "#FFFFFF"
        : (rule?.accessibility.text_on_color_hex ?? "#FFFFFF");

      const x1 = det.bbox.x1 * width;
      const y1 = det.bbox.y1 * height;
      const boxW = Math.max(12, (det.bbox.x2 - det.bbox.x1) * width);
      const boxH = Math.max(12, (det.bbox.y2 - det.bbox.y1) * height);

      // Subtle translucent highlight inside bounding box
      ctx.save();
      ctx.fillStyle = hexToRgba(strokeHex, det.is_low_confidence ? 0.14 : 0.12);
      ctx.fillRect(x1, y1, boxW, boxH);
      ctx.restore();

      // Bounding box frame
      ctx.save();
      ctx.strokeStyle = strokeHex;
      ctx.lineWidth = det.is_low_confidence ? 3 : 3.5;
      if (det.is_low_confidence) {
        ctx.setLineDash([8, 6]);
      }
      ctx.strokeRect(x1, y1, boxW, boxH);
      ctx.restore();

      // Viewfinder corner brackets for immediate visibility on live video
      if (!det.is_low_confidence) {
        drawCornerBrackets(ctx, x1, y1, boxW, boxH, strokeHex);
      }

      // Label pill (#1 + shape + specific Spanish item + confidence % + Eco-Points)
      const itemLabelRaw =
        det.detected_item_es?.trim() || rule?.short_label || det.category_id;
      const shortItem =
        itemLabelRaw.length > 26
          ? `${itemLabelRaw.slice(0, 25)}…`
          : itemLabelRaw;
      const ptsSuffix =
        rule && !det.is_low_confidence ? ` · +${rule.metrics.eco_points} pts` : "";
      const labelText = det.is_low_confidence
        ? `#${det.display_index} Dudoso: ${shortItem} (${Math.round(det.confidence * 100)}%)`
        : `#${det.display_index} ${shortItem} · ${Math.round(det.confidence * 100)}%${ptsSuffix}`;

      ctx.save();
      ctx.font = '700 13px system-ui, -apple-system, "Segoe UI", sans-serif';
      const textWidth = ctx.measureText(labelText).width;
      const pillW = Math.min(
        width - 8,
        textWidth + (rule && !det.is_low_confidence ? 38 : 20)
      );
      const pillH = 28;
      const pillX = Math.min(Math.max(4, x1), width - pillW - 4);
      let pillY = y1 >= pillH + 6 ? y1 - pillH - 4 : y1 + 4;
      for (const prev of placedPills) {
        const horizOverlap = pillX < prev.x2 + 4 && pillX + pillW > prev.x1 - 4;
        const vertOverlap = pillY < prev.y2 + 4 && pillY + pillH > prev.y1 - 4;
        if (horizOverlap && vertOverlap) {
          pillY = Math.min(height - pillH - 4, y1 + 8);
        }
      }
      placedPills.push({
        x1: pillX,
        y1: pillY,
        x2: pillX + pillW,
        y2: pillY + pillH,
      });

      ctx.fillStyle = strokeHex;
      ctx.beginPath();
      ctx.roundRect(pillX, pillY, pillW, pillH, 7);
      ctx.fill();

      let textOffsetX = pillX + 10;
      if (rule && !det.is_low_confidence) {
        drawShapeGlyph(
          ctx,
          rule.accessibility.shape,
          pillX + 16,
          pillY + pillH / 2,
          6,
          textOnColor
        );
        textOffsetX = pillX + 28;
      }

      ctx.fillStyle = textOnColor;
      ctx.textBaseline = "middle";
      ctx.fillText(labelText, textOffsetX, pillY + pillH / 2 + 0.5);
      ctx.restore();

      // Bottom stabilization progress track (<= 0.5s conveyor fast lock)
      if (!det.is_low_confidence) {
        const barH = 8;
        const barY = Math.min(height - barH - 2, y1 + boxH - barH);
        ctx.save();
        ctx.fillStyle = "rgba(15, 23, 42, 0.65)";
        ctx.fillRect(x1, barY, boxW, barH);
        ctx.fillStyle =
          det.status === "confirmed" || det.status === "cooldown"
            ? "#10B981"
            : strokeHex;
        ctx.fillRect(x1, barY, boxW * det.stabilization_progress, barH);
        ctx.restore();
      }
    }
  }, [detections, categoryMap, size, roiBox, scanMode, confirmationFlash]);

  const streamUrl = `${getVisionStreamUrl(cameraId)}?s=${streamNonce}`;
  const isDisconnected =
    connectionStatus !== "connected" && !usingHttpFallback;
  const confidentCount = detections.filter((d) => !d.is_low_confidence).length;

  return (
    <div
      ref={containerRef}
      onClick={onSelect}
      role={onSelect ? "button" : undefined}
      tabIndex={onSelect ? 0 : undefined}
      onKeyDown={
        onSelect
          ? (ev) => {
              if (ev.key === "Enter" || ev.key === " ") {
                ev.preventDefault();
                onSelect();
              }
            }
          : undefined
      }
      className={`relative aspect-[4/3] w-full overflow-hidden rounded-3xl border bg-slate-950 shadow-2xl shadow-black/60 transition ${
        isSelected
          ? "border-emerald-400/80 ring-2 ring-emerald-400/50"
          : "border-white/15 ring-1 ring-white/5"
      } ${onSelect ? "cursor-pointer hover:border-emerald-400/60" : ""}`}
    >
      {!streamFailed ? (
        /* eslint-disable-next-line @next/next/no-img-element -- MJPEG multipart stream requires native img element */
        <img
          key={`${cameraId ?? "primary"}_${streamNonce}`}
          src={streamUrl}
          alt={
            cameraLabel
              ? `Vista en vivo: ${cameraLabel}`
              : "Vista en vivo de la cámara EcoVision"
          }
          className="h-full w-full object-fill select-none"
          onError={() => setStreamFailed(true)}
        />
      ) : (
        <div className="flex h-full w-full flex-col items-center justify-center gap-3 p-6 text-center text-slate-200">
          <CameraOff className="h-10 w-10 text-amber-400" />
          <p className="text-base font-semibold">
            Esperando señal de video local
          </p>
          <p className="max-w-xs text-xs text-slate-400">
            Verificando conexión con el motor de visión en puerto 8000. Reintento
            automático en curso.
          </p>
          <button
            type="button"
            onClick={() => {
              setStreamFailed(false);
              setStreamNonce((n) => n + 1);
            }}
            className="inline-flex items-center gap-2 rounded-lg bg-white/10 px-4 py-2 text-xs font-semibold text-white transition hover:bg-white/20"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Reintentar video</span>
          </button>
        </div>
      )}

      <canvas
        ref={canvasRef}
        aria-label="Superposición de detecciones en tiempo real"
        className="pointer-events-none absolute inset-0 h-full w-full"
      />

      {/* Live Camera Detection HUD Badge */}
      <div className="pointer-events-none absolute top-3 left-3 flex flex-wrap items-center gap-2">
        {isDisconnected ? (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-400/70 bg-slate-950/85 px-3 py-1 text-xs font-bold text-amber-300 backdrop-blur-xs">
            <WifiOff className="h-3.5 w-3.5" />
            <span>Reconectando telemetría en vivo...</span>
          </span>
        ) : state === "camera_error" ? (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-400/70 bg-slate-950/85 px-3 py-1 text-xs font-bold text-amber-300">
            <CameraOff className="h-3.5 w-3.5" />
            <span>Cámara sin señal</span>
          </span>
        ) : detections.length > 0 ? (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/70 bg-slate-950/85 px-3 py-1 text-xs font-bold text-emerald-300 tabular-nums backdrop-blur-xs">
            <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
            <span>
              {confidentCount > 0
                ? `${confidentCount} ${confidentCount === 1 ? "residuo detectado" : "residuos detectados"}`
                : "Objeto dudoso (<60%)"}
              {state === "stabilizing" ? " · Confirmando..." : ""}
              {state === "confirmed" || state === "cooldown"
                ? " · ¡Objeto guardado!"
                : ""}
            </span>
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-slate-950/75 px-3 py-1 text-xs font-semibold text-slate-100 tabular-nums backdrop-blur-xs">
            <ScanLine className="h-3.5 w-3.5 text-emerald-400" />
            <span>
              Escaneando cámara
              {fps > 0 ? ` · ${fps.toFixed(1)} FPS` : ""}
              {usingHttpFallback ? " (HTTP)" : ""}
            </span>
          </span>
        )}
      </div>

      {/* Top-right Camera Identity Badge */}
      {cameraLabel && (
        <div className="pointer-events-none absolute top-3 right-3">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-slate-950/80 px-2.5 py-1 text-[11px] font-bold text-slate-100 backdrop-blur-xs">
            {sourceType === "mobile_push" ? (
              <Smartphone className="h-3 w-3 text-emerald-400" />
            ) : sourceType === "ip_stream" ? (
              <Globe className="h-3 w-3 text-sky-400" />
            ) : sourceType === "usb" ? (
              <Usb className="h-3 w-3 text-emerald-300" />
            ) : (
              <Camera className="h-3 w-3 text-slate-300" />
            )}
            <span className={compact ? "max-w-[130px] truncate" : ""}>
              {cameraLabel}
            </span>
          </span>
        </div>
      )}

      {confirmationFlash && !compact && (
        <div
          role="status"
          aria-live="polite"
          className="pointer-events-none absolute inset-x-4 bottom-4 flex justify-center"
        >
          <div className="inline-flex items-center gap-4 rounded-2xl border-2 border-emerald-200 bg-emerald-600/95 px-6 py-3 text-white shadow-xl shadow-emerald-950/70 backdrop-blur-md">
            <CheckCircle2 className="h-9 w-9 shrink-0 text-emerald-100" />
            <div className="text-left leading-tight">
              <p className="text-3xl font-black tabular-nums sm:text-4xl">
                +{confirmationFlash.points} Eco-Puntos
              </p>
              <p className="mt-0.5 text-sm font-bold text-emerald-50">
                {confirmationFlash.itemsCount > 1
                  ? "Objetos guardados"
                  : "Objeto guardado"}{" "}
                · {confirmationFlash.title}
              </p>
            </div>
          </div>
        </div>
      )}

      {state === "camera_error" && (
        <div className="absolute inset-x-4 bottom-4 rounded-xl border border-amber-400/60 bg-slate-950/90 px-4 py-3 text-xs text-amber-200">
          Cámara física no disponible. Conecta una webcam USB o activa{" "}
          <code className="font-mono text-amber-100">VISION_MOCK_MODE=true</code>.
        </div>
      )}
    </div>
  );
}
