// REBORN — Simulación 3D con Three.js (Banda Transportadora + Escáner Láser + Desviador Motorizado + 4 Carriles + 4 Contenedores Esquema A)

import * as THREE from "https://esm.sh/three@0.170.0";
import { OrbitControls } from "https://esm.sh/three@0.170.0/examples/jsm/controls/OrbitControls.js";
import { BIN_ORDER, NAVAN_BINS } from "../shared/schema.js";

// Geometría principal de la línea de clasificación
const BELT_Y = 1.45;
const BELT_START_X = -5.9;
const SCANNER_X = -3.45;
const PIVOT_X = -0.45;
const PIVOT_Z = 0.0;

const BRIDGE_LEN = 1.5;
const LANE_START_R = 1.56;
const LANE_END_R = 4.12;
const BIN_CENTER_R = 4.68;
const LANE_START_Y = 1.43;
const LANE_END_Y = 1.22;

// Ángulos en abanico para los 4 carriles (Esquema A)
const LANE_ANGLES = {
  organico: -0.72,     // -41.2° (Verde)
  plastico: -0.24,     // -13.7° (Amarillo)
  papel: 0.24,         // +13.7° (Azul)
  vidrio_otros: 0.72,  // +41.2° (Grafito / Blanco)
};

const CAMERA_PRESETS = {
  overview: { pos: new THREE.Vector3(-0.35, 6.2, 9.4), target: new THREE.Vector3(0.35, 0.95, 0.15) },
  diverter: { pos: new THREE.Vector3(-0.9, 3.9, 5.1), target: new THREE.Vector3(0.85, 1.3, 0.0) },
  arm: { pos: new THREE.Vector3(-0.9, 3.9, 5.1), target: new THREE.Vector3(0.85, 1.3, 0.0) }, // alias compatible
  bins: { pos: new THREE.Vector3(4.9, 4.4, 6.6), target: new THREE.Vector3(3.2, 0.9, 0.2) },
};

function easeInOutCubic(t) {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

function createBinLabelTexture(shortName, colorHex, isDarkBin) {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = isDarkBin ? "#1b472b" : "#12311d";
  ctx.fillRect(0, 0, 512, 256);

  ctx.strokeStyle = colorHex;
  ctx.lineWidth = 10;
  ctx.strokeRect(12, 12, 488, 232);

  ctx.fillStyle = colorHex;
  ctx.beginPath();
  ctx.arc(256, 86, 36, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = "#0c2214";
  ctx.font = "bold 40px sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("♻", 256, 88);

  ctx.fillStyle = "#f7f8f3";
  ctx.font = "800 44px 'Bricolage Grotesque', 'Plus Jakarta Sans', sans-serif";
  ctx.fillText(shortName, 256, 178);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createLaneBadgeTexture(laneNumber, shortName, colorHex) {
  const canvas = document.createElement("canvas");
  canvas.width = 384;
  canvas.height = 128;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = "#12311d";
  ctx.fillRect(0, 0, 384, 128);

  ctx.strokeStyle = colorHex;
  ctx.lineWidth = 8;
  ctx.strokeRect(8, 8, 368, 112);

  ctx.fillStyle = colorHex;
  ctx.fillRect(16, 16, 84, 96);

  ctx.fillStyle = "#0c2214";
  ctx.font = "800 50px 'Bricolage Grotesque', 'Plus Jakarta Sans', sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(`C${laneNumber}`, 58, 66);

  ctx.fillStyle = "#eaf4d3";
  ctx.font = "800 32px 'Bricolage Grotesque', 'Plus Jakarta Sans', sans-serif";
  ctx.fillText(shortName, 240, 66);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createWasteMesh(shape3d, colorHex) {
  const group = new THREE.Group();
  const accent = new THREE.Color(colorHex);

  if (shape3d === "bottle" || shape3d === "glass") {
    const isGlass = shape3d === "glass";
    const bodyMat = new THREE.MeshPhysicalMaterial({
      color: isGlass ? 0x6ee7b7 : 0x38bdf8,
      roughness: 0.15,
      metalness: 0.05,
      transmission: 0.55,
      transparent: true,
      opacity: 0.88,
    });
    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.16, 0.42, 18), bodyMat);
    body.position.y = 0.21;
    const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.13, 0.13, 16), bodyMat);
    neck.position.y = 0.48;
    const cap = new THREE.Mesh(
      new THREE.CylinderGeometry(0.065, 0.065, 0.07, 14),
      new THREE.MeshStandardMaterial({ color: accent, roughness: 0.35 })
    );
    cap.position.y = 0.57;
    const label = new THREE.Mesh(
      new THREE.CylinderGeometry(0.156, 0.156, 0.15, 18),
      new THREE.MeshStandardMaterial({ color: accent, emissive: accent, emissiveIntensity: 0.25 })
    );
    label.position.y = 0.23;
    group.add(body, neck, cap, label);
  } else if (shape3d === "can") {
    const canMat = new THREE.MeshStandardMaterial({
      color: 0xe2e8f0,
      metalness: 0.85,
      roughness: 0.22,
    });
    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.36, 20), canMat);
    body.position.y = 0.18;
    const stripe = new THREE.Mesh(
      new THREE.CylinderGeometry(0.144, 0.144, 0.17, 20),
      new THREE.MeshStandardMaterial({ color: accent, metalness: 0.45, roughness: 0.3 })
    );
    stripe.position.y = 0.18;
    group.add(body, stripe);
  } else if (shape3d === "box") {
    const box = new THREE.Mesh(
      new THREE.BoxGeometry(0.38, 0.3, 0.34),
      new THREE.MeshStandardMaterial({ color: 0xc89b6c, roughness: 0.85 })
    );
    box.position.y = 0.15;
    const tape = new THREE.Mesh(
      new THREE.BoxGeometry(0.39, 0.045, 0.08),
      new THREE.MeshStandardMaterial({ color: accent, roughness: 0.4 })
    );
    tape.position.y = 0.295;
    group.add(box, tape);
  } else if (shape3d === "paper") {
    const paper = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.2, 1),
      new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.9, flatShading: true })
    );
    paper.position.y = 0.2;
    paper.scale.set(1.15, 0.88, 1.0);
    group.add(paper);
  } else if (shape3d === "fruit") {
    const body = new THREE.Mesh(
      new THREE.SphereGeometry(0.2, 18, 16),
      new THREE.MeshStandardMaterial({ color: 0x4ade80, roughness: 0.55 })
    );
    body.position.y = 0.2;
    body.scale.set(1.05, 0.92, 1.05);
    const stem = new THREE.Mesh(
      new THREE.CylinderGeometry(0.02, 0.024, 0.11, 8),
      new THREE.MeshStandardMaterial({ color: 0x713f12, roughness: 0.9 })
    );
    stem.position.set(0, 0.4, 0);
    stem.rotation.z = 0.25;
    const leaf = new THREE.Mesh(
      new THREE.SphereGeometry(0.075, 10, 8),
      new THREE.MeshStandardMaterial({ color: 0x16a34a, roughness: 0.5 })
    );
    leaf.scale.set(1.4, 0.35, 0.8);
    leaf.position.set(0.085, 0.41, 0);
    group.add(body, stem, leaf);
  } else if (shape3d === "cup") {
    const cup = new THREE.Mesh(
      new THREE.CylinderGeometry(0.17, 0.11, 0.34, 18),
      new THREE.MeshStandardMaterial({ color: accent, roughness: 0.42 })
    );
    cup.position.y = 0.17;
    const rim = new THREE.Mesh(
      new THREE.TorusGeometry(0.17, 0.018, 10, 20),
      new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.3 })
    );
    rim.rotation.x = Math.PI / 2;
    rim.position.y = 0.34;
    group.add(cup, rim);
  } else if (shape3d === "bag") {
    const bag = new THREE.Mesh(
      new THREE.DodecahedronGeometry(0.2, 0),
      new THREE.MeshStandardMaterial({ color: accent, roughness: 0.55, metalness: 0.1 })
    );
    bag.scale.set(1.2, 0.72, 1.0);
    bag.position.y = 0.16;
    group.add(bag);
  } else {
    const cube = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.2, 0),
      new THREE.MeshStandardMaterial({ color: accent, roughness: 0.45, metalness: 0.3 })
    );
    cube.position.y = 0.2;
    group.add(cube);
  }

  // Halo luminoso debajo del residuo mientras viaja en la banda
  const halo = new THREE.Mesh(
    new THREE.RingGeometry(0.22, 0.28, 28),
    new THREE.MeshBasicMaterial({
      color: accent,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.85,
    })
  );
  halo.rotation.x = -Math.PI / 2;
  halo.position.y = 0.02;
  halo.name = "halo";
  group.add(halo);

  group.traverse((obj) => {
    if (obj.isMesh && obj.name !== "halo") {
      obj.castShadow = true;
      obj.receiveShadow = true;
    }
  });

  return group;
}

export class NavanRobot3D {
  constructor(container, callbacks = {}) {
    this.container = container;
    this.callbacks = callbacks;

    this.queue = [];
    this.activeJob = null;
    this.bins = {};
    this.lanes = {};
    this.beltSlats = [];
    this.bridgeSlats = [];
    this.mainRollers = [];

    this.diverterAngle = 0;
    this.targetDiverterAngle = 0;
    this.activeLaneId = null;

    this.camLerp = null;
    this.clock = new THREE.Clock();
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this.pickables = [];
    this._pointerDownPos = null;

    this._initScene();
    this._buildEnvironment();
    this._buildMainConveyor();
    this._buildDiverterHub();
    this._buildSortingLanesAndBins();
    this._bindPointerPick();

    this._onResize = this._handleResize.bind(this);
    window.addEventListener("resize", this._onResize);
    this._animate();
  }

  _initScene() {
    this.scene = new THREE.Scene();
    this.scene.fog = new THREE.FogExp2(0x112e1b, 0.025);

    const w = this.container.clientWidth || 900;
    const h = this.container.clientHeight || 600;

    this.camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 90);
    this.camera.position.copy(CAMERA_PRESETS.overview.pos);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setSize(w, h);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.15;
    this.container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.06;
    this.controls.target.copy(CAMERA_PRESETS.overview.target);
    this.controls.minDistance = 4.2;
    this.controls.maxDistance = 17.5;
    this.controls.maxPolarAngle = Math.PI / 2.08;
  }

  _buildEnvironment() {
    const hemi = new THREE.HemisphereLight(0xeaf4d3, 0x0c2214, 1.05);
    this.scene.add(hemi);

    const key = new THREE.DirectionalLight(0xf7f8f3, 1.55);
    key.position.set(5.5, 10.5, 7.5);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    key.shadow.camera.near = 1;
    key.shadow.camera.far = 30;
    key.shadow.camera.left = -9.5;
    key.shadow.camera.right = 9.5;
    key.shadow.camera.top = 9.5;
    key.shadow.camera.bottom = -9.5;
    this.scene.add(key);

    const rim = new THREE.DirectionalLight(0xa9f32b, 0.65);
    rim.position.set(-7, 5.5, -5.5);
    this.scene.add(rim);

    // Luz focal dinámica sobre el carril y contenedor activo
    this.spotAccent = new THREE.PointLight(0xa9f32b, 0, 9.5, 1.5);
    this.spotAccent.position.set(2.2, 3.4, 0);
    this.scene.add(this.spotAccent);

    // Piso industrial Bosque Profundo
    const floor = new THREE.Mesh(
      new THREE.CircleGeometry(20, 56),
      new THREE.MeshStandardMaterial({
        color: 0x102b1a,
        roughness: 0.76,
        metalness: 0.2,
      })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    this.scene.add(floor);

    const grid = new THREE.GridHelper(26, 36, 0x3b7a4f, 0x183d25);
    grid.position.y = 0.005;
    this.scene.add(grid);
  }

  _buildMainConveyor() {
    const conveyor = new THREE.Group();
    const beltLen = PIVOT_X - BELT_START_X; // 5.45
    const beltCenterX = (BELT_START_X + PIVOT_X) / 2;

    const frameMat = new THREE.MeshStandardMaterial({ color: 0x1b472b, metalness: 0.58, roughness: 0.36 });
    const railMat = new THREE.MeshStandardMaterial({ color: 0x2a5f3c, metalness: 0.65, roughness: 0.3 });
    const beltMat = new THREE.MeshStandardMaterial({ color: 0x0d2115, roughness: 0.86 });
    const rollerMat = new THREE.MeshStandardMaterial({ color: 0xeaf4d3, metalness: 0.72, roughness: 0.26 });

    // Bastidor principal de la banda
    const frame = new THREE.Mesh(new THREE.BoxGeometry(beltLen + 0.2, 0.22, 1.18), frameMat);
    frame.position.set(beltCenterX, BELT_Y - 0.11, PIVOT_Z);
    frame.castShadow = true;
    frame.receiveShadow = true;
    conveyor.add(frame);

    // Barandas laterales guía
    const railGeo = new THREE.BoxGeometry(beltLen + 0.1, 0.16, 0.07);
    [-0.55, 0.55].forEach((rz) => {
      const rail = new THREE.Mesh(railGeo, railMat);
      rail.position.set(beltCenterX, BELT_Y + 0.07, rz);
      rail.castShadow = true;
      conveyor.add(rail);
    });

    // Tiras LED laterales en la banda principal (Lima Renacer)
    this.mainLedMat = new THREE.MeshStandardMaterial({
      color: 0xa9f32b,
      emissive: 0xa9f32b,
      emissiveIntensity: 0.9,
    });
    const ledStripGeo = new THREE.BoxGeometry(beltLen - 0.2, 0.035, 0.025);
    [-0.6, 0.6].forEach((rz) => {
      const strip = new THREE.Mesh(ledStripGeo, this.mainLedMat);
      strip.position.set(beltCenterX, BELT_Y - 0.09, rz);
      conveyor.add(strip);
    });

    // Patas de soporte con travesaño
    const legGeo = new THREE.BoxGeometry(0.15, BELT_Y - 0.18, 0.15);
    const braceGeo = new THREE.BoxGeometry(0.1, 0.1, 1.0);
    [-5.65, -3.45, -1.25].forEach((lx) => {
      [-0.48, 0.48].forEach((lz) => {
        const leg = new THREE.Mesh(legGeo, frameMat);
        leg.position.set(lx, (BELT_Y - 0.18) / 2, lz);
        leg.castShadow = true;
        conveyor.add(leg);
      });
      const brace = new THREE.Mesh(braceGeo, railMat);
      brace.position.set(lx, 0.42, 0);
      conveyor.add(brace);
    });

    // Superficie superior de la banda
    const beltSurface = new THREE.Mesh(new THREE.BoxGeometry(beltLen, 0.04, 0.96), beltMat);
    beltSurface.position.set(beltCenterX, BELT_Y, PIVOT_Z);
    beltSurface.receiveShadow = true;
    conveyor.add(beltSurface);

    // Rodillos motorizados en entrada y salida
    const rollerGeo = new THREE.CylinderGeometry(0.11, 0.11, 1.04, 20);
    [BELT_START_X, PIVOT_X].forEach((rx) => {
      const roller = new THREE.Mesh(rollerGeo, rollerMat);
      roller.rotation.x = Math.PI / 2;
      roller.position.set(rx, BELT_Y - 0.08, PIVOT_Z);
      conveyor.add(roller);
      this.mainRollers.push(roller);
    });

    // Listones móviles animados sobre la banda
    const slatMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.6 });
    const slatCount = 15;
    const spacing = beltLen / slatCount;
    for (let i = 0; i < slatCount; i++) {
      const slat = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.02, 0.9), slatMat);
      slat.position.set(BELT_START_X + 0.1 + i * spacing, BELT_Y + 0.025, PIVOT_Z);
      conveyor.add(slat);
      this.beltSlats.push(slat);
    }

    // Tolva discreta de entrada
    const entryLip = new THREE.Mesh(new THREE.BoxGeometry(0.45, 0.05, 1.1), railMat);
    entryLip.position.set(BELT_START_X - 0.2, BELT_Y + 0.12, 0);
    entryLip.rotation.z = -0.35;
    conveyor.add(entryLip);

    // Arco escáner de Visión Artificial (cámara superior + cortina láser)
    const archMat = new THREE.MeshStandardMaterial({ color: 0x1b472b, metalness: 0.65, roughness: 0.28 });
    const postGeo = new THREE.BoxGeometry(0.18, 1.4, 0.18);
    [-0.64, 0.64].forEach((pz) => {
      const post = new THREE.Mesh(postGeo, archMat);
      post.position.set(SCANNER_X, BELT_Y + 0.68, pz);
      post.castShadow = true;
      conveyor.add(post);
    });
    const topBar = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.2, 1.48), archMat);
    topBar.position.set(SCANNER_X, BELT_Y + 1.38, 0);
    topBar.castShadow = true;
    conveyor.add(topBar);

    // Módulo óptico / cámara apuntando hacia abajo sobre la banda
    const camHousing = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.16, 0.22, 18), railMat);
    camHousing.position.set(SCANNER_X, BELT_Y + 1.22, 0);
    const camLens = new THREE.Mesh(
      new THREE.CylinderGeometry(0.07, 0.07, 0.04, 16),
      new THREE.MeshStandardMaterial({ color: 0xa9f32b, emissive: 0xa9f32b, emissiveIntensity: 1.4 })
    );
    camLens.position.set(SCANNER_X, BELT_Y + 1.1, 0);
    conveyor.add(camHousing, camLens);

    // Cortina láser translúcida (Lima Renacer por defecto)
    this.laserMat = new THREE.MeshBasicMaterial({
      color: 0xa9f32b,
      transparent: true,
      opacity: 0.22,
      side: THREE.DoubleSide,
    });
    this.laserPlane = new THREE.Mesh(new THREE.PlaneGeometry(1.08, 1.26), this.laserMat);
    this.laserPlane.rotation.y = Math.PI / 2;
    this.laserPlane.position.set(SCANNER_X, BELT_Y + 0.66, 0);
    conveyor.add(this.laserPlane);

    this.scene.add(conveyor);
  }

  _buildDiverterHub() {
    // Pedestal giratorio económico de 1 solo motor (Bosque Profundo + Crema Brote + Lima Renacer)
    const darkMetal = new THREE.MeshStandardMaterial({ color: 0x1b472b, metalness: 0.62, roughness: 0.32 });
    const lightMetal = new THREE.MeshStandardMaterial({ color: 0xeaf4d3, metalness: 0.45, roughness: 0.3 });
    const beltMat = new THREE.MeshStandardMaterial({ color: 0x0d2115, roughness: 0.85 });

    this.diverterLedMat = new THREE.MeshStandardMaterial({
      color: 0xa9f32b,
      emissive: 0xa9f32b,
      emissiveIntensity: 1.2,
    });

    const baseGroup = new THREE.Group();
    baseGroup.position.set(PIVOT_X, 0, PIVOT_Z);

    const plinth = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.68, 0.24, 28), darkMetal);
    plinth.position.y = 0.12;
    plinth.castShadow = true;
    plinth.receiveShadow = true;

    const column = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.36, BELT_Y - 0.32, 24), darkMetal);
    column.position.y = 0.24 + (BELT_Y - 0.32) / 2;
    column.castShadow = true;

    const rotaryRing = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.03, 12, 36), this.diverterLedMat);
    rotaryRing.rotation.x = Math.PI / 2;
    rotaryRing.position.y = BELT_Y - 0.16;

    // Riel curvo de apoyo bajo el extremo del puente desviador
    const supportArc = new THREE.Mesh(
      new THREE.TorusGeometry(BRIDGE_LEN * 0.82, 0.055, 12, 32, 1.7),
      darkMetal
    );
    supportArc.rotation.x = Math.PI / 2;
    supportArc.rotation.z = -0.85;
    supportArc.position.y = BELT_Y - 0.24;

    // Patas del riel curvo
    [-0.78, 0, 0.78].forEach((ang) => {
      const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.065, BELT_Y - 0.24, 12), darkMetal);
      leg.position.set(
        Math.cos(ang) * BRIDGE_LEN * 0.82,
        (BELT_Y - 0.24) / 2,
        Math.sin(ang) * BRIDGE_LEN * 0.82
      );
      leg.castShadow = true;
      baseGroup.add(leg);
    });

    baseGroup.add(plinth, column, rotaryRing, supportArc);
    this.scene.add(baseGroup);

    // Puente desviador giratorio con minibanda integrada (se alinea al carril destino)
    this.diverterBridge = new THREE.Group();
    this.diverterBridge.position.set(PIVOT_X, BELT_Y, PIVOT_Z);

    const bridgeFrame = new THREE.Mesh(new THREE.BoxGeometry(BRIDGE_LEN, 0.16, 0.86), darkMetal);
    bridgeFrame.position.set(BRIDGE_LEN / 2, -0.09, 0);
    bridgeFrame.castShadow = true;
    bridgeFrame.receiveShadow = true;

    const bridgeBelt = new THREE.Mesh(new THREE.BoxGeometry(BRIDGE_LEN - 0.04, 0.035, 0.68), beltMat);
    bridgeBelt.position.set(BRIDGE_LEN / 2, 0.0, 0);
    bridgeBelt.receiveShadow = true;

    // Barandas guía del puente desviador con LED indicador
    const guideGeo = new THREE.BoxGeometry(BRIDGE_LEN, 0.18, 0.06);
    const guideLedGeo = new THREE.BoxGeometry(BRIDGE_LEN - 0.1, 0.04, 0.025);
    [-0.4, 0.4].forEach((gz) => {
      const guide = new THREE.Mesh(guideGeo, lightMetal);
      guide.position.set(BRIDGE_LEN / 2, 0.08, gz);
      guide.castShadow = true;
      this.diverterBridge.add(guide);

      const led = new THREE.Mesh(guideLedGeo, this.diverterLedMat);
      led.position.set(BRIDGE_LEN / 2, 0.12, gz + (gz > 0 ? 0.035 : -0.035));
      this.diverterBridge.add(led);
    });

    // Listones móviles del puente desviador
    const slatMat = new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.55 });
    for (let i = 0; i < 6; i++) {
      const slat = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.02, 0.62), slatMat);
      slat.position.set(0.12 + i * (BRIDGE_LEN / 6), 0.022, 0);
      this.diverterBridge.add(slat);
      this.bridgeSlats.push(slat);
    }

    this.diverterBridge.add(bridgeFrame, bridgeBelt);
    this.scene.add(this.diverterBridge);
  }

  _buildSortingLanesAndBins() {
    const laneLen = LANE_END_R - LANE_START_R; // 2.56
    const dy = LANE_START_Y - LANE_END_Y;      // 0.21
    const slopeAngle = Math.atan2(dy, laneLen);
    const slopeLen = Math.hypot(laneLen, dy);

    const frameMat = new THREE.MeshStandardMaterial({ color: 0x1b472b, metalness: 0.58, roughness: 0.36 });
    const surfaceMat = new THREE.MeshStandardMaterial({ color: 0x0d2115, roughness: 0.8, metalness: 0.2 });
    const rollerMat = new THREE.MeshStandardMaterial({ color: 0xeaf4d3, metalness: 0.7, roughness: 0.26 });

    BIN_ORDER.forEach((binId, idx) => {
      const spec = NAVAN_BINS[binId];
      const theta = LANE_ANGLES[binId];
      const isDarkBin = binId === "vidrio_otros";
      const binColor = new THREE.Color(spec.color);

      // --- CARRIL INCLINADO DE CLASIFICACIÓN ---
      const lanePivot = new THREE.Group();
      lanePivot.position.set(PIVOT_X, 0, PIVOT_Z);
      lanePivot.rotation.y = -theta; // +X local apunta hacia (cos(theta), 0, sin(theta))

      const midR = (LANE_START_R + LANE_END_R) / 2;
      const midY = (LANE_START_Y + LANE_END_Y) / 2;

      const chuteGroup = new THREE.Group();
      chuteGroup.position.set(midR, midY, 0);
      chuteGroup.rotation.z = -slopeAngle;

      const basePlate = new THREE.Mesh(new THREE.BoxGeometry(slopeLen, 0.12, 0.72), frameMat);
      basePlate.position.y = -0.07;
      basePlate.castShadow = true;
      basePlate.receiveShadow = true;

      const track = new THREE.Mesh(new THREE.BoxGeometry(slopeLen, 0.03, 0.58), surfaceMat);
      track.position.y = 0.0;
      track.receiveShadow = true;

      // Barandas laterales y rieles LED del carril
      const railLedMat = new THREE.MeshStandardMaterial({
        color: binColor,
        emissive: binColor,
        emissiveIntensity: 0.28,
        roughness: 0.3,
      });

      const sideWallGeo = new THREE.BoxGeometry(slopeLen, 0.16, 0.055);
      const sideLedGeo = new THREE.BoxGeometry(slopeLen - 0.1, 0.04, 0.025);
      [-0.33, 0.33].forEach((sz) => {
        const wall = new THREE.Mesh(sideWallGeo, frameMat);
        wall.position.set(0, 0.07, sz);
        wall.castShadow = true;
        chuteGroup.add(wall);

        const led = new THREE.Mesh(sideLedGeo, railLedMat);
        led.position.set(0, 0.12, sz + (sz > 0 ? 0.03 : -0.03));
        chuteGroup.add(led);
      });

      // Rodillos de deslizamiento a lo largo del carril
      const rollers = [];
      const rollerGeo = new THREE.CylinderGeometry(0.032, 0.032, 0.56, 12);
      const rollerCount = 9;
      for (let r = 0; r < rollerCount; r++) {
        const rx = -slopeLen / 2 + 0.18 + r * ((slopeLen - 0.36) / (rollerCount - 1));
        const roller = new THREE.Mesh(rollerGeo, rollerMat);
        roller.rotation.x = Math.PI / 2;
        roller.position.set(rx, 0.015, 0);
        chuteGroup.add(roller);
        rollers.push(roller);
      }

      chuteGroup.add(basePlate, track);
      lanePivot.add(chuteGroup);

      // Patas de soporte del carril
      [LANE_START_R + 0.35, LANE_END_R - 0.35].forEach((rx) => {
        const frac = (rx - LANE_START_R) / laneLen;
        const h = THREE.MathUtils.lerp(LANE_START_Y, LANE_END_Y, frac) - 0.12;
        [-0.28, 0.28].forEach((rz) => {
          const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.048, h, 10), frameMat);
          leg.position.set(rx, h / 2, rz);
          leg.castShadow = true;
          lanePivot.add(leg);
        });
      });

      // Pórtico identificador elevado de carril (C1..C4)
      [-0.34, 0.34].forEach((pz) => {
        const signPost = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.024, 0.48, 8), frameMat);
        signPost.position.set(LANE_START_R + 0.35, LANE_START_Y + 0.24, pz);
        lanePivot.add(signPost);
      });
      const badgeTex = createLaneBadgeTexture(idx + 1, spec.shortName, spec.color);
      const badgeBoard = new THREE.Mesh(
        new THREE.BoxGeometry(0.04, 0.24, 0.72),
        [
          new THREE.MeshBasicMaterial({ map: badgeTex }),
          new THREE.MeshBasicMaterial({ map: badgeTex }),
          frameMat,
          frameMat,
          frameMat,
          frameMat,
        ]
      );
      badgeBoard.position.set(LANE_START_R + 0.35, LANE_START_Y + 0.48, 0);
      badgeBoard.userData.binId = binId;
      this.pickables.push(badgeBoard);
      lanePivot.add(badgeBoard);

      this.scene.add(lanePivot);
      this.lanes[binId] = {
        theta,
        railLedMat,
        rollers,
        activeGlow: 0,
      };

      // --- CONTENEDOR ESQUEMA A AL FINAL DEL CARRIL ---
      const bx = PIVOT_X + Math.cos(theta) * BIN_CENTER_R;
      const bz = PIVOT_Z + Math.sin(theta) * BIN_CENTER_R;

      const binGroup = new THREE.Group();
      binGroup.position.set(bx, 0, bz);
      binGroup.rotation.y = -theta;

      const bodyMat = new THREE.MeshStandardMaterial({
        color: isDarkBin ? 0x1f4f31 : 0x153922,
        roughness: 0.45,
        metalness: 0.3,
      });

      const body = new THREE.Mesh(new THREE.BoxGeometry(1.06, 1.12, 1.02), bodyMat);
      body.position.y = 0.56;
      body.castShadow = true;
      body.receiveShadow = true;
      binGroup.add(body);

      const rimMat = new THREE.MeshStandardMaterial({
        color: binColor,
        emissive: binColor,
        emissiveIntensity: 0.35,
        roughness: 0.3,
      });
      const rim = new THREE.Mesh(new THREE.BoxGeometry(1.12, 0.1, 1.08), rimMat);
      rim.position.y = 1.12;
      binGroup.add(rim);

      // Etiqueta frontal visible hacia la cámara (+Z local y +X exterior para legibilidad desde cualquier ángulo)
      const labelTex = createBinLabelTexture(spec.shortName, spec.color, isDarkBin);
      const labelMat = new THREE.MeshBasicMaterial({ map: labelTex });

      const sidePlate = new THREE.Mesh(new THREE.PlaneGeometry(0.92, 0.48), labelMat);
      sidePlate.position.set(0, 0.62, 0.515);
      binGroup.add(sidePlate);

      const outerPlate = new THREE.Mesh(new THREE.PlaneGeometry(0.92, 0.48), labelMat);
      outerPlate.rotation.y = Math.PI / 2;
      outerPlate.position.set(0.535, 0.62, 0);
      binGroup.add(outerPlate);

      // Barra 3D luminosa de nivel de llenado (en cara +Z y cara exterior +X)
      const fillBarMat = new THREE.MeshStandardMaterial({
        color: binColor,
        emissive: binColor,
        emissiveIntensity: 0.9,
      });

      const barBgZ = new THREE.Mesh(
        new THREE.BoxGeometry(0.84, 0.08, 0.02),
        new THREE.MeshBasicMaterial({ color: 0x0f172a })
      );
      barBgZ.position.set(0, 0.22, 0.515);
      const fillBarZ = new THREE.Mesh(new THREE.BoxGeometry(0.8, 0.06, 0.03), fillBarMat);
      fillBarZ.position.set(0, 0.22, 0.52);
      fillBarZ.scale.x = 0.001;
      binGroup.add(barBgZ, fillBarZ);

      const barBgX = new THREE.Mesh(
        new THREE.BoxGeometry(0.02, 0.08, 0.84),
        new THREE.MeshBasicMaterial({ color: 0x0f172a })
      );
      barBgX.position.set(0.535, 0.22, 0);
      const fillBarX = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.06, 0.8), fillBarMat);
      fillBarX.position.set(0.54, 0.22, 0);
      fillBarX.scale.z = 0.001;
      binGroup.add(barBgX, fillBarX);

      // Tapa motorizada articulada en el borde exterior (+X) para abrir hacia atrás sin estorbar el carril
      const lidPivot = new THREE.Group();
      lidPivot.position.set(0.52, 1.18, 0);
      const lid = new THREE.Mesh(
        new THREE.BoxGeometry(1.06, 0.07, 1.04),
        new THREE.MeshStandardMaterial({
          color: isDarkBin ? 0x334155 : binColor,
          roughness: 0.38,
          metalness: 0.25,
        })
      );
      lid.position.set(-0.52, 0.035, 0);
      lid.castShadow = true;
      lidPivot.add(lid);
      binGroup.add(lidPivot);

      binGroup.traverse((obj) => {
        if (obj.isMesh) {
          obj.userData.binId = binId;
          this.pickables.push(obj);
        }
      });

      this.scene.add(binGroup);
      this.bins[binId] = {
        group: binGroup,
        lidPivot,
        rimMat,
        fillBarZ,
        fillBarX,
        color: binColor,
        theta,
        worldCenter: new THREE.Vector3(bx, 1.15, bz),
        targetLidAngle: 0,
        currentLidAngle: 0,
        pulse: 0,
      };
    });
  }

  _pickBinAt(clientX, clientY) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    this.pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
    this.pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const hits = this.raycaster.intersectObjects(this.pickables, false);
    if (hits.length > 0 && hits[0].object?.userData?.binId) {
      return hits[0].object.userData.binId;
    }
    return null;
  }

  _bindPointerPick() {
    const dom = this.renderer.domElement;
    dom.addEventListener("pointerdown", (ev) => {
      this._pointerDownPos = { x: ev.clientX, y: ev.clientY };
    });
    dom.addEventListener("pointermove", (ev) => {
      const hovered = this._pickBinAt(ev.clientX, ev.clientY);
      dom.style.cursor = hovered ? "pointer" : "grab";
    });
    dom.addEventListener("pointerup", (ev) => {
      if (!this._pointerDownPos) return;
      const dist = Math.hypot(ev.clientX - this._pointerDownPos.x, ev.clientY - this._pointerDownPos.y);
      this._pointerDownPos = null;
      if (dist > 6) return; // Fue arrastre de cámara OrbitControls
      const binId = this._pickBinAt(ev.clientX, ev.clientY);
      if (binId) {
        const bin = this.bins[binId];
        if (bin) bin.pulse = 1.0;
        if (this.callbacks.onBinSelect) {
          this.callbacks.onBinSelect(binId);
        }
      }
    });
  }

  setCameraPreset(presetName) {
    const preset = CAMERA_PRESETS[presetName];
    if (!preset) return;
    this.camLerp = {
      startPos: this.camera.position.clone(),
      startTarget: this.controls.target.clone(),
      endPos: preset.pos.clone(),
      endTarget: preset.target.clone(),
      t: 0,
    };
  }

  updateBinLevels(binsMetrics) {
    if (!binsMetrics) return;
    BIN_ORDER.forEach((binId) => {
      const bin = this.bins[binId];
      const info = binsMetrics[binId];
      if (!bin || !info) return;
      const pct = Math.max(0.01, Math.min(1, info.fill_pct / 100));
      bin.fillBarZ.scale.x = pct;
      bin.fillBarZ.position.x = -0.4 * (1 - pct);
      bin.fillBarX.scale.z = pct;
      bin.fillBarX.position.z = 0.4 * (1 - pct);
    });
  }

  enqueueClassification(event) {
    // Evita backlog infinito si 6 dispositivos envían ráfagas simultáneas
    if (this.queue.length >= 12) {
      this.queue.shift();
    }
    this.queue.push(event);
    this._emitQueue();
    if (!this.activeJob) {
      this._startNextJob();
    }
  }

  _emitQueue() {
    if (this.callbacks.onQueueChange) {
      this.callbacks.onQueueChange(this.queue.length + (this.activeJob ? 1 : 0));
    }
  }

  _emitState(label, category = null) {
    if (this.callbacks.onStateChange) {
      this.callbacks.onStateChange(label, category);
    }
  }

  _startNextJob() {
    if (this.queue.length === 0) {
      this.activeJob = null;
      this.activeLaneId = null;
      this.targetDiverterAngle = 0;
      this._emitState("BANDA EN ESPERA", null);
      this._emitQueue();
      return;
    }

    const event = this.queue.shift();
    const binId = this.bins[event.category] ? event.category : "plastico";
    const bin = this.bins[binId];
    const lane = this.lanes[binId];
    const mesh = createWasteMesh(event.shape_3d || "misc", event.color || "#06b6d4");
    mesh.position.set(BELT_START_X + 0.15, BELT_Y + 0.03, PIVOT_Z);
    this.scene.add(mesh);

    this.activeJob = {
      event,
      binId,
      bin,
      lane,
      mesh,
      phase: "conveying",
      t: 0,
      scanned: false,
    };

    this._emitState(`EN BANDA: ${event.label.toUpperCase()}`, event.category);
    this._emitQueue();
  }

  _animateBelts(dt, speedMult = 1.0) {
    const beltLen = PIVOT_X - BELT_START_X;
    this.beltSlats.forEach((s) => {
      s.position.x += dt * 1.95 * speedMult;
      if (s.position.x > PIVOT_X - 0.05) {
        s.position.x -= beltLen;
      }
    });

    this.mainRollers.forEach((r) => {
      r.rotation.y -= dt * 4.5 * speedMult;
    });

    this.bridgeSlats.forEach((s) => {
      s.position.x += dt * 1.95 * speedMult;
      if (s.position.x > BRIDGE_LEN - 0.06) {
        s.position.x -= BRIDGE_LEN - 0.12;
      }
    });
  }

  _updateJob(dt) {
    const job = this.activeJob;

    // Banda siempre en marcha suave (en espera gira lento; con residuo acelera)
    const beltSpeed = job ? (job.phase === "conveying" || job.phase === "diverting" ? 1.45 : 0.7) : 0.35;
    this._animateBelts(dt, beltSpeed);

    // Giro suave del puente desviador motorizado hacia el carril destino
    this.diverterAngle = THREE.MathUtils.lerp(this.diverterAngle, this.targetDiverterAngle, Math.min(1, dt * 8.5));
    this.diverterBridge.rotation.y = -this.diverterAngle;

    if (!job) {
      this.spotAccent.intensity = THREE.MathUtils.lerp(this.spotAccent.intensity, 0, Math.min(1, dt * 4));
      this.laserMat.opacity = THREE.MathUtils.lerp(this.laserMat.opacity, 0.18, Math.min(1, dt * 4));
      this.laserMat.color.lerp(new THREE.Color(0xa9f32b), Math.min(1, dt * 4));
      this.diverterLedMat.color.lerp(new THREE.Color(0xa9f32b), Math.min(1, dt * 4));
      this.diverterLedMat.emissive.lerp(new THREE.Color(0xa9f32b), Math.min(1, dt * 4));
      this.mainLedMat.color.lerp(new THREE.Color(0xa9f32b), Math.min(1, dt * 4));
      this.mainLedMat.emissive.lerp(new THREE.Color(0xa9f32b), Math.min(1, dt * 4));
      return;
    }

    // Acelera suavemente el flujo si hay varios residuos en cola (hasta 6 teléfonos simultáneos)
    const queueBoost = this.queue.length >= 4 ? 1.85 : this.queue.length >= 2 ? 1.45 : 1.0;
    job.t += dt * queueBoost;
    const theta = job.lane.theta;
    const cosT = Math.cos(theta);
    const sinT = Math.sin(theta);

    if (job.phase === "conveying") {
      const dur = 0.92;
      const p = Math.min(1, job.t / dur);
      const x = THREE.MathUtils.lerp(BELT_START_X + 0.15, PIVOT_X, p);
      job.mesh.position.set(x, BELT_Y + 0.03, PIVOT_Z);

      // Al pasar por el escáner láser, activa el desviador y el carril destino
      if (!job.scanned && x >= SCANNER_X - 0.1) {
        job.scanned = true;
        this.activeLaneId = job.binId;
        this.targetDiverterAngle = theta;
        this.laserMat.color.set(job.event.color);
        this.laserMat.opacity = 0.82;
        this.diverterLedMat.color.set(job.event.color);
        this.diverterLedMat.emissive.set(job.event.color);
        this.mainLedMat.color.set(job.event.color);
        this.mainLedMat.emissive.set(job.event.color);

        job.bin.targetLidAngle = -1.28; // Abre tapa del contenedor destino
        this.spotAccent.color.copy(job.bin.color);
        this.spotAccent.position.set(job.bin.worldCenter.x - cosT * 0.8, 3.3, job.bin.worldCenter.z - sinT * 0.8);

        const laneNum = BIN_ORDER.indexOf(job.binId) + 1;
        this._emitState(`CARRIL ${laneNum} → ${job.event.bin_short}`, job.event.category);
        if (this.callbacks.onScan) this.callbacks.onScan(job.event);
        if (this.callbacks.onBinHighlight) this.callbacks.onBinHighlight(job.event.category);
      }

      if (job.scanned) {
        this.spotAccent.intensity = THREE.MathUtils.lerp(this.spotAccent.intensity, 3.6, Math.min(1, dt * 5));
      }

      if (p >= 1) {
        job.phase = "diverting";
        job.t = 0;
      }
    } else if (job.phase === "diverting") {
      // Desliza a lo largo del puente desviador ya alineado al carril
      const dur = 0.42;
      const p = Math.min(1, job.t / dur);
      const r = THREE.MathUtils.lerp(0, LANE_START_R, p);
      const y = THREE.MathUtils.lerp(BELT_Y + 0.03, LANE_START_Y + 0.04, p);
      job.mesh.position.set(PIVOT_X + cosT * r, y, PIVOT_Z + sinT * r);
      job.mesh.rotation.y = -theta * p;
      this.laserMat.opacity = THREE.MathUtils.lerp(this.laserMat.opacity, 0.2, Math.min(1, dt * 6));

      if (p >= 1) {
        job.phase = "lane_travel";
        job.t = 0;
        this._emitState(`DESVIANDO → ${job.event.bin_short}`, job.event.category);
      }
    } else if (job.phase === "lane_travel") {
      // Avanza por el carril inclinado de rodillos hasta la boca del contenedor
      const dur = 0.68;
      const p = Math.min(1, job.t / dur);
      const r = THREE.MathUtils.lerp(LANE_START_R, LANE_END_R, easeInOutCubic(p));
      const y = THREE.MathUtils.lerp(LANE_START_Y + 0.04, LANE_END_Y + 0.04, easeInOutCubic(p));
      job.mesh.position.set(PIVOT_X + cosT * r, y, PIVOT_Z + sinT * r);
      this.spotAccent.intensity = THREE.MathUtils.lerp(this.spotAccent.intensity, 4.4, Math.min(1, dt * 6));

      // Gira los rodillos del carril activo
      job.lane.rollers.forEach((roller) => {
        roller.rotation.y -= dt * 10.0;
      });

      if (p >= 1) {
        const halo = job.mesh.getObjectByName("halo");
        if (halo) halo.visible = false;
        job.phase = "dropping";
        job.t = 0;
      }
    } else if (job.phase === "dropping") {
      // Cae suavemente desde el borde del carril al interior del contenedor
      const dur = 0.34;
      const p = Math.min(1, job.t / dur);
      const r = THREE.MathUtils.lerp(LANE_END_R, BIN_CENTER_R, p);
      const y = THREE.MathUtils.lerp(LANE_END_Y + 0.04, 0.58, p * p);
      job.mesh.position.set(PIVOT_X + cosT * r, y, PIVOT_Z + sinT * r);
      job.mesh.rotation.z -= dt * 4.2;

      if (p >= 1) {
        this.scene.remove(job.mesh);
        job.bin.pulse = 1.0;
        job.bin.targetLidAngle = 0;
        if (this.callbacks.onDeposit) this.callbacks.onDeposit(job.event);
        if (this.callbacks.onBinHighlight) this.callbacks.onBinHighlight(null);
        this._startNextJob();
      }
    }
  }

  _updateLanesAndBins(dt) {
    BIN_ORDER.forEach((binId) => {
      const bin = this.bins[binId];
      const lane = this.lanes[binId];

      bin.currentLidAngle = THREE.MathUtils.lerp(bin.currentLidAngle, bin.targetLidAngle, Math.min(1, dt * 9));
      bin.lidPivot.rotation.z = bin.currentLidAngle;

      if (bin.pulse > 0) {
        bin.pulse = Math.max(0, bin.pulse - dt * 2.2);
      }
      bin.rimMat.emissiveIntensity = 0.35 + bin.pulse * 1.9;

      const isActive = this.activeLaneId === binId;
      lane.activeGlow = THREE.MathUtils.lerp(lane.activeGlow, isActive ? 1.0 : 0.0, Math.min(1, dt * 7));
      lane.railLedMat.emissiveIntensity = 0.25 + lane.activeGlow * 1.55;
    });
  }

  _handleResize() {
    const w = this.container.clientWidth;
    const h = this.container.clientHeight;
    if (!w || !h) return;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
  }

  _animate() {
    requestAnimationFrame(() => this._animate());
    const dt = Math.min(this.clock.getDelta(), 0.05);

    if (this.camLerp) {
      this.camLerp.t = Math.min(1, this.camLerp.t + dt * 2.2);
      const e = easeInOutCubic(this.camLerp.t);
      this.camera.position.lerpVectors(this.camLerp.startPos, this.camLerp.endPos, e);
      this.controls.target.lerpVectors(this.camLerp.startTarget, this.camLerp.endTarget, e);
      if (this.camLerp.t >= 1) this.camLerp = null;
    }

    this._updateJob(dt);
    this._updateLanesAndBins(dt);
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }
}
