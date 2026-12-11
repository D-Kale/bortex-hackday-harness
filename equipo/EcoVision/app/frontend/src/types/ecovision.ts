/**
 * Shared TypeScript contracts synchronized with backend Pydantic schemas
 * (Documentacion/01_Arquitectura/ARQUITECTURA_INICIAL.md — Rule 7 & Rule 9).
 */

export type WasteCategoryId =
  | "plastic_pet"
  | "metal_cans"
  | "paper_cardboard"
  | "organic"
  | "non_recyclable";

export type BinShape = "circle" | "triangle" | "square" | "hexagon" | "diamond";

export type DataScope = "all" | "real_only" | "demo_only";

export type DetectionSource =
  | "live_yolo"
  | "mock_vision"
  | "manual_kiosk"
  | "demo_seed";

export type VisionMode =
  | "not_initialized"
  | "hybrid_onnx"
  | "open_vocab_onnx"
  | "yolo_cpu"
  | "yolo_onnx"
  | "coco_fallback"
  | "mock";

export type DetectionState =
  | "idle"
  | "scanning"
  | "stabilizing"
  | "low_confidence"
  | "confirmed"
  | "cooldown"
  | "camera_error";

export type ScanMode = "single" | "multi";

export type RoiBox = [number, number, number, number];

export type MockScenarioName =
  | "idle"
  | "single_pet"
  | "multi_can_napkin"
  | "low_confidence"
  | "organic_apple"
  | "paper_box";

export type CameraSourceType = "usb" | "ip_stream" | "mobile_push" | "mock";

export type CameraConnectionState =
  | "connecting"
  | "connected"
  | "disconnected"
  | "error"
  | "mock";

export type CaptureBackend = "auto" | "msmf" | "dshow";

export interface CameraSummaryRead {
  camera_id: string;
  label: string;
  source_type: CameraSourceType;
  source_ref: string;
  enabled: boolean;
  is_primary: boolean;
  status: CameraConnectionState;
  fps: number;
  ai_fps?: number;
  active_tracks: number;
  scan_mode: ScanMode;
  last_error: string | null;
  ingest_token: string | null;
  mobile_cam_path: string | null;
  capture_backend?: CaptureBackend;
}

export interface CameraListResponse {
  cameras: CameraSummaryRead[];
  primary_camera_id: string;
  max_active_cameras: number;
}

export interface CameraCreateRequest {
  label: string;
  source_type: CameraSourceType;
  usb_index?: number | null;
  capture_backend?: CaptureBackend;
  stream_url?: string | null;
  mock_scenario?: MockScenarioName | null;
  enabled?: boolean;
  set_primary?: boolean;
}

export interface CameraPatchRequest {
  label?: string | null;
  enabled?: boolean | null;
  set_primary?: boolean | null;
  scan_mode?: ScanMode | null;
}

export interface CameraDeleteResponse {
  status: "ok";
  camera_id: string;
}

export interface DiscoveredUsbCamera {
  index: number;
  label: string;
  in_use: boolean;
  resolution: string | null;
  backend?: CaptureBackend;
  is_virtual?: boolean;
}

export interface CameraDiscoverResponse {
  cameras: DiscoveredUsbCamera[];
}

export interface NetworkOriginOption {
  url: string;
  label: string;
  protocol: "http" | "https";
  is_hotspot: boolean;
  recommended: boolean;
  path_prefix: "/mobile-cam" | "/mobile-cam-live";
}

export interface NetworkInfoResponse {
  lan_ips: string[];
  frontend_port: number;
  backend_port: number;
  https_port?: number;
  https_active?: boolean;
  suggested_origins: string[];
  origin_options?: NetworkOriginOption[];
  https_recommended_note: string;
  campus_wifi_warning?: string | null;
}

export interface MobileFrameIngestResponse {
  status: "ok";
  camera_id: string;
  fps: number;
  state: DetectionState;
}

export interface VisionStatusRead {
  running: boolean;
  mode: VisionMode;
  camera_connected: boolean;
  fps: number;
  ai_fps?: number;
  inference_ms_avg: number;
  resolution: string;
  active_tracks: number;
  mock_scenario: MockScenarioName | null;
  active_team_code: string;
  scan_mode?: ScanMode;
  roi_box?: RoiBox | null;
  active_cameras?: number;
  connected_cameras?: number;
  primary_camera_id?: string;
}

export interface MockScenarioResponse {
  status: "ok";
  scenario: MockScenarioName;
  vision_mode: VisionMode;
  camera_id?: string;
}

export interface ScanModeResponse {
  status: "ok";
  scan_mode: ScanMode;
  vision_mode: VisionMode;
  camera_id?: string;
}

export type ContaminationReason =
  | "non_recyclable_intercepted"
  | "low_confidence_redirected"
  | "manual_correction_prevented";

export type ActiveLearningStatus =
  | "pending"
  | "verified"
  | "exported"
  | "discarded";

export interface ApiErrorPayload {
  detail: string;
  error_code: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  db_ok: boolean;
  db_journal_mode: string;
  vision_mode: VisionMode;
  camera_connected: boolean;
  active_fps: number;
  rules_version: string;
  demo_data_present: boolean;
}

export interface StationDefaults {
  station_name: string;
  locale: string;
  confidence_min: number;
  stabilization_seconds: number;
  dedup_cooldown_seconds: number;
  bin_alert_threshold_pct: number;
  qr_token_ttl_minutes: number;
  max_simultaneous_objects: number;
  default_scan_mode?: ScanMode;
}

export interface MethodologyNotes {
  disclaimer_es: string;
  co2_basis: string;
  last_reviewed: string;
}

export interface ImpactEquivalencesConfig {
  co2_g_per_car_km: number;
  co2_g_per_phone_charge: number;
  baseline_fixed_rounds_per_day: number;
  water_liters_per_kg: Record<WasteCategoryId, number>;
  circular_value_mxn_per_kg: Record<WasteCategoryId, number>;
}

export interface AccessibilitySpec {
  color_hex: string;
  color_bg_soft_hex: string;
  text_on_color_hex: string;
  shape: BinShape;
  shape_label_es: string;
}

export interface CategoryMetrics {
  estimated_weight_g: number;
  estimated_volume_ml: number;
  co2_saved_g: number;
  eco_points: number;
  bin_max_items: number;
  bin_max_volume_ml: number;
}

export interface WasteCategoryRule {
  id: WasteCategoryId;
  yolo_class_id: number;
  display_name: string;
  bin_name: string;
  short_label: string;
  is_recyclable: boolean;
  accessibility: AccessibilitySpec;
  metrics: CategoryMetrics;
  voice_instruction_es: string;
  micro_tips_es: string[];
  contamination_warning_es: string;
}

export interface VisionPrecisionSettings {
  stage1_internal_conf: number;
  stage1_iou_threshold: number;
  min_bbox_area_ratio: number;
  max_bbox_area_ratio: number;
  stage2_override_min_conf: number;
  stage1_weak_max_conf: number;
  stage2_cache_ttl_ms: number;
  min_stable_frames?: number;
  post_confirm_hold_seconds?: number;
  processed_zone_clear_seconds?: number;
  bbox_ema_alpha?: number;
  skin_rejection_max_ratio?: number;
  roi_enabled?: boolean;
  roi_box?: RoiBox;
  stage2_ignore_classes?: string[];
  stage2_ignore_prob_threshold?: number;
  reject_bottom_torso_width_ratio?: number;
  face_rejection_enabled?: boolean;
}

export interface PromptMappingEntry {
  category_id: WasteCategoryId;
  item_label_es: string;
  protect_contaminant: boolean;
  is_generic: boolean;
}

export interface OpenVocabWasteMapping {
  prompts: Record<string, PromptMappingEntry>;
  ignore_classes: string[];
}

export interface Stage2ClassMapping {
  category_id: WasteCategoryId;
  item_label_es: string;
}

export interface ModelClassMappings {
  waste_yolo11_3c?: Record<string, string>;
  ecovision_custom_5c: Record<string, WasteCategoryId>;
  coco_fallback: Record<string, WasteCategoryId>;
  open_vocab_waste?: OpenVocabWasteMapping | null;
  stage2_material_classifier?: Record<string, Stage2ClassMapping>;
  item_labels_es?: Record<string, string>;
}

export interface WasteRulesConfig {
  schema_version: string;
  station_defaults: StationDefaults;
  vision_precision?: VisionPrecisionSettings;
  impact_equivalences?: ImpactEquivalencesConfig;
  methodology_notes: MethodologyNotes;
  categories: WasteCategoryRule[];
  model_class_mappings: ModelClassMappings;
}

export interface NormalizedBBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface TrackedDetection {
  track_id: string;
  display_index: number;
  category_id: WasteCategoryId;
  raw_label: string;
  detected_item_es: string;
  confidence: number;
  is_low_confidence: boolean;
  bbox: NormalizedBBox;
  stabilization_progress: number;
  stabilization_elapsed_s: number;
  status: DetectionState;
}

export interface FrameTelemetryMessage {
  type: "frame_telemetry";
  timestamp: string;
  camera_id?: string;
  camera_label?: string;
  vision_mode: VisionMode;
  fps: number;
  ai_fps?: number;
  state: DetectionState;
  active_team_code: string;
  scan_mode?: ScanMode;
  roi_box?: RoiBox | null;
  detections: TrackedDetection[];
  multi_object_detected: boolean;
  distinct_categories_count: number;
}

export interface ProcessedChecklistEntry {
  id: string;
  event_id: number;
  track_id: string | null;
  camera_id?: string | null;
  camera_label?: string | null;
  batch_id: string;
  timestamp: string;
  category_id: WasteCategoryId;
  detected_item_es: string;
  confidence: number;
  co2_saved_g: number;
  eco_points_awarded: number;
  bbox: NormalizedBBox | null;
  qr_token: string;
  qr_claim_path: string;
}

export interface ConfirmationFlash {
  id: string;
  title: string;
  points: number;
  categoryId: WasteCategoryId;
  itemsCount: number;
}

export interface ConfirmedBatchItem {
  event_id: number;
  track_id: string | null;
  category_id: WasteCategoryId;
  detected_item_es?: string | null;
  confidence: number;
  co2_saved_g: number;
  eco_points_awarded: number;
  bbox: NormalizedBBox | null;
}

export interface BinAlertSummary {
  category_id: WasteCategoryId;
  fill_percentage: number;
  eta_label: string;
}

export interface BatchConfirmedMessage {
  type: "batch_confirmed";
  timestamp: string;
  session_batch_id: string;
  camera_id?: string | null;
  camera_label?: string | null;
  event_ids: number[];
  items: ConfirmedBatchItem[];
  total_points_awarded: number;
  total_co2_saved_g: number;
  team_code: string;
  team_streak: number;
  qr_token: string;
  qr_claim_path: string;
  bin_alerts: BinAlertSummary[];
}

export interface CamerasUpdatedMessage {
  type: "cameras_updated";
  cameras: CameraSummaryRead[];
  primary_camera_id: string;
  timestamp: string;
}

export interface PongMessage {
  type: "pong";
  timestamp: string;
}

export type KioskWsMessage =
  | FrameTelemetryMessage
  | BatchConfirmedMessage
  | CamerasUpdatedMessage
  | PongMessage;

export type DashboardWsMessage =
  | {
      type: "event_recorded";
      session_batch_id: string;
      categories: WasteCategoryId[];
      is_demo: boolean;
      timestamp: string;
    }
  | {
      type: "bin_alert";
      category_id: WasteCategoryId;
      fill_percentage: number;
      eta_label: string;
    }
  | {
      type: "bin_emptied";
      category_id: WasteCategoryId;
      timestamp: string;
    }
  | {
      type: "active_learning_added";
      item_id: number;
      corrected_category_id: WasteCategoryId;
    }
  | {
      type: "active_learning_updated";
      item_id: number;
      status: ActiveLearningStatus;
      corrected_category_id: WasteCategoryId;
    }
  | {
      type: "demo_state_changed";
      action: "seed" | "reset" | "simulate";
      demo_active: boolean;
    }
  | {
      type: "team_updated";
      team_code: string;
      total_points: number;
    };

export interface WasteEventRead {
  id: number;
  session_batch_id: string;
  track_id: string | null;
  category_id: WasteCategoryId;
  confidence: number;
  detection_source: DetectionSource;
  estimated_weight_g: number;
  estimated_volume_ml: number;
  co2_saved_g: number;
  eco_points_awarded: number;
  team_code: string | null;
  is_recyclable: boolean;
  is_contamination_prevented: boolean;
  contamination_reason: ContaminationReason | null;
  is_corrected: boolean;
  is_demo: boolean;
  created_at: string;
}

export interface CategoryBreakdown {
  category_id: WasteCategoryId;
  count: number;
  percentage: number;
  estimated_weight_g: number;
  co2_saved_g: number;
}

export interface AnalyticsSummary {
  data_scope: DataScope;
  has_demo_data: boolean;
  total_items: number;
  recycled_items: number;
  non_recyclable_items: number;
  recycling_rate_pct: number;
  estimated_weight_kg: number;
  estimated_co2_saved_kg: number;
  contamination_prevented_count: number;
  contamination_prevented_rate_pct: number;
  active_alerts_count: number;
  by_category: CategoryBreakdown[];
  methodology_disclaimer: string;
}

export interface TimeseriesBucket {
  hour_iso: string;
  hour_label: string;
  total: number;
  recyclable: number;
  non_recyclable: number;
  by_category: Record<WasteCategoryId, number>;
}

export interface TimeseriesResponse {
  buckets: TimeseriesBucket[];
  peak_hour: string | null;
  peak_count: number;
}

export interface BinStatusRead {
  category_id: WasteCategoryId;
  current_items_count: number;
  current_weight_g: number;
  current_volume_ml: number;
  max_capacity_items: number;
  max_capacity_volume_ml: number;
  fill_percentage: number;
  alert_active: boolean;
  items_per_hour_rate: number;
  eta_minutes_to_full: number | null;
  eta_label: string;
  status: "normal" | "warning" | "critical";
  last_emptied_at: string;
}

export interface ContaminationMetrics {
  total_prevented: number;
  by_reason: Record<ContaminationReason, number>;
  estimated_protected_batches: number;
  methodology_note: string;
}

export type RecommendationSeverity = "critical" | "opportunity" | "quality";

export interface EnvironmentalEquivalences {
  car_km_avoided: number;
  phone_charges_equivalent: number;
  water_liters_saved: number;
  estimated_circular_value_mxn: number;
  estimated_rounds_saved_per_day: number;
}

export interface DataQualityMetrics {
  avg_confidence_pct: number;
  high_confidence_rate_pct: number;
  manual_correction_rate_pct: number;
  pending_active_learning_count: number;
  verified_active_learning_count: number;
  active_prototypes_count: number;
  empirical_benchmark_precision_pct: number;
}

export interface OperationalRecommendation {
  severity: RecommendationSeverity;
  title: string;
  detail: string;
  metric_highlight: string;
}

export interface AnalyticsInsightsResponse {
  data_scope: DataScope;
  hours: number;
  equivalences: EnvironmentalEquivalences;
  data_quality: DataQualityMetrics;
  recommendations: OperationalRecommendation[];
  methodology_note: string;
}

export interface ActiveLearningItemRead {
  id: number;
  event_id: number | null;
  crop_filename: string;
  original_category_id: WasteCategoryId;
  original_confidence: number;
  corrected_category_id: WasteCategoryId;
  bbox_normalized_json: string;
  frame_resolution: string;
  status: ActiveLearningStatus;
  notes: string | null;
  is_demo: boolean;
  created_at: string;
  reviewed_at: string | null;
}

export interface TeamRead {
  id: number;
  team_code: string;
  name: string;
  department: string;
  total_points: number;
  total_items: number;
  total_co2_saved_g: number;
  current_streak: number;
  best_streak: number;
  is_default: boolean;
}

export interface CategorySummaryCount {
  category_id: WasteCategoryId;
  count: number;
}

export interface QrClaimDetail {
  token: string;
  points: number;
  co2_saved_g: number;
  items_count: number;
  categories_summary: CategorySummaryCount[];
  team_code: string | null;
  claimed: boolean;
  claimed_by_label: string | null;
  claimed_at: string | null;
  expired: boolean;
  teams_available: TeamRead[];
}

export interface QrClaimActionResponse {
  status: string;
  token: string;
  team_code: string;
  points: number;
  co2_saved_g: number;
  claimed_by_label: string | null;
  claimed_at: string;
  team: TeamRead;
}

export interface EventListResponse {
  total: number;
  items: WasteEventRead[];
}

export interface BinListResponse {
  bins: BinStatusRead[];
}

export interface ActiveLearningListResponse {
  total: number;
  items: ActiveLearningItemRead[];
}

export interface ActiveLearningExportResponse {
  export_dir: string;
  exported_count: number;
  class_counts: Record<string, number>;
}

export interface TeamListResponse {
  teams: TeamRead[];
}

export interface DemoStatusResponse {
  demo_active: boolean;
  real_events_count: number;
  demo_events_count: number;
  active_runs: number;
}

export interface DemoSeedResponse {
  status: "ok";
  scenario_name: string;
  events_inserted: number;
  active_learning_seeded: number;
  bins_in_alert: WasteCategoryId[];
}

export interface DemoSimulateResponse {
  status: "ok";
  batch: BatchConfirmedMessage;
}

export interface DemoResetResponse {
  status: "ok";
  scope: "demo_only" | "all";
  events_deleted: number;
  active_learning_deleted: number;
  remaining_real_events: number;
}
