"use client";

import { useState } from "react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import type {
  CategoryBreakdown,
  WasteCategoryId,
  WasteCategoryRule,
} from "@/types/ecovision";

interface MaterialDistributionChartProps {
  items: CategoryBreakdown[];
  totalItems: number;
  categoryMap: Partial<Record<WasteCategoryId, WasteCategoryRule>>;
}

export function MaterialDistributionChart({
  items,
  totalItems,
  categoryMap,
}: MaterialDistributionChartProps) {
  const [hoveredId, setHoveredId] = useState<WasteCategoryId | null>(null);

  const radius = 64;
  const strokeWidth = 22;
  const circumference = 2 * Math.PI * radius;

  // Build non-overlapping SVG donut segments
  const segments = items.reduce<
    Array<{
      categoryId: WasteCategoryId;
      color: string;
      dashLength: number;
      offset: number;
      count: number;
      percentage: number;
    }>
  >((acc, entry) => {
    const rule = categoryMap[entry.category_id];
    const ratio = totalItems > 0 ? entry.count / totalItems : 0;
    const dashLength = ratio * circumference;
    const previousTotal = acc.reduce((sum, s) => sum + s.dashLength, 0);
    acc.push({
      categoryId: entry.category_id,
      color: rule?.accessibility.color_hex ?? "#64748B",
      dashLength,
      offset: -previousTotal,
      count: entry.count,
      percentage: entry.percentage,
    });
    return acc;
  }, []);

  const hoveredItem = hoveredId
    ? items.find((i) => i.category_id === hoveredId) ?? null
    : null;
  const hoveredRule = hoveredId ? categoryMap[hoveredId] ?? null : null;

  return (
    <section
      aria-label="Distribución de residuos por material"
      className="eco-glass-light flex flex-col rounded-3xl p-5"
    >
      <div className="flex items-baseline justify-between gap-2">
        <div>
          <h2 className="text-base font-extrabold text-slate-900">
            Distribución por material
          </h2>
          <p className="text-xs text-slate-500">
            Colores y formas sincronizados desde waste_rules.json
          </p>
        </div>
        <span className="font-mono text-xs text-slate-500 tabular-nums">
          {totalItems} ítems
        </span>
      </div>

      <div className="mt-5 grid grid-cols-1 items-center gap-6 md:grid-cols-12">
        {/* Vector Donut SVG */}
        <div className="flex flex-col items-center justify-center md:col-span-5">
          <div className="relative flex h-44 w-44 items-center justify-center">
            <svg
              viewBox="0 0 180 180"
              className="h-full w-full -rotate-90"
              role="img"
              aria-label="Gráfica circular de distribución por categoría"
            >
              <circle
                cx="90"
                cy="90"
                r={radius}
                fill="none"
                stroke="#E2E8F0"
                strokeWidth={strokeWidth}
              />
              {totalItems > 0 &&
                segments.map((seg) =>
                  seg.dashLength > 0 ? (
                    <circle
                      key={seg.categoryId}
                      cx="90"
                      cy="90"
                      r={radius}
                      fill="none"
                      stroke={seg.color}
                      strokeWidth={
                        hoveredId === seg.categoryId
                          ? strokeWidth + 4
                          : strokeWidth
                      }
                      strokeDasharray={`${seg.dashLength} ${circumference}`}
                      strokeDashoffset={seg.offset}
                      className="cursor-pointer transition-all duration-150"
                      onMouseEnter={() => setHoveredId(seg.categoryId)}
                      onMouseLeave={() => setHoveredId(null)}
                    />
                  ) : null
                )}
            </svg>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
              <span className="text-2xl font-black text-slate-900 tabular-nums">
                {hoveredItem ? `${hoveredItem.percentage.toFixed(0)}%` : totalItems}
              </span>
              <span className="max-w-[96px] truncate text-[11px] font-semibold text-slate-500">
                {hoveredRule ? hoveredRule.short_label : "Total ítems"}
              </span>
            </div>
          </div>
        </div>

        {/* Horizontal Bars + Metrics Table */}
        <div className="space-y-3 md:col-span-7">
          {items.map((entry) => {
            const rule = categoryMap[entry.category_id];
            if (!rule) return null;
            const isHovered = hoveredId === entry.category_id;
            return (
              <div
                key={entry.category_id}
                onMouseEnter={() => setHoveredId(entry.category_id)}
                onMouseLeave={() => setHoveredId(null)}
                className={`rounded-xl border p-2.5 transition ${
                  isHovered
                    ? "border-slate-400 bg-slate-50"
                    : "border-slate-100 bg-white"
                }`}
              >
                <div className="flex items-center justify-between gap-2 text-xs">
                  <div className="flex min-w-0 items-center gap-2">
                    <span
                      className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md"
                      style={{
                        backgroundColor: rule.accessibility.color_hex,
                        color: rule.accessibility.text_on_color_hex,
                      }}
                    >
                      <BinShapeIcon
                        shape={rule.accessibility.shape}
                        size={15}
                        fill="transparent"
                        stroke={rule.accessibility.text_on_color_hex}
                        label={rule.accessibility.shape_label_es}
                      />
                    </span>
                    <span className="truncate font-bold text-slate-900">
                      {rule.display_name}
                    </span>
                  </div>
                  <div className="flex shrink-0 items-baseline gap-2 tabular-nums">
                    <span className="font-extrabold text-slate-900">
                      {entry.count}
                    </span>
                    <span className="text-slate-500">
                      ({entry.percentage.toFixed(1)}%)
                    </span>
                  </div>
                </div>

                <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{
                      width: `${Math.min(100, entry.percentage)}%`,
                      backgroundColor: rule.accessibility.color_hex,
                    }}
                  />
                </div>

                <div className="mt-1 flex justify-between text-[11px] text-slate-500 tabular-nums">
                  <span>Peso est.: {entry.estimated_weight_g.toFixed(0)} g</span>
                  <span>CO₂ est.: {entry.co2_saved_g.toFixed(0)} g</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
