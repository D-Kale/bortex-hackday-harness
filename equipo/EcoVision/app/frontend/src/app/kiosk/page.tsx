"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { RefreshCw, WifiOff } from "lucide-react";

import { CameraManagerModal } from "@/components/kiosk/CameraManagerModal";
import {
  CorrectionModal,
  type CorrectionTarget,
} from "@/components/kiosk/CorrectionModal";
import { DisposalInstructionPanel } from "@/components/kiosk/DisposalInstructionPanel";
import { ProcessedChecklistPanel } from "@/components/kiosk/ProcessedChecklistPanel";
import { QrRewardCard } from "@/components/kiosk/QrRewardCard";
import { UncertaintyCard } from "@/components/kiosk/UncertaintyCard";
import { VideoOverlayCanvas } from "@/components/kiosk/VideoOverlayCanvas";
import { VoiceControlBar } from "@/components/kiosk/VoiceControlBar";
import { useKioskSocket } from "@/hooks/useKioskSocket";
import { useWasteRules } from "@/hooks/useWasteRules";
import { createManualEvent, fetchTeams } from "@/lib/api";
import { EcoSpeechController, readStoredVoiceMuted } from "@/lib/speech";
import type {
  BatchConfirmedMessage,
  ConfirmedBatchItem,
  FrameTelemetryMessage,
  MockScenarioName,
  ProcessedChecklistEntry,
  ScanMode,
  TeamRead,
  TrackedDetection,
} from "@/types/ecovision";

export default function KioskPage() {
  const {
    rules,
    categoryMap,
    loading: rulesLoading,
    error: rulesError,
    reload: reloadRules,
  } = useWasteRules();

  const [teams, setTeams] = useState<TeamRead[]>([]);
  const [voiceMutedOverride, setVoiceMutedOverride] = useState<boolean | null>(
    null
  );
  const storedVoiceMuted = useSyncExternalStore(
    () => () => {},
    readStoredVoiceMuted,
    () => false
  );
  const voiceMuted = voiceMutedOverride ?? storedVoiceMuted;
  const [audioBlocked, setAudioBlocked] = useState<boolean>(false);
  const [correctionTarget, setCorrectionTarget] =
    useState<CorrectionTarget | null>(null);
  const [redirectSubmitting, setRedirectSubmitting] = useState<boolean>(false);
  const [actionFeedback, setActionFeedback] = useState<string | null>(null);
  const [activeMockScenario, setActiveMockScenario] =
    useState<MockScenarioName>("idle");
  const [isFullscreen, setIsFullscreen] = useState<boolean>(false);
  const [qrDrawerOpen, setQrDrawerOpen] = useState<boolean>(false);
  const [cameraModalOpen, setCameraModalOpen] = useState<boolean>(false);
  const [selectedCameraId, setSelectedCameraId] = useState<string | null>(null);
  const [viewLayout, setViewLayout] = useState<"focused" | "mosaic">("focused");
  // Tarjeta de residuo cerrada por el usuario: se identifica por los objetos
  // que mostraba, así reaparece sola cuando entra un objeto distinto.
  const [closedCardKey, setClosedCardKey] = useState<string | null>(null);

  const speechRef = useRef<EcoSpeechController | null>(null);
  const categoryMapRef = useRef(categoryMap);
  const lowConfidenceSinceByCamRef = useRef<Record<string, number>>({});

  useEffect(() => {
    categoryMapRef.current = categoryMap;
  }, [categoryMap]);

  useEffect(() => {
    const controller = new EcoSpeechController();
    speechRef.current = controller;
    return () => {
      controller.dispose();
      speechRef.current = null;
    };
  }, []);

  useEffect(() => {
    const handleFsChange = () => {
      setIsFullscreen(Boolean(document.fullscreenElement));
    };
    document.addEventListener("fullscreenchange", handleFsChange);
    return () => {
      document.removeEventListener("fullscreenchange", handleFsChange);
    };
  }, []);

  const handleToggleFullscreen = useCallback(() => {
    if (typeof document === "undefined") return;
    if (document.fullscreenElement) {
      void document.exitFullscreen?.().catch(() => {});
    } else {
      void document.documentElement.requestFullscreen?.().catch(() => {});
    }
  }, []);

  const handleCloseCameraModal = useCallback(() => {
    setCameraModalOpen(false);
  }, []);

  const refreshTeams = useCallback(async () => {
    try {
      const data = await fetchTeams("all");
      setTeams(data.teams);
    } catch {
      // Non-blocking: team dropdown gracefully retains fallback option
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetchTeams("all")
      .then((data) => {
        if (active) setTeams(data.teams);
      })
      .catch(() => {
        // Non-blocking
      });
    return () => {
      active = false;
    };
  }, []);

  // Calm audio policy: stay silent while focusing/stabilizing; only speak on
  // confirmed/saved batch or after >= 1.4s of continuous low confidence per camera.
  const handleTelemetry = useCallback((msg: FrameTelemetryMessage) => {
    const speech = speechRef.current;
    if (!speech) return;
    const camId = msg.camera_id ?? "cam-0";
    const isLowConf =
      msg.state === "low_confidence" ||
      (msg.detections.length > 0 &&
        msg.detections.every((d) => d.is_low_confidence));
    if (isLowConf) {
      const now = Date.now();
      const since = lowConfidenceSinceByCamRef.current[camId];
      if (since === undefined) {
        lowConfidenceSinceByCamRef.current[camId] = now;
      } else if (now - since >= 1400) {
        speech.announceLowConfidenceSustained();
        setAudioBlocked(speech.isAudioBlocked());
      }
    } else {
      delete lowConfidenceSinceByCamRef.current[camId];
    }
  }, []);

  const handleBatchConfirmed = useCallback(
    (batch: BatchConfirmedMessage) => {
      if (batch.camera_id) {
        delete lowConfidenceSinceByCamRef.current[batch.camera_id];
      } else {
        lowConfidenceSinceByCamRef.current = {};
      }
      const speech = speechRef.current;
      if (speech) {
        speech.announceSavedBatch(batch, categoryMapRef.current);
        setAudioBlocked(speech.isAudioBlocked());
      }
      void refreshTeams();
    },
    [refreshTeams]
  );

  const {
    telemetry,
    telemetryByCamera,
    cameras,
    primaryCameraId,
    maxActiveCameras,
    lastBatch,
    savedHoldByCamera,
    processedChecklist,
    confirmationFlash,
    connectionStatus,
    usingHttpFallback,
    activeTeamCode,
    scanMode,
    selectTeam,
    selectScanMode,
    triggerMockScenario,
    refreshCameras,
    dismissLastBatch,
    clearChecklist,
    setManualBatch,
  } = useKioskSocket({
    onTelemetry: handleTelemetry,
    onBatchConfirmed: handleBatchConfirmed,
  });

  const effectiveCameraId = useMemo(() => {
    if (
      selectedCameraId &&
      cameras.some((c) => c.camera_id === selectedCameraId)
    ) {
      return selectedCameraId;
    }
    return primaryCameraId || cameras[0]?.camera_id || "cam-0";
  }, [selectedCameraId, cameras, primaryCameraId]);

  const focusedCamera = useMemo(
    () => cameras.find((c) => c.camera_id === effectiveCameraId) ?? null,
    [cameras, effectiveCameraId]
  );

  const activeTelemetry =
    telemetryByCamera[effectiveCameraId] ?? telemetry;

  const handleSelectScanMode = async (mode: ScanMode) => {
    setActionFeedback(null);
    try {
      await selectScanMode(mode);
    } catch (err) {
      setActionFeedback(
        err instanceof Error
          ? err.message
          : "No se pudo cambiar el modo de escaneo."
      );
    }
  };

  const activeTeam = useMemo(
    () => teams.find((t) => t.team_code === activeTeamCode) ?? null,
    [teams, activeTeamCode]
  );

  const handleToggleVoice = () => {
    const controller = speechRef.current;
    if (!controller) return;
    if (audioBlocked && !voiceMuted) {
      controller.unlockFromGesture();
      setAudioBlocked(false);
      return;
    }
    const nextMuted = !voiceMuted;
    controller.setMuted(nextMuted);
    if (!nextMuted) {
      controller.unlockFromGesture();
      setAudioBlocked(false);
    }
    setVoiceMutedOverride(nextMuted);
  };

  const handleSelectMockScenario = async (scenario: MockScenarioName) => {
    setActionFeedback(null);
    setActiveMockScenario(scenario);
    try {
      await triggerMockScenario(scenario, effectiveCameraId);
    } catch (err) {
      setActionFeedback(
        err instanceof Error
          ? err.message
          : "No se pudo cambiar el escenario simulado."
      );
    }
  };

  const handleRedirectNonRecyclable = async (det: TrackedDetection) => {
    setRedirectSubmitting(true);
    setActionFeedback(null);
    try {
      const batch = await createManualEvent({
        category_id: "non_recyclable",
        detected_item_es: det.detected_item_es || null,
        confidence: det.confidence,
        team_code: activeTeamCode,
        is_contamination_prevented: true,
        contamination_reason: "low_confidence_redirected",
      });
      setManualBatch(batch);
      speechRef.current?.announceSavedBatch(batch, categoryMapRef.current);
      void refreshTeams();
    } catch (err) {
      setActionFeedback(
        err instanceof Error
          ? err.message
          : "No se pudo registrar la redirección preventiva."
      );
    } finally {
      setRedirectSubmitting(false);
    }
  };

  const handleRequestTrackCorrection = (det: TrackedDetection) => {
    setCorrectionTarget({
      eventId: null,
      trackId: det.track_id,
      cameraId: effectiveCameraId,
      originalCategoryId: det.category_id,
      originalConfidence: det.confidence,
      bbox: det.bbox,
    });
  };

  const handleRequestBatchItemCorrection = (item: ConfirmedBatchItem) => {
    if (!item.bbox) return;
    setCorrectionTarget({
      eventId: item.event_id,
      trackId: item.track_id,
      cameraId: lastBatch?.camera_id ?? effectiveCameraId,
      originalCategoryId: item.category_id,
      originalConfidence: item.confidence,
      bbox: item.bbox,
    });
  };

  const handleRequestChecklistCorrection = (entry: ProcessedChecklistEntry) => {
    if (!entry.bbox) return;
    setCorrectionTarget({
      eventId: entry.event_id,
      trackId: entry.track_id,
      cameraId: entry.camera_id ?? effectiveCameraId,
      originalCategoryId: entry.category_id,
      originalConfidence: entry.confidence,
      bbox: entry.bbox,
    });
  };

  if (rulesLoading && !rules) {
    return (
      <main className="eco-canvas-dark flex min-h-screen items-center justify-center p-6">
        <div className="eco-glass-dark flex items-center gap-3 rounded-2xl px-6 py-5">
          <RefreshCw className="h-5 w-5 animate-spin text-emerald-400" />
          <span className="text-sm font-semibold text-slate-100">
            Cargando reglas de clasificación locales...
          </span>
        </div>
      </main>
    );
  }

  if (rulesError || !rules) {
    return (
      <main className="eco-canvas-dark flex min-h-screen items-center justify-center p-6">
        <div className="eco-glass-dark-elevated max-w-md rounded-3xl border-amber-400/40 p-6 text-center">
          <WifiOff className="mx-auto h-10 w-10 text-amber-400" />
          <h1 className="mt-3 text-xl font-extrabold text-white">
            Sin conexión con EcoVision local
          </h1>
          <p className="mt-2 text-sm text-slate-300">
            {rulesError ?? "No se pudieron obtener las reglas del servidor."}
          </p>
          <button
            type="button"
            onClick={() => void reloadRules()}
            className="mt-5 inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-extrabold text-slate-950 transition hover:bg-emerald-400"
          >
            <RefreshCw className="h-4 w-4" />
            <span>Reintentar conexión</span>
          </button>
        </div>
      </main>
    );
  }

  const focusedPaused = focusedCamera !== null && !focusedCamera.enabled;
  const detections = focusedPaused ? [] : (activeTelemetry?.detections ?? []);
  const state = focusedPaused
    ? "camera_error"
    : (activeTelemetry?.state ?? "idle");
  const visionMode = activeTelemetry?.vision_mode ?? "not_initialized";
  const fps = focusedPaused ? 0 : (activeTelemetry?.fps ?? 0);
  const effectiveScanMode =
    activeTelemetry?.scan_mode ?? focusedCamera?.scan_mode ?? scanMode;
  const roiBox =
    activeTelemetry?.roi_box ??
    (rules.vision_precision?.roi_enabled
      ? (rules.vision_precision.roi_box ?? null)
      : null);
  const activeCamerasCount =
    cameras.length > 0 ? cameras.filter((c) => c.enabled).length : 1;
  const totalCamerasCount = Math.max(1, cameras.length);
  const effectiveLayout = totalCamerasCount > 1 ? viewLayout : "focused";

  const focusedSavedHold = savedHoldByCamera[effectiveCameraId] ?? null;
  const focusedConfirmationFlash =
    confirmationFlash &&
    (!lastBatch?.camera_id || lastBatch.camera_id === effectiveCameraId)
      ? confirmationFlash
      : null;

  // Keep the saved side card smoothly visible during the ~2s post-save pause
  // even if the user immediately pulled the item out of the camera frame.
  const rawPanelDetections =
    detections.length > 0
      ? detections
      : state === "idle" && focusedSavedHold
        ? focusedSavedHold
        : detections;
  const panelKey = rawPanelDetections
    .filter((d) => !d.is_low_confidence)
    .map((d) => d.track_id)
    .join("|");
  const panelDetections =
    closedCardKey !== null && panelKey === closedCardKey
      ? []
      : rawPanelDetections;

  const onlyLowConfidence =
    detections.length > 0 && detections.every((d) => d.is_low_confidence);
  // Non-blocking QR view: only opens when requested from the checklist, and auto-yields if a new item starts scanning
  const showQrModal =
    qrDrawerOpen &&
    lastBatch !== null &&
    state !== "stabilizing" &&
    state !== "scanning";

  return (
    <div className="eco-canvas-dark eco-kiosk-nature flex min-h-screen flex-col">
      <VoiceControlBar
        stationName={rules.station_defaults.station_name}
        connectionStatus={connectionStatus}
        visionMode={visionMode}
        detectionState={state}
        fps={fps}
        scanMode={effectiveScanMode}
        onSelectScanMode={(mode) => void handleSelectScanMode(mode)}
        voiceMuted={voiceMuted}
        voiceSupported={true}
        audioBlocked={audioBlocked}
        onToggleVoice={handleToggleVoice}
        teams={teams}
        activeTeamCode={activeTeamCode}
        activeTeamStreak={activeTeam?.current_streak ?? lastBatch?.team_streak ?? 0}
        onSelectTeam={selectTeam}
        activeMockScenario={activeMockScenario}
        onSelectMockScenario={handleSelectMockScenario}
        showMockScenarios={
          focusedCamera
            ? focusedCamera.source_type === "mock"
            : visionMode === "mock"
        }
        activeCamerasCount={activeCamerasCount}
        totalCamerasCount={totalCamerasCount}
        viewLayout={effectiveLayout}
        onChangeViewLayout={setViewLayout}
        onOpenCameraManager={() => setCameraModalOpen(true)}
        isFullscreen={isFullscreen}
        onToggleFullscreen={handleToggleFullscreen}
      />

      {actionFeedback && (
        <div className="mx-auto mt-3 w-full max-w-[1440px] px-4 sm:px-6">
          <div className="rounded-xl border border-amber-400/40 bg-amber-500/15 px-4 py-2.5 text-xs font-semibold text-amber-200 backdrop-blur-md">
            {actionFeedback}
          </div>
        </div>
      )}

      <main className="mx-auto grid w-full max-w-[1440px] flex-1 grid-cols-1 gap-5 px-4 py-5 sm:px-6 md:grid-cols-12">
        {/* Left stage: live 4:3 camera(s) + Active Scan Zone ROI + Wide Live Processed Checklist */}
        <div className="flex flex-col gap-4 md:col-span-7">
          {cameras.length > 1 && effectiveLayout === "focused" && (
            <div className="flex flex-wrap items-center gap-2">
              {cameras.map((cam) => {
                const selected = cam.camera_id === effectiveCameraId;
                return (
                  <button
                    key={cam.camera_id}
                    type="button"
                    onClick={() => setSelectedCameraId(cam.camera_id)}
                    className={`inline-flex items-center gap-2 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
                      selected
                        ? "border-emerald-400/70 bg-emerald-500/20 text-emerald-100"
                        : "border-white/12 bg-white/6 text-slate-300 hover:bg-white/12 hover:text-white"
                    }`}
                  >
                    <span
                      className={`h-2 w-2 rounded-full ${
                        !cam.enabled
                          ? "bg-slate-500"
                          : cam.status === "connected" || cam.status === "mock"
                            ? "bg-emerald-400"
                            : "bg-amber-400"
                      }`}
                    />
                    <span>{cam.label}</span>
                  </button>
                );
              })}
            </div>
          )}

          {effectiveLayout === "mosaic" && cameras.length > 1 ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {cameras.map((cam) => {
                const camTel = telemetryByCamera[cam.camera_id];
                return (
                  <VideoOverlayCanvas
                    key={cam.camera_id}
                    cameraId={cam.camera_id}
                    cameraLabel={cam.label}
                    sourceType={cam.source_type}
                    compact={true}
                    isSelected={cam.camera_id === effectiveCameraId}
                    onSelect={() => setSelectedCameraId(cam.camera_id)}
                    detections={cam.enabled ? (camTel?.detections ?? []) : []}
                    state={cam.enabled ? (camTel?.state ?? "idle") : "camera_error"}
                    categoryMap={categoryMap}
                    connectionStatus={connectionStatus}
                    usingHttpFallback={usingHttpFallback}
                    fps={cam.enabled ? (camTel?.fps ?? cam.fps) : 0}
                    roiBox={camTel?.roi_box ?? roiBox}
                    scanMode={camTel?.scan_mode ?? cam.scan_mode}
                    confirmationFlash={
                      confirmationFlash && lastBatch?.camera_id === cam.camera_id
                        ? confirmationFlash
                        : null
                    }
                  />
                );
              })}
            </div>
          ) : (
            <VideoOverlayCanvas
              key={focusedCamera?.camera_id ?? effectiveCameraId}
              cameraId={focusedCamera?.camera_id ?? effectiveCameraId}
              cameraLabel={
                cameras.length > 1 ? (focusedCamera?.label ?? null) : null
              }
              sourceType={focusedCamera?.source_type}
              detections={detections}
              state={state}
              categoryMap={categoryMap}
              connectionStatus={connectionStatus}
              usingHttpFallback={usingHttpFallback}
              fps={fps}
              roiBox={roiBox}
              scanMode={effectiveScanMode}
              confirmationFlash={focusedConfirmationFlash}
            />
          )}
          <ProcessedChecklistPanel
            entries={processedChecklist}
            lastBatch={lastBatch}
            categoryMap={categoryMap}
            latestFlashBatchId={confirmationFlash?.id ?? null}
            onOpenQrModal={() => setQrDrawerOpen((prev) => !prev)}
            onClearChecklist={() => {
              setQrDrawerOpen(false);
              clearChecklist();
            }}
            onRequestEntryCorrection={handleRequestChecklistCorrection}
          />
          <p className="text-xs text-slate-400">
            Procesamiento 100% local (Edge AI) sin envío de video a internet.{" "}
            {rules.methodology_notes.disclaimer_es}
          </p>
        </div>

        {/* Right stage: Continuous Fast Conveyor Active Card / Uncertainty / On-Demand QR */}
        <div className="flex flex-col gap-4 md:col-span-5">
          {showQrModal && lastBatch ? (
            <QrRewardCard
              batch={lastBatch}
              categoryMap={categoryMap}
              onDismiss={() => {
                setQrDrawerOpen(false);
                dismissLastBatch();
              }}
              onClose={() => setQrDrawerOpen(false)}
              onCorrectConfirmedItem={handleRequestBatchItemCorrection}
            />
          ) : onlyLowConfidence ? (
            <UncertaintyCard
              detection={detections[0]}
              confidenceMin={rules.station_defaults.confidence_min}
              submitting={redirectSubmitting}
              onRedirectNonRecyclable={handleRedirectNonRecyclable}
              onRequestCorrection={handleRequestTrackCorrection}
            />
          ) : (
            <DisposalInstructionPanel
              detections={panelDetections}
              categories={rules.categories}
              categoryMap={categoryMap}
              stabilizationSeconds={rules.station_defaults.stabilization_seconds}
              activeTeamName={activeTeam?.name ?? activeTeamCode}
              activeTeamStreak={activeTeam?.current_streak ?? 0}
              compactIdle={false}
              onCloseCard={() => setClosedCardKey(panelKey)}
              onRequestCorrection={handleRequestTrackCorrection}
            />
          )}
        </div>
      </main>

      <CameraManagerModal
        open={cameraModalOpen}
        cameras={cameras}
        maxActiveCameras={maxActiveCameras}
        visionMode={visionMode}
        onClose={handleCloseCameraModal}
        onChanged={refreshCameras}
      />

      <CorrectionModal
        key={
          correctionTarget
            ? `${correctionTarget.eventId ?? "live"}_${correctionTarget.trackId ?? "trk"}`
            : "closed"
        }
        target={correctionTarget}
        categories={rules.categories}
        onClose={() => setCorrectionTarget(null)}
        onSuccess={() => {
          void refreshTeams();
        }}
      />
    </div>
  );
}
