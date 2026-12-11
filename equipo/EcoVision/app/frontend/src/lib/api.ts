import type {
  ActiveLearningExportResponse,
  ActiveLearningItemRead,
  ActiveLearningListResponse,
  ActiveLearningStatus,
  AnalyticsInsightsResponse,
  AnalyticsSummary,
  ApiErrorPayload,
  BatchConfirmedMessage,
  BinListResponse,
  BinStatusRead,
  CameraCreateRequest,
  CameraDeleteResponse,
  CameraDiscoverResponse,
  CameraListResponse,
  CameraPatchRequest,
  CameraSummaryRead,
  ContaminationMetrics,
  ContaminationReason,
  DataScope,
  DemoResetResponse,
  DemoSeedResponse,
  DemoSimulateResponse,
  DemoStatusResponse,
  EventListResponse,
  FrameTelemetryMessage,
  HealthResponse,
  MobileFrameIngestResponse,
  MockScenarioName,
  MockScenarioResponse,
  NetworkInfoResponse,
  NormalizedBBox,
  QrClaimActionResponse,
  QrClaimDetail,
  ScanMode,
  ScanModeResponse,
  TeamListResponse,
  TimeseriesResponse,
  WasteCategoryId,
  WasteRulesConfig,
} from "@/types/ecovision";

const DEFAULT_API_BASE_URL = "http://localhost:8000";
const DEFAULT_TIMEOUT_MS = 8000;

function isLoopbackHost(hostname: string): boolean {
  return (
    hostname === "localhost" ||
    hostname === "127.0.0.1" ||
    hostname === "::1"
  );
}

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (typeof window !== "undefined" && window.location.hostname) {
    const host = window.location.hostname;
    if (!isLoopbackHost(host)) {
      // Accessed from a smartphone or remote device on local LAN: target the same LAN host on :8000
      const configuredIsLocal =
        !configured ||
        configured.includes("localhost") ||
        configured.includes("127.0.0.1");
      if (configuredIsLocal) {
        return `${window.location.protocol}//${host}:8000`;
      }
    }
  }
  return configured && configured.length > 0
    ? configured.replace(/\/+$/, "")
    : DEFAULT_API_BASE_URL;
}

export function getWsBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_WS_BASE_URL?.trim();
  if (typeof window !== "undefined" && window.location.hostname) {
    const host = window.location.hostname;
    if (!isLoopbackHost(host)) {
      const configuredIsLocal =
        !configured ||
        configured.includes("localhost") ||
        configured.includes("127.0.0.1");
      if (configuredIsLocal) {
        const wsProto = window.location.protocol === "https:" ? "wss:" : "ws:";
        return `${wsProto}//${host}:8000`;
      }
    }
  }
  if (configured && configured.length > 0) {
    return configured.replace(/\/+$/, "");
  }
  const apiBase = getApiBaseUrl();
  let wsBase = "ws://127.0.0.1:8000";
  if (apiBase.startsWith("https://")) {
    wsBase = `wss://${apiBase.slice("https://".length)}`;
  } else if (apiBase.startsWith("http://")) {
    wsBase = `ws://${apiBase.slice("http://".length)}`;
  }
  // Avoid sending unrelated browser localhost cookies during local WS handshakes (INC-004)
  if (wsBase === "ws://localhost:8000") {
    return "ws://127.0.0.1:8000";
  }
  return wsBase;
}

export function getVisionStreamUrl(cameraId?: string | null): string {
  if (cameraId && cameraId.trim()) {
    return `${getApiBaseUrl()}/api/vision/cameras/${encodeURIComponent(cameraId)}/stream`;
  }
  return `${getApiBaseUrl()}/api/vision/stream`;
}

export function getPublicQrOrigin(): string {
  const configured = process.env.NEXT_PUBLIC_PUBLIC_QR_ORIGIN?.trim();
  if (configured && configured.length > 0) {
    return configured.replace(/\/+$/, "");
  }
  if (typeof window !== "undefined" && window.location.origin) {
    return window.location.origin.replace(/\/+$/, "");
  }
  return "http://localhost:3000";
}

export class EcoVisionApiError extends Error {
  public readonly status: number;
  public readonly errorCode: string;

  constructor(message: string, status: number, errorCode = "API_ERROR") {
    super(message);
    this.name = "EcoVisionApiError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs = DEFAULT_TIMEOUT_MS
): Promise<T> {
  const controller = new AbortController();
  const timerId = setTimeout(() => controller.abort(), timeoutMs);

  const url = `${getApiBaseUrl()}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = new Headers(init.headers);
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  try {
    const response = await fetch(url, {
      ...init,
      headers,
      signal: controller.signal,
      cache: "no-store",
      credentials: "omit",
    });

    if (!response.ok) {
      let detail = `Error HTTP ${response.status}`;
      let errorCode = "HTTP_ERROR";
      try {
        const body = (await response.json()) as Partial<ApiErrorPayload>;
        if (typeof body.detail === "string") detail = body.detail;
        if (typeof body.error_code === "string") errorCode = body.error_code;
      } catch {
        // Non-JSON error response; keep status message.
      }
      throw new EcoVisionApiError(detail, response.status, errorCode);
    }

    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof EcoVisionApiError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new EcoVisionApiError(
        "Tiempo de espera agotado al conectar con el backend local.",
        408,
        "TIMEOUT"
      );
    }
    throw new EcoVisionApiError(
      "No se pudo conectar con el backend local de EcoVision.",
      0,
      "NETWORK_OFFLINE"
    );
  } finally {
    clearTimeout(timerId);
  }
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/api/health");
}

export function fetchVisionTelemetry(
  cameraId?: string | null
): Promise<FrameTelemetryMessage> {
  const suffix =
    cameraId && cameraId.trim()
      ? `?camera_id=${encodeURIComponent(cameraId)}`
      : "";
  return apiFetch<FrameTelemetryMessage>(
    `/api/vision/telemetry${suffix}`,
    {},
    4000
  );
}

export function fetchCameras(): Promise<CameraListResponse> {
  return apiFetch<CameraListResponse>("/api/vision/cameras");
}

export function discoverUsbCameras(
  maxIndex = 6
): Promise<CameraDiscoverResponse> {
  return apiFetch<CameraDiscoverResponse>(
    `/api/vision/cameras/discover?max_index=${maxIndex}`,
    {},
    12000
  );
}

export function fetchNetworkInfo(): Promise<NetworkInfoResponse> {
  return apiFetch<NetworkInfoResponse>("/api/vision/network-info");
}

export function createCamera(
  payload: CameraCreateRequest
): Promise<CameraSummaryRead> {
  return apiFetch<CameraSummaryRead>("/api/vision/cameras", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateCamera(
  cameraId: string,
  payload: CameraPatchRequest
): Promise<CameraSummaryRead> {
  return apiFetch<CameraSummaryRead>(
    `/api/vision/cameras/${encodeURIComponent(cameraId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );
}

export function deleteCamera(cameraId: string): Promise<CameraDeleteResponse> {
  return apiFetch<CameraDeleteResponse>(
    `/api/vision/cameras/${encodeURIComponent(cameraId)}`,
    { method: "DELETE" }
  );
}

export async function uploadMobileCameraFrame(
  cameraId: string,
  token: string,
  jpegBlob: Blob,
  timeoutMs = 12000
): Promise<MobileFrameIngestResponse> {
  const controller = new AbortController();
  const timerId = setTimeout(() => controller.abort(), timeoutMs);
  const url = `${getApiBaseUrl()}/api/vision/cameras/${encodeURIComponent(
    cameraId
  )}/frame?token=${encodeURIComponent(token)}`;
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "image/jpeg", Accept: "application/json" },
      body: jpegBlob,
      signal: controller.signal,
      cache: "no-store",
      credentials: "omit",
    });
    if (!response.ok) {
      let detail = `Error HTTP ${response.status}`;
      try {
        const errBody = (await response.json()) as Partial<ApiErrorPayload>;
        if (typeof errBody.detail === "string") detail = errBody.detail;
      } catch {
        // ignore non-json error
      }
      throw new EcoVisionApiError(detail, response.status);
    }
    return (await response.json()) as MobileFrameIngestResponse;
  } catch (err) {
    if (err instanceof EcoVisionApiError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new EcoVisionApiError(
        "Tiempo de espera agotado al enviar la foto al Kiosco local.",
        408,
        "TIMEOUT"
      );
    }
    throw new EcoVisionApiError(
      "Sin conexión con el servidor local EcoVision. Verifica que estés en el mismo Wi-Fi.",
      0,
      "NETWORK_OFFLINE"
    );
  } finally {
    clearTimeout(timerId);
  }
}

export function fetchWasteRules(): Promise<WasteRulesConfig> {
  return apiFetch<WasteRulesConfig>("/api/config/waste-rules");
}

export function fetchTeams(
  dataScope: DataScope = "all"
): Promise<TeamListResponse> {
  return apiFetch<TeamListResponse>(`/api/teams?data_scope=${dataScope}`);
}

export function setMockScenario(
  scenario: MockScenarioName,
  cameraId?: string | null
): Promise<MockScenarioResponse> {
  return apiFetch<MockScenarioResponse>("/api/vision/mock/scenario", {
    method: "POST",
    body: JSON.stringify({
      scenario,
      ...(cameraId ? { camera_id: cameraId } : {}),
    }),
  });
}

export function setVisionScanMode(
  scanMode: ScanMode,
  cameraId?: string | null
): Promise<ScanModeResponse> {
  return apiFetch<ScanModeResponse>("/api/vision/scan-mode", {
    method: "POST",
    body: JSON.stringify({
      scan_mode: scanMode,
      ...(cameraId ? { camera_id: cameraId } : {}),
    }),
  });
}

export interface ManualEventInput {
  category_id: WasteCategoryId;
  detected_item_es?: string | null;
  confidence: number;
  team_code?: string;
  is_contamination_prevented?: boolean;
  contamination_reason?: ContaminationReason;
}

export function createManualEvent(
  payload: ManualEventInput
): Promise<BatchConfirmedMessage> {
  return apiFetch<BatchConfirmedMessage>("/api/events/manual", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export interface ActiveLearningCorrectionInput {
  event_id?: number | null;
  track_id?: string | null;
  camera_id?: string | null;
  original_category_id: WasteCategoryId;
  original_confidence: number;
  corrected_category_id: WasteCategoryId;
  bbox: NormalizedBBox;
  notes?: string | null;
}

export function submitActiveLearningCorrection(
  payload: ActiveLearningCorrectionInput
): Promise<ActiveLearningItemRead> {
  return apiFetch<ActiveLearningItemRead>("/api/active-learning/correct", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchClaimDetail(token: string): Promise<QrClaimDetail> {
  return apiFetch<QrClaimDetail>(
    `/api/claim/${encodeURIComponent(token)}`
  );
}

export interface ClaimQrInput {
  team_code?: string;
  claimed_by_label?: string;
}

export function claimQrToken(
  token: string,
  payload: ClaimQrInput
): Promise<QrClaimActionResponse> {
  return apiFetch<QrClaimActionResponse>(
    `/api/claim/${encodeURIComponent(token)}`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

// === Phase 5: Dashboard DATA, Active Learning, ESG Reports & Demo ===

export function fetchAnalyticsSummary(
  dataScope: DataScope = "all",
  hours = 24
): Promise<AnalyticsSummary> {
  return apiFetch<AnalyticsSummary>(
    `/api/analytics/summary?data_scope=${dataScope}&hours=${hours}`
  );
}

export function fetchAnalyticsTimeseries(
  dataScope: DataScope = "all",
  hours = 24
): Promise<TimeseriesResponse> {
  return apiFetch<TimeseriesResponse>(
    `/api/analytics/timeseries?data_scope=${dataScope}&hours=${hours}`
  );
}

export function fetchAnalyticsBins(
  dataScope: DataScope = "all"
): Promise<BinListResponse> {
  return apiFetch<BinListResponse>(
    `/api/analytics/bins?data_scope=${dataScope}`
  );
}

export function emptyBin(
  categoryId: WasteCategoryId,
  operatorNote?: string
): Promise<BinStatusRead> {
  return apiFetch<BinStatusRead>(`/api/analytics/bins/${categoryId}/empty`, {
    method: "POST",
    body: JSON.stringify({ operator_note: operatorNote ?? null }),
  });
}

export function fetchContaminationMetrics(
  dataScope: DataScope = "all"
): Promise<ContaminationMetrics> {
  return apiFetch<ContaminationMetrics>(
    `/api/analytics/contamination?data_scope=${dataScope}`
  );
}

export function fetchAnalyticsInsights(
  dataScope: DataScope = "all",
  hours = 24
): Promise<AnalyticsInsightsResponse> {
  return apiFetch<AnalyticsInsightsResponse>(
    `/api/analytics/insights?data_scope=${dataScope}&hours=${hours}`
  );
}

export function fetchRecentEvents(
  dataScope: DataScope = "all",
  limit = 10
): Promise<EventListResponse> {
  return apiFetch<EventListResponse>(
    `/api/events?data_scope=${dataScope}&limit=${limit}`
  );
}

export function fetchActiveLearningQueue(
  status?: ActiveLearningStatus | "all",
  dataScope: DataScope = "all"
): Promise<ActiveLearningListResponse> {
  const params = new URLSearchParams({ data_scope: dataScope });
  if (status && status !== "all") {
    params.set("status", status);
  }
  return apiFetch<ActiveLearningListResponse>(
    `/api/active-learning/queue?${params.toString()}`
  );
}

export function getActiveLearningCropUrl(cropFilename: string): string {
  return `${getApiBaseUrl()}/api/active-learning/images/${encodeURIComponent(
    cropFilename
  )}`;
}

export function reviewActiveLearningItem(
  itemId: number,
  payload: {
    status: "pending" | "verified" | "discarded";
    corrected_category_id?: WasteCategoryId;
    notes?: string;
  }
): Promise<ActiveLearningItemRead> {
  return apiFetch<ActiveLearningItemRead>(`/api/active-learning/${itemId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function exportActiveLearningYolo(
  includeDemo = false
): Promise<ActiveLearningExportResponse> {
  return apiFetch<ActiveLearningExportResponse>(
    `/api/active-learning/export?include_demo=${includeDemo ? "true" : "false"}`,
    { method: "POST" }
  );
}

export function fetchDemoStatus(): Promise<DemoStatusResponse> {
  return apiFetch<DemoStatusResponse>("/api/demo/status");
}

export function seedDemo(eventsCount = 140): Promise<DemoSeedResponse> {
  return apiFetch<DemoSeedResponse>("/api/demo/seed", {
    method: "POST",
    body: JSON.stringify({ preset: "hackday_full", events_count: eventsCount }),
  });
}

export function simulateDemoEvent(
  categories: WasteCategoryId[],
  teamCode = "ING",
  confidence = 0.91
): Promise<DemoSimulateResponse> {
  return apiFetch<DemoSimulateResponse>("/api/demo/simulate-event", {
    method: "POST",
    body: JSON.stringify({ categories, team_code: teamCode, confidence }),
  });
}

export function resetDemo(
  scope: "demo_only" | "all" = "demo_only"
): Promise<DemoResetResponse> {
  return apiFetch<DemoResetResponse>("/api/demo/reset", {
    method: "POST",
    body: JSON.stringify({ scope, confirm: true }),
  });
}

export async function downloadEsgReport(
  format: "pdf" | "csv",
  dataScope: DataScope = "all",
  hours = 168
): Promise<{ filename: string; bytes: number }> {
  const url = `${getApiBaseUrl()}/api/reports/esg.${format}?data_scope=${dataScope}&hours=${hours}`;
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) {
    throw new EcoVisionApiError(
      `No se pudo generar el reporte ESG (${format.toUpperCase()}).`,
      response.status
    );
  }

  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = /filename="([^"]+)"/i.exec(disposition);
  const filename = match?.[1] ?? `ecovision_esg_report.${format}`;

  const objectUrl = URL.createObjectURL(blob);
  try {
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
  } finally {
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  }

  return { filename, bytes: blob.size };
}
