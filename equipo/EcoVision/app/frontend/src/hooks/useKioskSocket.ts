"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  fetchCameras,
  fetchVisionTelemetry,
  getWsBaseUrl,
  setMockScenario,
  setVisionScanMode,
} from "@/lib/api";
import {
  ReconnectingWebSocket,
  type SocketConnectionStatus,
} from "@/lib/ws";
import type {
  BatchConfirmedMessage,
  CameraSummaryRead,
  ConfirmationFlash,
  FrameTelemetryMessage,
  KioskWsMessage,
  MockScenarioName,
  ProcessedChecklistEntry,
  ScanMode,
  TrackedDetection,
} from "@/types/ecovision";

const MAX_CHECKLIST_ITEMS = 30;
const CONFIRMATION_FLASH_MS = 2200;

interface UseKioskSocketOptions {
  onBatchConfirmed?: (batch: BatchConfirmedMessage) => void;
  onTelemetry?: (telemetry: FrameTelemetryMessage) => void;
}

interface UseKioskSocketResult {
  telemetry: FrameTelemetryMessage | null;
  telemetryByCamera: Record<string, FrameTelemetryMessage>;
  cameras: CameraSummaryRead[];
  primaryCameraId: string;
  maxActiveCameras: number;
  lastBatch: BatchConfirmedMessage | null;
  savedHoldByCamera: Record<string, TrackedDetection[]>;
  processedChecklist: ProcessedChecklistEntry[];
  confirmationFlash: ConfirmationFlash | null;
  connectionStatus: SocketConnectionStatus;
  usingHttpFallback: boolean;
  activeTeamCode: string;
  scanMode: ScanMode;
  selectTeam: (teamCode: string) => void;
  selectScanMode: (mode: ScanMode, cameraId?: string | null) => Promise<void>;
  triggerMockScenario: (
    scenario: MockScenarioName,
    cameraId?: string | null
  ) => Promise<void>;
  refreshCameras: () => Promise<void>;
  dismissLastBatch: () => void;
  clearChecklist: () => void;
  setManualBatch: (batch: BatchConfirmedMessage) => void;
}

function batchToHoldDetections(batch: BatchConfirmedMessage): TrackedDetection[] {
  return batch.items.map((item, idx) => ({
    track_id: item.track_id || `saved_${batch.session_batch_id}_${idx}`,
    display_index: idx + 1,
    category_id: item.category_id,
    raw_label: item.category_id,
    detected_item_es: item.detected_item_es?.trim() || item.category_id,
    confidence: item.confidence,
    is_low_confidence: false,
    bbox: item.bbox ?? { x1: 0.25, y1: 0.2, x2: 0.75, y2: 0.8 },
    stabilization_progress: 1.0,
    stabilization_elapsed_s: 0.65,
    status: "cooldown",
  }));
}

function batchToChecklistEntries(
  batch: BatchConfirmedMessage
): ProcessedChecklistEntry[] {
  return batch.items.map((item, idx) => ({
    id: `${batch.session_batch_id}_${item.event_id || idx}_${idx}`,
    event_id: item.event_id,
    track_id: item.track_id,
    camera_id: batch.camera_id ?? null,
    camera_label: batch.camera_label ?? null,
    batch_id: batch.session_batch_id,
    timestamp: batch.timestamp,
    category_id: item.category_id,
    detected_item_es: item.detected_item_es?.trim() || item.category_id,
    confidence: item.confidence,
    co2_saved_g: item.co2_saved_g,
    eco_points_awarded: item.eco_points_awarded,
    bbox: item.bbox,
    qr_token: batch.qr_token,
    qr_claim_path: batch.qr_claim_path,
  }));
}

export function useKioskSocket(
  options: UseKioskSocketOptions = {}
): UseKioskSocketResult {
  const [telemetry, setTelemetry] = useState<FrameTelemetryMessage | null>(null);
  const [telemetryByCamera, setTelemetryByCamera] = useState<
    Record<string, FrameTelemetryMessage>
  >({});
  const [cameras, setCameras] = useState<CameraSummaryRead[]>([]);
  const [primaryCameraId, setPrimaryCameraId] = useState<string>("cam-0");
  const [maxActiveCameras, setMaxActiveCameras] = useState<number>(4);
  const [lastBatch, setLastBatch] = useState<BatchConfirmedMessage | null>(null);
  const [savedHoldByCamera, setSavedHoldByCamera] = useState<
    Record<string, TrackedDetection[]>
  >({});
  const [processedChecklist, setProcessedChecklist] = useState<
    ProcessedChecklistEntry[]
  >([]);
  const [confirmationFlash, setConfirmationFlash] =
    useState<ConfirmationFlash | null>(null);
  const [connectionStatus, setConnectionStatus] =
    useState<SocketConnectionStatus>("connecting");
  const [usingHttpFallback, setUsingHttpFallback] = useState<boolean>(false);
  const [activeTeamCode, setActiveTeamCode] = useState<string>("VIS");
  const [scanMode, setScanMode] = useState<ScanMode>("single");

  const socketRef = useRef<ReconnectingWebSocket<KioskWsMessage> | null>(null);
  const primaryCameraIdRef = useRef<string>("cam-0");
  const telemetryByCameraRef = useRef<Record<string, FrameTelemetryMessage>>({});
  const onBatchRef = useRef(options.onBatchConfirmed);
  const onTelemetryRef = useRef(options.onTelemetry);
  const flashTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const holdTimersByCameraRef = useRef<
    Record<string, ReturnType<typeof setTimeout>>
  >({});
  const seenBatchIdsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    onBatchRef.current = options.onBatchConfirmed;
    onTelemetryRef.current = options.onTelemetry;
  }, [options.onBatchConfirmed, options.onTelemetry]);

  useEffect(() => {
    primaryCameraIdRef.current = primaryCameraId;
  }, [primaryCameraId]);

  useEffect(() => {
    const holdTimers = holdTimersByCameraRef.current;
    return () => {
      if (flashTimerRef.current !== null) {
        clearTimeout(flashTimerRef.current);
      }
      for (const timer of Object.values(holdTimers)) {
        clearTimeout(timer);
      }
    };
  }, []);

  const refreshCameras = useCallback(async () => {
    try {
      const res = await fetchCameras();
      setCameras(res.cameras);
      setPrimaryCameraId(res.primary_camera_id);
      setMaxActiveCameras(res.max_active_cameras);
      setTelemetryByCamera((prev) => {
        const validIds = new Set(res.cameras.map((c) => c.camera_id));
        const next: Record<string, FrameTelemetryMessage> = {};
        for (const [key, val] of Object.entries(prev)) {
          if (validIds.has(key)) next[key] = val;
        }
        return next;
      });
    } catch {
      // Non-blocking: WS updates keep camera list fresh when reconnected
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetchCameras()
      .then((res) => {
        if (!active) return;
        setCameras(res.cameras);
        setPrimaryCameraId(res.primary_camera_id);
        setMaxActiveCameras(res.max_active_cameras);
      })
      .catch(() => {
        // Non-blocking
      });
    return () => {
      active = false;
    };
  }, []);

  const recordConfirmedBatch = useCallback((batch: BatchConfirmedMessage) => {
    setLastBatch(batch);
    setActiveTeamCode(batch.team_code);

    if (!seenBatchIdsRef.current.has(batch.session_batch_id)) {
      seenBatchIdsRef.current.add(batch.session_batch_id);
      const newEntries = batchToChecklistEntries(batch);
      setProcessedChecklist((prev) =>
        [...newEntries.reverse(), ...prev].slice(0, MAX_CHECKLIST_ITEMS)
      );
    }

    const leadItem = batch.items[0];
    if (leadItem) {
      const batchCamId = batch.camera_id ?? primaryCameraIdRef.current;
      const title =
        batch.items.length > 1
          ? `${batch.items.length} residuos`
          : leadItem.detected_item_es?.trim() || leadItem.category_id;
      setSavedHoldByCamera((prev) => ({
        ...prev,
        [batchCamId]: batchToHoldDetections(batch),
      }));
      setConfirmationFlash({
        id: batch.session_batch_id,
        title,
        points: batch.total_points_awarded,
        categoryId: leadItem.category_id,
        itemsCount: batch.items.length,
      });
      if (flashTimerRef.current !== null) {
        clearTimeout(flashTimerRef.current);
      }
      flashTimerRef.current = setTimeout(() => {
        setConfirmationFlash(null);
      }, CONFIRMATION_FLASH_MS);

      const prevHoldTimer = holdTimersByCameraRef.current[batchCamId];
      if (prevHoldTimer) {
        clearTimeout(prevHoldTimer);
      }
      holdTimersByCameraRef.current[batchCamId] = setTimeout(() => {
        setSavedHoldByCamera((prev) => {
          const next = { ...prev };
          delete next[batchCamId];
          return next;
        });
        delete holdTimersByCameraRef.current[batchCamId];
      }, CONFIRMATION_FLASH_MS);
    }
  }, []);

  useEffect(() => {
    const wsUrl = `${getWsBaseUrl()}/ws/kiosk`;
    const client = new ReconnectingWebSocket<KioskWsMessage>({
      url: wsUrl,
      onStatusChange: (status) => {
        setConnectionStatus(status);
        if (status === "connected") {
          setUsingHttpFallback(false);
        }
      },
      onMessage: (message) => {
        if (message.type === "frame_telemetry") {
          const camId = message.camera_id ?? "cam-0";
          telemetryByCameraRef.current = {
            ...telemetryByCameraRef.current,
            [camId]: message,
          };
          setTelemetryByCamera((prev) => ({ ...prev, [camId]: message }));
          if (camId === primaryCameraIdRef.current) {
            setTelemetry(message);
            if (message.scan_mode) {
              setScanMode(message.scan_mode);
            }
          } else {
            setTelemetry((prev) => prev ?? message);
          }
          setActiveTeamCode(message.active_team_code);
          if (
            message.state === "scanning" ||
            message.state === "stabilizing" ||
            message.state === "low_confidence"
          ) {
            setSavedHoldByCamera((prev) => {
              if (!(camId in prev)) return prev;
              const next = { ...prev };
              delete next[camId];
              return next;
            });
          }
          onTelemetryRef.current?.(message);
        } else if (message.type === "cameras_updated") {
          primaryCameraIdRef.current = message.primary_camera_id;
          setCameras(message.cameras);
          setPrimaryCameraId(message.primary_camera_id);
          const validIds = new Set(message.cameras.map((c) => c.camera_id));
          const pruned: Record<string, FrameTelemetryMessage> = {};
          for (const [key, val] of Object.entries(telemetryByCameraRef.current)) {
            if (validIds.has(key)) pruned[key] = val;
          }
          telemetryByCameraRef.current = pruned;
          setTelemetryByCamera(pruned);
          const primaryTel = pruned[message.primary_camera_id];
          if (primaryTel) {
            setTelemetry(primaryTel);
            if (primaryTel.scan_mode) {
              setScanMode(primaryTel.scan_mode);
            }
          } else {
            const primaryCam = message.cameras.find(
              (c) => c.camera_id === message.primary_camera_id
            );
            if (primaryCam) {
              setScanMode(primaryCam.scan_mode);
            }
          }
        } else if (message.type === "batch_confirmed") {
          recordConfirmedBatch(message);
          onBatchRef.current?.(message);
        }
      },
    });

    socketRef.current = client;
    client.connect();

    return () => {
      client.close();
      socketRef.current = null;
    };
  }, [recordConfirmedBatch]);

  // Automatic lightweight HTTP telemetry fallback if WebSocket is unavailable (INC-004)
  useEffect(() => {
    if (connectionStatus === "connected") {
      return;
    }

    let active = true;
    let inFlight = false;
    let pollInterval: ReturnType<typeof setInterval> | null = null;

    const pollOnce = () => {
      if (!active || inFlight) return;
      inFlight = true;
      fetchVisionTelemetry()
        .then((msg) => {
          if (!active) return;
          setUsingHttpFallback(true);
          const camId = msg.camera_id ?? "cam-0";
          setTelemetry(msg);
          setTelemetryByCamera((prev) => ({ ...prev, [camId]: msg }));
          setActiveTeamCode(msg.active_team_code);
          if (msg.scan_mode) {
            setScanMode(msg.scan_mode);
          }
          onTelemetryRef.current?.(msg);
        })
        .catch(() => {
          // Non-blocking: WS reconnect loop continues in parallel
        })
        .finally(() => {
          inFlight = false;
        });
    };

    const armTimer = setTimeout(() => {
      if (!active) return;
      pollOnce();
      pollInterval = setInterval(pollOnce, 220);
    }, 1200);

    return () => {
      active = false;
      clearTimeout(armTimer);
      if (pollInterval !== null) {
        clearInterval(pollInterval);
      }
    };
  }, [connectionStatus]);

  const selectTeam = useCallback((teamCode: string) => {
    const clean = teamCode.trim().toUpperCase();
    if (!clean) return;
    setActiveTeamCode(clean);
    socketRef.current?.sendJson({ type: "set_team", team_code: clean });
  }, []);

  const selectScanMode = useCallback(
    async (mode: ScanMode, cameraId?: string | null) => {
      setScanMode(mode);
      const sent = socketRef.current?.sendJson({
        type: "set_scan_mode",
        scan_mode: mode,
        ...(cameraId ? { camera_id: cameraId } : {}),
      });
      if (!sent) {
        await setVisionScanMode(mode, cameraId);
      }
    },
    []
  );

  const triggerMockScenario = useCallback(
    async (scenario: MockScenarioName, cameraId?: string | null) => {
      if (scenario === "multi_can_napkin") {
        setScanMode("multi");
      }
      await setMockScenario(scenario, cameraId);
    },
    []
  );

  const dismissLastBatch = useCallback(() => {
    setLastBatch(null);
  }, []);

  const clearChecklist = useCallback(() => {
    setProcessedChecklist([]);
    setLastBatch(null);
    seenBatchIdsRef.current.clear();
  }, []);

  const setManualBatch = useCallback(
    (batch: BatchConfirmedMessage) => {
      recordConfirmedBatch(batch);
    },
    [recordConfirmedBatch]
  );

  return {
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
  };
}
