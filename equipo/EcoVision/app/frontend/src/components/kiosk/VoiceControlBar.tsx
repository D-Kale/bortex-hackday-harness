"use client";

import Link from "next/link";
import {
  BarChart3,
  Bot,
  Camera,
  Flame,
  Focus,
  Grid2x2,
  Home,
  Layers,
  Maximize2,
  Minimize2,
  SlidersHorizontal,
  Square,
  Users,
  Volume2,
  VolumeX,
} from "lucide-react";

import { ConnectionBadge } from "@/components/shared/ConnectionBadge";
import type { SocketConnectionStatus } from "@/lib/ws";
import type {
  DetectionState,
  MockScenarioName,
  ScanMode,
  TeamRead,
  VisionMode,
} from "@/types/ecovision";

interface VoiceControlBarProps {
  stationName: string;
  connectionStatus: SocketConnectionStatus;
  visionMode: VisionMode;
  detectionState: DetectionState;
  fps: number;
  scanMode: ScanMode;
  onSelectScanMode: (mode: ScanMode) => void;
  voiceMuted: boolean;
  voiceSupported: boolean;
  audioBlocked: boolean;
  onToggleVoice: () => void;
  teams: TeamRead[];
  activeTeamCode: string;
  activeTeamStreak: number;
  onSelectTeam: (teamCode: string) => void;
  activeMockScenario: MockScenarioName;
  onSelectMockScenario: (scenario: MockScenarioName) => Promise<void>;
  showMockScenarios?: boolean;
  activeCamerasCount?: number;
  totalCamerasCount?: number;
  viewLayout?: "focused" | "mosaic";
  onChangeViewLayout?: (layout: "focused" | "mosaic") => void;
  onOpenCameraManager?: () => void;
  isFullscreen?: boolean;
  onToggleFullscreen?: () => void;
}

const MOCK_SCENARIOS: ReadonlyArray<{ id: MockScenarioName; label: string }> = [
  { id: "idle", label: "En espera" },
  { id: "single_pet", label: "Botella PET" },
  { id: "multi_can_napkin", label: "Multi: Lata + Servilleta" },
  { id: "low_confidence", label: "Duda (<60%)" },
  { id: "organic_apple", label: "Orgánico" },
  { id: "paper_box", label: "Cartón" },
];

export function VoiceControlBar({
  stationName,
  connectionStatus,
  visionMode,
  detectionState,
  fps,
  scanMode,
  onSelectScanMode,
  voiceMuted,
  voiceSupported,
  audioBlocked,
  onToggleVoice,
  teams,
  activeTeamCode,
  activeTeamStreak,
  onSelectTeam,
  activeMockScenario,
  onSelectMockScenario,
  showMockScenarios,
  activeCamerasCount = 1,
  totalCamerasCount = 1,
  viewLayout = "focused",
  onChangeViewLayout,
  onOpenCameraManager,
  isFullscreen = false,
  onToggleFullscreen,
}: VoiceControlBarProps) {
  const groupLabel = "text-[11px] font-semibold text-slate-400";

  return (
    <header className="eco-glass-header-dark relative z-30">
      <div className="mx-auto flex max-w-[1440px] flex-col gap-4 px-4 py-4 sm:px-6">
        {/* Fila 1: navegación y estado */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <Link
              href="/"
              className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/8 px-3.5 py-2 text-sm font-extrabold text-slate-50 transition hover:bg-white/15"
            >
              <Home className="h-4 w-4 text-emerald-400" />
              <span>{stationName}</span>
            </Link>

            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-400/35 bg-emerald-500/15 px-3.5 py-2 text-sm font-bold text-emerald-200 transition hover:bg-emerald-500/25"
            >
              <BarChart3 className="h-4 w-4 text-emerald-300" />
              <span>Dashboard DATA</span>
            </Link>

            <Link
              href="/simulation"
              className="inline-flex items-center gap-1.5 rounded-xl border border-teal-400/35 bg-teal-500/15 px-3.5 py-2 text-sm font-bold text-teal-200 transition hover:bg-teal-500/25"
            >
              <Bot className="h-4 w-4 text-teal-300" />
              <span>Robot 3D</span>
            </Link>
          </div>

          <ConnectionBadge
            connectionStatus={connectionStatus}
            visionMode={visionMode}
            detectionState={detectionState}
            fps={fps}
            theme="dark"
          />
        </div>

        {/* Fila 2: controles, cada uno con su nombre visible */}
        <div className="flex flex-wrap items-end gap-x-6 gap-y-3 border-t border-white/10 pt-3">
          <div>
            <p className={groupLabel}>Qué analiza la cámara</p>
            <div
              role="group"
              aria-label="Modo de escaneo de cámara"
              className="mt-1 inline-flex items-center rounded-xl border border-white/15 bg-white/8 p-0.5"
            >
              <button
                type="button"
                onClick={() => onSelectScanMode("single")}
                aria-pressed={scanMode === "single"}
                title="Analiza un solo objeto a la vez (banda)"
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                  scanMode === "single"
                    ? "bg-emerald-500 text-slate-950"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                <Focus className="h-3.5 w-3.5" />
                <span>Un objeto</span>
              </button>
              <button
                type="button"
                onClick={() => onSelectScanMode("multi")}
                aria-pressed={scanMode === "multi"}
                title="Analiza varios objetos al mismo tiempo"
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                  scanMode === "multi"
                    ? "bg-emerald-500 text-slate-950"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                <Layers className="h-3.5 w-3.5" />
                <span>Varios objetos</span>
              </button>
            </div>
          </div>

          <div>
            <label htmlFor="kiosk-team-select" className={groupLabel}>
              Equipo que recibe los puntos
            </label>
            <div className="mt-1 flex items-center gap-2 rounded-xl border border-white/15 bg-white/8 px-3 py-1.5">
              <Users className="h-4 w-4 text-slate-400" />
              <select
                id="kiosk-team-select"
                value={activeTeamCode}
                onChange={(e) => onSelectTeam(e.target.value)}
                className="bg-transparent text-xs font-bold text-slate-100 focus:outline-none"
              >
                {teams.length === 0 ? (
                  <option value={activeTeamCode} className="bg-slate-900 text-white">
                    {activeTeamCode}
                  </option>
                ) : (
                  teams.map((team) => (
                    <option
                      key={team.team_code}
                      value={team.team_code}
                      className="bg-slate-900 text-white"
                    >
                      {team.name} ({team.total_points} pts)
                    </option>
                  ))
                )}
              </select>
              <span
                title="Racha del equipo"
                className="inline-flex items-center gap-1 rounded-md border border-emerald-400/30 bg-emerald-500/20 px-2 py-0.5 text-xs font-extrabold text-emerald-200 tabular-nums"
              >
                <Flame className="h-3.5 w-3.5 text-emerald-300" />
                {activeTeamStreak}
              </span>
            </div>
          </div>

          <div>
            <p className={groupLabel}>Voz</p>
            <button
              type="button"
              onClick={onToggleVoice}
              aria-pressed={!voiceMuted}
              disabled={!voiceSupported}
              className={`mt-1 inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-bold transition ${
                voiceMuted
                  ? "border-white/15 bg-white/8 text-slate-200 hover:bg-white/15"
                  : audioBlocked
                    ? "border-amber-400/50 bg-amber-500/25 text-amber-100 hover:bg-amber-500/35"
                    : "border-emerald-400/50 bg-emerald-600 text-white hover:bg-emerald-500"
              } disabled:opacity-50`}
            >
              {voiceMuted ? (
                <VolumeX className="h-4 w-4" />
              ) : (
                <Volume2 className="h-4 w-4" />
              )}
              <span>
                {!voiceSupported
                  ? "Voz no disponible"
                  : voiceMuted
                    ? "Voz silenciada"
                    : audioBlocked
                      ? "Activar guía por voz"
                      : "Guía por voz activa"}
              </span>
            </button>
          </div>

          {onOpenCameraManager && (
            <div>
              <p className={groupLabel}>Cámaras y celulares</p>
              <div className="mt-1 flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={onOpenCameraManager}
                  className="inline-flex items-center gap-2 rounded-xl border border-emerald-400/40 bg-emerald-500/15 px-3 py-2 text-xs font-bold text-emerald-100 transition hover:bg-emerald-500/25"
                >
                  <Camera className="h-4 w-4 text-emerald-300" />
                  <span>
                    Cámaras ({activeCamerasCount}
                    {totalCamerasCount > activeCamerasCount
                      ? `/${totalCamerasCount}`
                      : ""}
                    )
                  </span>
                </button>
                {onChangeViewLayout && totalCamerasCount > 1 && (
                  <div
                    role="group"
                    aria-label="Diseño de cámaras"
                    className="inline-flex items-center rounded-xl border border-white/15 bg-white/8 p-0.5"
                  >
                    <button
                      type="button"
                      onClick={() => onChangeViewLayout("focused")}
                      aria-pressed={viewLayout === "focused"}
                      title="Vista enfocada (1 cámara grande)"
                      className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-bold transition ${
                        viewLayout === "focused"
                          ? "bg-emerald-500 text-slate-950"
                          : "text-slate-300 hover:text-white"
                      }`}
                    >
                      <Square className="h-3.5 w-3.5" />
                      <span>1</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => onChangeViewLayout("mosaic")}
                      aria-pressed={viewLayout === "mosaic"}
                      title="Vista mosaico multi-cámara"
                      className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-bold transition ${
                        viewLayout === "mosaic"
                          ? "bg-emerald-500 text-slate-950"
                          : "text-slate-300 hover:text-white"
                      }`}
                    >
                      <Grid2x2 className="h-3.5 w-3.5" />
                      <span>Mosaico</span>
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {onToggleFullscreen && (
            <div className="sm:ml-auto">
              <p className={groupLabel}>Pantalla</p>
              <button
                type="button"
                onClick={onToggleFullscreen}
                aria-pressed={isFullscreen}
                title={
                  isFullscreen
                    ? "Salir de pantalla completa"
                    : "Modo Kiosco Pantalla Completa"
                }
                className="mt-1 inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/8 px-3.5 py-2 text-xs font-bold text-slate-100 transition hover:bg-white/15"
              >
                {isFullscreen ? (
                  <Minimize2 className="h-4 w-4" />
                ) : (
                  <Maximize2 className="h-4 w-4" />
                )}
                <span>{isFullscreen ? "Salir" : "Pantalla completa"}</span>
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Escenarios de prueba: solo existen con el simulador (VISION_MOCK_MODE) */}
      {(showMockScenarios ?? visionMode === "mock") && (
        <div className="border-t border-white/10 bg-slate-950/55 px-4 py-2.5 sm:px-6">
          <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-400">
              <SlidersHorizontal className="h-3.5 w-3.5 text-emerald-400" />
              <span>Escenario de prueba:</span>
            </span>
            {MOCK_SCENARIOS.map((scen) => {
              const active = activeMockScenario === scen.id;
              return (
                <button
                  key={scen.id}
                  type="button"
                  onClick={() => void onSelectMockScenario(scen.id)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-bold transition ${
                    active
                      ? "bg-emerald-500 text-slate-950"
                      : "border border-white/12 bg-white/6 text-slate-200 hover:bg-white/14"
                  }`}
                >
                  {scen.label}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </header>
  );
}
