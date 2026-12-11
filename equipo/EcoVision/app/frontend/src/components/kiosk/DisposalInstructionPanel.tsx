"use client";

import { Award, Flame, Leaf, Scale, ScanLine } from "lucide-react";

import {
  LowConfidenceInlineCard,
  ResidueDetectionCard,
} from "@/components/kiosk/ResidueDetectionCard";
import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import type {
  TrackedDetection,
  WasteCategoryId,
  WasteCategoryRule,
} from "@/types/ecovision";

interface DisposalInstructionPanelProps {
  detections: TrackedDetection[];
  categories: WasteCategoryRule[];
  categoryMap: Partial<Record<WasteCategoryId, WasteCategoryRule>>;
  stabilizationSeconds: number;
  activeTeamName: string;
  activeTeamStreak: number;
  compactIdle?: boolean;
  onRequestCorrection: (det: TrackedDetection) => void;
  onCloseCard?: () => void;
}

export function DisposalInstructionPanel({
  detections,
  categories,
  categoryMap,
  stabilizationSeconds,
  activeTeamName,
  activeTeamStreak,
  compactIdle = false,
  onRequestCorrection,
  onCloseCard,
}: DisposalInstructionPanelProps) {
  const confidentDetections = detections.filter((d) => !d.is_low_confidence);
  const uncertainDetections = detections.filter((d) => d.is_low_confidence);

  // Idle state: Dark Glass invitation + 5-bin inclusive WCAG wayfinding legend
  if (confidentDetections.length === 0) {
    return (
      <section
        aria-label="En espera de residuo"
        className={`eco-glass-dark flex flex-col justify-between rounded-3xl ${
          compactIdle ? "p-4" : "p-5"
        }`}
      >
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-400/35 bg-emerald-500/15 px-3 py-1 text-xs font-bold text-emerald-200">
              <ScanLine className="h-4 w-4 text-emerald-400" />
              <span>Zona de escaneo lista · {stabilizationSeconds} s</span>
            </div>
            <span className="inline-flex items-center gap-1 rounded-lg border border-emerald-400/30 bg-emerald-500/15 px-2.5 py-1 text-xs font-extrabold text-emerald-300 tabular-nums">
              <Flame className="h-3.5 w-3.5 text-emerald-400" />
              <span>
                {activeTeamName} · Racha {activeTeamStreak}
              </span>
            </span>
          </div>
          <h2
            className={`font-black tracking-tight text-white ${
              compactIdle ? "mt-3 text-xl" : "mt-3.5 text-2xl"
            }`}
          >
            Pasa un producto por el recuadro central
          </h2>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
            Solo se analiza el objeto dentro de la{" "}
            <strong className="text-white">Zona de Escaneo</strong> (ignorando
            fondo y ropa). Se clasifica y añade al checklist en{" "}
            <strong className="text-emerald-300">
              {stabilizationSeconds} s
            </strong>
            .
          </p>

          <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {categories.map((cat) => (
              <div
                key={cat.id}
                className="flex items-center justify-between gap-2 rounded-2xl border border-white/10 bg-white/[0.05] px-2.5 py-2 transition hover:bg-white/[0.09]"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <div
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl shadow-md"
                    style={{
                      backgroundColor: cat.accessibility.color_hex,
                      color: cat.accessibility.text_on_color_hex,
                    }}
                  >
                    <BinShapeIcon
                      shape={cat.accessibility.shape}
                      size={22}
                      fill="transparent"
                      stroke={cat.accessibility.text_on_color_hex}
                      label={`${cat.display_name} — ${cat.accessibility.shape_label_es}`}
                    />
                  </div>
                  <div className="min-w-0">
                    <p className="truncate text-xs font-bold text-slate-100">
                      {cat.display_name}
                    </p>
                    <p className="truncate text-[11px] text-slate-400 tabular-nums">
                      {cat.accessibility.shape_label_es} · ~
                      {cat.metrics.estimated_weight_g} g
                    </p>
                  </div>
                </div>
                <span className="shrink-0 rounded-lg border border-emerald-400/30 bg-emerald-500/20 px-2 py-0.5 font-mono text-[11px] font-extrabold text-emerald-200 tabular-nums">
                  +{cat.metrics.eco_points} pts
                </span>
              </div>
            ))}
          </div>
        </div>
      </section>
    );
  }

  // Single confident residue -> full detailed Dark Glass ResidueDetectionCard
  if (confidentDetections.length === 1) {
    const det = confidentDetections[0];
    const rule = categoryMap[det.category_id];
    if (!rule) return null;

    return (
      <section
        aria-label={`Tarjeta de residuo detectado: ${rule.display_name}`}
        className="flex h-full flex-col gap-3"
      >
        <div className="flex-1">
          <ResidueDetectionCard
            detection={det}
            rule={rule}
            stabilizationSeconds={stabilizationSeconds}
            compact={false}
            onRequestCorrection={onRequestCorrection}
            onClose={onCloseCard}
          />
        </div>

        {uncertainDetections.map((unc) => (
          <LowConfidenceInlineCard
            key={unc.track_id}
            detection={unc}
            onRequestCorrection={onRequestCorrection}
          />
        ))}

        <div className="eco-glass-dark flex items-center justify-between rounded-2xl px-4 py-2.5 text-xs">
          <span className="font-semibold text-slate-300">
            Equipo activo:{" "}
            <strong className="text-white">{activeTeamName}</strong>
          </span>
          <span className="inline-flex items-center gap-1 font-extrabold text-emerald-300 tabular-nums">
            <Flame className="h-3.5 w-3.5 text-emerald-400" />
            <span>Racha {activeTeamStreak}</span>
          </span>
        </div>
      </section>
    );
  }

  // Multi-object view (2..4 residues simultaneously): Dark Glass Batch summary + 1 card per residue
  const visibleItems = confidentDetections.slice(0, 4);
  const totalBatchPoints = visibleItems.reduce(
    (sum, det) => sum + (categoryMap[det.category_id]?.metrics.eco_points ?? 0),
    0
  );
  const totalBatchWeightG = visibleItems.reduce(
    (sum, det) =>
      sum + (categoryMap[det.category_id]?.metrics.estimated_weight_g ?? 0),
    0
  );
  const totalBatchCo2G = visibleItems.reduce(
    (sum, det) =>
      sum + (categoryMap[det.category_id]?.metrics.co2_saved_g ?? 0),
    0
  );

  return (
    <section
      aria-label="Tarjetas individuales de residuos detectados"
      className="eco-glass-dark flex h-full flex-col gap-3 rounded-3xl p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
        <div>
          <h2 className="text-lg font-black text-white">
            {confidentDetections.length} residuos detectados a la vez
          </h2>
          <p className="text-xs text-slate-400">
            Una tarjeta por cada residuo marcado (#1, #2...) sobre el video.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1 rounded-lg border border-white/12 bg-white/8 px-2.5 py-1 text-xs font-bold text-slate-200 tabular-nums">
            <Scale className="h-3.5 w-3.5 text-slate-400" />
            <span>~{totalBatchWeightG.toFixed(0)} g</span>
          </span>
          <span className="inline-flex items-center gap-1 rounded-lg border border-white/12 bg-white/8 px-2.5 py-1 text-xs font-bold text-slate-200 tabular-nums">
            <Leaf className="h-3.5 w-3.5 text-emerald-400" />
            <span>{totalBatchCo2G.toFixed(0)} g CO₂</span>
          </span>
          <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-3 py-1 text-xs font-black text-slate-950 tabular-nums shadow-md shadow-emerald-500/25">
            <Award className="h-3.5 w-3.5" />
            <span>Total: +{totalBatchPoints} Eco-Puntos</span>
          </span>
        </div>
      </div>

      <div className="grid flex-1 grid-cols-1 gap-3">
        {visibleItems.map((det) => {
          const rule = categoryMap[det.category_id];
          if (!rule) return null;
          return (
            <ResidueDetectionCard
              key={det.track_id}
              detection={det}
              rule={rule}
              stabilizationSeconds={stabilizationSeconds}
              compact={true}
              onRequestCorrection={onRequestCorrection}
              onClose={onCloseCard}
            />
          );
        })}
      </div>

      {uncertainDetections.map((unc) => (
        <LowConfidenceInlineCard
          key={unc.track_id}
          detection={unc}
          onRequestCorrection={onRequestCorrection}
        />
      ))}
    </section>
  );
}
