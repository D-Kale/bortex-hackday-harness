import { ShieldCheck } from "lucide-react";

import type { ContaminationMetrics, ContaminationReason } from "@/types/ecovision";

interface ContaminationCardProps {
  metrics: ContaminationMetrics;
}

const REASON_LABELS: ReadonlyArray<{
  key: ContaminationReason;
  label: string;
  color: string;
}> = [
  {
    key: "non_recyclable_intercepted",
    label: "No reciclables interceptados",
    color: "#374151",
  },
  {
    key: "low_confidence_redirected",
    label: "Dudosas (<60%) redirigidas",
    color: "#D97706",
  },
  {
    key: "manual_correction_prevented",
    label: "Correcciones manuales preventivas",
    color: "#1D4ED8",
  },
];

export function ContaminationCard({ metrics }: ContaminationCardProps) {
  const denom = Math.max(1, metrics.total_prevented);

  return (
    <section
      aria-label="Índice de Contaminación Evitada"
      className="eco-glass-light flex flex-col justify-between rounded-3xl p-5"
    >
      <div>
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="text-base font-extrabold text-slate-900">
              Índice de Contaminación Evitada
            </h2>
            <p className="text-xs text-slate-500">
              Residuos no reciclables o dudosos desviados a tiempo
            </p>
          </div>
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-100 text-emerald-800">
            <ShieldCheck className="h-5 w-5" />
          </span>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-3">
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
            <p className="text-xs font-semibold text-slate-500">
              Incidentes evitados
            </p>
            <p className="mt-1 text-3xl font-black text-slate-900 tabular-nums">
              {metrics.total_prevented}
            </p>
          </div>
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5">
            <p className="text-xs font-semibold text-emerald-900">
              Lotes protegidos (est.)
            </p>
            <p className="mt-1 text-3xl font-black text-emerald-800 tabular-nums">
              {metrics.estimated_protected_batches}
            </p>
          </div>
        </div>

        <div className="mt-4 space-y-3">
          {REASON_LABELS.map((reason) => {
            const count = metrics.by_reason[reason.key] ?? 0;
            const pct =
              metrics.total_prevented > 0
                ? Math.round((count / denom) * 100)
                : 0;
            return (
              <div key={reason.key}>
                <div className="flex items-center justify-between text-xs tabular-nums">
                  <span className="font-semibold text-slate-700">
                    {reason.label}
                  </span>
                  <span className="font-bold text-slate-900">
                    {count} ({pct}%)
                  </span>
                </div>
                <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{
                      width: `${pct}%`,
                      backgroundColor: reason.color,
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <p className="mt-4 border-t border-slate-100 pt-3 text-[11px] leading-relaxed text-slate-500">
        {metrics.methodology_note}
      </p>
    </section>
  );
}
