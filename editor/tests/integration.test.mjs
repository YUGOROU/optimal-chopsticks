import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';
import { contactGeometry } from '../geometry.js';
import { rodToScene, setWorldTransform } from '../pose_math.js';

const base = process.env.EDITOR_URL;

async function json(response) {
  const value = await response.json();
  assert.ok(response.ok, JSON.stringify(value));
  return value;
}

test('live server: MyoHand geometry, pose, OBJ and scene roundtrip', { skip: !base }, async () => {
  const model = await json(await fetch(`${base}/api/model`));
  assert.equal(model.joints.length, 23);
  assert.equal(model.geoms.length, 24);
  for (const path of ['/', '/app.js', '/geometry.js', '/pose_math.js', '/vendor/three.module.js',
    '/vendor/addons/controls/TransformControls.js', '/vendor/addons/loaders/OBJLoader.js']) {
    const response = await fetch(`${base}${path}`);
    assert.equal(response.status, 200, path);
    assert.ok((await response.arrayBuffer()).byteLength > 100, path);
  }
  for (const geom of model.geoms) {
    const geometry = contactGeometry(geom);
    geometry.computeBoundingBox();
    assert.ok(Number.isFinite(geometry.boundingBox.min.x), geom.name);
    assert.ok(geometry.attributes.position.count > 0, geom.name);
    geometry.dispose();
  }
  const pose = await json(await fetch(`${base}/api/pose`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ qpos: model.initial_scene.qpos }),
  }));
  for (const geom of model.geoms) {
    const mesh = new THREE.Mesh(contactGeometry(geom));
    setWorldTransform(mesh, pose.geoms[geom.name]);
    mesh.updateMatrixWorld(true);
    assert.ok(mesh.position.toArray().every(Number.isFinite), geom.name);
    assert.ok(mesh.quaternion.toArray().every(Number.isFinite), geom.name);
    mesh.geometry.dispose();
  }
  const object = model.objects.find((item) => item.name === model.initial_scene.obj_name);
  const objResponse = await fetch(`${base}/obj/${encodeURIComponent(object.name)}`);
  assert.equal(objResponse.status, 200);
  const obj = new OBJLoader().parse(await objResponse.text());
  let vertices = 0;
  obj.traverse((child) => {
    if (!child.isMesh) return;
    vertices += child.geometry.attributes.position.count;
    child.geometry.computeBoundingBox();
    assert.ok(Number.isFinite(child.geometry.boundingBox.min.x));
  });
  assert.ok(vertices > 100);
  for (const rod of model.initial_scene.rods) {
    const group = new THREE.Group();
    setWorldTransform(group, rod);
    const exported = rodToScene(rod.name, group);
    exported.position.forEach((value, index) => assert.ok(Math.abs(value - rod.position[index]) < 1e-12));
    const dot = Math.abs(exported.quat_wxyz.reduce((sum, value, index) =>
      sum + value * rod.quat_wxyz[index], 0));
    assert.ok(dot > 1 - 1e-12);
  }
});
