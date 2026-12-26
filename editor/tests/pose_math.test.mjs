import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { applyPairDelta, rodToScene, setWorldTransform } from '../pose_math.js';

function pairFixture() {
  const rods = { A: new THREE.Group(), B: new THREE.Group() };
  rods.A.position.set(0, 0, 0);
  rods.B.position.set(0, 10, 0);
  const proxy = new THREE.Group();
  proxy.position.set(0, 5, 0);
  for (const object of [...Object.values(rods), proxy]) object.updateMatrixWorld(true);
  const start = {
    proxy: proxy.matrixWorld.clone(),
    A: rods.A.matrixWorld.clone(),
    B: rods.B.matrixWorld.clone(),
  };
  return { rods, proxy, start };
}

function closeVector(actual, expected, tolerance = 1e-8) {
  assert.equal(actual.length, expected.length);
  actual.forEach((value, index) => assert.ok(Math.abs(value - expected[index]) < tolerance,
    `${actual} != ${expected}`));
}

test('pair translation preserves relative OBJ placement', () => {
  const { rods, proxy, start } = pairFixture();
  proxy.position.x += 20;
  applyPairDelta(proxy, start, rods);
  closeVector(rods.A.position.toArray(), [20, 0, 0]);
  closeVector(rods.B.position.toArray(), [20, 10, 0]);
  assert.equal(rods.A.position.distanceTo(rods.B.position), 10);
});

test('pair rotation uses the common center and preserves separation', () => {
  const { rods, proxy, start } = pairFixture();
  proxy.quaternion.setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2);
  applyPairDelta(proxy, start, rods);
  closeVector(rods.A.position.toArray(), [5, 5, 0]);
  closeVector(rods.B.position.toArray(), [-5, 5, 0]);
  assert.ok(Math.abs(rods.A.position.distanceTo(rods.B.position) - 10) < 1e-8);
});

test('metre/wxyz scene roundtrip preserves world transform', () => {
  const source = new THREE.Group();
  source.position.set(1000, -2000, 3000);
  source.quaternion.setFromEuler(new THREE.Euler(0.1, 0.2, 0.3, 'XYZ'));
  const record = rodToScene('concept_chopstick_a', source);
  closeVector(record.position, [1, -2, 3]);
  const restored = new THREE.Group();
  setWorldTransform(restored, record);
  closeVector(restored.position.toArray(), source.position.toArray());
  assert.ok(Math.abs(restored.quaternion.dot(source.quaternion)) > 1 - 1e-12);
});
