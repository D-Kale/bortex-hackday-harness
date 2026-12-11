"use client";

import { useState } from "react";
import { Clock } from "lucide-react";

import type { TimeseriesBucket, TimeseriesResponse } from "@/types/ecovision";

interface PeakHoursChartProps {
  timeseries: TimeseriesResponse;
}

export function PeakHoursChart({ timeseries }: PeakHoursChartProps) {
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);
  const buckets = timeseries.buckets;
  const maxVal = Math.max(
    4,
    ...buckets.map((b) => b.total)
  );

  const chartHeight = 172;
  const chartTopPad = 14;
  const chartBottomPad = 26;
  const usableHeight = chartHeight - chartTopPad - chartBottomPad;
  const slotWidth = 24;
  const barWidth = 15;
  const viewWidth = Math.max(320, buckets.length * slotWidth + 16);

  const activeBucket: TimeseriesBucket | null =
    selectedIdx !== null && buckets[selectedIdx]
      ? buckets[selectedIdx]
      : null;

  return (
    <section
      aria-label="Horas pico y actividad por hora"
      className="eco-glass-light flex flex-col justify-between rounded-3xl p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-extrabold text-slate-900">
            Actividad por hora y horas pico (24h)
          </h2>
          <p className="text-xs text-slate-500">
            Reciclables vs. no reciclables (UTC)
          </p>
        </div>

        <div className="inline-flex items-center gap-1.5 rounded-xl border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-bold text-blue-950 tabular-nums">
          <Clock className="h-3.5 w-3.5 text-blue-700" />
          <span>
            {timeseries.peak_hour && timeseries.peak_count > 0
              ? `Hora pico: ${timeseries.peak_hour} (${timeseries.peak_count} ítems)`
              : "Sin hora pico aún"}
          </span>
        </div>
      </div>

      {/* Interactive readout strip */}
      <div className="mt-3 flex min-h-[28px] flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-1.5 text-xs text-slate-700 tabular-nums">
        {activeBucket ? (
          <>
            <span className="font-bold text-slate-900">
              Hora {activeBucket.hour_label}
            </span>
            <span>
              Total: <strong>{activeBucket.total}</strong> · Reciclables:{" "}
              <strong className="text-emerald-700">
                {activeBucket.recyclable}
              </strong>{" "}
              · No reciclables:{" "}
              <strong className="text-slate-700">
                {activeBucket.non_recyclable}
              </strong>
            </span>
          </>
        ) : (
          <span className="text-slate-500">
            Pasa el puntero sobre cualquier barra para ver el detalle por hora.
          </span>
        )}
      </div>

      <div className="mt-3 w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${viewWidth} ${chartHeight}`}
          className="h-48 w-full min-w-[420px]"
          role="img"
          aria-label="Gráfica de barras por hora de residuos clasificados"
        >
          {/* Horizontal reference gridlines */}
          {[0, 0.5, 1].map((frac) => {
            const y = chartTopPad + usableHeight * (1 - frac);
            return (
              <line
                key={frac}
                x1={4}
                x2={viewWidth - 4}
                y1={y}
                y2={y}
                stroke="#E2E8F0"
                strokeDasharray={frac === 0 ? undefined : "3 3"}
                strokeWidth={1}
              />
            );
          })}

          {buckets.map((bucket, idx) => {
            const x = 10 + idx * slotWidth;
            const totalH = (bucket.total / maxVal) * usableHeight;
            const recH = (bucket.recyclable / maxVal) * usableHeight;
            const nonRecH = Math.max(0, totalH - recH);

            const baseY = chartTopPad + usableHeight;
            const recY = baseY - recH;
            const nonRecY = recY - nonRecH;
            const isPeak =
              timeseries.peak_count > 0 &&
              bucket.hour_label === timeseries.peak_hour &&
              bucket.total === timeseries.peak_count;
            const isSelected = selectedIdx === idx;

            return (
              <g
                key={bucket.hour_iso}
                className="cursor-pointer"
                onMouseEnter={() => setSelectedIdx(idx)}
                onMouseLeave={() => setSelectedIdx(null)}
                onClick={() =>
                  setSelectedIdx((prev) => (prev === idx ? null : idx))
                }
              >
                {/* Invisible hit column */}
                <rect
                  x={x - 3}
                  y={chartTopPad}
                  width={slotWidth}
                  height={usableHeight}
                  fill={isSelected ? "rgba(15, 23, 42, 0.05)" : "transparent"}
                  rx={3}
                />

                {/* Recyclable segment (bottom) */}
                {recH > 0 && (
                  <rect
                    x={x}
                    y={recY}
                    width={barWidth}
                    height={recH}
                    rx={nonRecH > 0 ? 0 : 3}
                    fill={isPeak ? "#1D4ED8" : "#15803D"}
                  />
                )}

                {/* Non-recyclable segment (top) */}
                {nonRecH > 0 && (
                  <rect
                    x={x}
                    y={nonRecY}
                    width={barWidth}
                    height={nonRecH}
                    rx={3}
                    fill="#475569"
                  />
                )}

                {/* Peak crown dot */}
                {isPeak && (
                  <circle
                    cx={x + barWidth / 2}
                    cy={Math.max(6, nonRecY - 6)}
                    r={3.5}
                    fill="#1D4ED8"
                  />
                )}

                {/* Hour label every 3 hours */}
                {idx % 3 === 0 && (
                  <text
                    x={x + barWidth / 2}
                    y={chartHeight - 6}
                    textAnchor="middle"
                    fontSize="9.5"
                    fill="#64748B"
                    fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                  >
                    {bucket.hour_label.slice(0, 2)}h
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[#15803D]" />
          <span>Reciclables</span>
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[#475569]" />
          <span>No reciclables</span>
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[#1D4ED8]" />
          <span>Hora pico</span>
        </span>
      </div>
    </section>
  );
}
