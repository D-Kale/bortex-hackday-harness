"use client";

import Link from "next/link";
import { QRCodeSVG } from "qrcode.react";
import {
  AlertTriangle,
  ArrowRight,
  Award,
  CheckCircle2,
  ExternalLink,
  Flame,
  MapPin,
  PencilLine,
  Scale,
  X,
} from "lucide-react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import { getPublicQrOrigin } from "@/lib/api";
import type {
  BatchConfirmedMessage,
  ConfirmedBatchItem,
  WasteCategoryId,
  WasteCategoryRule,
} from "@/types/ecovision";

interface QrRewardCardProps {
  batch: BatchConfirmedMessage;
  categoryMap: Partial<Record<WasteCategoryId, WasteCategoryRule>>;
  onDismiss: () => void;
  /** Cierra solo este panel; el ticket sigue disponible con "Ver QR". */
  onClose?: () => void;
  onCorrectConfirmedItem?: (item: ConfirmedBatchItem) => void;
}

export function QrRewardCard({
  batch,
  categoryMap,
  onDismiss,
  onClose,
  onCorrectConfirmedItem,
}: QrRewardCardProps) {
  const qrUrl = `${getPublicQrOrigin()}${batch.qr_claim_path}`;
  const firstCorrectable = batch.items.find((i) => i.bbox !== null) ?? null;
  const totalWeightG = batch.items.reduce(
    (sum, item) =>
      sum + (categoryMap[item.category_id]?.metrics.estimated_weight_g ?? 0),
    0
  );

  return (
    <section
      aria-label="Residuo registrado y puntaje ganado"
      className="eco-glass-dark-glow flex flex-col rounded-3xl p-4"
    >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/40 bg-emerald-500/20 px-3 py-1 text-xs font-extrabold text-emerald-200">
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            <span>Clasificación confirmada</span>
          </span>
          <span className="inline-flex items-center gap-2">
            <span className="inline-flex items-center gap-1 font-mono text-xs font-bold text-emerald-300 tabular-nums">
              <Flame className="h-4 w-4 text-emerald-400" />
              <span>
                Equipo {batch.team_code} · Racha {batch.team_streak}
              </span>
            </span>
            {onClose && (
              <button
                type="button"
                onClick={onClose}
                aria-label="Cerrar panel del QR"
                title="Cerrar"
                className="rounded-lg border border-white/15 bg-white/8 p-1.5 text-slate-200 transition hover:bg-white/15 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </span>
        </div>

        {/* Glowing Emerald Earned Points Banner */}
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-400/40 bg-gradient-to-r from-emerald-600/35 via-emerald-500/20 to-teal-500/15 px-3 py-2.5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-500 text-slate-950 shadow-lg shadow-emerald-500/35">
              <Award className="h-6 w-6" />
            </div>
            <div>
              <p className="font-mono text-[10px] font-bold tracking-wider text-emerald-200 uppercase">
                Puntaje ganado
              </p>
              <p className="text-2xl font-black leading-none text-white tabular-nums">
                +{batch.total_points_awarded} Eco-Puntos
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1 rounded-lg border border-white/15 bg-slate-950/55 px-2.5 py-1.5 text-xs font-bold text-slate-100 tabular-nums">
              <Scale className="h-3.5 w-3.5 text-slate-400" />
              <span>~{totalWeightG.toFixed(0)} g aprox.</span>
            </span>
            <span className="rounded-lg border border-emerald-400/30 bg-slate-950/55 px-2.5 py-1.5 text-xs font-bold text-emerald-200 tabular-nums">
              {batch.total_co2_saved_g > 0
                ? `${batch.total_co2_saved_g.toFixed(0)} g CO₂`
                : "Contaminación evitada"}
            </span>
          </div>
        </div>

        {/* Itemized breakdown card per confirmed residue */}
        <div className="mt-3 space-y-1.5">
          {batch.items.map((item) => {
            const rule = categoryMap[item.category_id];
            if (!rule) return null;
            const itemName =
              item.detected_item_es?.trim() || rule.display_name;

            return (
              <div
                key={item.event_id}
                className="flex items-center justify-between gap-3 rounded-2xl border border-white/12 bg-white/[0.06] px-3 py-2"
                style={{
                  borderLeftWidth: "4px",
                  borderLeftColor: rule.accessibility.color_hex,
                }}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <div
                    className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl shadow-sm"
                    style={{
                      backgroundColor: rule.accessibility.color_hex,
                      color: rule.accessibility.text_on_color_hex,
                    }}
                  >
                    <BinShapeIcon
                      shape={rule.accessibility.shape}
                      size={24}
                      fill="transparent"
                      stroke={rule.accessibility.text_on_color_hex}
                      label={rule.accessibility.shape_label_es}
                    />
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <p className="truncate text-sm font-black text-white">
                        {itemName}
                      </p>
                      <span className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-bold text-slate-200">
                        {rule.display_name}
                      </span>
                    </div>
                    <p className="flex items-center gap-1 truncate text-xs font-semibold text-slate-300">
                      <MapPin className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      <span className="truncate">
                        {rule.bin_name} ({rule.accessibility.shape_label_es})
                      </span>
                    </p>
                  </div>
                </div>
                <span className="shrink-0 rounded-lg border border-emerald-400/35 bg-emerald-500/20 px-2.5 py-1 font-mono text-xs font-black text-emerald-200 tabular-nums">
                  +{item.eco_points_awarded} pts
                </span>
              </div>
            );
          })}
        </div>

        {/* High-Contrast Pure White Optical QR Plate inside Dark Glass container */}
        <div className="mt-3 flex flex-col items-center gap-3 rounded-2xl border border-white/12 bg-white/[0.05] p-3 sm:flex-row">
          <div className="rounded-2xl bg-white p-2.5 shadow-lg shadow-black/40">
            <QRCodeSVG
              value={qrUrl}
              size={92}
              level="M"
              includeMargin={false}
              bgColor="#FFFFFF"
              fgColor="#0F172A"
            />
          </div>
          <div className="flex-1 text-center sm:text-left">
            <h3 className="text-sm font-extrabold text-white">
              Escanea y reclama tus Eco-Puntos
            </h3>
            <p className="mt-1 text-xs leading-relaxed text-slate-300">
              Consulta tu impacto en el móvil o asigna estos puntos a tu equipo.
              Generado 100% en local.
            </p>
            <div className="mt-2.5 flex flex-wrap items-center justify-center gap-2 sm:justify-start">
              <Link
                href={batch.qr_claim_path}
                target="_blank"
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3.5 py-1.5 text-xs font-extrabold text-slate-950 shadow-sm shadow-emerald-500/30 transition hover:bg-emerald-400"
              >
                <span>Abrir vista móvil</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </Link>
              <span className="font-mono text-[11px] text-slate-400">
                Código: {batch.qr_token}
              </span>
            </div>
          </div>
        </div>

        {batch.bin_alerts.length > 0 && (
          <div className="mt-3 flex items-start gap-2 rounded-xl border border-amber-400/45 bg-amber-500/15 px-3.5 py-2.5 text-xs font-semibold text-amber-100">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <span>
              Aviso operativo:{" "}
              {batch.bin_alerts
                .map((a) => {
                  const r = categoryMap[a.category_id];
                  return `${r?.display_name ?? a.category_id} (${a.fill_percentage.toFixed(0)}%, ${a.eta_label})`;
                })
                .join(" · ")}
            </span>
          </div>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-3">
        {firstCorrectable && onCorrectConfirmedItem ? (
          <button
            type="button"
            onClick={() => onCorrectConfirmedItem(firstCorrectable)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/8 px-3.5 py-2 text-xs font-bold text-slate-200 transition hover:bg-white/15"
          >
            <PencilLine className="h-4 w-4 text-sky-400" />
            <span>¿Error? Corregir</span>
          </button>
        ) : (
          <span />
        )}

        <button
          type="button"
          onClick={onDismiss}
          className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-2.5 text-sm font-extrabold text-slate-950 shadow-md transition hover:bg-slate-200"
        >
          <span>Siguiente residuo</span>
          <ArrowRight className="h-4 w-4" />
        </button>
      </div>
    </section>
  );
}
