"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Camera,
  Check,
  Copy,
  Globe,
  Pause,
  Play,
  Plus,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Star,
  Trash2,
  Usb,
  X,
} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";

import {
  createCamera,
  deleteCamera,
  discoverUsbCameras,
  fetchNetworkInfo,
  getPublicQrOrigin,
  updateCamera,
} from "@/lib/api";
import type {
  CameraSourceType,
  CameraSummaryRead,
  CaptureBackend,
  DiscoveredUsbCamera,
  NetworkInfoResponse,
  VisionMode,
} from "@/types/ecovision";

type AddTab = "usb" | "mobile" | "ip";

interface CameraManagerModalProps {
  open: boolean;
  cameras: CameraSummaryRead[];
  maxActiveCameras: number;
  visionMode: VisionMode;
  onClose: () => void;
  onChanged: () => Promise<void>;
}

const SOURCE_LABELS: Record<CameraSourceType, string> = {
  usb: "USB",
  ip_stream: "IP LAN",
  mobile_push: "Celular QR",
  mock: "Simulador",
};

export function CameraManagerModal({
  open,
  cameras,
  maxActiveCameras,
  visionMode,
  onClose,
  onChanged,
}: CameraManagerModalProps) {
  const [tab, setTab] = useState<AddTab>("mobile");
  const [usbList, setUsbList] = useState<DiscoveredUsbCamera[]>([]);
  const [usbLoading, setUsbLoading] = useState<boolean>(false);
  const [manualUsbIndex, setManualUsbIndex] = useState<string>("1");
  const [manualUsbLabel, setManualUsbLabel] = useState<string>("Cámara USB #1");
  const [manualUsbBackend, setManualUsbBackend] =
    useState<CaptureBackend>("msmf");

  const [mobileLabel, setMobileLabel] = useState<string>("Celular Kiosco");
  const [ipLabel, setIpLabel] = useState<string>("Celular IP LAN");
  const [ipUrl, setIpUrl] = useState<string>("http://192.168.1.50:8080/video");

  const [networkInfo, setNetworkInfo] = useState<NetworkInfoResponse | null>(
    null
  );
  const [selectedOrigin, setSelectedOrigin] = useState<string>("");
  const [qrCameraId, setQrCameraId] = useState<string | null>(null);
  const [copiedUrl, setCopiedUrl] = useState<boolean>(false);

  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const onCloseRef = useRef(onClose);
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const handleDiscoverUsb = useCallback(async () => {
    setUsbLoading(true);
    setError(null);
    try {
      const res = await discoverUsbCameras(6);
      setUsbList(res.cameras);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo escanear las cámaras USB locales."
      );
    } finally {
      setUsbLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    let active = true;
    fetchNetworkInfo()
      .then((info) => {
        if (!active) return;
        setNetworkInfo(info);
        const preferred =
          info.origin_options?.find((o) => o.recommended)?.url ??
          info.suggested_origins[0] ??
          getPublicQrOrigin();
        setSelectedOrigin((prev) => prev || preferred);
      })
      .catch(() => {
        if (!active) return;
        setSelectedOrigin((prev) => prev || getPublicQrOrigin());
      });

    const handleKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") onCloseRef.current();
    };
    window.addEventListener("keydown", handleKey);
    return () => {
      active = false;
      window.removeEventListener("keydown", handleKey);
    };
  }, [open]);

  if (!open) return null;

  const activeCount = cameras.filter((c) => c.enabled).length;
  const qrCamera =
    cameras.find((c) => c.camera_id === qrCameraId) ??
    cameras.find((c) => c.source_type === "mobile_push") ??
    null;

  const originOptions = networkInfo?.origin_options ?? [];
  const resolvedOrigin = (selectedOrigin || getPublicQrOrigin()).replace(
    /\/+$/,
    ""
  );
  const activeOriginOpt = originOptions.find(
    (opt) => opt.url.replace(/\/+$/, "") === resolvedOrigin
  );
  const qrPath = (() => {
    if (!qrCamera?.mobile_cam_path) return "";
    if (
      activeOriginOpt?.path_prefix === "/mobile-cam-live" &&
      qrCamera.ingest_token
    ) {
      return `/mobile-cam-live/${encodeURIComponent(qrCamera.camera_id)}?token=${encodeURIComponent(qrCamera.ingest_token)}`;
    }
    return qrCamera.mobile_cam_path;
  })();
  const qrFullUrl = qrPath ? `${resolvedOrigin}${qrPath}` : "";

  const handleAddUsb = async (
    index: number,
    label: string,
    captureBackend: CaptureBackend = "auto"
  ) => {
    setBusy(true);
    setError(null);
    try {
      await createCamera({
        label: label.trim() || `Cámara USB #${index}`,
        source_type: "usb",
        usb_index: index,
        capture_backend: captureBackend,
        enabled: activeCount < maxActiveCameras,
      });
      await onChanged();
      await handleDiscoverUsb();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "No se pudo agregar la cámara USB."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleCreateMobileCamera = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await createCamera({
        label: mobileLabel.trim() || "Celular Kiosco",
        source_type: "mobile_push",
        enabled: activeCount < maxActiveCameras,
      });
      setQrCameraId(created.camera_id);
      setMobileLabel(`Celular Kiosco ${cameras.length + 1}`);
      await onChanged();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo crear la cámara móvil."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleCreateIpCamera = async () => {
    setBusy(true);
    setError(null);
    try {
      await createCamera({
        label: ipLabel.trim() || "Cámara IP LAN",
        source_type: "ip_stream",
        stream_url: ipUrl.trim(),
        enabled: activeCount < maxActiveCameras,
      });
      await onChanged();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo conectar el stream IP local."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleCreateMockCamera = async () => {
    setBusy(true);
    setError(null);
    try {
      await createCamera({
        label: `Simulador #${cameras.length + 1}`,
        source_type: "mock",
        mock_scenario: "single_pet",
        enabled: activeCount < maxActiveCameras,
      });
      await onChanged();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo crear la cámara simulada."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleToggleEnabled = async (cam: CameraSummaryRead) => {
    setBusy(true);
    setError(null);
    try {
      await updateCamera(cam.camera_id, { enabled: !cam.enabled });
      await onChanged();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo cambiar el estado de la cámara."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleSetPrimary = async (cam: CameraSummaryRead) => {
    setBusy(true);
    setError(null);
    try {
      await updateCamera(cam.camera_id, { set_primary: true });
      await onChanged();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo fijar la cámara principal."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (cam: CameraSummaryRead) => {
    setBusy(true);
    setError(null);
    try {
      await deleteCamera(cam.camera_id);
      if (qrCameraId === cam.camera_id) {
        setQrCameraId(null);
      }
      await onChanged();
      if (cam.source_type === "usb") {
        await handleDiscoverUsb();
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo eliminar la cámara."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleCopyUrl = async () => {
    if (!qrFullUrl) return;
    try {
      await navigator.clipboard.writeText(qrFullUrl);
      setCopiedUrl(true);
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
      copyTimerRef.current = setTimeout(() => setCopiedUrl(false), 1800);
    } catch {
      // Non-blocking
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="camera-manager-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-md"
    >
      <div className="eco-glass-dark-elevated max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-3xl border border-emerald-400/35 p-6 text-slate-100 shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-white/10 pb-4">
          <div>
            <p className="font-mono text-[10px] font-extrabold tracking-wider text-emerald-400 uppercase">
              Multi-Cámara Edge AI · 100% Local ({activeCount}/{maxActiveCameras}{" "}
              activas)
            </p>
            <h2
              id="camera-manager-title"
              className="mt-1 text-xl font-black text-white"
            >
              Gestionar cámaras y conectar celulares
            </h2>
            <p className="mt-1 text-xs text-slate-300">
              Todas las cámaras comparten un único motor ONNX en CPU para cuidar
              el rendimiento local (Regla 10).
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar gestor de cámaras"
            className="rounded-xl border border-white/15 bg-white/8 p-2 text-slate-300 transition hover:bg-white/15 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {error && (
          <div className="mt-4 rounded-xl border border-rose-400/40 bg-rose-500/15 px-4 py-2.5 text-xs font-semibold text-rose-200">
            {error}
          </div>
        )}

        <div className="mt-5 grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left column: active camera roster */}
          <div className="flex flex-col gap-3 lg:col-span-5">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-extrabold text-white">
                Cámaras registradas ({cameras.length})
              </h3>
              {visionMode === "mock" && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleCreateMockCamera()}
                  className="inline-flex items-center gap-1 rounded-lg border border-emerald-400/35 bg-emerald-500/15 px-2.5 py-1 text-[11px] font-bold text-emerald-200 transition hover:bg-emerald-500/25 disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>+ Mock</span>
                </button>
              )}
            </div>

            <div className="space-y-2.5">
              {cameras.map((cam) => {
                const statusColor =
                  cam.status === "connected" || cam.status === "mock"
                    ? "bg-emerald-400"
                    : cam.status === "connecting"
                      ? "bg-amber-400"
                      : "bg-rose-400";
                return (
                  <div
                    key={cam.camera_id}
                    className={`rounded-2xl border p-3.5 transition ${
                      cam.is_primary
                        ? "border-emerald-400/50 bg-emerald-500/10"
                        : "border-white/12 bg-white/5"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span
                            className={`h-2.5 w-2.5 shrink-0 rounded-full ${statusColor}`}
                          />
                          <p className="truncate text-sm font-extrabold text-white">
                            {cam.label}
                          </p>
                        </div>
                        <p className="mt-1 font-mono text-[11px] text-slate-400">
                          {SOURCE_LABELS[cam.source_type]} · {cam.camera_id}
                          {cam.fps > 0 ? ` · ${cam.fps.toFixed(1)} FPS` : ""}
                        </p>
                      </div>
                      {cam.is_primary && (
                        <span className="shrink-0 rounded-md border border-emerald-400/40 bg-emerald-500/20 px-2 py-0.5 text-[10px] font-extrabold text-emerald-200">
                          Principal
                        </span>
                      )}
                    </div>

                    <div className="mt-3 flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleToggleEnabled(cam)}
                        className="inline-flex items-center gap-1 rounded-lg border border-white/12 bg-white/8 px-2.5 py-1 text-[11px] font-bold text-slate-200 transition hover:bg-white/15 disabled:opacity-50"
                      >
                        {cam.enabled ? (
                          <>
                            <Pause className="h-3 w-3" />
                            <span>Pausar</span>
                          </>
                        ) : (
                          <>
                            <Play className="h-3 w-3" />
                            <span>Activar</span>
                          </>
                        )}
                      </button>

                      {!cam.is_primary && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleSetPrimary(cam)}
                          className="inline-flex items-center gap-1 rounded-lg border border-white/12 bg-white/8 px-2.5 py-1 text-[11px] font-bold text-slate-200 transition hover:bg-white/15 disabled:opacity-50"
                        >
                          <Star className="h-3 w-3" />
                          <span>Principal</span>
                        </button>
                      )}

                      {cam.source_type === "mobile_push" && (
                        <button
                          type="button"
                          onClick={() => {
                            setTab("mobile");
                            setQrCameraId(cam.camera_id);
                          }}
                          className="inline-flex items-center gap-1 rounded-lg border border-emerald-400/35 bg-emerald-500/15 px-2.5 py-1 text-[11px] font-bold text-emerald-200 transition hover:bg-emerald-500/25"
                        >
                          <QrCode className="h-3 w-3" />
                          <span>Ver QR</span>
                        </button>
                      )}

                      {cameras.length > 1 && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleDelete(cam)}
                          className="ml-auto inline-flex items-center gap-1 rounded-lg border border-rose-400/30 bg-rose-500/10 px-2 py-1 text-[11px] font-bold text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-50"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Right column: add new source */}
          <div className="flex flex-col gap-4 rounded-2xl border border-white/12 bg-slate-950/50 p-4 lg:col-span-7">
            <div
              role="tablist"
              aria-label="Tipo de fuente de cámara"
              className="grid grid-cols-3 gap-1.5 rounded-xl border border-white/10 bg-white/5 p-1"
            >
              <button
                type="button"
                role="tab"
                aria-selected={tab === "mobile"}
                onClick={() => setTab("mobile")}
                className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-extrabold transition ${
                  tab === "mobile"
                    ? "bg-emerald-500 text-slate-950"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                <Smartphone className="h-3.5 w-3.5" />
                <span>Celular (QR)</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "usb"}
                onClick={() => {
                  setTab("usb");
                  void handleDiscoverUsb();
                }}
                className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-extrabold transition ${
                  tab === "usb"
                    ? "bg-emerald-500 text-slate-950"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                <Usb className="h-3.5 w-3.5" />
                <span>USB / Iriun</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "ip"}
                onClick={() => setTab("ip")}
                className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-extrabold transition ${
                  tab === "ip"
                    ? "bg-emerald-500 text-slate-950"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                <Globe className="h-3.5 w-3.5" />
                <span>App IP / RTSP</span>
              </button>
            </div>

            {/* Tab 1: Mobile Browser QR */}
            {tab === "mobile" && (
              <div className="space-y-4">
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input
                    type="text"
                    value={mobileLabel}
                    onChange={(e) => setMobileLabel(e.target.value)}
                    placeholder="Nombre (ej. Celular Cenital)"
                    maxLength={60}
                    className="flex-1 rounded-xl border border-white/15 bg-white/8 px-3.5 py-2 text-sm text-white placeholder:text-slate-400 focus:border-emerald-400 focus:outline-none"
                  />
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleCreateMobileCamera()}
                    className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-extrabold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
                  >
                    <Plus className="h-4 w-4" />
                    <span>Crear QR para celular</span>
                  </button>
                </div>

                {qrCamera && qrFullUrl ? (
                  <div className="rounded-2xl border border-emerald-400/30 bg-emerald-950/35 p-4">
                    <div className="flex flex-col items-center gap-4 sm:flex-row sm:items-start">
                      <div className="shrink-0 rounded-2xl bg-white p-3 shadow-lg">
                        <QRCodeSVG
                          value={qrFullUrl}
                          size={152}
                          level="M"
                          includeMargin={false}
                        />
                      </div>
                      <div className="min-w-0 flex-1 space-y-2.5">
                        <div>
                          <p className="text-sm font-extrabold text-white">
                            {qrCamera.label}
                          </p>
                          <p className="text-xs text-emerald-200">
                            {qrCamera.status === "connected"
                              ? `Conectado · ${qrCamera.fps.toFixed(1)} FPS`
                              : "Escanea este QR con el celular en el mismo Wi-Fi o hotspot"}
                          </p>
                        </div>

                        {networkInfo &&
                          (originOptions.length > 0 ||
                            networkInfo.suggested_origins.length > 0) && (
                            <div>
                              <label
                                htmlFor="lan-origin-select"
                                className="flex items-center gap-1.5 text-[11px] font-bold text-slate-300"
                              >
                                {networkInfo.https_active && (
                                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                                )}
                                <span>
                                  Dirección de red local (elige Hotspot si tu
                                  Wi-Fi bloquea dispositivos)
                                </span>
                              </label>
                              <select
                                id="lan-origin-select"
                                value={selectedOrigin}
                                onChange={(e) =>
                                  setSelectedOrigin(e.target.value)
                                }
                                className="mt-1 w-full rounded-lg border border-white/15 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-slate-100 focus:border-emerald-400 focus:outline-none"
                              >
                                {originOptions.length > 0 ? (
                                  originOptions.map((opt) => (
                                    <option key={opt.url} value={opt.url}>
                                      {opt.label}
                                    </option>
                                  ))
                                ) : (
                                  <>
                                    {networkInfo.suggested_origins.map(
                                      (orig) => (
                                        <option key={orig} value={orig}>
                                          {orig}
                                        </option>
                                      )
                                    )}
                                    <option value="http://localhost:3000">
                                      http://localhost:3000 (USB adb reverse)
                                    </option>
                                  </>
                                )}
                              </select>
                            </div>
                          )}

                        {networkInfo?.campus_wifi_warning && (
                          <div className="flex items-start gap-2 rounded-xl border border-amber-400/40 bg-amber-500/12 px-3 py-2 text-[11px] leading-relaxed text-amber-100">
                            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-300" />
                            <span>{networkInfo.campus_wifi_warning}</span>
                          </div>
                        )}

                        <div className="flex items-center gap-2">
                          <code className="block flex-1 truncate rounded-lg bg-slate-950/80 px-2.5 py-1.5 font-mono text-[11px] text-emerald-200">
                            {qrFullUrl}
                          </code>
                          <button
                            type="button"
                            onClick={() => void handleCopyUrl()}
                            className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-white/15 bg-white/10 px-2.5 py-1.5 text-xs font-bold text-white transition hover:bg-white/20"
                          >
                            {copiedUrl ? (
                              <Check className="h-3.5 w-3.5 text-emerald-400" />
                            ) : (
                              <Copy className="h-3.5 w-3.5" />
                            )}
                            <span>{copiedUrl ? "Copiado" : "Copiar"}</span>
                          </button>
                        </div>

                        <p className="text-[11px] leading-relaxed text-slate-300">
                          {networkInfo?.https_recommended_note ??
                            "En Wi-Fi HTTP el celular funciona con captura instantánea; con USB adb reverse o HTTPS local transmite video en vivo continuo."}
                        </p>
                      </div>
                    </div>
                  </div>
                ) : (
                  <p className="rounded-xl border border-white/10 bg-white/5 p-4 text-xs text-slate-300">
                    Crea una cámara móvil para generar un código QR 100% local y
                    emparejar tu celular sin instalar aplicaciones externas.
                  </p>
                )}
              </div>
            )}

            {/* Tab 2: Local USB Webcams */}
            {tab === "usb" && (
              <div className="space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs text-slate-300">
                    Detecta al instante webcams USB y cámaras virtuales (Iriun
                    Webcam, OBS, DroidCam) por Windows Media Foundation sin
                    pantalla negra.
                  </p>
                  <button
                    type="button"
                    disabled={usbLoading}
                    onClick={() => void handleDiscoverUsb()}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-emerald-400/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-bold text-emerald-200 transition hover:bg-emerald-500/25 disabled:opacity-50"
                  >
                    <RefreshCw
                      className={`h-3.5 w-3.5 ${usbLoading ? "animate-spin" : ""}`}
                    />
                    <span>Buscar cámaras</span>
                  </button>
                </div>

                {usbList.length > 0 ? (
                  <div className="space-y-2">
                    {usbList.map((usb) => (
                      <div
                        key={`${usb.backend ?? "auto"}-${usb.index}`}
                        className="flex items-center justify-between gap-3 rounded-xl border border-white/12 bg-white/5 px-3.5 py-2.5"
                      >
                        <div className="flex min-w-0 items-center gap-2.5">
                          <Camera className="h-4 w-4 shrink-0 text-emerald-400" />
                          <div className="min-w-0">
                            <p className="truncate text-xs font-extrabold text-white">
                              {usb.label}
                            </p>
                            <p className="font-mono text-[11px] text-slate-400">
                              Índice {usb.index} ·{" "}
                              {(usb.backend ?? "auto").toUpperCase()}
                              {usb.is_virtual ? " · Virtual/App" : " · Física"}
                              {usb.resolution ? ` · ${usb.resolution}` : ""}
                            </p>
                          </div>
                        </div>
                        {usb.in_use ? (
                          <span className="shrink-0 rounded-md bg-white/10 px-2.5 py-1 text-[11px] font-bold text-slate-300">
                            Ya registrada
                          </span>
                        ) : (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              void handleAddUsb(
                                usb.index,
                                usb.label,
                                usb.backend ?? "msmf"
                              )
                            }
                            className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-extrabold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
                          >
                            <Plus className="h-3.5 w-3.5" />
                            <span>Conectar</span>
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="rounded-xl border border-white/10 bg-white/5 p-3 text-xs text-slate-400">
                    {usbLoading
                      ? "Buscando cámaras USB y virtuales (Iriun)..."
                      : "Presiona 'Buscar cámaras' o agrega un índice manualmente abajo."}
                  </p>
                )}

                <div className="grid grid-cols-1 gap-2 border-t border-white/10 pt-3 sm:grid-cols-12">
                  <input
                    type="number"
                    min={0}
                    max={16}
                    value={manualUsbIndex}
                    onChange={(e) => setManualUsbIndex(e.target.value)}
                    aria-label="Índice USB"
                    className="rounded-xl border border-white/15 bg-white/8 px-3 py-2 text-xs text-white sm:col-span-2"
                  />
                  <select
                    value={manualUsbBackend}
                    onChange={(e) =>
                      setManualUsbBackend(e.target.value as CaptureBackend)
                    }
                    aria-label="Motor de captura"
                    className="rounded-xl border border-white/15 bg-slate-900 px-2 py-2 font-mono text-xs text-white sm:col-span-3"
                  >
                    <option value="msmf">MSMF (Iriun)</option>
                    <option value="dshow">DSHOW</option>
                    <option value="auto">AUTO</option>
                  </select>
                  <input
                    type="text"
                    value={manualUsbLabel}
                    onChange={(e) => setManualUsbLabel(e.target.value)}
                    placeholder="Nombre de cámara"
                    className="rounded-xl border border-white/15 bg-white/8 px-3 py-2 text-xs text-white sm:col-span-4"
                  />
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void handleAddUsb(
                        Number.parseInt(manualUsbIndex, 10) || 0,
                        manualUsbLabel,
                        manualUsbBackend
                      )
                    }
                    className="rounded-xl bg-white/15 px-3 py-2 text-xs font-bold text-white transition hover:bg-white/25 sm:col-span-3"
                  >
                    Agregar índice
                  </button>
                </div>
              </div>
            )}

            {/* Tab 3: Local IP / RTSP stream (IP Webcam / DroidCam) */}
            {tab === "ip" && (
              <div className="space-y-3">
                <p className="text-xs text-slate-300">
                  Conecta un celular en la misma Wi-Fi usando una app local de
                  cámara IP (MJPEG o RTSP). Solo se permiten direcciones de red
                  local (Reglas 8 y 13).
                </p>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setIpLabel("Celular IP Webcam");
                      setIpUrl("http://192.168.1.50:8080/video");
                    }}
                    className="rounded-lg border border-white/15 bg-white/8 px-2.5 py-1 text-[11px] font-bold text-slate-200 hover:bg-white/15"
                  >
                    Plantilla IP Webcam (:8080/video)
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setIpLabel("Celular DroidCam");
                      setIpUrl("http://192.168.1.50:4747/video");
                    }}
                    className="rounded-lg border border-white/15 bg-white/8 px-2.5 py-1 text-[11px] font-bold text-slate-200 hover:bg-white/15"
                  >
                    Plantilla DroidCam (:4747/video)
                  </button>
                </div>
                <div className="space-y-2">
                  <input
                    type="text"
                    value={ipLabel}
                    onChange={(e) => setIpLabel(e.target.value)}
                    placeholder="Nombre de cámara"
                    className="w-full rounded-xl border border-white/15 bg-white/8 px-3.5 py-2 text-sm text-white placeholder:text-slate-400 focus:border-emerald-400 focus:outline-none"
                  />
                  <input
                    type="url"
                    value={ipUrl}
                    onChange={(e) => setIpUrl(e.target.value)}
                    placeholder="http://192.168.x.x:8080/video o rtsp://..."
                    className="w-full rounded-xl border border-white/15 bg-white/8 px-3.5 py-2 font-mono text-xs text-white placeholder:text-slate-400 focus:border-emerald-400 focus:outline-none"
                  />
                </div>
                <button
                  type="button"
                  disabled={busy || !ipUrl.trim()}
                  onClick={() => void handleCreateIpCamera()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-extrabold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
                >
                  <Plus className="h-4 w-4" />
                  <span>Conectar cámara IP local</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
