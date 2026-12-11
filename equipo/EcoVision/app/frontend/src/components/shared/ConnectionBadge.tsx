import { AlertTriangle, Cpu, RefreshCw, Wifi, WifiOff } from "lucide-react";

import type { SocketConnectionStatus } from "@/lib/ws";
import type { DetectionState, VisionMode } from "@/types/ecovision";

interface ConnectionBadgeProps {
  connectionStatus: SocketConnectionStatus;
  visionMode: VisionMode;
  detectionState?: DetectionState;
  fps?: number;
  theme?: "light" | "dark";
}

const VISION_MODE_LABELS: Record<VisionMode, string> = {
  not_initialized: "Sin motor",
  hybrid_onnx: "IA Híbrida ONNX",
  open_vocab_onnx: "YOLO Open-Vocab",
  yolo_onnx: "YOLO ONNX",
  yolo_cpu: "YOLO CPU",
  coco_fallback: "COCO Base",
  mock: "Modo Simulador",
};

export function ConnectionBadge({
  connectionStatus,
  visionMode,
  detectionState,
  fps,
  theme = "light",
}: ConnectionBadgeProps) {
  const isCameraError = detectionState === "camera_error";
  const isDark = theme === "dark";

  let statusClass = isDark
    ? "border-emerald-400/35 bg-emerald-500/15 text-emerald-200"
    : "border-emerald-200 bg-emerald-50/90 text-emerald-900";
  let statusText = "En vivo";
  let StatusIcon = Wifi;

  if (connectionStatus === "reconnecting" || connectionStatus === "connecting") {
    statusClass = isDark
      ? "border-amber-400/40 bg-amber-500/15 text-amber-200"
      : "border-amber-200 bg-amber-50/90 text-amber-900";
    statusText =
      connectionStatus === "connecting" ? "Conectando" : "Reconectando";
    StatusIcon = RefreshCw;
  } else if (connectionStatus === "disconnected") {
    statusClass = isDark
      ? "border-rose-400/40 bg-rose-500/15 text-rose-200"
      : "border-rose-200 bg-rose-50/90 text-rose-900";
    statusText = "Desconectado";
    StatusIcon = WifiOff;
  } else if (isCameraError) {
    statusClass = isDark
      ? "border-amber-400/45 bg-amber-500/20 text-amber-100"
      : "border-amber-300 bg-amber-100/90 text-amber-950";
    statusText = "Cámara sin señal";
    StatusIcon = AlertTriangle;
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span
        className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold backdrop-blur-md ${statusClass}`}
      >
        <StatusIcon
          className={`h-3.5 w-3.5 ${
            connectionStatus === "reconnecting" ||
            connectionStatus === "connecting"
              ? "animate-spin"
              : ""
          }`}
        />
        <span>{statusText}</span>
      </span>

      <span
        className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold tabular-nums backdrop-blur-md ${
          isDark
            ? "border-white/15 bg-white/8 text-slate-200"
            : "border-slate-200/80 bg-white/75 text-slate-700"
        }`}
      >
        <Cpu
          className={`h-3.5 w-3.5 ${
            isDark ? "text-emerald-400" : "text-slate-500"
          }`}
        />
        <span>{VISION_MODE_LABELS[visionMode]}</span>
        {typeof fps === "number" && fps > 0 && (
          <span className={isDark ? "text-slate-400" : "text-slate-500"}>
            {fps.toFixed(1)} FPS
          </span>
        )}
      </span>
    </div>
  );
}
