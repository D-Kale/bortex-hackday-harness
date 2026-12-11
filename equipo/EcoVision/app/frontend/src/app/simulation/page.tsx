"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Activity,
  BarChart3,
  Bot,
  Camera,
  Cpu,
  Home,
  Pause,
  Play,
  Radio,
  RotateCcw,
  Sparkles,
  Video,
} from "lucide-react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import {
  RoboticSimulationCanvas,
  type CameraPresetId,
} from "@/components/simulation/RoboticSimulationCanvas";
import { useWasteRules } from "@/hooks/useWasteRules";
import { fetchAnalyticsBins, getWsBaseUrl } from "@/lib/api";
import {
  BIN_TARGET_POSITIONS,
  CYCLE_DURATION_S,
  WASTE_CATEGORY_IDS,
  computeIdleRobotState,
  evaluateSortingCycle,
  type BinTargetMap,
  type RobotFrameState,
} from "@/lib/robotKinematics";
import {
  ReconnectingWebSocket,
  type SocketConnectionStatus,
} from "@/lib/ws";
import type {
  BinStatusRead,
  DashboardWsMessage,
  KioskWsMessage,
  WasteCategoryId,
} from "@/types/ecovision";

const IDLE_STATE_NORMAL: RobotFrameState = computeIdleRobotState(false);
const IDLE_STATE_ALERT: RobotFrameState = computeIdleRobotState(true);

const CAMERA_PRESET_BUTTONS: ReadonlyArray<{
  id: CameraPresetId;
  label: string;
}> = [
  { id: "isometric", label: "Isométrica" },
  { id: "front", label: "Frontal" },
  { id: "arm_detail", label: "Brazo 6-DOF" },
  { id: "gantry", label: "Pórtico Visión" },
  { id: "bins", label: "Contenedores" },
];

const SPEED_OPTIONS = [0.5, 1, 1.5, 2] as const;

function radToDeg(rad: number): string {
  return `${Math.round((rad * 180) / Math.PI)}°`;
}

export default function SimulationPage() {
  const {
    rules,
    categoryMap,
    loading: rulesLoading,
    error: rulesError,
    reload: reloadRules,
  } = useWasteRules();
  const categoryMapRef = useRef(categoryMap);
  const rulesRef = useRef(rules);

  useEffect(() => {
    categoryMapRef.current = categoryMap;
  }, [categoryMap]);

  useEffect(() => {
    rulesRef.current = rules;
  }, [rules]);

  const [bins, setBins] = useState<BinStatusRead[]>([]);
  const [wsStatus, setWsStatus] =
    useState<SocketConnectionStatus>("connecting");
  const [syncWithKiosk, setSyncWithKiosk] = useState<boolean>(true);
  const [autoShowcase, setAutoShowcase] = useState<boolean>(false);
  const [paused, setPaused] = useState<boolean>(false);
  const [speed, setSpeed] = useState<number>(1);
  const [cameraPreset, setCameraPreset] = useState<CameraPresetId>("isometric");
  const [cameraPresetNonce, setCameraPresetNonce] = useState<number>(0);

  const [queue, setQueue] = useState<WasteCategoryId[]>([]);
  const [completedCount, setCompletedCount] = useState<number>(0);
  const [lastTriggerSource, setLastTriggerSource] = useState<string>(
    "Esperando señal del Kiosco o prueba manual"
  );
  const [hudState, setHudState] = useState<RobotFrameState>(IDLE_STATE_NORMAL);

  const frameStateRef = useRef<RobotFrameState>(IDLE_STATE_NORMAL);
  const binTargetsRef = useRef<Partial<BinTargetMap>>(BIN_TARGET_POSITIONS);
  const queueRef = useRef<WasteCategoryId[]>([]);
  const activeCatRef = useRef<WasteCategoryId | null>(null);
  const progressRef = useRef<number>(0);
  const autoIdxRef = useRef<number>(0);
  const pausedRef = useRef<boolean>(false);
  const speedRef = useRef<number>(1);
  const autoShowcaseRef = useRef<boolean>(false);
  const hasAlertRef = useRef<boolean>(false);

  const hasBinAlert = useMemo(
    () => bins.some((b) => b.alert_active),
    [bins]
  );

  useEffect(() => {
    pausedRef.current = paused;
  }, [paused]);

  useEffect(() => {
    speedRef.current = speed;
  }, [speed]);

  useEffect(() => {
    autoShowcaseRef.current = autoShowcase;
  }, [autoShowcase]);

  useEffect(() => {
    hasAlertRef.current = hasBinAlert;
  }, [hasBinAlert]);

  const binFillPct = useMemo(() => {
    const map: Partial<Record<WasteCategoryId, number>> = {};
    for (const b of bins) {
      map[b.category_id] = b.fill_percentage;
    }
    return map;
  }, [bins]);

  const refreshBins = useCallback(async () => {
    try {
      const res = await fetchAnalyticsBins("all");
      setBins(res.bins);
    } catch {
      // Non-blocking when offline without backend running
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetchAnalyticsBins("all")
      .then((res) => {
        if (active) setBins(res.bins);
      })
      .catch(() => {
        // Non-blocking
      });
    return () => {
      active = false;
    };
  }, []);

  const enqueueCategory = useCallback(
    (category: WasteCategoryId, sourceLabel: string) => {
      queueRef.current = [...queueRef.current.slice(-14), category];
      setQueue([...queueRef.current]);
      setLastTriggerSource(sourceLabel);
    },
    []
  );

  const handleBinTargetsResolved = useCallback(
    (resolved: Partial<BinTargetMap>) => {
      binTargetsRef.current = { ...BIN_TARGET_POSITIONS, ...resolved };
    },
    []
  );

  // Live Digital Twin WebSocket subscriptions to /ws/kiosk (detections) & /ws/dashboard (bin empties/demo resets)
  useEffect(() => {
    if (!syncWithKiosk) {
      return;
    }
    let cancelled = false;
    const kioskClient = new ReconnectingWebSocket<KioskWsMessage>({
      url: `${getWsBaseUrl()}/ws/kiosk`,
      onStatusChange: (status) => {
        if (cancelled) return;
        setWsStatus(status);
        if (status === "connected") {
          void refreshBins();
          if (!rulesRef.current) {
            void reloadRules();
          }
        }
      },
      onMessage: (msg) => {
        if (cancelled) return;
        if (msg.type === "batch_confirmed") {
          for (const item of msg.items) {
            const label =
              item.detected_item_es?.trim() ||
              categoryMapRef.current[item.category_id]?.display_name ||
              item.category_id;
            const camTag = msg.camera_label ? ` (${msg.camera_label})` : "";
            enqueueCategory(
              item.category_id,
              `Kiosco en vivo${camTag}: ${label}`
            );
          }
          void refreshBins();
        }
      },
    });
    const dashboardClient = new ReconnectingWebSocket<DashboardWsMessage>({
      url: `${getWsBaseUrl()}/ws/dashboard`,
      onMessage: (msg) => {
        if (cancelled) return;
        if (
          msg.type === "bin_emptied" ||
          msg.type === "bin_alert" ||
          msg.type === "demo_state_changed" ||
          msg.type === "event_recorded"
        ) {
          void refreshBins();
        }
      },
    });
    kioskClient.connect();
    dashboardClient.connect();
    return () => {
      cancelled = true;
      kioskClient.close();
      dashboardClient.close();
    };
  }, [syncWithKiosk, enqueueCategory, refreshBins, reloadRules]);

  // Kinematic clock loop: zero allocations & zero React re-renders while idle, paused, or tab hidden (Rule 10)
  useEffect(() => {
    let rafId = 0;
    let lastTick = performance.now();
    let lastHudSync = 0;
    let lastHudStateRef: RobotFrameState = frameStateRef.current;

    const tick = (now: number) => {
      rafId = requestAnimationFrame(tick);
      const dt = Math.min(0.1, Math.max(0, (now - lastTick) / 1000));
      lastTick = now;

      if (pausedRef.current || document.hidden) {
        return;
      }

      if (activeCatRef.current === null) {
        if (queueRef.current.length > 0) {
          const [next, ...rest] = queueRef.current;
          queueRef.current = rest;
          activeCatRef.current = next;
          progressRef.current = 0;
          setQueue(rest);
        } else if (autoShowcaseRef.current) {
          const catOrder =
            rulesRef.current?.categories.map((c) => c.id) ?? WASTE_CATEGORY_IDS;
          const nextCat = catOrder[autoIdxRef.current % catOrder.length];
          autoIdxRef.current += 1;
          activeCatRef.current = nextCat;
          progressRef.current = 0;
          setLastTriggerSource("Ciclo automático de demostración (5 categorías)");
        }
      }

      if (activeCatRef.current !== null) {
        progressRef.current += (dt * speedRef.current) / CYCLE_DURATION_S;
        if (progressRef.current >= 1) {
          activeCatRef.current = null;
          progressRef.current = 0;
          setCompletedCount((c) => c + 1);
          const idleState = hasAlertRef.current
            ? IDLE_STATE_ALERT
            : IDLE_STATE_NORMAL;
          frameStateRef.current = idleState;
          lastHudStateRef = idleState;
          lastHudSync = now;
          setHudState(idleState);
        } else {
          const nextFrame = evaluateSortingCycle(
            activeCatRef.current,
            progressRef.current,
            hasAlertRef.current,
            binTargetsRef.current
          );
          frameStateRef.current = nextFrame;
          if (now - lastHudSync >= 100) {
            lastHudSync = now;
            lastHudStateRef = nextFrame;
            setHudState(nextFrame);
          }
        }
      } else {
        const idleState = hasAlertRef.current
          ? IDLE_STATE_ALERT
          : IDLE_STATE_NORMAL;
        frameStateRef.current = idleState;
        if (lastHudStateRef !== idleState) {
          lastHudStateRef = idleState;
          lastHudSync = now;
          setHudState(idleState);
        }
      }
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, []);

  const handleReset = () => {
    autoShowcaseRef.current = false;
    pausedRef.current = false;
    queueRef.current = [];
    activeCatRef.current = null;
    progressRef.current = 0;
    setQueue([]);
    setAutoShowcase(false);
    setPaused(false);
    const idleState = hasBinAlert ? IDLE_STATE_ALERT : IDLE_STATE_NORMAL;
    frameStateRef.current = idleState;
    setHudState(idleState);
    setLastTriggerSource("Estación reiniciada en posición inicial");
  };

  const activeCategoryRule = hudState.activeCategory
    ? categoryMap[hudState.activeCategory]
    : null;

  return (
    <div className="eco-canvas-dark eco-kiosk-nature flex min-h-screen flex-col text-slate-100">
      {/* Header */}
      <header className="eco-glass-header-dark relative z-30">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <div className="flex flex-wrap items-center gap-2.5">
            <Link
              href="/"
              className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/8 px-3.5 py-2 text-sm font-extrabold text-slate-50 transition hover:bg-white/15"
            >
              <Home className="h-4 w-4 text-emerald-400" />
              <span>{rules?.station_defaults.station_name ?? "EcoVision"}</span>
            </Link>
            <Link
              href="/kiosk"
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/8 px-3.5 py-2 text-sm font-bold text-slate-100 transition hover:bg-white/15"
            >
              <Camera className="h-4 w-4 text-emerald-300" />
              <span>Modo Kiosco</span>
            </Link>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-400/35 bg-emerald-500/15 px-3.5 py-2 text-sm font-bold text-emerald-200 transition hover:bg-emerald-500/25"
            >
              <BarChart3 className="h-4 w-4 text-emerald-300" />
              <span>Dashboard DATA</span>
            </Link>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSyncWithKiosk((v) => !v)}
              aria-pressed={syncWithKiosk}
              className={`inline-flex items-center gap-2 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
                syncWithKiosk
                  ? "border-emerald-400/50 bg-emerald-500/20 text-emerald-100"
                  : "border-white/15 bg-white/8 text-slate-300"
              }`}
            >
              <Radio
                className={`h-3.5 w-3.5 ${
                  syncWithKiosk && wsStatus === "connected"
                    ? "animate-pulse text-emerald-400"
                    : "text-slate-400"
                }`}
              />
              <span>
                {!syncWithKiosk
                  ? "Sincronía Kiosco pausada"
                  : wsStatus === "connected"
                    ? "Gemelo sincronizado con /ws/kiosk"
                    : "Conectando con /ws/kiosk..."}
              </span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto grid w-full max-w-[1440px] flex-1 grid-cols-1 gap-5 px-4 py-5 sm:px-6 lg:grid-cols-12">
        {/* Left 8 cols: 3D Blender Digital Twin Viewport + Camera Presets */}
        <div className="flex flex-col gap-4 lg:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h1 className="flex items-center gap-2 text-xl font-black text-white sm:text-2xl">
                <Bot className="h-6 w-6 text-emerald-400" />
                <span>Simulación Robótica 3D · EcoVision SortStation</span>
              </h1>
              <p className="mt-0.5 text-xs text-slate-300">
                Modelo paramétrico construido en <strong>Blender 5.2</strong>{" "}
                (brazo industrial 6-DOF, pórtico multi-cámara, banda motorizada y
                5 contenedores SSOT) ejecutándose 100% offline.
              </p>
            </div>
            <div
              role="group"
              aria-label="Vistas de cámara 3D"
              className="flex flex-wrap items-center gap-1.5"
            >
              {CAMERA_PRESET_BUTTONS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  aria-pressed={cameraPreset === preset.id}
                  onClick={() => {
                    setCameraPreset(preset.id);
                    setCameraPresetNonce((n) => n + 1);
                  }}
                  className={`inline-flex items-center gap-1 rounded-xl border px-2.5 py-1.5 text-xs font-bold transition ${
                    cameraPreset === preset.id
                      ? "border-emerald-400/70 bg-emerald-500/20 text-emerald-100"
                      : "border-white/12 bg-white/6 text-slate-300 hover:bg-white/12 hover:text-white"
                  }`}
                >
                  <Video className="h-3 w-3" />
                  <span>{preset.label}</span>
                </button>
              ))}
            </div>
          </div>

          <RoboticSimulationCanvas
            frameStateRef={frameStateRef}
            binFillPct={binFillPct}
            cameraPreset={cameraPreset}
            cameraPresetNonce={cameraPresetNonce}
            onBinTargetsResolved={handleBinTargetsResolved}
          />

          {/* Bottom live cycle bar */}
          <div className="eco-glass-dark flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/12 px-4 py-3">
            <div className="min-w-0" aria-live="polite" aria-atomic="true">
              <p className="font-mono text-[10px] font-bold tracking-wider text-emerald-400 uppercase">
                Estado del ciclo robótico · {hudState.phase}
              </p>
              <p className="mt-0.5 text-sm font-extrabold text-white">
                {hudState.phaseLabelEs}
                {activeCategoryRule
                  ? ` — ${activeCategoryRule.display_name}`
                  : ""}
              </p>
              <p className="mt-0.5 text-xs text-slate-400">
                Origen: {lastTriggerSource}
              </p>
            </div>
            <div className="flex items-center gap-4 text-xs tabular-nums">
              <div>
                <span className="block text-[10px] font-bold text-slate-400 uppercase">
                  En cola
                </span>
                <span className="text-lg font-black text-white">
                  {queue.length}
                </span>
              </div>
              <div>
                <span className="block text-[10px] font-bold text-slate-400 uppercase">
                  Clasificados
                </span>
                <span className="text-lg font-black text-emerald-300">
                  {completedCount}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Right 4 cols: Controls + 5 SSOT Waste Triggers + Live 6-DOF Kinematics Telemetry */}
        <div className="flex flex-col gap-4 lg:col-span-4">
          {/* Manual 5-Category Launcher (SSOT colors + geometric shapes — Rule 7 & 11) */}
          <section className="eco-glass-dark-elevated rounded-3xl border border-emerald-400/30 p-5">
            <h2 className="text-sm font-black tracking-tight text-white">
              Probar clasificación robótica (5 categorías SSOT)
            </h2>
            <p className="mt-1 text-xs text-slate-300">
              Envía un residuo manualmente a la banda o abre{" "}
              <Link href="/kiosk" className="underline text-emerald-300">
                /kiosk
              </Link>{" "}
              en otra pestaña para disparar el robot con tus cámaras en vivo.
            </p>

            <div className="mt-3.5 grid grid-cols-1 gap-2">
              {rulesLoading && !rules && (
                <p className="rounded-xl border border-white/10 bg-white/5 px-3 py-2.5 text-xs text-slate-300">
                  Cargando catálogo SSOT desde /api/config/waste-rules...
                </p>
              )}
              {rulesError && !rules && (
                <div className="rounded-xl border border-amber-400/30 bg-amber-500/10 px-3 py-2.5 text-xs text-amber-100">
                  <p>
                    Backend local no conectado ({rulesError}). Puedes ejecutar{" "}
                    <strong>Ciclo Auto (5)</strong> offline o iniciar el backend
                    en el puerto 8000.
                  </p>
                  <button
                    type="button"
                    onClick={() => {
                      void reloadRules();
                      void refreshBins();
                    }}
                    className="mt-2 inline-flex items-center gap-1 rounded-lg border border-amber-300/40 bg-amber-500/20 px-2.5 py-1 text-[11px] font-extrabold text-amber-50 transition hover:bg-amber-500/30"
                  >
                    <RotateCcw className="h-3 w-3" />
                    <span>Reintentar conexión</span>
                  </button>
                </div>
              )}
              {(rules?.categories ?? []).map((cat) => (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() =>
                    enqueueCategory(cat.id, `Prueba manual: ${cat.display_name}`)
                  }
                  className="group flex items-center justify-between gap-3 rounded-2xl border border-white/15 border-l-4 bg-slate-950/90 px-3.5 py-2.5 text-left text-slate-50 transition hover:border-white/30 hover:bg-slate-900"
                  style={{
                    borderLeftColor: cat.accessibility.color_hex,
                  }}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <span
                      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/20"
                      style={{
                        backgroundColor: cat.accessibility.color_hex,
                      }}
                    >
                      <BinShapeIcon
                        shape={cat.accessibility.shape}
                        size={22}
                        fill="transparent"
                        stroke={cat.accessibility.text_on_color_hex}
                        label={cat.accessibility.shape_label_es}
                      />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-black text-white">
                        {cat.display_name}
                      </p>
                      <p className="truncate text-[11px] font-medium text-slate-300">
                        {cat.accessibility.shape_label_es} · Llenado:{" "}
                        {(binFillPct[cat.id] ?? 0).toFixed(0)}%
                      </p>
                    </div>
                  </div>
                  <span className="shrink-0 rounded-lg border border-white/20 bg-white/10 px-2.5 py-1 text-[11px] font-extrabold text-white transition group-hover:bg-emerald-500 group-hover:text-slate-950">
                    Simular
                  </span>
                </button>
              ))}
            </div>

            {/* Playback & Speed Controls */}
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-white/10 pt-4">
              <button
                type="button"
                onClick={() => setAutoShowcase((v) => !v)}
                aria-pressed={autoShowcase}
                className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-xs font-extrabold transition ${
                  autoShowcase
                    ? "bg-emerald-500 text-slate-950"
                    : "border border-emerald-400/40 bg-emerald-500/15 text-emerald-100 hover:bg-emerald-500/25"
                }`}
              >
                <Sparkles className="h-3.5 w-3.5" />
                <span>{autoShowcase ? "Detener Ciclo Auto" : "Ciclo Auto (5)"}</span>
              </button>

              <button
                type="button"
                onClick={() => setPaused((v) => !v)}
                aria-pressed={paused}
                className="inline-flex items-center gap-1 rounded-xl border border-white/15 bg-white/8 px-3 py-2 text-xs font-bold text-slate-100 hover:bg-white/15"
              >
                {paused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
                <span>{paused ? "Reanudar" : "Pausar"}</span>
              </button>

              <button
                type="button"
                onClick={handleReset}
                title="Reiniciar simulación"
                aria-label="Reiniciar simulación"
                className="inline-flex items-center gap-1 rounded-xl border border-white/15 bg-white/8 px-2.5 py-2 text-xs font-bold text-slate-100 hover:bg-white/15"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="mt-3 flex items-center justify-between text-xs text-slate-300">
              <span className="font-bold">Velocidad simulación:</span>
              <div
                role="group"
                aria-label="Velocidad de simulación"
                className="inline-flex rounded-xl border border-white/12 bg-white/5 p-0.5"
              >
                {SPEED_OPTIONS.map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    aria-pressed={speed === opt}
                    aria-label={`Velocidad de simulación ${opt}x`}
                    onClick={() => setSpeed(opt)}
                    className={`rounded-lg px-2 py-1 text-xs font-bold transition ${
                      speed === opt
                        ? "bg-emerald-500 text-slate-950"
                        : "text-slate-300 hover:text-white"
                    }`}
                  >
                    {opt}×
                  </button>
                ))}
              </div>
            </div>
          </section>

          {/* Live 6-DOF Joint Telemetry */}
          <section className="eco-glass-dark rounded-3xl border border-white/12 p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-black text-white">
                <Activity className="h-4 w-4 text-emerald-400" />
                <span>Telemetría Cinemática 6-DOF</span>
              </h2>
              <span className="font-mono text-[11px] font-bold text-emerald-300 tabular-nums">
                Pinza: {Math.round(hudState.gripperOpen * 100)}%
              </span>
            </div>

            <dl className="mt-3 grid grid-cols-3 gap-2 text-xs tabular-nums">
              {[
                { label: "J1 Base", val: radToDeg(hudState.angles.j1Yaw) },
                { label: "J2 Hombro", val: radToDeg(hudState.angles.j2Shoulder) },
                { label: "J3 Codo", val: radToDeg(hudState.angles.j3Elbow) },
                { label: "J4 Antebrazo", val: radToDeg(hudState.angles.j4Roll) },
                { label: "J5 Muñeca", val: radToDeg(hudState.angles.j5Wrist) },
                { label: "J6 Brida", val: radToDeg(hudState.angles.j6Roll) },
              ].map((joint) => (
                <div
                  key={joint.label}
                  className="rounded-xl border border-white/10 bg-white/5 px-2.5 py-2"
                >
                  <dt className="text-[10px] font-bold text-slate-400">
                    {joint.label}
                  </dt>
                  <dd className="mt-0.5 font-mono text-sm font-black text-white">
                    {joint.val}
                  </dd>
                </div>
              ))}
            </dl>

            <div className="mt-3 rounded-xl border border-emerald-400/25 bg-emerald-500/10 p-3 text-[11px] leading-relaxed text-emerald-100">
              <p className="flex items-center gap-1.5 font-extrabold text-emerald-200">
                <Cpu className="h-3.5 w-3.5" />
                <span>Proyecto Blender 5.2 editable incluido</span>
              </p>
              <p className="mt-1 text-slate-300">
                Escena completa con 5 ciclos animados en{" "}
                <code className="font-mono text-emerald-200">
                  blender/output/ecovision_sorting_machine.blend
                </code>{" "}
                y renders de estudio en{" "}
                <code className="font-mono text-emerald-200">
                  blender/renders/
                </code>
                .
              </p>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
