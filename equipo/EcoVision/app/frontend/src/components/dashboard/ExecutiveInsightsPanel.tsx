"use client";

import {
  AlertTriangle,
  Car,
  Coins,
  Cpu,
  Droplets,
  Lightbulb,
  ShieldCheck,
  Smartphone,
  Sparkles,
} from "lucide-react";

import type {
  AnalyticsInsightsResponse,
  RecommendationSeverity,
} from "@/types/ecovision";

interface ExecutiveInsightsPanelProps {
  insights: AnalyticsInsightsResponse;
}

const SEVERITY_CONFIG: Record<
  RecommendationSeverity,
  {
    label: string;
    borderCls: string;
    badgeCls: string;
    bgCls: string;
    icon: typeof AlertTriangle;
  }
> = {
  critical: {
    label: "CRÍTICA",
    borderCls: "border-l-rose-600",
    badgeCls: "bg-rose-100 text-rose-900 border-rose-200",
    bgCls: "bg-rose-50/40",
    icon: AlertTriangle,
  },
  opportunity: {
    label: "OPTIMIZACIÓN",
    borderCls: "border-l-blue-600",
    badgeCls: "bg-blue-100 text-blue-900 border-blue-200",
    bgCls: "bg-blue-50/40",
    icon: Lightbulb,
  },
  quality: {
    label: "CALIDAD IA",
    borderCls: "border-l-amber-500",
    badgeCls: "bg-amber-100 text-amber-900 border-amber-200",
    bgCls: "bg-amber-50/40",
    icon: Cpu,
  },
};

export function EquivalencesStrip({ insights }: ExecutiveInsightsPanelProps) {
  const eq = insights.equivalences;
  return (
    <div className="grid grid-cols-2 gap-3.5 lg:grid-cols-4">
        <article className="eco-glass-light rounded-2xl border-emerald-200/80 bg-emerald-50/55 p-4 transition duration-200 hover:-translate-y-0.5">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-emerald-900">
              Auto evitado (EPA)
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
              <Car className="h-4 w-4" />
            </span>
          </div>
          <p className="mt-2 text-2xl font-black text-slate-900 tabular-nums">
            {eq.car_km_avoided.toFixed(2)}{" "}
            <span className="text-sm font-bold text-slate-500">km</span>
          </p>
          <p className="mt-1 text-[11px] text-slate-600">
            Equivalente en emisiones vehiculares evitadas
          </p>
        </article>

        <article className="eco-glass-light rounded-2xl border-sky-200/80 bg-sky-50/55 p-4 transition duration-200 hover:-translate-y-0.5">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-sky-900">
              Cargas smartphone
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-sky-100 text-sky-700">
              <Smartphone className="h-4 w-4" />
            </span>
          </div>
          <p className="mt-2 text-2xl font-black text-slate-900 tabular-nums">
            {eq.phone_charges_equivalent.toLocaleString("es-MX")}
          </p>
          <p className="mt-1 text-[11px] text-slate-600">
            Energía equivalente ahorrada por reciclaje
          </p>
        </article>

        <article className="eco-glass-light rounded-2xl border-cyan-200/80 bg-cyan-50/55 p-4 transition duration-200 hover:-translate-y-0.5">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-900">
              Agua ahorrada est.
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-cyan-100 text-cyan-700">
              <Droplets className="h-4 w-4" />
            </span>
          </div>
          <p className="mt-2 text-2xl font-black text-slate-900 tabular-nums">
            {eq.water_liters_saved.toFixed(1)}{" "}
            <span className="text-sm font-bold text-slate-500">L</span>
          </p>
          <p className="mt-1 text-[11px] text-slate-600">
            Huella hídrica industrial evitada por material
          </p>
        </article>

        <article className="eco-glass-light rounded-2xl border-amber-200/80 bg-amber-50/55 p-4 transition duration-200 hover:-translate-y-0.5">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-amber-900">
              Valor circular est.
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-amber-100 text-amber-700">
              <Coins className="h-4 w-4" />
            </span>
          </div>
          <p className="mt-2 text-2xl font-black text-slate-900 tabular-nums">
            ${eq.estimated_circular_value_mxn.toFixed(2)}{" "}
            <span className="text-sm font-bold text-slate-500">MXN</span>
          </p>
          <p className="mt-1 text-[11px] text-slate-600">
            +{eq.estimated_rounds_saved_per_day} rondas de limpieza ahorradas/día
          </p>
        </article>
      </div>
  );
}

interface PrescriptiveDecisionsProps extends ExecutiveInsightsPanelProps {
  onGoToBins?: () => void;
  onGoToReview?: () => void;
}

export function PrescriptiveDecisions({
  insights,
  onGoToBins,
  onGoToReview,
}: PrescriptiveDecisionsProps) {
  const { recommendations } = insights;
  return (
    <div className="eco-glass-light-elevated rounded-3xl p-5 ">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-slate-900 text-emerald-400">
                <Sparkles className="h-4 w-4" />
              </span>
              <div>
                <h2 className="text-base font-extrabold text-slate-900">
                  Decisiones Prescriptivas en Tiempo Real
                </h2>
                <p className="text-xs text-slate-500">
                  Acciones operativas priorizadas automáticamente a partir de telemetría real
                </p>
              </div>
            </div>
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-bold text-slate-700 tabular-nums">
              Ventana {insights.hours}h · {recommendations.length}{" "}
              {recommendations.length === 1 ? "recomendación" : "recomendaciones"}
            </span>
          </div>

          <div className="mt-4 space-y-3">
            {recommendations.map((rec, idx) => {
              const cfg = SEVERITY_CONFIG[rec.severity];
              const Icon = cfg.icon;
              return (
                <article
                  key={`${rec.severity}-${idx}`}
                  className={`rounded-xl border border-slate-200 border-l-4 p-3.5 ${cfg.borderCls} ${cfg.bgCls}`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide ${cfg.badgeCls}`}
                      >
                        <Icon className="h-3 w-3" />
                        <span>{cfg.label}</span>
                      </span>
                      <h3 className="text-sm font-extrabold text-slate-900">
                        {rec.title}
                      </h3>
                    </div>
                    <span className="flex items-center gap-2">
                      <span className="rounded-lg bg-white px-2.5 py-0.5 font-mono text-[11px] font-bold text-slate-800 shadow-2xs ring-1 ring-slate-200 tabular-nums">
                        {rec.metric_highlight}
                      </span>
                      {rec.severity === "critical" && onGoToBins && (
                        <button
                          type="button"
                          onClick={onGoToBins}
                          className="rounded-lg bg-rose-600 px-3 py-1 text-xs font-bold text-white transition hover:bg-rose-700"
                        >
                          Ir a vaciar ↓
                        </button>
                      )}
                      {rec.severity === "quality" && onGoToReview && (
                        <button
                          type="button"
                          onClick={onGoToReview}
                          className="rounded-lg bg-amber-600 px-3 py-1 text-xs font-bold text-white transition hover:bg-amber-700"
                        >
                          Revisar en HITL →
                        </button>
                      )}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-700">
                    {rec.detail}
                  </p>
                </article>
              );
            })}
          </div>
        </div>
  );
}

export function DataQualityCard({ insights }: ExecutiveInsightsPanelProps) {
  const dq = insights.data_quality;
  return (
    <div className="eco-glass-light-elevated flex flex-col justify-between rounded-3xl p-5 ">
          <div>
            <div className="flex items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-extrabold text-slate-900">
                  Calidad del Dato IA
                </h2>
                <p className="text-xs text-slate-500">
                  Confianza en vivo y calibración HITL
                </p>
              </div>
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-100 text-blue-700">
                <Cpu className="h-5 w-5" />
              </span>
            </div>

            <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-3.5">
              <div className="flex items-baseline justify-between">
                <span className="text-xs font-bold text-slate-600">
                  Confianza media en vivo
                </span>
                <span className="text-xl font-black text-slate-900 tabular-nums">
                  {dq.avg_confidence_pct.toFixed(1)}%
                </span>
              </div>
              <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
                <div
                  className="h-full rounded-full bg-blue-600 transition-all duration-300"
                  style={{
                    width: `${Math.min(100, Math.max(0, dq.avg_confidence_pct))}%`,
                  }}
                />
              </div>
              <p className="mt-2 text-[11px] text-slate-500 tabular-nums">
                {dq.high_confidence_rate_pct.toFixed(1)}% alta confianza (&ge;60%) ·
                Benchmark empírico: {dq.empirical_benchmark_precision_pct.toFixed(2)}%
              </p>
            </div>

            <dl className="mt-3.5 grid grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
                <dt className="text-[11px] font-semibold text-slate-500">
                  Tasa corrección
                </dt>
                <dd className="mt-1 text-lg font-black text-slate-900 tabular-nums">
                  {dq.manual_correction_rate_pct.toFixed(1)}%
                </dd>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
                <dt className="text-[11px] font-semibold text-slate-500">
                  Cola HITL pend.
                </dt>
                <dd className="mt-1 text-lg font-black text-amber-700 tabular-nums">
                  {dq.pending_active_learning_count}
                </dd>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
                <dt className="text-[11px] font-semibold text-slate-500">
                  HITL aprobadas
                </dt>
                <dd className="mt-1 text-lg font-black text-emerald-700 tabular-nums">
                  {dq.verified_active_learning_count}
                </dd>
              </div>
              <div
                className={`rounded-xl border p-3 ${
                  dq.active_prototypes_count > 0
                    ? "border-emerald-300 bg-emerald-50"
                    : "border-slate-100 bg-slate-50"
                }`}
              >
                <dt className="text-[11px] font-semibold text-slate-600">
                  Prototipos vivos
                </dt>
                <dd className="mt-1 text-lg font-black text-emerald-800 tabular-nums">
                  {dq.active_prototypes_count}
                </dd>
              </div>
            </dl>
          </div>

          <div className="mt-4 flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-[11px] text-slate-600">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
            <span>
              Al aprobar una corrección en la cola HITL, el Kiosco extrae su
              embedding semántico Deep Few-Shot 768-D (&lt;0.1 ms) y calibra ese
              objeto en vivo sin reiniciar el modelo ONNX.
            </span>
          </div>
        </div>
  );
}
