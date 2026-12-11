"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Clock,
  Leaf,
  RefreshCw,
  Trophy,
  Users,
} from "lucide-react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import { useWasteRules } from "@/hooks/useWasteRules";
import {
  claimQrToken,
  EcoVisionApiError,
  fetchClaimDetail,
} from "@/lib/api";
import type { QrClaimActionResponse, QrClaimDetail } from "@/types/ecovision";

type ErrorKind = "not_found" | "expired" | "network" | null;

function ClaimTokenContent() {
  const params = useParams<{ token: string }>();
  const token = typeof params?.token === "string" ? params.token : "";

  const { categoryMap } = useWasteRules();
  const [detail, setDetail] = useState<QrClaimDetail | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorKind, setErrorKind] = useState<ErrorKind>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [selectedTeamCode, setSelectedTeamCode] = useState<string>("VIS");
  const [alias, setAlias] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [claimResult, setClaimResult] = useState<QrClaimActionResponse | null>(
    null
  );
  const [submitError, setSubmitError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let active = true;

    fetchClaimDetail(token)
      .then((data) => {
        if (!active) return;
        setDetail(data);
        setSelectedTeamCode(
          data.team_code ?? data.teams_available[0]?.team_code ?? "VIS"
        );
        setErrorKind(null);
        setErrorMessage(null);
      })
      .catch((err: unknown) => {
        if (!active) return;
        if (err instanceof EcoVisionApiError) {
          if (err.status === 410) {
            setErrorKind("expired");
            setErrorMessage("Este código QR ya expiró.");
          } else if (err.status === 404) {
            setErrorKind("not_found");
            setErrorMessage("Código QR no encontrado en la estación local.");
          } else {
            setErrorKind("network");
            setErrorMessage(err.message);
          }
        } else {
          setErrorKind("network");
          setErrorMessage("No se pudo consultar el código QR.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [token]);

  const handleClaim = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!token) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const response = await claimQrToken(token, {
        team_code: selectedTeamCode,
        claimed_by_label: alias.trim() || undefined,
      });
      setClaimResult(response);
      // Refresh detail so leaderboard reflects updated totals
      const refreshed = await fetchClaimDetail(token);
      setDetail(refreshed);
    } catch (err) {
      if (
        err instanceof EcoVisionApiError &&
        err.errorCode === "TOKEN_ALREADY_CLAIMED"
      ) {
        setSubmitError("Estos Eco-Puntos ya fueron reclamados anteriormente.");
        try {
          const refreshed = await fetchClaimDetail(token);
          setDetail(refreshed);
        } catch {
          // Ignore secondary refresh error
        }
      } else {
        setSubmitError(
          err instanceof Error
            ? err.message
            : "No se pudieron reclamar los Eco-Puntos."
        );
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <main className="eco-canvas-dark flex min-h-screen items-center justify-center p-4">
        <div className="eco-glass-dark flex items-center gap-3 rounded-2xl px-6 py-5">
          <RefreshCw className="h-5 w-5 animate-spin text-emerald-400" />
          <span className="text-sm font-semibold text-slate-100">
            Consultando tus Eco-Puntos...
          </span>
        </div>
      </main>
    );
  }

  if (errorKind || !detail) {
    return (
      <main className="eco-canvas-dark flex min-h-screen items-center justify-center p-4">
        <section className="eco-glass-dark-elevated w-full max-w-md rounded-3xl p-6 text-center">
          {errorKind === "expired" ? (
            <Clock className="mx-auto h-11 w-11 text-amber-400" />
          ) : (
            <AlertTriangle className="mx-auto h-11 w-11 text-rose-400" />
          )}
          <h1 className="mt-3 text-xl font-black text-white">
            {errorKind === "expired"
              ? "Código QR expirado"
              : "Código no disponible"}
          </h1>
          <p className="mt-2 text-sm text-slate-300">{errorMessage}</p>
          <Link
            href="/kiosk"
            className="mt-5 inline-flex items-center justify-center rounded-2xl bg-emerald-500 px-5 py-2.5 text-sm font-extrabold text-slate-950 transition hover:bg-emerald-400"
          >
            Volver al Kiosco
          </Link>
        </section>
      </main>
    );
  }

  const isClaimed = detail.claimed || claimResult !== null;
  const claimedTeamName =
    claimResult?.team.name ??
    detail.teams_available.find((t) => t.team_code === detail.team_code)?.name ??
    detail.team_code ??
    "General";

  return (
    <main className="eco-canvas-dark min-h-screen px-4 py-6">
      <div className="mx-auto w-full max-w-md space-y-4">
        {/* Top Wallet Header */}
        <header className="flex items-center justify-between">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-400/40 bg-emerald-500/20 px-3.5 py-1.5 text-xs font-extrabold text-emerald-200 backdrop-blur-md">
            <Leaf className="h-4 w-4 text-emerald-400" />
            <span>EcoVision · Eco-Pass</span>
          </div>
          <span className="font-mono text-xs font-bold text-slate-400">
            #{detail.token}
          </span>
        </header>

        {/* Dark Wallet Glass Pass Card */}
        <section className="eco-glass-dark-glow rounded-3xl p-6">
          <p className="font-mono text-[10px] font-extrabold uppercase tracking-wider text-emerald-300">
            Impacto de tu clasificación
          </p>
          <div className="mt-2 flex items-baseline gap-3">
            <span className="text-5xl font-black tracking-tight text-white tabular-nums">
              +{detail.points}
            </span>
            <span className="text-base font-extrabold text-emerald-300">
              Eco-Puntos
            </span>
          </div>
          <p className="mt-1.5 text-sm font-semibold text-slate-300 tabular-nums">
            {detail.co2_saved_g.toFixed(0)} g de CO₂ evitados (estimado) ·{" "}
            {detail.items_count}{" "}
            {detail.items_count === 1 ? "residuo" : "residuos"}
          </p>

          <div className="mt-4 flex flex-wrap gap-2">
            {detail.categories_summary.map((entry) => {
              const rule = categoryMap[entry.category_id];
              return (
                <span
                  key={entry.category_id}
                  className="inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-extrabold shadow-md"
                  style={{
                    backgroundColor:
                      rule?.accessibility.color_hex ?? "#1E293B",
                    color: rule?.accessibility.text_on_color_hex ?? "#FFFFFF",
                  }}
                >
                  {rule && (
                    <BinShapeIcon
                      shape={rule.accessibility.shape}
                      size={16}
                      fill="transparent"
                      stroke={rule.accessibility.text_on_color_hex}
                      label={rule.accessibility.shape_label_es}
                    />
                  )}
                  <span>
                    {entry.count}x {rule?.display_name ?? entry.category_id}
                  </span>
                </span>
              );
            })}
          </div>
        </section>

        {/* Claim Action or Already Claimed State */}
        <section className="eco-glass-dark-elevated rounded-3xl p-6">
          {isClaimed ? (
            <div className="text-center">
              <div className="mx-auto inline-flex items-center gap-1.5 rounded-full border border-emerald-400/45 bg-emerald-500/20 px-3.5 py-1 font-mono text-[11px] font-extrabold text-emerald-200">
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                <span>ACREDITADO</span>
              </div>
              <h1 className="mt-3 text-xl font-black text-white">
                {claimResult
                  ? "¡Eco-Puntos acreditados!"
                  : "Eco-Puntos ya reclamados"}
              </h1>
              <p className="mt-1.5 text-sm text-slate-300">
                Asignados al equipo{" "}
                <strong className="text-emerald-300">{claimedTeamName}</strong>
                {(claimResult?.claimed_by_label ?? detail.claimed_by_label) && (
                  <>
                    {" "}
                    por{" "}
                    <strong className="text-white">
                      {claimResult?.claimed_by_label ?? detail.claimed_by_label}
                    </strong>
                  </>
                )}
                .
              </p>
            </div>
          ) : (
            <form onSubmit={(e) => void handleClaim(e)} className="space-y-4">
              <div>
                <h1 className="text-lg font-black text-white">
                  Asigna tus puntos a un equipo
                </h1>
                <p className="mt-1 text-xs text-slate-400">
                  Cada código QR puede reclamarse una sola vez en red local.
                </p>
              </div>

              <div>
                <label
                  htmlFor="claim-team"
                  className="flex items-center gap-1.5 text-xs font-bold text-slate-300"
                >
                  <Users className="h-3.5 w-3.5 text-emerald-400" />
                  <span>Equipo o área</span>
                </label>
                <select
                  id="claim-team"
                  value={selectedTeamCode}
                  onChange={(e) => setSelectedTeamCode(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/8 px-3.5 py-2.5 text-sm font-semibold text-white focus:border-emerald-400 focus:outline-none"
                >
                  {detail.teams_available.map((t) => (
                    <option
                      key={t.team_code}
                      value={t.team_code}
                      className="bg-slate-900 text-white"
                    >
                      {t.name} — {t.department} ({t.total_points} pts)
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="claim-alias"
                  className="block text-xs font-bold text-slate-300"
                >
                  Tu nombre o alias (opcional)
                </label>
                <input
                  id="claim-alias"
                  type="text"
                  maxLength={50}
                  value={alias}
                  onChange={(e) => setAlias(e.target.value)}
                  placeholder="Ej. Ana, Equipo Verde..."
                  className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/8 px-3.5 py-2.5 text-sm text-white placeholder:text-slate-400 focus:border-emerald-400 focus:outline-none"
                />
              </div>

              {submitError && (
                <p className="rounded-xl border border-rose-400/40 bg-rose-500/15 px-3 py-2 text-xs font-semibold text-rose-200">
                  {submitError}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-emerald-400 via-emerald-500 to-teal-400 px-5 py-3.5 text-sm font-black text-slate-950 shadow-lg shadow-emerald-500/25 transition hover:brightness-105 disabled:opacity-60"
              >
                <Award className="h-5 w-5" />
                <span>
                  {submitting
                    ? "Acreditando puntos..."
                    : `Reclamar +${detail.points} Eco-Puntos`}
                </span>
              </button>
            </form>
          )}
        </section>

        {/* Institutional Mini Leaderboard (Dark Glass) */}
        <section className="eco-glass-dark rounded-3xl p-5">
          <div className="flex items-center gap-2">
            <Trophy className="h-4 w-4 text-amber-400" />
            <h2 className="text-sm font-black text-white">
              Ranking de Equipos
            </h2>
          </div>
          <ol className="mt-3 space-y-2">
            {detail.teams_available.map((team, idx) => {
              const highlight =
                team.team_code === (claimResult?.team_code ?? detail.team_code);
              return (
                <li
                  key={team.team_code}
                  className={`flex items-center justify-between rounded-xl px-3.5 py-2.5 text-xs ${
                    highlight
                      ? "border border-emerald-400/45 bg-emerald-500/20 font-extrabold text-emerald-100"
                      : "border border-white/8 bg-white/[0.04] text-slate-300"
                  }`}
                >
                  <span>
                    {idx + 1}. {team.name}
                  </span>
                  <span
                    className={`font-mono font-bold tabular-nums ${
                      highlight ? "text-emerald-300" : "text-slate-400"
                    }`}
                  >
                    {team.total_points} pts · {team.total_items}{" "}
                    {team.total_items === 1 ? "ítem" : "ítems"}
                  </span>
                </li>
              );
            })}
          </ol>
        </section>
      </div>
    </main>
  );
}

export default function ClaimTokenPage() {
  return (
    <Suspense
      fallback={
        <main className="eco-canvas-dark flex min-h-screen items-center justify-center p-4">
          <div className="eco-glass-dark flex items-center gap-3 rounded-2xl px-6 py-5">
            <RefreshCw className="h-5 w-5 animate-spin text-emerald-400" />
            <span className="text-sm font-semibold text-slate-100">
              Cargando Eco-Puntos...
            </span>
          </div>
        </main>
      }
    >
      <ClaimTokenContent />
    </Suspense>
  );
}
