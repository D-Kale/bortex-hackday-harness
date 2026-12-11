import {
  AlertTriangle,
  Info,
  Leaf,
  Package,
  Recycle,
  Scale,
  ShieldCheck,
} from "lucide-react";

import type { AnalyticsSummary } from "@/types/ecovision";

interface KpiSummaryGridProps {
  summary: AnalyticsSummary;
}

export function KpiSummaryGrid({ summary }: KpiSummaryGridProps) {
  const cards = [
    {
      label: "Total clasificados",
      value: summary.total_items.toLocaleString("es-MX"),
      sub: `${summary.recycled_items} reciclables · ${summary.non_recyclable_items} rechazo`,
      icon: Package,
      accent: "text-slate-900",
      badgeBg: "bg-slate-100 text-slate-700",
    },
    {
      label: "Tasa de reciclaje efectivo",
      value: `${summary.recycling_rate_pct.toFixed(1)}%`,
      sub:
        summary.total_items > 0
          ? `${summary.recycled_items} de ${summary.total_items} aprovechados`
          : "Sin registros en ventana",
      icon: Recycle,
      accent: "text-emerald-700",
      badgeBg: "bg-emerald-100 text-emerald-800",
    },
    {
      label: "Material recuperado (est.)",
      value: `${summary.estimated_weight_kg.toFixed(2)} kg`,
      sub: "Peso estimado según waste_rules.json",
      icon: Scale,
      accent: "text-blue-700",
      badgeBg: "bg-blue-100 text-blue-800",
    },
    {
      label: "CO₂ evitado (est.)",
      value: `${summary.estimated_co2_saved_kg.toFixed(2)} kg`,
      sub: "Equivalencia ambiental estimada",
      icon: Leaf,
      accent: "text-emerald-800",
      badgeBg: "bg-emerald-100 text-emerald-900",
    },
    {
      label: "Contaminación evitada",
      value: summary.contamination_prevented_count.toLocaleString("es-MX"),
      sub: `${summary.contamination_prevented_rate_pct.toFixed(1)}% interceptados · ${summary.active_alerts_count} ${
        summary.active_alerts_count === 1 ? "alerta" : "alertas"
      }`,
      icon: summary.active_alerts_count > 0 ? AlertTriangle : ShieldCheck,
      accent:
        summary.active_alerts_count > 0 ? "text-amber-700" : "text-slate-900",
      badgeBg:
        summary.active_alerts_count > 0
          ? "bg-amber-100 text-amber-900"
          : "bg-slate-100 text-slate-700",
    },
  ];

  return (
    <section aria-label="Indicadores clave de sostenibilidad">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <article
              key={card.label}
              className="eco-glass-light flex flex-col justify-between rounded-2xl p-5 transition duration-200 hover:-translate-y-0.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-slate-500">
                  {card.label}
                </span>
                <span
                  className={`flex h-8 w-8 items-center justify-center rounded-lg ${card.badgeBg}`}
                >
                  <Icon className="h-4 w-4" />
                </span>
              </div>
              <p
                className={`mt-3 text-3xl font-black tracking-tight tabular-nums ${card.accent}`}
              >
                {card.value}
              </p>
              <p className="mt-1.5 text-xs text-slate-600 tabular-nums">
                {card.sub}
              </p>
            </article>
          );
        })}
      </div>

      <div className="eco-glass-light mt-3 flex items-start gap-2 rounded-2xl px-4 py-2.5 text-xs text-slate-600">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
        <p>
          <strong className="text-slate-800">Transparencia metodológica:</strong>{" "}
          {summary.methodology_disclaimer}
        </p>
      </div>
    </section>
  );
}
