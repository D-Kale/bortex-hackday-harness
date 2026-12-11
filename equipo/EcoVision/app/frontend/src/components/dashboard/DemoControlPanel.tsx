"use client";

import { useState } from "react";
import {
  DatabaseZap,
  FlaskConical,
  RotateCcw,
  Sparkles,
  Trash2,
} from "lucide-react";

import { resetDemo, seedDemo, simulateDemoEvent } from "@/lib/api";
import type { DemoStatusResponse } from "@/types/ecovision";

interface DemoControlPanelProps {
  status: DemoStatusResponse;
  onChanged: () => Promise<void>;
}

export function DemoControlPanel({ status, onChanged }: DemoControlPanelProps) {
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [confirmWipeAll, setConfirmWipeAll] = useState<boolean>(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const runAction = async (
    key: string,
    fn: () => Promise<string>
  ): Promise<void> => {
    setBusyAction(key);
    setError(null);
    setMessage(null);
    try {
      const msg = await fn();
      setMessage(msg);
      setConfirmWipeAll(false);
      await onChanged();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Error ejecutando acción Demo."
      );
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <section
      aria-label="Consola de Modo Demo y Seed Reversible"
      className="eco-glass-light rounded-3xl p-5"
    >
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="inline-flex items-center gap-2 text-sm font-extrabold text-slate-900">
            <FlaskConical className="h-4 w-4 text-amber-700" />
            <span>Consola de Modo Demo / Seed Reversible (Regla 16)</span>
          </div>
          <p className="mt-1 text-xs text-slate-600 tabular-nums">
            Eventos reales en vivo:{" "}
            <strong className="text-slate-900">
              {status.real_events_count}
            </strong>{" "}
            · Eventos simulados Demo:{" "}
            <strong className="text-amber-800">
              {status.demo_events_count}
            </strong>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busyAction !== null}
            onClick={() =>
              void runAction("seed", async () => {
                const res = await seedDemo(140);
                return `Escenario Demo cargado (${res.events_inserted} eventos 24h, ${res.active_learning_seeded} muestras HITL).`;
              })
            }
            className="inline-flex items-center gap-1.5 rounded-xl bg-amber-600 px-3.5 py-2 text-xs font-extrabold text-white transition hover:bg-amber-700 disabled:opacity-50"
          >
            <DatabaseZap className="h-4 w-4" />
            <span>
              {busyAction === "seed"
                ? "Cargando..."
                : "Cargar Escenario Demo 24h"}
            </span>
          </button>

          <button
            type="button"
            disabled={busyAction !== null}
            onClick={() =>
              void runAction("simulate", async () => {
                const res = await simulateDemoEvent(
                  ["metal_cans", "non_recyclable"],
                  "ING"
                );
                return `Simulado lote multi-objeto (+${res.batch.total_points_awarded} pts para ${res.batch.team_code}).`;
              })
            }
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-900 transition hover:bg-slate-100 disabled:opacity-50"
          >
            <Sparkles className="h-4 w-4 text-blue-700" />
            <span>
              {busyAction === "simulate"
                ? "Simulando..."
                : "Simular Multi-Objeto en Vivo"}
            </span>
          </button>

          <button
            type="button"
            disabled={busyAction !== null || status.demo_events_count === 0}
            onClick={() =>
              void runAction("reset_demo", async () => {
                const res = await resetDemo("demo_only");
                return `Demo limpiado (${res.events_deleted} eliminados; ${res.remaining_real_events} eventos reales preservados).`;
              })
            }
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2 text-xs font-bold text-slate-800 transition hover:bg-slate-200 disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>
              {busyAction === "reset_demo"
                ? "Limpiando..."
                : "Limpiar Solo Demo"}
            </span>
          </button>

          {!confirmWipeAll ? (
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={() => setConfirmWipeAll(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-bold text-rose-800 transition hover:bg-rose-100 disabled:opacity-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Reiniciar Todo a 0</span>
            </button>
          ) : (
            <div className="inline-flex items-center gap-1.5 rounded-xl border border-rose-400 bg-rose-50 px-2.5 py-1">
              <span className="text-[11px] font-bold text-rose-900">
                ¿Confirmar borrado total?
              </span>
              <button
                type="button"
                disabled={busyAction !== null}
                onClick={() =>
                  void runAction("reset_all", async () => {
                    await resetDemo("all");
                    return "Estación reiniciada completamente a 0.";
                  })
                }
                className="rounded-lg bg-rose-700 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-rose-800"
              >
                Sí, borrar todo
              </button>
              <button
                type="button"
                onClick={() => setConfirmWipeAll(false)}
                className="rounded-lg bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
              >
                Cancelar
              </button>
            </div>
          )}
        </div>
      </div>

      {message && (
        <p className="mt-3 rounded-lg bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-900">
          {message}
        </p>
      )}
      {error && (
        <p className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-800">
          {error}
        </p>
      )}
    </section>
  );
}
