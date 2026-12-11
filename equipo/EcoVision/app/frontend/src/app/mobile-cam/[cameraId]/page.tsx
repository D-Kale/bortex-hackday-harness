"use client";

import {
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type ChangeEvent,
} from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  FlipHorizontal2,
  Play,
  RefreshCw,
  ShieldAlert,
  Square,
  Upload,
  Wifi,
} from "lucide-react";

import { getWsBaseUrl, uploadMobileCameraFrame } from "@/lib/api";

type StreamStatus = "idle" | "connecting" | "streaming" | "error";

function resizeImageToJpegBlob(
  source: CanvasImageSource,
  srcW: number,
  srcH: number,
  targetW = 640,
  targetH = 480,
  quality = 0.72
): Promise<Blob | null> {
  return new Promise((resolve) => {
    const canvas = document.createElement("canvas");
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      resolve(null);
      return;
    }

    // Center-crop to 4:3 so objects are never stretched
    const srcRatio = srcW / Math.max(1, srcH);
    const dstRatio = targetW / targetH;
    let sx = 0;
    let sy = 0;
    let sw = srcW;
    let sh = srcH;
    if (srcRatio > dstRatio) {
      sw = srcH * dstRatio;
      sx = (srcW - sw) / 2;
    } else if (srcRatio < dstRatio) {
      sh = srcW / dstRatio;
      sy = (srcH - sh) / 2;
    }

    ctx.drawImage(source, sx, sy, sw, sh, 0, 0, targetW, targetH);
    canvas.toBlob((blob) => resolve(blob), "image/jpeg", quality);
  });
}

function MobileCamContent() {
  const params = useParams<{ cameraId: string }>();
  const searchParams = useSearchParams();
  const cameraId = typeof params?.cameraId === "string" ? params.cameraId : "";
  const token = searchParams.get("token") ?? "";

  const [facingMode, setFacingMode] = useState<"environment" | "user">(
    "environment"
  );
  const [targetFps, setTargetFps] = useState<number>(6);
  const [status, setStatus] = useState<StreamStatus>("idle");
  const [statusNote, setStatusNote] = useState<string>(
    "Listo para transmitir al Kiosco local."
  );
  const [serverFps, setServerFps] = useState<number>(0);
  const [serverState, setServerState] = useState<string>("idle");
  const [framesSent, setFramesSent] = useState<number>(0);
  const [uploadingPhoto, setUploadingPhoto] = useState<boolean>(false);
  const [photoFeedback, setPhotoFeedback] = useState<string | null>(null);
  const [liveDisabledByRuntime, setLiveDisabledByRuntime] =
    useState<boolean>(false);
  const browserLiveSupported = useSyncExternalStore(
    () => () => {},
    () =>
      typeof navigator !== "undefined" &&
      Boolean(navigator.mediaDevices?.getUserMedia),
    () => true
  );
  const liveSupported = browserLiveSupported && !liveDisabledByRuntime;

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const attemptIdRef = useRef<number>(0);
  const hasErrorRef = useRef<boolean>(false);
  const inFlightRef = useRef<boolean>(false);
  const inFlightSinceRef = useRef<number>(0);

  const releaseMediaTracks = useCallback(() => {
    if (streamRef.current !== null) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }, []);

  const stopStreaming = useCallback(() => {
    attemptIdRef.current += 1;
    hasErrorRef.current = false;
    if (wsRef.current !== null) {
      const ws = wsRef.current;
      wsRef.current = null;
      try {
        ws.close();
      } catch {
        // ignore close errors
      }
    }
    releaseMediaTracks();
    inFlightRef.current = false;
    setStatus("idle");
    setStatusNote("Transmisión detenida.");
  }, [releaseMediaTracks]);

  useEffect(() => {
    return () => {
      stopStreaming();
    };
  }, [stopStreaming]);

  // Reactive frame-send loop so live FPS changes take effect immediately
  useEffect(() => {
    if (status !== "streaming") return;
    const intervalMs = Math.max(110, Math.round(1000 / targetFps));
    const timer = setInterval(() => {
      const v = videoRef.current;
      const ws = wsRef.current;
      if (!v || !ws || v.readyState < 2 || ws.readyState !== WebSocket.OPEN) {
        return;
      }
      const now = Date.now();
      if (inFlightRef.current && now - inFlightSinceRef.current < 1200) {
        return;
      }
      inFlightRef.current = true;
      inFlightSinceRef.current = now;
      void resizeImageToJpegBlob(
        v,
        v.videoWidth || 640,
        v.videoHeight || 480,
        640,
        480,
        0.72
      )
        .then((blob) => {
          if (!blob || wsRef.current !== ws || ws.readyState !== WebSocket.OPEN) {
            inFlightRef.current = false;
            return;
          }
          return blob.arrayBuffer().then((buf) => {
            if (wsRef.current === ws && ws.readyState === WebSocket.OPEN) {
              ws.send(buf);
              setFramesSent((n) => n + 1);
            } else {
              inFlightRef.current = false;
            }
          });
        })
        .catch(() => {
          inFlightRef.current = false;
        });
    }, intervalMs);

    return () => {
      clearInterval(timer);
    };
  }, [status, targetFps]);

  const startStreaming = useCallback(
    async (requestedFacing: "environment" | "user" = facingMode) => {
      if (!cameraId || !token) {
        setStatus("error");
        setStatusNote("Falta cameraId o token en el enlace QR.");
        return;
      }
      if (!navigator.mediaDevices?.getUserMedia) {
        setLiveDisabledByRuntime(true);
        setStatus("error");
        setStatusNote(
          "El navegador bloqueó el video continuo sobre HTTP. Usa el botón de captura directa abajo."
        );
        return;
      }

      stopStreaming();
      const attemptId = ++attemptIdRef.current;
      hasErrorRef.current = false;
      setStatus("connecting");
      setStatusNote("Abriendo cámara del celular y conectando al Kiosco...");

      try {
        const mediaStream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: requestedFacing },
            width: { ideal: 640 },
            height: { ideal: 480 },
          },
          audio: false,
        });
        // If user stopped or unmounted while awaiting camera permission, release immediately
        if (attemptId !== attemptIdRef.current) {
          for (const track of mediaStream.getTracks()) {
            track.stop();
          }
          return;
        }
        streamRef.current = mediaStream;
        const videoEl = videoRef.current;
        if (videoEl) {
          videoEl.srcObject = mediaStream;
          await videoEl.play();
        }
        if (attemptId !== attemptIdRef.current) {
          releaseMediaTracks();
          return;
        }

        const wsUrl = `${getWsBaseUrl()}/ws/camera/ingest/${encodeURIComponent(
          cameraId
        )}?token=${encodeURIComponent(token)}`;
        const ws = new WebSocket(wsUrl);
        ws.binaryType = "arraybuffer";
        wsRef.current = ws;

        ws.onopen = () => {
          if (attemptId !== attemptIdRef.current) {
            ws.close();
            return;
          }
          setStatus("streaming");
          setStatusNote("Transmitiendo en vivo al motor Edge AI local.");
        };

        ws.onmessage = (event) => {
          inFlightRef.current = false;
          try {
            const msg = JSON.parse(String(event.data)) as {
              type?: string;
              fps?: number;
              state?: string;
              detail?: string;
            };
            if (msg.type === "ack") {
              if (typeof msg.fps === "number") setServerFps(msg.fps);
              if (typeof msg.state === "string") setServerState(msg.state);
            } else if (msg.type === "error" && msg.detail) {
              setStatusNote(msg.detail);
            }
          } catch {
            // ignore non-json
          }
        };

        ws.onerror = () => {
          if (attemptId !== attemptIdRef.current) return;
          hasErrorRef.current = true;
          releaseMediaTracks();
          setStatus("error");
          setStatusNote(
            "Error de conexión WebSocket con el servidor local EcoVision."
          );
        };

        ws.onclose = (ev) => {
          if (attemptId !== attemptIdRef.current) return;
          wsRef.current = null;
          inFlightRef.current = false;
          releaseMediaTracks();
          if (ev.code === 4403) {
            hasErrorRef.current = true;
            setStatus("error");
            setStatusNote(
              "Token inválido o cámara eliminada en el Kiosco. Genera un nuevo QR."
            );
          } else if (ev.code === 4409) {
            hasErrorRef.current = true;
            setStatus("error");
            setStatusNote("La cámara fue pausada desde el Kiosco.");
          } else if (!hasErrorRef.current) {
            setStatus("idle");
            setStatusNote("Conexión cerrada por el Kiosco.");
          }
        };
      } catch (err) {
        if (attemptId !== attemptIdRef.current) return;
        releaseMediaTracks();
        setStatus("error");
        setStatusNote(
          err instanceof Error
            ? `No se pudo abrir la cámara: ${err.message}`
            : "Permiso de cámara denegado o no disponible."
        );
      }
    },
    [cameraId, token, facingMode, stopStreaming, releaseMediaTracks]
  );

  const handleFlipCamera = () => {
    const next = facingMode === "environment" ? "user" : "environment";
    setFacingMode(next);
    if (status === "streaming" || status === "connecting") {
      void startStreaming(next);
    }
  };

  const handlePhotoCapture = async (ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    ev.target.value = "";
    if (!file || !cameraId || !token) return;

    setUploadingPhoto(true);
    setPhotoFeedback(null);
    try {
      const bitmap = await createImageBitmap(file);
      const blob = await resizeImageToJpegBlob(
        bitmap,
        bitmap.width,
        bitmap.height,
        640,
        480,
        0.78
      );
      bitmap.close();
      if (!blob) {
        throw new Error("No se pudo procesar la foto capturada.");
      }
      const res = await uploadMobileCameraFrame(cameraId, token, blob);
      setServerFps(res.fps);
      setServerState(res.state);
      setFramesSent((n) => n + 1);
      setPhotoFeedback("Imagen enviada al Kiosco correctamente.");
    } catch (err) {
      setPhotoFeedback(
        err instanceof Error ? err.message : "No se pudo enviar la imagen."
      );
    } finally {
      setUploadingPhoto(false);
    }
  };

  if (!cameraId || !token) {
    return (
      <main className="eco-canvas-dark flex min-h-screen items-center justify-center p-5 text-slate-100">
        <div className="eco-glass-dark-elevated max-w-md rounded-3xl border border-amber-400/40 p-6 text-center">
          <AlertTriangle className="mx-auto h-10 w-10 text-amber-400" />
          <h1 className="mt-3 text-xl font-black text-white">
            Enlace móvil incompleto
          </h1>
          <p className="mt-2 text-sm text-slate-300">
            Escanea el código QR desde el botón{" "}
            <strong>Cámaras → Celular (QR)</strong> en la pantalla del Kiosco
            EcoVision.
          </p>
          <Link
            href="/kiosk"
            className="mt-5 inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-xs font-extrabold text-slate-950"
          >
            Ir al Kiosco
          </Link>
        </div>
      </main>
    );
  }

  return (
    <main className="eco-canvas-dark eco-kiosk-nature min-h-screen px-4 py-6 text-slate-100">
      <div className="mx-auto max-w-lg space-y-4">
        <header className="eco-glass-dark-elevated rounded-3xl border border-emerald-400/35 p-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <p className="font-mono text-[10px] font-extrabold tracking-wider text-emerald-400 uppercase">
                EcoVision · Webcam Móvil 100% Local
              </p>
              <h1 className="mt-0.5 text-lg font-black text-white">
                Cámara {cameraId}
              </h1>
            </div>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-extrabold ${
                status === "streaming"
                  ? "border-emerald-400/50 bg-emerald-500/20 text-emerald-200"
                  : status === "error"
                    ? "border-rose-400/50 bg-rose-500/20 text-rose-200"
                    : "border-white/15 bg-white/8 text-slate-200"
              }`}
            >
              <Wifi className="h-3.5 w-3.5" />
              <span>
                {status === "streaming"
                  ? "En vivo"
                  : status === "connecting"
                    ? "Conectando"
                    : status === "error"
                      ? "Error"
                      : "En espera"}
              </span>
            </span>
          </div>
          <p className="mt-2 text-xs text-slate-300">{statusNote}</p>
        </header>

        {/* Live Video Preview */}
        <section className="relative aspect-[4/3] w-full overflow-hidden rounded-3xl border border-white/15 bg-slate-950 shadow-2xl">
          <video
            ref={videoRef}
            playsInline
            muted
            className="h-full w-full object-cover"
          />
          {status !== "streaming" && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-slate-950/75 p-6 text-center">
              <Camera className="h-10 w-10 text-emerald-400" />
              <p className="text-sm font-bold text-white">
                {liveSupported
                  ? "Presiona Iniciar para transmitir al Kiosco"
                  : "Video continuo bloqueado en HTTP sin HTTPS"}
              </p>
              <p className="text-xs text-slate-400">
                Resolución optimizada 640×480 JPEG · Sin conexión a internet
              </p>
            </div>
          )}
          {status === "streaming" && (
            <div className="absolute top-3 left-3 flex items-center gap-2 rounded-full border border-emerald-400/50 bg-slate-950/80 px-3 py-1 text-xs font-bold text-emerald-200 tabular-nums">
              <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
              <span>
                {framesSent} frames · {serverFps.toFixed(1)} FPS · {serverState}
              </span>
            </div>
          )}
        </section>

        {/* Live Streaming Controls */}
        {liveSupported ? (
          <section className="eco-glass-dark rounded-3xl border border-white/12 p-4 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              {status === "streaming" || status === "connecting" ? (
                <button
                  type="button"
                  onClick={stopStreaming}
                  className="inline-flex flex-1 items-center justify-center gap-2 rounded-2xl bg-rose-500 px-4 py-3 text-sm font-black text-white transition hover:bg-rose-400"
                >
                  <Square className="h-4 w-4" />
                  <span>Detener transmisión</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => void startStreaming()}
                  className="inline-flex flex-1 items-center justify-center gap-2 rounded-2xl bg-emerald-500 px-4 py-3 text-sm font-black text-slate-950 transition hover:bg-emerald-400"
                >
                  <Play className="h-4 w-4" />
                  <span>Iniciar transmisión en vivo</span>
                </button>
              )}

              <button
                type="button"
                onClick={handleFlipCamera}
                className="inline-flex items-center justify-center gap-1.5 rounded-2xl border border-white/15 bg-white/8 px-3.5 py-3 text-xs font-bold text-slate-100 transition hover:bg-white/15"
              >
                <FlipHorizontal2 className="h-4 w-4" />
                <span>{facingMode === "environment" ? "Trasera" : "Frontal"}</span>
              </button>
            </div>

            <div className="flex items-center justify-between gap-2 text-xs text-slate-300">
              <span className="font-bold">Frecuencia de envío (CPU-safe):</span>
              <div className="inline-flex rounded-xl border border-white/12 bg-white/5 p-0.5">
                {[4, 6, 8].map((fpsOpt) => (
                  <button
                    key={fpsOpt}
                    type="button"
                    onClick={() => setTargetFps(fpsOpt)}
                    className={`rounded-lg px-2.5 py-1 text-xs font-bold transition ${
                      targetFps === fpsOpt
                        ? "bg-emerald-500 text-slate-950"
                        : "text-slate-300 hover:text-white"
                    }`}
                  >
                    {fpsOpt} FPS
                  </button>
                ))}
              </div>
            </div>
          </section>
        ) : (
          <section className="rounded-3xl border border-amber-400/40 bg-amber-500/12 p-4 text-xs text-amber-100 space-y-2">
            <div className="flex items-start gap-2">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
              <p className="leading-relaxed">
                Los navegadores móviles requieren <strong>HTTPS</strong> o{" "}
                <strong>localhost (USB adb reverse)</strong> para video continuo.
                Puedes enviar capturas directas abajo o usar una app IP LAN como{" "}
                <em>IP Webcam</em> en la pestaña <strong>App IP / RTSP</strong>{" "}
                del Kiosco.
              </p>
            </div>
          </section>
        )}

        {/* Instant Direct Photo Capture Fallback (works on plain HTTP Wi-Fi too!) */}
        <section className="eco-glass-dark rounded-3xl border border-white/12 p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-extrabold text-white">
                Captura instantánea (compatible HTTP Wi-Fi)
              </h2>
              <p className="text-xs text-slate-400">
                Toma una foto con la cámara del celular y envíala directamente al
                detector del Kiosco.
              </p>
            </div>
          </div>

          <label className="flex cursor-pointer items-center justify-center gap-2 rounded-2xl border border-emerald-400/45 bg-emerald-500/20 px-4 py-3 text-sm font-extrabold text-emerald-100 transition hover:bg-emerald-500/30">
            {uploadingPhoto ? (
              <RefreshCw className="h-4 w-4 animate-spin" />
            ) : (
              <Upload className="h-4 w-4" />
            )}
            <span>
              {uploadingPhoto
                ? "Enviando al Kiosco..."
                : "Tomar foto y analizar en Kiosco"}
            </span>
            <input
              type="file"
              accept="image/*"
              capture="environment"
              disabled={uploadingPhoto}
              onChange={(e) => void handlePhotoCapture(e)}
              className="hidden"
            />
          </label>

          {photoFeedback && (
            <p className="flex items-center gap-1.5 text-xs font-semibold text-emerald-200">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
              <span>{photoFeedback}</span>
            </p>
          )}
        </section>
      </div>
    </main>
  );
}

export default function MobileCamPage() {
  return (
    <Suspense
      fallback={
        <main className="eco-canvas-dark flex min-h-screen items-center justify-center p-6 text-slate-200">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <RefreshCw className="h-4 w-4 animate-spin text-emerald-400" />
            <span>Preparando cámara móvil local...</span>
          </div>
        </main>
      }
    >
      <MobileCamContent />
    </Suspense>
  );
}
