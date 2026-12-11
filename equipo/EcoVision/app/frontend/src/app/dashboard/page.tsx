"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Camera,
  ChevronDown,
  Home,
  Radio,
  RefreshCw,
  Trophy,
  Wifi,
  WifiOff,
} from "lucide-react";

import { ActiveLearningTable } from "@/components/dashboard/ActiveLearningTable";
import { BinCapacityPanel } from "@/components/dashboard/BinCapacityPanel";
import { ContaminationCard } from "@/components/dashboard/ContaminationCard";
import { DemoControlPanel } from "@/components/dashboard/DemoControlPanel";
import { EsgExportBar } from "@/components/dashboard/EsgExportBar";
import {
  DataQualityCard,
  EquivalencesStrip,
  PrescriptiveDecisions,
} from "@/components/dashboard/ExecutiveInsightsPanel";
import { ImpactProjectionWidget } from "@/components/dashboard/ImpactProjectionWidget";
import { KpiSummaryGrid } from "@/components/dashboard/KpiSummaryGrid";
import { LiveEventFeed } from "@/components/dashboard/LiveEventFeed";
import { MaterialDistributionChart } from "@/components/dashboard/MaterialDistributionChart";
import { PeakHoursChart } from "@/components/dashboard/PeakHoursChart";
import { DataScopeBadge } from "@/components/shared/DataScopeBadge";
import { useDashboardSocket } from "@/hooks/useDashboardSocket";
import { useWasteRules } from "@/hooks/useWasteRules";
import {
  emptyBin,
  fetchActiveLearningQueue,
  fetchAnalyticsBins,
  fetchAnalyticsInsights,
  fetchAnalyticsSummary,
  fetchAnalyticsTimeseries,
  fetchContaminationMetrics,
  fetchDemoStatus,
  fetchRecentEvents,
  fetchTeams,
} from "@/lib/api";
import type {
  ActiveLearningItemRead,
  AnalyticsInsightsResponse,
  AnalyticsSummary,
  BinStatusRead,
  ContaminationMetrics,
  DataScope,
  DemoStatusResponse,
  TeamRead,
  TimeseriesResponse,
  WasteCategoryId,
  WasteEventRead,
} from "@/types/ecovision";

type DashboardTab = "live" | "impact" | "quality";

interface DashboardSnapshot {
  summary: AnalyticsSummary;
  insights: AnalyticsInsightsResponse;
  timeseries: TimeseriesResponse;
  bins: BinStatusRead[];
  contamination: ContaminationMetrics;
  recentEvents: WasteEventRead[];
  teams: TeamRead[];
  activeLearning: ActiveLearningItemRead[];
  demoStatus: DemoStatusResponse;
}

async function loadDashboardSnapshot(
  scope: DataScope
): Promise<DashboardSnapshot> {
  const [
    summary,
    insights,
    timeseries,
    binsRes,
    contamination,
    eventsRes,
    teamsRes,
    alRes,
    demoStatus,
  ] = await Promise.all([
    fetchAnalyticsSummary(scope, 24),
    fetchAnalyticsInsights(scope, 24),
    fetchAnalyticsTimeseries(scope, 24),
    fetchAnalyticsBins(scope),
    fetchContaminationMetrics(scope),
    fetchRecentEvents(scope, 10),
    fetchTeams(scope),
    fetchActiveLearningQueue("all", scope),
    fetchDemoStatus(),
  ]);

  return {
    summary,
    insights,
    timeseries,
    bins: binsRes.bins,
    contamination,
    recentEvents: eventsRes.items,
    teams: teamsRes.teams,
    activeLearning: alRes.items,
    demoStatus,
  };
}

export default function DashboardPage() {
  const {
    rules,
    categoryMap,
    loading: rulesLoading,
    error: rulesError,
    reload: reloadRules,
  } = useWasteRules();

  const [dataScope, setDataScope] = useState<DataScope>("all");
  const [snapshot, setSnapshot] = useState<DashboardSnapshot | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<DashboardTab>("live");
  const [demoOpen, setDemoOpen] = useState<boolean>(false);

  useEffect(() => {
    let active = true;
    loadDashboardSnapshot(dataScope)
      .then((data) => {
        if (!active) return;
        setSnapshot(data);
        setError(null);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(
          err instanceof Error
            ? err.message
            : "No se pudieron cargar las métricas del Dashboard."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [dataScope]);

  const refreshAll = useCallback(async () => {
    setRefreshing(true);
    try {
      const data = await loadDashboardSnapshot(dataScope);
      setSnapshot(data);
      setError(null);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Error al actualizar el Dashboard."
      );
    } finally {
      setRefreshing(false);
    }
  }, [dataScope]);

  const { connectionStatus, lastEventLabel } = useDashboardSocket({
    onLiveUpdate: () => {
      void refreshAll();
    },
    debounceMs: 300,
  });

  const handleEmptyBin = async (categoryId: WasteCategoryId) => {
    await emptyBin(categoryId, "Vaciado registrado desde Dashboard DATA");
    await refreshAll();
  };

  if ((rulesLoading || loading) && (!rules || !snapshot)) {
    return (
      <main className="eco-canvas-light flex min-h-screen items-center justify-center p-6">
        <div className="eco-glass-light flex items-center gap-3 rounded-2xl px-6 py-5">
          <RefreshCw className="h-5 w-5 animate-spin text-emerald-700" />
          <span className="text-sm font-semibold text-slate-800">
            Cargando Dashboard DATA de EcoVision...
          </span>
        </div>
      </main>
    );
  }

  if (rulesError || !rules || !snapshot) {
    return (
      <main className="eco-canvas-light flex min-h-screen items-center justify-center p-6">
        <div className="eco-glass-light-elevated max-w-md rounded-3xl border-amber-300/80 p-6 text-center">
          <WifiOff className="mx-auto h-10 w-10 text-amber-600" />
          <h1 className="mt-3 text-xl font-extrabold text-slate-900">
            Dashboard sin conexión local
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            {rulesError ?? error ?? "Verifica que el backend FastAPI esté activo."}
          </p>
          <button
            type="button"
            onClick={() => {
              void reloadRules();
              void refreshAll();
            }}
            className="mt-5 inline-flex items-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-bold text-white transition hover:bg-slate-800"
          >
            <RefreshCw className="h-4 w-4" />
            <span>Reintentar</span>
          </button>
        </div>
      </main>
    );
  }

  const alertCount = snapshot.bins.filter((b) => b.alert_active).length;
  const pendingCount = snapshot.activeLearning.filter(
    (i) => i.status === "pending"
  ).length;
  const tabs: Array<{
    id: DashboardTab;
    label: string;
    badge?: number;
    badgeCls?: string;
  }> = [
    {
      id: "live",
      label: "Operación en Vivo",
      badge: alertCount,
      badgeCls: "bg-rose-100 text-rose-800",
    },
    { id: "impact", label: "Impacto ESG y Analítica" },
    {
      id: "quality",
      label: "Calidad IA y HITL",
      badge: pendingCount,
      badgeCls: "bg-amber-100 text-amber-900",
    },
  ];

  const handleTabKey = (
    e: React.KeyboardEvent<HTMLButtonElement>,
    id: DashboardTab
  ) => {
    const idx = tabs.findIndex((t) => t.id === id);
    let next = idx;
    if (e.key === "ArrowRight") next = (idx + 1) % tabs.length;
    else if (e.key === "ArrowLeft") next = (idx - 1 + tabs.length) % tabs.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = tabs.length - 1;
    else return;
    e.preventDefault();
    setActiveTab(tabs[next].id);
    document.getElementById(`dash-tab-${tabs[next].id}`)?.focus();
  };

  return (
    <div className="eco-canvas-light min-h-screen pb-12">
      {/* Top Executive Glass Navigation & Export Bar */}
      <header className="eco-glass-header-light sticky top-0 z-30">
        <div className="mx-auto flex max-w-[1440px] flex-col gap-4 px-4 py-3.5 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-2.5">
            <Link
              href="/"
              className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-3.5 py-2 text-sm font-black text-white shadow-sm transition hover:bg-slate-800"
            >
              <Home className="h-4 w-4 text-emerald-400" />
              <span>EcoVision DATA</span>
            </Link>

            <Link
              href="/kiosk"
              className="inline-flex items-center gap-1.5 rounded-xl border border-blue-200/90 bg-blue-50/85 px-3 py-2 text-xs font-bold text-blue-900 backdrop-blur-xs transition hover:bg-blue-100"
            >
              <Camera className="h-3.5 w-3.5" />
              <span>Abrir Modo Kiosco</span>
            </Link>

            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-bold backdrop-blur-xs ${
                connectionStatus === "connected"
                  ? "border-emerald-200/90 bg-emerald-50/85 text-emerald-900"
                  : "border-amber-200/90 bg-amber-50/85 text-amber-900"
              }`}
            >
              {connectionStatus === "connected" ? (
                <Wifi className="h-3.5 w-3.5 text-emerald-600" />
              ) : (
                <RefreshCw className="h-3.5 w-3.5 animate-spin" />
              )}
              <span>
                {connectionStatus === "connected"
                  ? "Tiempo real activo"
                  : "Reconectando WS"}
              </span>
            </span>

            {lastEventLabel && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200/80 bg-white/75 px-3 py-1 text-xs font-semibold text-slate-700 backdrop-blur-xs">
                <Radio className="h-3.5 w-3.5 text-emerald-600" />
                <span>{lastEventLabel}</span>
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              disabled={refreshing}
              onClick={() => void refreshAll()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300/80 bg-white/80 px-3.5 py-2 text-xs font-bold text-slate-700 backdrop-blur-xs transition hover:bg-white disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`}
              />
              <span>Actualizar</span>
            </button>
            <EsgExportBar dataScope={dataScope} />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] space-y-6 px-4 pt-6 sm:px-6">
        {error && (
          <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs font-semibold text-amber-950">
            {error}
          </div>
        )}

        {/* Real vs Demo Transparency Bar (Rule 16) + controles Demo plegables */}
        <DataScopeBadge
          scope={dataScope}
          hasDemoData={snapshot.demoStatus.demo_active}
          realCount={snapshot.demoStatus.real_events_count}
          demoCount={snapshot.demoStatus.demo_events_count}
          onChangeScope={(nextScope) => {
            setDataScope(nextScope);
          }}
          extra={
            <button
              type="button"
              onClick={() => setDemoOpen((v) => !v)}
              aria-expanded={demoOpen}
              aria-controls="controles-demo"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300/80 bg-white/80 px-3 py-2 text-xs font-bold text-slate-700 transition hover:bg-white"
            >
              <span>Controles Demo</span>
              <ChevronDown
                className={`h-3.5 w-3.5 transition ${demoOpen ? "rotate-180" : ""}`}
              />
            </button>
          }
        />

        {demoOpen && (
          <div id="controles-demo">
            <DemoControlPanel
              status={snapshot.demoStatus}
              onChanged={refreshAll}
            />
          </div>
        )}

        {/* Indicadores clave: siempre visibles sobre las pestañas */}
        <KpiSummaryGrid summary={snapshot.summary} />

        <div
          role="tablist"
          aria-label="Secciones del Dashboard"
          className="flex gap-1 overflow-x-auto overflow-y-hidden border-b border-slate-200"
        >
          {tabs.map((tab) => {
            const active = tab.id === activeTab;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                id={`dash-tab-${tab.id}`}
                aria-selected={active}
                aria-controls={`dash-panel-${tab.id}`}
                tabIndex={active ? 0 : -1}
                onClick={() => setActiveTab(tab.id)}
                onKeyDown={(e) => handleTabKey(e, tab.id)}
                className={`-mb-px inline-flex shrink-0 items-center gap-2 border-b-2 px-4 py-3 text-sm font-bold transition ${
                  active
                    ? "border-slate-900 text-slate-900"
                    : "border-transparent text-slate-500 hover:text-slate-800"
                }`}
              >
                <span>{tab.label}</span>
                {tab.badge !== undefined && tab.badge > 0 && (
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-extrabold tabular-nums ${tab.badgeCls}`}
                  >
                    {tab.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {activeTab === "live" && (
          <div
            role="tabpanel"
            id="dash-panel-live"
            aria-labelledby="dash-tab-live"
            className="space-y-6"
          >
            <PrescriptiveDecisions
              insights={snapshot.insights}
              onGoToBins={() =>
                document
                  .getElementById("llenado-contenedores")
                  ?.scrollIntoView({ behavior: "smooth", block: "start" })
              }
              onGoToReview={() => setActiveTab("quality")}
            />

            <div id="llenado-contenedores" className="scroll-mt-24">
              <BinCapacityPanel
                bins={snapshot.bins}
                categoryMap={categoryMap}
                alertThresholdPct={rules.station_defaults.bin_alert_threshold_pct}
                onEmptyBin={handleEmptyBin}
              />
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="lg:col-span-7">
                <LiveEventFeed
                  events={snapshot.recentEvents}
                  categoryMap={categoryMap}
                />
              </div>
              <div className="lg:col-span-5">
                <ContaminationCard metrics={snapshot.contamination} />
              </div>
            </div>
          </div>
        )}

        {activeTab === "impact" && (
          <div
            role="tabpanel"
            id="dash-panel-impact"
            aria-labelledby="dash-tab-impact"
            className="space-y-6"
          >
            <EquivalencesStrip insights={snapshot.insights} />

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <MaterialDistributionChart
                items={snapshot.summary.by_category}
                totalItems={snapshot.summary.total_items}
                categoryMap={categoryMap}
              />
              <PeakHoursChart timeseries={snapshot.timeseries} />
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="lg:col-span-7">
                <ImpactProjectionWidget
                  summary={snapshot.summary}
                  insights={snapshot.insights}
                />
              </div>
          <section
            aria-label="Ranking institucional de Eco-Puntos"
            className="eco-glass-light flex flex-col justify-between rounded-3xl p-5 lg:col-span-5"
          >
            <div>
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-extrabold text-slate-900">
                    Gamificación Institucional
                  </h2>
                  <p className="text-xs text-slate-500">
                    Eco-Puntos y CO₂ acumulado por equipo/área
                  </p>
                </div>
                <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-100 text-amber-700">
                  <Trophy className="h-5 w-5" />
                </span>
              </div>

              <div className="mt-4 space-y-2.5">
                {snapshot.teams.map((team, idx) => (
                  <div
                    key={team.team_code}
                    className={`flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-xs ${
                      idx === 0 && team.total_points > 0
                        ? "border-amber-300 bg-amber-50/70"
                        : "border-slate-100 bg-slate-50"
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="truncate font-extrabold text-slate-900">
                        {idx + 1}. {team.name}{" "}
                        <span className="font-mono text-[11px] font-normal text-slate-500">
                          ({team.team_code})
                        </span>
                      </p>
                      <p className="truncate text-[11px] text-slate-500">
                        {team.department} · Racha {team.current_streak}
                      </p>
                    </div>
                    <div className="shrink-0 text-right tabular-nums">
                      <p className="text-sm font-black text-emerald-700">
                        {team.total_points} pts
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {team.total_items}{" "}
                        {team.total_items === 1 ? "ítem" : "ítems"} ·{" "}
                        {(team.total_co2_saved_g / 1000).toFixed(2)} kg CO₂
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <p className="mt-4 border-t border-slate-100 pt-3 text-[11px] text-slate-500">
              Los usuarios pueden asignar sus descartes escaneando el QR local
              en <code className="font-mono">/kiosk</code>.
            </p>
          </section>
            </div>
          </div>
        )}

        {activeTab === "quality" && (
          <div
            role="tabpanel"
            id="dash-panel-quality"
            aria-labelledby="dash-tab-quality"
            className="space-y-6"
          >
            <DataQualityCard insights={snapshot.insights} />
            <ActiveLearningTable
              items={snapshot.activeLearning}
              categoryMap={categoryMap}
              activePrototypesCount={
                snapshot.insights.data_quality.active_prototypes_count
              }
              onChanged={refreshAll}
            />
          </div>
        )}
      </main>
    </div>
  );
}
