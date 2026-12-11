/**
 * Exact 6-DOF analytical kinematics & state machine synchronized 1:1 with
 * blender/builders/{chassis_and_conveyor,robot_arm,smart_bins_and_waste}.py
 * (ADR-012 — Zero external runtime dependencies, 100% offline).
 */

import type { WasteCategoryId } from "@/types/ecovision";

// Blender Z-up dimensional constants (meters)
export const ROBOT_BASE_X = 0.20;
export const ROBOT_BASE_Y = 0.44;
export const ROBOT_BASE_Z = 0.785;
export const J2_HEIGHT_OFFSET = 0.235;
export const LINK_L1 = 0.76;
export const LINK_L2 = 0.70;
export const LINK_L3 = 0.22;

export const CONVEYOR_TOP_Z = 0.86;
export const CONVEYOR_X_START = -1.16;
export const SCAN_ZONE_X = -0.68;
export const PICK_ZONE_X = 0.20;
export const WASTE_BELT_Z = CONVEYOR_TOP_Z + 0.055;

export const BIN_ROW_Y = -0.54;
export const BIN_DROP_Z = 0.84;

export const WASTE_CATEGORY_IDS: readonly WasteCategoryId[] = [
  "plastic_pet",
  "metal_cans",
  "paper_cardboard",
  "organic",
  "non_recyclable",
];

export type BinTargetMap = Record<
  WasteCategoryId,
  readonly [number, number, number]
>;

export const BIN_TARGET_POSITIONS: BinTargetMap = {
  plastic_pet: [-0.52, BIN_ROW_Y, BIN_DROP_Z],
  metal_cans: [-0.16, BIN_ROW_Y, BIN_DROP_Z],
  paper_cardboard: [0.20, BIN_ROW_Y, BIN_DROP_Z],
  organic: [0.56, BIN_ROW_Y, BIN_DROP_Z],
  non_recyclable: [0.92, BIN_ROW_Y, BIN_DROP_Z],
};

export interface ArmAngles {
  j1Yaw: number;
  j2Shoulder: number;
  j3Elbow: number;
  j4Roll: number;
  j5Wrist: number;
  j6Roll: number;
}

export type RobotCyclePhase =
  | "idle"
  | "conveying"
  | "scanning"
  | "picking"
  | "moving_to_bin"
  | "dropping"
  | "returning";

export interface RobotFrameState {
  phase: RobotCyclePhase;
  phaseLabelEs: string;
  activeCategory: WasteCategoryId | null;
  angles: ArmAngles;
  gripperOpen: number; // 0 = closed, 1 = open
  lidOpenByCategory: Record<WasteCategoryId, number>; // 0..1
  wastePosBlender: [number, number, number] | null;
  conveyorRunning: boolean;
  scanActive: boolean;
  beaconMode: "idle" | "working" | "alert";
  cycleProgress: number; // 0..1
}

export const CYCLE_DURATION_S = 5.4;

export function smoothstep(t: number): number {
  const c = Math.max(0, Math.min(1, t));
  return c * c * (3 - 2 * c);
}

export function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

export function lerpAngles(a: ArmAngles, b: ArmAngles, t: number): ArmAngles {
  const s = smoothstep(t);
  return {
    j1Yaw: lerp(a.j1Yaw, b.j1Yaw, s),
    j2Shoulder: lerp(a.j2Shoulder, b.j2Shoulder, s),
    j3Elbow: lerp(a.j3Elbow, b.j3Elbow, s),
    j4Roll: lerp(a.j4Roll, b.j4Roll, s),
    j5Wrist: lerp(a.j5Wrist, b.j5Wrist, s),
    j6Roll: lerp(a.j6Roll, b.j6Roll, s),
  };
}

/**
 * Exact 2-link analytical IK keeping end-effector pointing straight down (-Z in Blender).
 */
export function solveArmIk(
  targetX: number,
  targetY: number,
  targetZ: number
): ArmAngles {
  const dx = targetX - ROBOT_BASE_X;
  const dy = ROBOT_BASE_Y - targetY;
  const j1Yaw = Math.atan2(dx, Math.max(1e-4, dy));

  let r = Math.hypot(dx, dy);
  const wristZ = targetZ + LINK_L3;
  let dz = wristZ - (ROBOT_BASE_Z + J2_HEIGHT_OFFSET);

  let d = Math.hypot(r, dz);
  const maxReach = LINK_L1 + LINK_L2 - 0.015;
  const minReach = Math.abs(LINK_L1 - LINK_L2) + 0.05;
  if (d > maxReach) {
    const scale = maxReach / d;
    r *= scale;
    dz *= scale;
    d = maxReach;
  } else if (d < minReach) {
    if (d > 1e-6) {
      const scale = minReach / d;
      r *= scale;
      dz *= scale;
    } else {
      r = minReach;
      dz = 0;
    }
    d = minReach;
  }

  const cosElbowRaw =
    (d * d - LINK_L1 * LINK_L1 - LINK_L2 * LINK_L2) / (2 * LINK_L1 * LINK_L2);
  const cosElbow = Math.max(-1, Math.min(1, cosElbowRaw));
  const j3Elbow = Math.acos(cosElbow);

  const alpha = Math.atan2(r, dz);
  const beta = Math.atan2(
    LINK_L2 * Math.sin(j3Elbow),
    LINK_L1 + LINK_L2 * Math.cos(j3Elbow)
  );
  const j2Shoulder = alpha - beta;
  const j5Wrist = Math.PI - j2Shoulder - j3Elbow;

  return {
    j1Yaw,
    j2Shoulder,
    j3Elbow,
    j4Roll: 0,
    j5Wrist,
    j6Roll: 0,
  };
}

/**
 * Exact analytical Forward Kinematics for the gripper TCP in Blender Z-up coordinates.
 * Guarantees zero drift between the jaws and any held waste item along joint-space arcs.
 */
export function computeTcpPositionBlender(
  angles: ArmAngles
): [number, number, number] {
  const { j1Yaw, j2Shoulder, j3Elbow, j5Wrist } = angles;
  const pitch2 = j2Shoulder;
  const pitch3 = j2Shoulder + j3Elbow;
  const pitch5 = pitch3 + j5Wrist;
  const r =
    LINK_L1 * Math.sin(pitch2) +
    LINK_L2 * Math.sin(pitch3) +
    LINK_L3 * Math.sin(pitch5);
  const z =
    ROBOT_BASE_Z +
    J2_HEIGHT_OFFSET +
    LINK_L1 * Math.cos(pitch2) +
    LINK_L2 * Math.cos(pitch3) +
    LINK_L3 * Math.cos(pitch5);
  const x = ROBOT_BASE_X + r * Math.sin(j1Yaw);
  const y = ROBOT_BASE_Y - r * Math.cos(j1Yaw);
  return [x, y, z];
}

/** Convert Blender Z-up coordinates (x, y, z) to Three.js Y-up (x, z, -y). */
export function blenderToThreePos(
  bx: number,
  by: number,
  bz: number
): [number, number, number] {
  return [bx, bz, -by];
}

const HOME_POSE = solveArmIk(PICK_ZONE_X, 0.08, 1.24);
const PRE_PICK_POSE = solveArmIk(PICK_ZONE_X, 0.0, 1.12);
const PICK_POSE = solveArmIk(PICK_ZONE_X, 0.0, WASTE_BELT_Z);

function emptyLids(): Record<WasteCategoryId, number> {
  return {
    plastic_pet: 0,
    metal_cans: 0,
    paper_cardboard: 0,
    organic: 0,
    non_recyclable: 0,
  };
}

export function computeIdleRobotState(hasAlert = false): RobotFrameState {
  return {
    phase: "idle",
    phaseLabelEs: "En espera de detección",
    activeCategory: null,
    angles: HOME_POSE,
    gripperOpen: 1,
    lidOpenByCategory: emptyLids(),
    wastePosBlender: null,
    conveyorRunning: false,
    scanActive: false,
    beaconMode: hasAlert ? "alert" : "idle",
    cycleProgress: 0,
  };
}

/**
 * Evaluate full sorting cycle state at normalized progress p in [0, 1]
 * for a given SSOT waste category.
 */
export function evaluateSortingCycle(
  category: WasteCategoryId,
  progress: number,
  hasAlert = false,
  binTargets: Partial<BinTargetMap> = BIN_TARGET_POSITIONS
): RobotFrameState {
  const p = Math.max(0, Math.min(1, progress));
  const [bx, by, bz] = binTargets[category] ?? BIN_TARGET_POSITIONS[category];
  const binHover = solveArmIk(bx, by, bz + 0.22);
  const binDrop = solveArmIk(bx, by, bz + 0.04);
  const lids = emptyLids();
  const entryX = CONVEYOR_X_START + 0.14;

  // 0.00 -> 0.20: Conveyor brings item to Vision Gantry (Scan Zone)
  if (p < 0.20) {
    const t = smoothstep(p / 0.20);
    return {
      phase: "conveying",
      phaseLabelEs: "Transportando en banda hacia arco de visión",
      activeCategory: category,
      angles: lerpAngles(HOME_POSE, PRE_PICK_POSE, t * 0.4),
      gripperOpen: 1,
      lidOpenByCategory: lids,
      wastePosBlender: [lerp(entryX, SCAN_ZONE_X, t), 0, WASTE_BELT_Z],
      conveyorRunning: true,
      scanActive: p > 0.14,
      beaconMode: hasAlert ? "alert" : "working",
      cycleProgress: p,
    };
  }

  // 0.20 -> 0.34: Vision Gantry scans item + item advances to Pick Zone
  if (p < 0.34) {
    const t = (p - 0.20) / 0.14;
    const moveT = t < 0.45 ? 0 : smoothstep((t - 0.45) / 0.55);
    return {
      phase: "scanning",
      phaseLabelEs: "Escaneo Edge AI multi-cámara en Zona ROI",
      activeCategory: category,
      angles: lerpAngles(HOME_POSE, PRE_PICK_POSE, 0.4 + 0.6 * moveT),
      gripperOpen: 1,
      lidOpenByCategory: lids,
      wastePosBlender: [lerp(SCAN_ZONE_X, PICK_ZONE_X, moveT), 0, WASTE_BELT_Z],
      conveyorRunning: t >= 0.45,
      scanActive: t < 0.65,
      beaconMode: hasAlert ? "alert" : "working",
      cycleProgress: p,
    };
  }

  // 0.34 -> 0.52: Arm descends, closes pneumatic gripper, lifts off belt
  if (p < 0.52) {
    const t = (p - 0.34) / 0.18;
    if (t < 0.38) {
      const k = t / 0.38;
      return {
        phase: "picking",
        phaseLabelEs: "Descendiendo efector final al punto de agarre",
        activeCategory: category,
        angles: lerpAngles(PRE_PICK_POSE, PICK_POSE, k),
        gripperOpen: 1,
        lidOpenByCategory: lids,
        wastePosBlender: [PICK_ZONE_X, 0, WASTE_BELT_Z],
        conveyorRunning: false,
        scanActive: false,
        beaconMode: hasAlert ? "alert" : "working",
        cycleProgress: p,
      };
    }
    if (t < 0.62) {
      const k = smoothstep((t - 0.38) / 0.24);
      return {
        phase: "picking",
        phaseLabelEs: "Sujetando residuo con pinza neumática",
        activeCategory: category,
        angles: PICK_POSE,
        gripperOpen: lerp(1, 0.14, k),
        lidOpenByCategory: lids,
        wastePosBlender: [PICK_ZONE_X, 0, WASTE_BELT_Z],
        conveyorRunning: false,
        scanActive: false,
        beaconMode: hasAlert ? "alert" : "working",
        cycleProgress: p,
      };
    }
    const k = (t - 0.62) / 0.38;
    const liftAngles = lerpAngles(PICK_POSE, PRE_PICK_POSE, k);
    return {
      phase: "picking",
      phaseLabelEs: "Elevando residuo desde banda",
      activeCategory: category,
      angles: liftAngles,
      gripperOpen: 0.14,
      lidOpenByCategory: lids,
      wastePosBlender: computeTcpPositionBlender(liftAngles),
      conveyorRunning: false,
      scanActive: false,
      beaconMode: hasAlert ? "alert" : "working",
      cycleProgress: p,
    };
  }

  // 0.52 -> 0.74: Arm swings smoothly above target SSOT bin & opens motorized lid
  if (p < 0.74) {
    const t = (p - 0.52) / 0.22;
    const swingAngles = lerpAngles(PRE_PICK_POSE, binHover, t);
    lids[category] = smoothstep(Math.max(0, (t - 0.25) / 0.65));
    return {
      phase: "moving_to_bin",
      phaseLabelEs: "Posicionando brazo 6-DOF sobre contenedor destino",
      activeCategory: category,
      angles: swingAngles,
      gripperOpen: 0.14,
      lidOpenByCategory: lids,
      wastePosBlender: computeTcpPositionBlender(swingAngles),
      conveyorRunning: false,
      scanActive: false,
      beaconMode: hasAlert ? "alert" : "working",
      cycleProgress: p,
    };
  }

  // 0.74 -> 0.88: Lower into bin throat, release gripper, waste falls cleanly into bin
  if (p < 0.88) {
    const t = (p - 0.74) / 0.14;
    lids[category] = 1;
    if (t < 0.45) {
      const k = t / 0.45;
      const dropAngles = lerpAngles(binHover, binDrop, k);
      return {
        phase: "dropping",
        phaseLabelEs: "Depositando residuo en contenedor",
        activeCategory: category,
        angles: dropAngles,
        gripperOpen: 0.14,
        lidOpenByCategory: lids,
        wastePosBlender: computeTcpPositionBlender(dropAngles),
        conveyorRunning: false,
        scanActive: false,
        beaconMode: hasAlert ? "alert" : "working",
        cycleProgress: p,
      };
    }
    const k = (t - 0.45) / 0.55;
    const ks = smoothstep(k);
    return {
      phase: "dropping",
      phaseLabelEs: "Liberando pinza y verificando depósito",
      activeCategory: category,
      angles: lerpAngles(binDrop, binHover, k),
      gripperOpen: lerp(0.14, 1, Math.min(1, k * 2.2)),
      lidOpenByCategory: lids,
      wastePosBlender: [bx, by, lerp(bz + 0.04, 0.34, ks)],
      conveyorRunning: false,
      scanActive: false,
      beaconMode: hasAlert ? "alert" : "working",
      cycleProgress: p,
    };
  }

  // 0.88 -> 1.00: Close lid and return smoothly to home pose
  const t = (p - 0.88) / 0.12;
  lids[category] = 1 - smoothstep(Math.min(1, t * 1.4));
  return {
    phase: "returning",
    phaseLabelEs: "Cerrando compuerta y regresando a posición inicial",
    activeCategory: category,
    angles: lerpAngles(binHover, HOME_POSE, t),
    gripperOpen: 1,
    lidOpenByCategory: lids,
    wastePosBlender: null,
    conveyorRunning: false,
    scanActive: false,
    beaconMode: hasAlert ? "alert" : "idle",
    cycleProgress: p,
  };
}
