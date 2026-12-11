import assert from "node:assert/strict";
import test from "node:test";

import {
  BIN_TARGET_POSITIONS,
  PICK_ZONE_X,
  WASTE_BELT_Z,
  WASTE_CATEGORY_IDS,
  blenderToThreePos,
  computeIdleRobotState,
  computeTcpPositionBlender,
  evaluateSortingCycle,
  solveArmIk,
} from "./robotKinematics.ts";

test("solveArmIk and computeTcpPositionBlender achieve sub-millimeter round-trip across pick zone and all 5 SSOT bins", () => {
  const targets = [
    [PICK_ZONE_X, 0.0, WASTE_BELT_Z],
    ...WASTE_CATEGORY_IDS.map((cat) => BIN_TARGET_POSITIONS[cat]),
  ];

  for (const [tx, ty, tz] of targets) {
    const angles = solveArmIk(tx, ty, tz);
    const [fx, fy, fz] = computeTcpPositionBlender(angles);
    const dist = Math.hypot(tx - fx, ty - fy, tz - fz);
    assert.ok(
      dist < 1e-6,
      `Expected < 1um IK/FK round-trip error for [${tx}, ${ty}, ${tz}], got ${dist}`
    );
    assert.ok(
      Math.abs(angles.j2Shoulder + angles.j3Elbow + angles.j5Wrist - Math.PI) <
        1e-9,
      "End-effector must remain strictly vertical (-Z)"
    );
  }
});

test("solveArmIk safely clamps extreme out-of-reach and singularity-close targets without NaN", () => {
  const extremes = [
    [5.0, -5.0, 3.0],
    [0.2, 0.44, 1.02],
    [-3.0, 0.0, -2.0],
  ];
  for (const [tx, ty, tz] of extremes) {
    const angles = solveArmIk(tx, ty, tz);
    for (const val of Object.values(angles)) {
      assert.ok(
        Number.isFinite(val),
        `Non-finite joint angle for [${tx}, ${ty}, ${tz}]`
      );
    }
  }
});

test("evaluateSortingCycle executes smooth continuous phases without vertical handoff snaps", () => {
  for (const cat of WASTE_CATEGORY_IDS) {
    const beforeLift = evaluateSortingCycle(cat, 0.44);
    const afterLift = evaluateSortingCycle(cat, 0.452);
    assert.ok(beforeLift.wastePosBlender && afterLift.wastePosBlender);
    const pickHandoffJump = Math.hypot(
      beforeLift.wastePosBlender[0] - afterLift.wastePosBlender[0],
      beforeLift.wastePosBlender[1] - afterLift.wastePosBlender[1],
      beforeLift.wastePosBlender[2] - afterLift.wastePosBlender[2]
    );
    assert.ok(
      pickHandoffJump < 0.005,
      `Unexpected pick handoff jump (${pickHandoffJump.toFixed(4)}m) for ${cat}`
    );

    const midSwing = evaluateSortingCycle(cat, 0.63);
    assert.equal(midSwing.phase, "moving_to_bin");
    assert.ok(midSwing.lidOpenByCategory[cat] > 0.2);

    const beforeRelease = evaluateSortingCycle(cat, 0.802);
    const afterRelease = evaluateSortingCycle(cat, 0.804);
    assert.ok(beforeRelease.wastePosBlender && afterRelease.wastePosBlender);
    const dropJump = Math.hypot(
      beforeRelease.wastePosBlender[0] - afterRelease.wastePosBlender[0],
      beforeRelease.wastePosBlender[1] - afterRelease.wastePosBlender[1],
      beforeRelease.wastePosBlender[2] - afterRelease.wastePosBlender[2]
    );
    assert.ok(
      dropJump < 0.01,
      `Unexpected drop release jump (${dropJump.toFixed(4)}m) for ${cat}`
    );
  }
});

test("evaluateSortingCycle honors dynamic GLB bin target overrides and blenderToThreePos axis mapping", () => {
  const customTargets = {
    plastic_pet: [0.42, -0.54, 0.84],
  };
  const dropState = evaluateSortingCycle(
    "plastic_pet",
    0.802,
    false,
    customTargets
  );
  assert.ok(dropState.wastePosBlender);
  assert.ok(Math.abs(dropState.wastePosBlender[0] - 0.42) < 0.01);

  assert.deepEqual(blenderToThreePos(0.2, 0.44, 0.785), [0.2, 0.785, -0.44]);
  assert.equal(computeIdleRobotState(true).beaconMode, "alert");
  assert.equal(computeIdleRobotState(false).beaconMode, "idle");
});
