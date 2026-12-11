"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Bot,
  Camera,
  CheckCircle2,
  ChevronDown,
  Database,
  Leaf,
  Recycle,
  RefreshCw,
  WifiOff,
} from "lucide-react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import { useWasteRules } from "@/hooks/useWasteRules";
import {
  fetchAnalyticsSummary,
  fetchHealth,
  getApiBaseUrl,
} from "@/lib/api";
import type {
  AnalyticsSummary,
  HealthResponse,
  VisionMode,
} from "@/types/ecovision";

const ENGINE_LABELS: Record<VisionMode, { title: string; subtitle: string }> = {
  hybrid_onnx: {
    title: "IA Híbrida ONNX (2 Etapas)",
    subtitle: "Inferencia 100% offline en CPU",
  },
  open_vocab_onnx: {
    title: "Detector Open-Vocab ONNX",
    subtitle: "Inferencia local ONNX Runtime sin nube",
  },
  yolo_onnx: {
    title: "Detector YOLO ONNX Local",
    subtitle: "Inferencia optimizada CPU 100% offline",
  },
  yolo_cpu: {
    title: "Detector YOLO Local CPU",
    subtitle: "Ejecución Edge AI local sin internet",
  },
  coco_fallback: {
    title: "Motor Baseline COCO",
    subtitle: "Modo de respaldo local en CPU",
  },
  mock: {
    title: "Simulador Determinístico Local",
    subtitle: "Modo de demostración controlada sin cámara física",
  },
  not_initialized: {
    title: "Inicializando motor...",
    subtitle: "Preparando inferencia Edge AI local",
  },
};

export default function HomePage() {
  const {
    rules,
    loading: rulesLoading,
    error: rulesError,
    reload: reloadRules,
  } = useWasteRules();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [healthLoading, setHealthLoading] = useState<boolean>(true);
  const [techOpen, setTechOpen] = useState<boolean>(false);

  const loadSystemSnapshot = useCallback(async () => {
    setHealthLoading(true);
    setHealthError(null);
    try {
      const [h, s] = await Promise.all([
        fetchHealth(),
        fetchAnalyticsSummary("all", 24).catch(() => null),
      ]);
      setHealth(h);
      setSummary(s);
    } catch (err) {
      setHealth(null);
      setSummary(null);
      setHealthError(
        err instanceof Error ? err.message : "Backend local no disponible"
      );
    } finally {
      setHealthLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchHealth(),
      fetchAnalyticsSummary("all", 24).catch(() => null),
    ])
      .then(([h, s]) => {
        if (!active) return;
        setHealth(h);
        setSummary(s);
        setHealthError(null);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setHealth(null);
        setSummary(null);
        setHealthError(
          err instanceof Error ? err.message : "Backend local no disponible"
        );
      })
      .finally(() => {
        if (active) setHealthLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const handleRefreshAll = async () => {
    await Promise.all([loadSystemSnapshot(), reloadRules()]);
  };

  const isConnected = health?.status === "ok" && health.db_ok;
  const engineInfo = health
    ? ENGINE_LABELS[health.vision_mode]
    : ENGINE_LABELS.not_initialized;

  return (
    <div className="eco-canvas-light min-h-screen w-full">
      <main className="mx-auto w-full max-w-6xl px-5 py-8 sm:px-6 sm:py-10">
        {/* Executive Hero Bento Glass Header */}
        <header className="eco-glass-light-elevated rounded-3xl p-6 sm:p-8">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
            <div className="max-w-2xl">
              <h1 className="text-3xl font-black tracking-tight text-slate-900 sm:text-4xl">
                {rules?.station_defaults.station_name ?? "Estación EcoVision"}
              </h1>
              <p className="mt-2 text-sm leading-relaxed text-slate-600 sm:text-base">
                Estación inteligente de separación de residuos asistida por
                visión artificial local, guía inclusiva en menos de 2 segundos y
                analítica prescriptiva ESG en tiempo real sin depender de
                internet.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={() => void handleRefreshAll()}
                disabled={healthLoading || rulesLoading}
                className="inline-flex items-center justify-center gap-2 rounded-2xl border border-slate-300/80 bg-white/80 px-4 py-3 text-sm font-bold text-slate-800 backdrop-blur-xs transition hover:bg-white disabled:opacity-60"
              >
                <RefreshCw
                  className={`h-4 w-4 ${healthLoading || rulesLoading ? "animate-spin" : ""}`}
                />
                <span>Actualizar estado</span>
              </button>
            </div>
          </div>

          {/* Live 24h Station Impact Strip */}
          {summary && (
            <div className="mt-6 grid grid-cols-2 gap-3 border-t border-slate-200/70 pt-5 sm:grid-cols-4">
              <div className="rounded-2xl border border-slate-200/80 bg-white/70 px-4 py-3 backdrop-blur-xs">
                <p className="font-mono text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  Descartes (24h)
                </p>
                <p className="mt-1 text-2xl font-black text-slate-900 tabular-nums">
                  {summary.total_items}
                </p>
              </div>
              <div className="rounded-2xl border border-emerald-200/80 bg-emerald-50/75 px-4 py-3 backdrop-blur-xs">
                <p className="flex items-center gap-1 font-mono text-[10px] font-bold uppercase tracking-wider text-emerald-800">
                  <Recycle className="h-3.5 w-3.5" />
                  <span>Tasa de reciclaje</span>
                </p>
                <p className="mt-1 text-2xl font-black text-emerald-950 tabular-nums">
                  {summary.recycling_rate_pct.toFixed(1)}%
                </p>
              </div>
              <div className="rounded-2xl border border-blue-200/80 bg-blue-50/75 px-4 py-3 backdrop-blur-xs">
                <p className="flex items-center gap-1 font-mono text-[10px] font-bold uppercase tracking-wider text-blue-800">
                  <Leaf className="h-3.5 w-3.5" />
                  <span>CO₂ evitado est.</span>
                </p>
                <p className="mt-1 text-2xl font-black text-blue-950 tabular-nums">
                  {summary.estimated_co2_saved_kg.toFixed(2)} kg
                </p>
              </div>
              <div className="rounded-2xl border border-amber-200/80 bg-amber-50/70 px-4 py-3 backdrop-blur-xs">
                <p className="font-mono text-[10px] font-bold uppercase tracking-wider text-amber-900">
                  Alertas contenedores
                </p>
                <p
                  className={`mt-1 text-2xl font-black tabular-nums ${
                    summary.active_alerts_count > 0
                      ? "text-amber-700"
                      : "text-slate-900"
                  }`}
                >
                  {summary.active_alerts_count}
                </p>
              </div>
            </div>
          )}
        </header>

        {/* Primary Launchpad Cards (Kiosk, Dashboard DATA, 3D Robotic Digital Twin) */}
        <section
          aria-label="Módulos de la estación"
          className="mt-6 grid grid-cols-1 gap-5 md:grid-cols-3"
        >
          {/* Kiosk Card — Preview of Hardware Dark Glass */}
          <Link
            href="/kiosk"
            className="eco-portal-dark-card group flex flex-col justify-between rounded-3xl p-6 text-slate-50 transition duration-200 hover:-translate-y-0.5 hover:border-emerald-400/70"
          >
            <div>
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3.5">
                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-600 text-white shadow-lg shadow-emerald-600/30">
                    <Camera className="h-6 w-6" />
                  </div>
                  <div>
                    <h2 className="text-xl font-black tracking-tight text-white">
                      Modo Kiosco Interactivo
                    </h2>
                  </div>
                </div>
              </div>
              <p className="mt-4 text-sm leading-relaxed text-slate-300">
                Detección multi-objeto con tarjetas por residuo (clasificación,
                peso, volumen, CO₂ y Eco-Puntos), símbolos geométricos accesibles
                para daltonismo, chime sintético, pantalla completa y QR local.
              </p>
            </div>
            <span className="mt-5 inline-flex w-fit items-center gap-1.5 rounded-xl border border-emerald-400/40 bg-emerald-500/20 px-4 py-2 text-xs font-extrabold text-emerald-200 transition group-hover:bg-emerald-500/30">
              <span>Iniciar estación Kiosco</span>
              <ArrowRight className="h-4 w-4" />
            </span>
          </Link>

          {/* Dashboard Card — Executive Light Bento Glass */}
          <Link
            href="/dashboard"
            className="eco-glass-light-elevated group flex flex-col justify-between rounded-3xl border-emerald-400/45 p-6 transition duration-200 hover:-translate-y-0.5 hover:border-emerald-500/75"
          >
            <div>
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3.5">
                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-700 text-white shadow-lg shadow-emerald-700/25">
                    <BarChart3 className="h-6 w-6" />
                  </div>
                  <div>
                    <h2 className="text-xl font-black tracking-tight text-slate-900">
                      Dashboard DATA y ESG
                    </h2>
                  </div>
                </div>
              </div>
              <p className="mt-4 text-sm leading-relaxed text-slate-600">
                Equivalencias ambientales tangibles, decisiones operativas
                priorizadas, predicción de llenado y ETA, simulador de 1 a 25
                estaciones, Active Learning instantáneo y reporte ESG offline.
              </p>
            </div>
            <span className="mt-5 inline-flex w-fit items-center gap-1.5 rounded-xl border border-emerald-300 bg-emerald-50/90 px-4 py-2 text-xs font-extrabold text-emerald-900 transition group-hover:bg-emerald-100">
              <span>Abrir centro de inteligencia DATA</span>
              <ArrowRight className="h-4 w-4" />
            </span>
          </Link>

          {/* 3D Robotic Digital Twin Card — Blender 5.2 Offline */}
          <Link
            href="/simulation"
            className="eco-portal-dark-card group flex flex-col justify-between rounded-3xl p-6 text-slate-50 transition duration-200 hover:-translate-y-0.5 hover:border-emerald-400/70"
          >
            <div>
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3.5">
                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-teal-600 text-white shadow-lg shadow-teal-600/30">
                    <Bot className="h-6 w-6" />
                  </div>
                  <div>
                    <h2 className="text-xl font-black tracking-tight text-white">
                      Gemelo Robótico 3D
                    </h2>
                  </div>
                </div>
              </div>
              <p className="mt-4 text-sm leading-relaxed text-slate-300">
                Simulación 3D interactiva construida en Blender 5.2 (brazo
                articulado 6-DOF, pórtico multi-cámara, banda motorizada y 5
                contenedores SSOT) sincronizada en vivo con el Kiosco sin
                internet.
              </p>
            </div>
            <span className="mt-5 inline-flex w-fit items-center gap-1.5 rounded-xl border border-teal-400/40 bg-teal-500/20 px-4 py-2 text-xs font-extrabold text-teal-200 transition group-hover:bg-teal-500/30">
              <span>Abrir simulación robótica 3D</span>
              <ArrowRight className="h-4 w-4" />
            </span>
          </Link>
        </section>

        {/* Active Waste Taxonomy */}
        <section aria-label="Taxonomía oficial de contenedores" className="mt-8">
          <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:justify-between">
            <h2 className="text-xl font-black tracking-tight text-slate-900">
              Contenedores y Reglas Activas de Separación
            </h2>
            {rules && (
              <span className="font-mono text-xs font-semibold text-slate-500 tabular-nums">
                Umbral IA:{" "}
                {(rules.station_defaults.confidence_min * 100).toFixed(0)}% ·
                Estabilización: {rules.station_defaults.stabilization_seconds}s
                · Alerta vaciado:{" "}
                {rules.station_defaults.bin_alert_threshold_pct}%
              </span>
            )}
          </div>

          {rulesError && (
            <div className="mt-4 rounded-2xl border border-amber-300 bg-amber-50/90 p-4 text-sm text-amber-900 backdrop-blur-xs">
              No se pudieron cargar las reglas desde el servidor local (
              {rulesError}). Verifica que el servicio esté activo en{" "}
              <code className="font-mono">{getApiBaseUrl()}</code>.
            </div>
          )}

          {rules && (
            <>
              <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
                {rules.categories.map((cat) => (
                  <article
                    key={cat.id}
                    className="eco-glass-light flex flex-col justify-between rounded-2xl p-4 transition duration-200 hover:-translate-y-0.5"
                  >
                    <div>
                      <div
                        className="flex items-center justify-center rounded-xl px-3 py-4 shadow-xs"
                        style={{
                          backgroundColor: cat.accessibility.color_hex,
                          color: cat.accessibility.text_on_color_hex,
                        }}
                      >
                        <BinShapeIcon
                          shape={cat.accessibility.shape}
                          size={34}
                          fill="transparent"
                          stroke={cat.accessibility.text_on_color_hex}
                          label={`${cat.display_name} — ${cat.accessibility.shape_label_es}`}
                        />
                      </div>

                      <h3 className="mt-3 text-base font-extrabold text-slate-900">
                        {cat.display_name}
                      </h3>
                      <p className="mt-2 text-xs leading-relaxed text-slate-600">
                        {cat.micro_tips_es[0]}
                      </p>
                    </div>

                    <dl className="mt-4 grid grid-cols-2 gap-2 border-t border-slate-200/70 pt-3 text-xs tabular-nums">
                      <div>
                        <dt className="text-slate-500">Peso est.</dt>
                        <dd className="font-bold text-slate-900">
                          {cat.metrics.estimated_weight_g} g
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500">CO₂ est.</dt>
                        <dd className="font-bold text-emerald-700">
                          {cat.metrics.co2_saved_g} g
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500">Eco-Puntos</dt>
                        <dd className="font-bold text-slate-900">
                          +{cat.metrics.eco_points}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500">Capacidad</dt>
                        <dd className="font-bold text-slate-900">
                          {cat.metrics.bin_max_items} ítems
                        </dd>
                      </div>
                    </dl>
                  </article>
                ))}
              </div>
            </>
          )}
        </section>

        {/* Estado técnico local: resumen plegado */}
        <section aria-label="Estado técnico local" className="mt-6">
          <div className="eco-glass-light rounded-2xl">
            <button
              type="button"
              onClick={() => setTechOpen((v) => !v)}
              aria-expanded={techOpen}
              aria-controls="detalles-tecnicos"
              className="flex w-full items-center justify-between gap-3 rounded-2xl px-5 py-3.5 text-left"
            >
              <span className="flex items-center gap-2.5 text-sm font-semibold text-slate-800">
                <span
                  className={`h-2.5 w-2.5 rounded-full ${
                    healthLoading
                      ? "bg-slate-400"
                      : isConnected
                        ? "bg-emerald-500"
                        : "bg-amber-500"
                  }`}
                />
                <span>
                  {healthLoading
                    ? "Verificando sistema local..."
                    : isConnected
                      ? "Sistema Local Activo"
                      : "Sin conexión con el sistema local"}
                  {health
                    ? ` · ${health.db_journal_mode?.toUpperCase() ?? ""} · ${engineInfo.title}${health.active_fps > 0 ? ` ${health.active_fps.toFixed(1)} FPS` : ""}`
                    : ""}
                </span>
              </span>
              <span className="inline-flex shrink-0 items-center gap-1 text-xs font-bold text-slate-700">
                {techOpen ? "Ocultar detalles técnicos" : "Ver detalles técnicos"}
                <ChevronDown
                  className={`h-4 w-4 transition ${techOpen ? "rotate-180" : ""}`}
                />
              </span>
            </button>

            {techOpen && (
              <div
                id="detalles-tecnicos"
                className="grid grid-cols-1 gap-4 px-5 pb-5 md:grid-cols-3"
              >
          <div className="eco-glass-light rounded-2xl p-5">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Servidor Edge Local
              </span>
              {isConnected ? (
                <CheckCircle2 className="h-5 w-5 text-emerald-600" />
              ) : (
                <WifiOff className="h-5 w-5 text-amber-600" />
              )}
            </div>
            <p className="mt-2 text-lg font-extrabold text-slate-900">
              {healthLoading
                ? "Verificando..."
                : isConnected
                  ? "Operativo · 100% Local"
                  : "Sin conexión"}
            </p>
            <p className="mt-1 font-mono text-xs text-slate-500">
              {getApiBaseUrl()}
            </p>
            {healthError && (
              <p className="mt-2 text-xs font-semibold text-amber-700">
                {healthError}
              </p>
            )}
          </div>

          <div className="eco-glass-light rounded-2xl p-5">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Persistencia SQLite WAL
              </span>
              <Database className="h-5 w-5 text-blue-600" />
            </div>
            <p className="mt-2 text-lg font-extrabold text-slate-900">
              {health
                ? health.db_ok
                  ? "Activa y auditable"
                  : "Degradada"
                : "—"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Modo {health?.db_journal_mode?.toUpperCase() ?? "—"} · Reglas ESG
              v{health?.rules_version ?? "—"}
            </p>
          </div>

          <div className="eco-glass-light rounded-2xl p-5">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Motor de Visión Artificial
              </span>
              <Activity className="h-5 w-5 text-emerald-600" />
            </div>
            <p className="mt-2 text-lg font-extrabold text-slate-900">
              {engineInfo.title}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {engineInfo.subtitle}
              {health && health.active_fps > 0
                ? ` · ${health.active_fps.toFixed(1)} FPS`
                : ""}
            </p>
          </div>
              </div>
            )}
          </div>
        </section>

        {rules && (
          <p className="mt-4 text-xs text-slate-500">
            <strong>Transparencia metodológica:</strong>{" "}
            {rules.methodology_notes.disclaimer_es}
          </p>
        )}
      </main>
    </div>
  );
}
