"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

import {
  BIN_DROP_Z,
  WASTE_CATEGORY_IDS,
  blenderToThreePos,
  type BinTargetMap,
  type RobotFrameState,
} from "@/lib/robotKinematics";
import type { WasteCategoryId } from "@/types/ecovision";

export type CameraPresetId =
  | "isometric"
  | "front"
  | "arm_detail"
  | "gantry"
  | "bins";

interface CameraPresetSpec {
  position: [number, number, number];
  target: [number, number, number];
}

const CAMERA_PRESETS: Record<CameraPresetId, CameraPresetSpec> = {
  isometric: {
    position: [2.55, 2.25, 3.05],
    target: [0.05, 0.80, 0.05],
  },
  front: {
    position: [0.10, 1.50, 3.65],
    target: [0.10, 0.80, 0.08],
  },
  arm_detail: {
    position: [1.35, 1.75, 1.85],
    target: [0.05, 1.05, -0.05],
  },
  gantry: {
    position: [-1.45, 1.70, 1.65],
    target: [-0.68, 1.15, 0.0],
  },
  bins: {
    position: [0.20, 1.18, 2.25],
    target: [0.20, 0.48, 0.54],
  },
};

const MODEL_URL = "/models/ecovision_sorting_machine.glb";
const TARGET_WEBGL_FPS = 30;
// Slight tolerance prevents 60 Hz vsync jitter from aliasing down to 20 FPS
const MIN_FRAME_MS = 1000 / TARGET_WEBGL_FPS - 1.5;

interface RigHandles {
  j1?: THREE.Object3D;
  j2?: THREE.Object3D;
  j3?: THREE.Object3D;
  j4?: THREE.Object3D;
  j5?: THREE.Object3D;
  j6?: THREE.Object3D;
  fingerL?: THREE.Object3D;
  fingerR?: THREE.Object3D;
  conveyorBelt?: THREE.Object3D;
  gantryLed?: THREE.Mesh;
  roiGlow?: THREE.Object3D;
  beaconGreen?: THREE.Mesh;
  beaconAmber?: THREE.Mesh;
  beaconRed?: THREE.Mesh;
  lids: Partial<Record<WasteCategoryId, THREE.Object3D>>;
  fillBars: Partial<Record<WasteCategoryId, THREE.Object3D>>;
  wastes: Partial<Record<WasteCategoryId, THREE.Object3D>>;
}

interface RoboticSimulationCanvasProps {
  frameStateRef: React.RefObject<RobotFrameState>;
  binFillPct: Partial<Record<WasteCategoryId, number>>;
  cameraPreset: CameraPresetId;
  cameraPresetNonce: number;
  onBinTargetsResolved?: (targets: Partial<BinTargetMap>) => void;
}

function setEmissiveIntensity(obj: THREE.Object3D | undefined, intensity: number) {
  if (!obj) return;
  obj.traverse((child) => {
    if (child instanceof THREE.Mesh) {
      const mat = child.material;
      if (mat instanceof THREE.MeshStandardMaterial) {
        mat.emissiveIntensity = intensity;
      }
    }
  });
}

function disposeSceneResources(root: THREE.Object3D) {
  root.traverse((obj) => {
    if (obj instanceof THREE.Mesh || obj instanceof THREE.Line) {
      obj.geometry?.dispose();
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      for (const m of mats) {
        if (!m) continue;
        for (const value of Object.values(m)) {
          if (value instanceof THREE.Texture) {
            value.dispose();
          }
        }
        if (typeof m.dispose === "function") {
          m.dispose();
        }
      }
    }
  });
}

export function RoboticSimulationCanvas({
  frameStateRef,
  binFillPct,
  cameraPreset,
  cameraPresetNonce,
  onBinTargetsResolved,
}: RoboticSimulationCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const binFillRef = useRef(binFillPct);
  const presetGoalRef = useRef<CameraPresetSpec | null>(null);
  const onBinTargetsResolvedRef = useRef(onBinTargetsResolved);

  const [loading, setLoading] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    binFillRef.current = binFillPct;
  }, [binFillPct]);

  useEffect(() => {
    onBinTargetsResolvedRef.current = onBinTargetsResolved;
  }, [onBinTargetsResolved]);

  useEffect(() => {
    presetGoalRef.current = CAMERA_PRESETS[cameraPreset];
  }, [cameraPreset, cameraPresetNonce]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let disposed = false;
    let renderer: THREE.WebGLRenderer | null = null;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        powerPreference: "default",
      });
    } catch {
      queueMicrotask(() => {
        if (!disposed) {
          setLoadError(
            "WebGL no está disponible en este navegador. Puedes inspeccionar el modelo en Blender 5.2 o revisar los renders PNG en blender/renders/."
          );
          setLoading(false);
        }
      });
      return () => {
        disposed = true;
      };
    }

    const activeRenderer = renderer;
    activeRenderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    activeRenderer.setSize(
      Math.max(1, container.clientWidth),
      Math.max(1, container.clientHeight)
    );
    activeRenderer.toneMapping = THREE.ACESFilmicToneMapping;
    activeRenderer.toneMappingExposure = 1.15;
    activeRenderer.outputColorSpace = THREE.SRGBColorSpace;
    container.innerHTML = "";
    container.appendChild(activeRenderer.domElement);

    const handleContextLost = (event: Event) => {
      event.preventDefault();
      if (!disposed) {
        setLoadError(
          "El contexto WebGL se pausó por ahorro de memoria/GPU. Recarga la vista para reanudar el Gemelo 3D."
        );
      }
    };
    activeRenderer.domElement.addEventListener(
      "webglcontextlost",
      handleContextLost,
      false
    );

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#071210");
    scene.fog = new THREE.Fog("#071210", 6.5, 16.0);

    const camera = new THREE.PerspectiveCamera(
      40,
      Math.max(1, container.clientWidth) / Math.max(1, container.clientHeight),
      0.05,
      40
    );
    const initPreset = CAMERA_PRESETS.isometric;
    camera.position.set(...initPreset.position);

    const controls = new OrbitControls(camera, activeRenderer.domElement);
    controls.target.set(...initPreset.target);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.minDistance = 1.1;
    controls.maxDistance = 8.5;
    controls.maxPolarAngle = Math.PI * 0.49;
    controls.update();

    const cancelPresetTransition = () => {
      presetGoalRef.current = null;
    };
    controls.addEventListener("start", cancelPresetTransition);

    // Executive industrial studio lighting (zero shadow-map overhead for CPU/iGPU — Rule 10)
    const hemi = new THREE.HemisphereLight("#d1fae5", "#0f172a", 0.95);
    scene.add(hemi);

    const keyLight = new THREE.DirectionalLight("#fffbeb", 1.85);
    keyLight.position.set(3.2, 4.5, 3.6);
    scene.add(keyLight);

    const fillLight = new THREE.DirectionalLight("#bae6fd", 0.85);
    fillLight.position.set(-3.4, 2.8, 2.4);
    scene.add(fillLight);

    const rimLight = new THREE.DirectionalLight("#34d399", 1.05);
    rimLight.position.set(0.2, 3.2, -3.5);
    scene.add(rimLight);

    // Industrial studio floor + subtle coordinate grid
    const floorGeo = new THREE.PlaneGeometry(18, 18);
    const floorMat = new THREE.MeshStandardMaterial({
      color: "#0b1715",
      roughness: 0.78,
      metalness: 0.12,
    });
    const floor = new THREE.Mesh(floorGeo, floorMat);
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -0.002;
    scene.add(floor);

    const grid = new THREE.GridHelper(10, 25, "#10b981", "#16352d");
    grid.position.y = 0.001;
    scene.add(grid);

    const rig: RigHandles = { lids: {}, fillBars: {}, wastes: {} };
    let loadedRoot: THREE.Group | null = null;

    const loader = new GLTFLoader();
    loader.load(
      MODEL_URL,
      (gltf) => {
        if (disposed) {
          disposeSceneResources(gltf.scene);
          return;
        }
        loadedRoot = gltf.scene;
        scene.add(loadedRoot);

        rig.j1 = loadedRoot.getObjectByName("J1_Base_Yaw") ?? undefined;
        rig.j2 = loadedRoot.getObjectByName("J2_Shoulder_Pitch") ?? undefined;
        rig.j3 = loadedRoot.getObjectByName("J3_Elbow_Pitch") ?? undefined;
        rig.j4 = loadedRoot.getObjectByName("J4_Forearm_Roll") ?? undefined;
        rig.j5 = loadedRoot.getObjectByName("J5_Wrist_Pitch") ?? undefined;
        rig.j6 = loadedRoot.getObjectByName("J6_Wrist_Roll") ?? undefined;
        rig.fingerL = loadedRoot.getObjectByName("Gripper_Finger_Left") ?? undefined;
        rig.fingerR = loadedRoot.getObjectByName("Gripper_Finger_Right") ?? undefined;
        rig.conveyorBelt = loadedRoot.getObjectByName("Conveyor_Belt") ?? undefined;
        rig.roiGlow = loadedRoot.getObjectByName("ROI_Frame_Glow") ?? undefined;

        const gantryNode = loadedRoot.getObjectByName("Gantry_Scan_LED");
        if (gantryNode instanceof THREE.Mesh) rig.gantryLed = gantryNode;
        const bG = loadedRoot.getObjectByName("Beacon_Green");
        if (bG instanceof THREE.Mesh) rig.beaconGreen = bG;
        const bA = loadedRoot.getObjectByName("Beacon_Amber");
        if (bA instanceof THREE.Mesh) rig.beaconAmber = bA;
        const bR = loadedRoot.getObjectByName("Beacon_Red");
        if (bR instanceof THREE.Mesh) rig.beaconRed = bR;

        const resolvedTargets: Partial<BinTargetMap> = {};
        const binWorld = new THREE.Vector3();
        loadedRoot.updateMatrixWorld(true);
        for (const cat of WASTE_CATEGORY_IDS) {
          const binObj = loadedRoot.getObjectByName(`Bin_${cat}`);
          if (binObj) {
            binObj.getWorldPosition(binWorld);
            // Inverse of Three.js Y-up (x, z, -y) back to Blender Z-up (x, -z_three, dropZ)
            resolvedTargets[cat] = [binWorld.x, -binWorld.z, BIN_DROP_Z];
          }
          rig.lids[cat] = loadedRoot.getObjectByName(`Lid_${cat}`) ?? undefined;
          rig.fillBars[cat] =
            loadedRoot.getObjectByName(`FillBar_${cat}`) ?? undefined;
          const wasteObj =
            loadedRoot.getObjectByName(`Waste_${cat}`) ?? undefined;
          if (wasteObj) {
            wasteObj.visible = false;
            rig.wastes[cat] = wasteObj;
          }
        }
        onBinTargetsResolvedRef.current?.(resolvedTargets);
        setLoading(false);
      },
      undefined,
      () => {
        if (disposed) return;
        setLoadError(
          "No se pudo cargar /models/ecovision_sorting_machine.glb. Ejecuta scripts/blender/build_robot.ps1."
        );
        setLoading(false);
      }
    );

    const resizeObserver = new ResizeObserver(() => {
      if (disposed) return;
      const w = Math.max(1, container.clientWidth);
      const h = Math.max(1, container.clientHeight);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      activeRenderer.setSize(w, h);
    });
    resizeObserver.observe(container);

    let rafId = 0;
    let lastRenderAt = 0;
    let beltPhase = 0;
    const tmpPos = new THREE.Vector3();
    const tmpTarget = new THREE.Vector3();

    const animate = (nowMs: number) => {
      rafId = requestAnimationFrame(animate);
      // Hardware protection: pause WebGL while tab is hidden and cap at 30 FPS (Rule 10)
      if (document.hidden || nowMs - lastRenderAt < MIN_FRAME_MS) {
        return;
      }
      const dt = Math.min(0.1, (nowMs - (lastRenderAt || nowMs)) / 1000);
      lastRenderAt = nowMs;

      // Smooth camera preset transitions
      const goal = presetGoalRef.current;
      if (goal) {
        tmpPos.set(...goal.position);
        tmpTarget.set(...goal.target);
        camera.position.lerp(tmpPos, 0.10);
        controls.target.lerp(tmpTarget, 0.10);
        if (
          camera.position.distanceTo(tmpPos) < 0.02 &&
          controls.target.distanceTo(tmpTarget) < 0.02
        ) {
          presetGoalRef.current = null;
        }
      }
      controls.update();

      const state = frameStateRef.current;
      if (loadedRoot && state) {
        if (rig.j1) rig.j1.rotation.y = state.angles.j1Yaw;
        if (rig.j2) rig.j2.rotation.x = state.angles.j2Shoulder;
        if (rig.j3) rig.j3.rotation.x = state.angles.j3Elbow;
        if (rig.j4) rig.j4.rotation.y = state.angles.j4Roll;
        if (rig.j5) rig.j5.rotation.x = state.angles.j5Wrist;
        if (rig.j6) rig.j6.rotation.y = state.angles.j6Roll;

        const fingerOffset = 0.044 + 0.030 * state.gripperOpen;
        if (rig.fingerL) rig.fingerL.position.x = -fingerOffset;
        if (rig.fingerR) rig.fingerR.position.x = fingerOffset;

        // Subtle belt motion cue on cleats while conveying
        if (rig.conveyorBelt) {
          if (state.conveyorRunning) {
            beltPhase = (beltPhase + dt * 0.55) % 0.12;
          }
          rig.conveyorBelt.position.x = -0.08 + (state.conveyorRunning ? (beltPhase - 0.06) * 0.18 : 0);
        }

        // Scan LED & ROI pulse
        const scanPulse = state.scanActive
          ? 2.4 + Math.sin(nowMs * 0.015) * 1.1
          : 0.7;
        setEmissiveIntensity(rig.gantryLed, scanPulse);
        setEmissiveIntensity(rig.roiGlow, state.scanActive ? 2.6 : 0.85);

        // 3-tier industrial stack light beacon
        setEmissiveIntensity(
          rig.beaconGreen,
          state.beaconMode === "idle" ? 2.2 : 0.45
        );
        setEmissiveIntensity(
          rig.beaconAmber,
          state.beaconMode === "working"
            ? 2.2 + Math.sin(nowMs * 0.01) * 0.8
            : 0.25
        );
        setEmissiveIntensity(
          rig.beaconRed,
          state.beaconMode === "alert"
            ? 2.6 + Math.sin(nowMs * 0.014) * 1.0
            : 0.2
        );

        // Smart bin motorized lids, live LED fill bars, and active waste item
        const fills = binFillRef.current;
        for (const cat of WASTE_CATEGORY_IDS) {
          const lid = rig.lids[cat];
          if (lid) {
            lid.rotation.x =
              -state.lidOpenByCategory[cat] * ((82 * Math.PI) / 180);
          }
          const bar = rig.fillBars[cat];
          if (bar) {
            const pct = fills[cat] ?? 0;
            bar.scale.y = Math.max(0.06, Math.min(1.0, pct / 100));
          }
          const waste = rig.wastes[cat];
          if (waste) {
            const isThisActive =
              state.activeCategory === cat && state.wastePosBlender !== null;
            waste.visible = isThisActive;
            if (isThisActive && state.wastePosBlender) {
              const [tx, ty, tz] = blenderToThreePos(...state.wastePosBlender);
              waste.position.set(tx, ty, tz);
            }
          }
        }
      }

      activeRenderer.render(scene, camera);
    };

    rafId = requestAnimationFrame(animate);

    return () => {
      disposed = true;
      cancelAnimationFrame(rafId);
      resizeObserver.disconnect();
      activeRenderer.domElement.removeEventListener(
        "webglcontextlost",
        handleContextLost,
        false
      );
      controls.removeEventListener("start", cancelPresetTransition);
      controls.dispose();
      disposeSceneResources(scene);
      activeRenderer.dispose();
      activeRenderer.forceContextLoss();
      if (activeRenderer.domElement.parentNode === container) {
        container.removeChild(activeRenderer.domElement);
      }
    };
  }, [frameStateRef]);

  return (
    <div className="relative h-[460px] w-full overflow-hidden rounded-3xl border border-emerald-400/25 bg-[#071210] shadow-2xl shadow-black/60 sm:h-[540px] lg:h-[600px]">
      <div ref={containerRef} className="h-full w-full" />

      {loading && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-slate-950/80 backdrop-blur-xs">
          <Loader2 className="h-8 w-8 animate-spin text-emerald-400" />
          <p className="text-sm font-bold text-slate-100">
            Cargando Gemelo Robótico 3D (Blender 5.2 GLB local)...
          </p>
        </div>
      )}

      {loadError && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-slate-950/90 p-6 text-center">
          <AlertTriangle className="h-10 w-10 text-amber-400" />
          <p className="max-w-md text-sm font-bold text-amber-100">
            {loadError}
          </p>
        </div>
      )}

      <div className="pointer-events-none absolute bottom-3 left-3 rounded-xl border border-white/15 bg-slate-950/75 px-3 py-1.5 text-[11px] font-semibold text-slate-300 backdrop-blur-xs">
        Arrastra para orbitar · Rueda para zoom · 100% WebGL local (30 FPS cap)
      </div>
    </div>
  );
}
