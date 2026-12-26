import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { TransformControls } from 'three/addons/controls/TransformControls.js';
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';
import { contactGeometry } from './geometry.js';
import { SCALE, setWorldTransform, applyPairDelta, rodToScene } from './pose_math.js';

const $ = (id) => document.getElementById(id);
const ROD_NAMES = { A: 'concept_chopstick_a', B: 'concept_chopstick_b' };
const TIP_COLORS = { THtip: 0xff6666, IFtip: 0x55dd88, MFtip: 0x66aaff, RFtip: 0xffdd55, LFtip: 0xdd77ff };
const JOINT_GROUPS = [
  ['Wrist / forearm', ['pro_sup', 'deviation', 'flexion']],
  ['Thumb', ['cmc_abduction', 'cmc_flexion', 'mp_flexion', 'ip_flexion']],
  ['Index', null, 2], ['Middle', null, 3], ['Ring', null, 4], ['Little', null, 5],
];

let model;
let currentObj;
let qpos = [];
let scene3d, camera, renderer, orbit, transform, pairProxy;
let contactGroup, skeletonLines, skeletonPoints, tipsGroup, grid, axes;
let rodMaterial;
const rodObjects = {};
const geomObjects = new Map();
const tipObjects = new Map();
let skeletonEdges = [];
let skeletonBodyNames = [];
let selected = 'pair';
let dragStart = null;
let poseTimer = null;
let poseVersion = 0;
let loadingObj = false;

function showLoadError(error) {
  const loading = $('loading');
  loading.classList.remove('hidden');
  loading.classList.add('error');
  loading.textContent = `Editor failed to load: ${error.message}. Check the local server and run npm install --prefix editor if Three.js is missing.`;
  console.error(error);
}

function setStatus(message, className = '') {
  const status = $('export-status');
  status.className = className;
  status.textContent = message;
}

async function responseJSON(response) {
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || `HTTP ${response.status}`);
  return value;
}

async function init() {
  try {
    const response = await fetch('/api/model');
    model = await responseJSON(response);
    setupThree();
    buildHand();
    buildObjectSelect();
    buildJointControls();
    bindUI();
    await applyScene(model.initial_scene, true);
    $('loading').classList.add('hidden');
    animate();
  } catch (error) {
    showLoadError(error);
  }
}

function setupThree() {
  const viewport = $('viewport');
  scene3d = new THREE.Scene();
  scene3d.background = new THREE.Color(0x0e1218);
  camera = new THREE.PerspectiveCamera(40, viewport.clientWidth / viewport.clientHeight, 0.1, 10000);
  camera.up.set(0, 0, 1);
  renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(viewport.clientWidth, viewport.clientHeight);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.15;
  renderer.domElement.addEventListener('contextmenu', (event) => event.preventDefault());
  viewport.prepend(renderer.domElement);

  orbit = new OrbitControls(camera, renderer.domElement);
  orbit.enableDamping = true;
  orbit.dampingFactor = 0.08;
  orbit.maxDistance = 5000;
  orbit.minDistance = 15;

  scene3d.add(new THREE.HemisphereLight(0xddeaff, 0x273142, 2.0));
  const key = new THREE.DirectionalLight(0xffffff, 2.5);
  key.position.set(400, -500, 900);
  scene3d.add(key);
  const fill = new THREE.DirectionalLight(0x9dbbff, 1.0);
  fill.position.set(-500, 300, 400);
  scene3d.add(fill);

  contactGroup = new THREE.Group();
  tipsGroup = new THREE.Group();
  scene3d.add(contactGroup, tipsGroup);
  rodMaterial = new THREE.MeshStandardMaterial({
    color: 0xf26a21, roughness: 0.42, metalness: 0.05, side: THREE.DoubleSide,
  });
  for (const key of ['A', 'B']) {
    const rod = new THREE.Group();
    rod.name = ROD_NAMES[key];
    rod.userData.rodKey = key;
    rodObjects[key] = rod;
    scene3d.add(rod);
  }

  pairProxy = new THREE.Group();
  pairProxy.name = 'pair-transform-proxy';
  scene3d.add(pairProxy);
  transform = new TransformControls(camera, renderer.domElement);
  transform.setSize(0.75);
  transform.setSpace('world');
  const helper = typeof transform.getHelper === 'function' ? transform.getHelper() : transform;
  scene3d.add(helper);
  transform.addEventListener('dragging-changed', onDraggingChanged);
  transform.addEventListener('objectChange', onTransformChange);

  grid = new THREE.GridHelper(800, 16, 0x49627e, 0x2b3b4e);
  grid.rotation.x = Math.PI / 2;
  grid.material.transparent = true;
  grid.material.opacity = 0.42;
  scene3d.add(grid);
  axes = new THREE.AxesHelper(60);
  scene3d.add(axes);

  renderer.domElement.addEventListener('dblclick', onDoubleClick);
  new ResizeObserver(() => {
    const width = viewport.clientWidth;
    const height = viewport.clientHeight;
    if (!width || !height) return;
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height);
  }).observe(viewport);
}

function buildHand() {
  const material = new THREE.MeshStandardMaterial({
    color: 0xd9b38c, roughness: 0.78, metalness: 0.0,
    transparent: true, opacity: 0.72, depthWrite: false, side: THREE.DoubleSide,
  });
  for (const geom of model.geoms) {
    const mesh = new THREE.Mesh(contactGeometry(geom), material);
    mesh.name = geom.name;
    mesh.renderOrder = 2;
    contactGroup.add(mesh);
    geomObjects.set(geom.name, mesh);
  }

  skeletonEdges = model.bodies.map((body, index) => ({ body, index })).filter(({ body }) =>
    body.hand && body.parent >= 0 && model.bodies[body.parent].hand);
  const linePositions = new Float32Array(skeletonEdges.length * 2 * 3);
  const lineGeometry = new THREE.BufferGeometry();
  lineGeometry.setAttribute('position', new THREE.BufferAttribute(linePositions, 3));
  skeletonLines = new THREE.LineSegments(lineGeometry, new THREE.LineBasicMaterial({
    color: 0xffd37a, transparent: true, opacity: 0.82,
  }));
  skeletonLines.frustumCulled = false;
  skeletonLines.renderOrder = 4;
  scene3d.add(skeletonLines);

  skeletonBodyNames = model.bodies.filter((body) => body.hand).map((body) => body.name);
  const pointPositions = new Float32Array(skeletonBodyNames.length * 3);
  const pointGeometry = new THREE.BufferGeometry();
  pointGeometry.setAttribute('position', new THREE.BufferAttribute(pointPositions, 3));
  skeletonPoints = new THREE.Points(pointGeometry, new THREE.PointsMaterial({
    color: 0xffe3a3, size: 3.2, sizeAttenuation: true,
  }));
  skeletonPoints.frustumCulled = false;
  skeletonPoints.renderOrder = 4;
  scene3d.add(skeletonPoints);

  for (const site of model.sites) {
    const tip = new THREE.Mesh(new THREE.SphereGeometry(site.size * SCALE, 16, 12),
      new THREE.MeshBasicMaterial({ color: TIP_COLORS[site.name] || 0xffffff, depthTest: false }));
    tip.renderOrder = 6;
    tipsGroup.add(tip);
    tipObjects.set(site.name, tip);
  }
}

function buildObjectSelect() {
  const select = $('obj-select');
  for (const object of model.objects) {
    const option = document.createElement('option');
    option.value = object.name;
    option.textContent = `${object.name} — ${object.source}`;
    select.appendChild(option);
  }
}

function jointGroupName(joint) {
  for (const [label, names, finger] of JOINT_GROUPS) {
    if (names && names.includes(joint.name)) return label;
    if (finger && joint.name.includes(String(finger))) return label;
  }
  return 'Other';
}

function buildJointControls() {
  const container = $('joints');
  const groups = new Map();
  for (const joint of model.joints) {
    const group = jointGroupName(joint);
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(joint);
  }
  for (const [label, names, finger] of JOINT_GROUPS) {
    const joints = groups.get(label) || [];
    if (!joints.length) continue;
    const section = document.createElement('div');
    section.className = 'joint-group';
    const heading = document.createElement('h3');
    heading.textContent = label;
    section.appendChild(heading);
    for (const joint of joints) {
      const row = document.createElement('div');
      row.className = 'joint-row';
      const name = document.createElement('label');
      name.textContent = joint.name;
      name.title = `${joint.name} · qpos[${joint.address}] · axis ${joint.axis.map((v) => v.toFixed(3)).join(', ')}`;
      const range = document.createElement('input');
      range.type = 'range';
      range.min = String(THREE.MathUtils.radToDeg(joint.range[0]));
      range.max = String(THREE.MathUtils.radToDeg(joint.range[1]));
      range.step = '0.1';
      range.dataset.joint = String(joint.address);
      range.setAttribute('aria-label', `${joint.name} slider`);
      const number = document.createElement('input');
      number.type = 'number';
      number.min = range.min;
      number.max = range.max;
      number.step = '0.1';
      number.dataset.jointNumber = String(joint.address);
      number.setAttribute('aria-label', `${joint.name} degrees`);
      range.addEventListener('input', () => {
        setJointDegrees(joint.address, Number(range.value));
        number.value = range.value;
        schedulePose();
      });
      number.addEventListener('change', () => {
        const value = THREE.MathUtils.clamp(Number(number.value), Number(range.min), Number(range.max));
        setJointDegrees(joint.address, value);
        number.value = value.toFixed(2);
        range.value = String(value);
        schedulePose();
      });
      row.append(name, range, number);
      section.appendChild(row);
    }
    container.appendChild(section);
  }
  setJointControls();
}

function setJointDegrees(address, degrees) {
  qpos[address] = THREE.MathUtils.degToRad(degrees);
}

function setJointControls() {
  for (const joint of model.joints) {
    const degrees = THREE.MathUtils.radToDeg(qpos[joint.address] || 0);
    const range = document.querySelector(`input[data-joint="${joint.address}"]`);
    const number = document.querySelector(`input[data-joint-number="${joint.address}"]`);
    if (range) range.value = String(degrees);
    if (number) number.value = degrees.toFixed(2);
  }
}

function bindUI() {
  document.querySelectorAll('[data-select]').forEach((button) => {
    button.addEventListener('click', () => setSelection(button.dataset.select));
  });
  document.querySelectorAll('[data-mode]').forEach((button) => {
    button.addEventListener('click', () => setMode(button.dataset.mode));
  });
  document.querySelectorAll('[data-toggle]').forEach((button) => {
    button.addEventListener('click', () => {
      const visible = !button.classList.contains('active');
      button.classList.toggle('active', visible);
      if (button.dataset.toggle === 'contact') contactGroup.visible = visible;
      if (button.dataset.toggle === 'skeleton') {
        skeletonLines.visible = visible;
        skeletonPoints.visible = visible;
      }
      if (button.dataset.toggle === 'tips') tipsGroup.visible = visible;
    });
  });
  $('space-button').addEventListener('click', () => {
    const space = transform.space === 'world' ? 'local' : 'world';
    transform.setSpace(space);
    $('space-button').textContent = space === 'world' ? 'World' : 'Local';
  });
  $('view-button').addEventListener('click', frameView);
  $('obj-select').addEventListener('change', async () => {
    if (loadingObj) return;
    const object = model.objects.find((item) => item.name === $('obj-select').value);
    if (!object) return;
    loadingObj = true;
    $('obj-select').disabled = true;
    try {
      currentObj = object;
      updateObjHash();
      await loadObj(object.name);
    } catch (error) {
      setStatus(error.message, 'error');
    } finally {
      loadingObj = false;
      $('obj-select').disabled = false;
    }
  });
  for (const axis of ['x', 'y', 'z']) {
    $(`pos-${axis}`).addEventListener('change', () => editNumericTransform());
    $(`rot-${axis}`).addEventListener('change', () => editNumericTransform());
  }
  $('preset-nominal').addEventListener('click', () => setPreset(model.nominal_qpos));
  $('preset-authored').addEventListener('click', () => setPreset(model.authored_qpos));
  $('preset-flexed').addEventListener('click', () => {
    const flexed = model.authored_qpos.map((value, index) => {
      const target = 2 * value - model.nominal_qpos[index];
      return THREE.MathUtils.clamp(target, model.joints[index].range[0], model.joints[index].range[1]);
    });
    setPreset(flexed);
  });
  $('download-scene').addEventListener('click', downloadScene);
  $('export-bundle').addEventListener('click', exportBundle);
  $('reset-scene').addEventListener('click', () => applyScene(model.initial_scene, true).catch((error) => setStatus(error.message, 'error')));
  $('import-button').addEventListener('click', () => $('import-file').click());
  $('import-file').addEventListener('change', importScene);
  window.addEventListener('keydown', (event) => {
    if (['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement.tagName)) return;
    if (event.key.toLowerCase() === 'g') setMode('translate');
    if (event.key.toLowerCase() === 'r') setMode('rotate');
    if (event.key === 'Escape') setSelection('pair');
  });
}

function setPreset(values) {
  qpos = [...values];
  setJointControls();
  schedulePose();
}

function schedulePose() {
  clearTimeout(poseTimer);
  poseTimer = setTimeout(() => refreshPose().catch((error) => setStatus(error.message, 'error')), 20);
}

async function refreshPose() {
  const version = ++poseVersion;
  const response = await fetch('/api/pose', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ qpos }),
  });
  const result = await responseJSON(response);
  if (version === poseVersion) applyPose(result);
}

function applyPose(result) {
  for (const [name, object] of geomObjects) setWorldTransform(object, result.geoms[name]);
  for (const [name, object] of tipObjects) setWorldTransform(object, result.sites[name]);
  const lineArray = skeletonLines.geometry.attributes.position.array;
  skeletonEdges.forEach(({ body }, index) => {
    const child = result.bodies[body.name].position;
    const parent = result.bodies[model.bodies[body.parent].name].position;
    lineArray.set(child.map((value) => value * SCALE), index * 6);
    lineArray.set(parent.map((value) => value * SCALE), index * 6 + 3);
  });
  skeletonLines.geometry.attributes.position.needsUpdate = true;
  const pointArray = skeletonPoints.geometry.attributes.position.array;
  skeletonBodyNames.forEach((name, index) => {
    pointArray.set(result.bodies[name].position.map((value) => value * SCALE), index * 3);
  });
  skeletonPoints.geometry.attributes.position.needsUpdate = true;
}

async function loadObj(name) {
  const template = await new OBJLoader().loadAsync(`/obj/${encodeURIComponent(name)}`);
  for (const key of ['A', 'B']) {
    const rod = rodObjects[key];
    if (rod.userData.inner) {
      rod.remove(rod.userData.inner);
      rod.userData.inner.traverse((child) => {
        if (child.isMesh) child.geometry.dispose();
      });
    }
    const inner = template.clone(true);
    inner.scale.setScalar(SCALE);
    inner.traverse((child) => {
      if (child.isMesh) {
        child.material = rodMaterial;
        child.renderOrder = 3;
      }
    });
    rod.add(inner);
    rod.userData.inner = inner;
  }
}

function validateClientScene(scene) {
  if (!scene || scene.format !== 'chopstick-pose-scene/v1') throw new Error('Unsupported scene format');
  if (!model.objects.some((object) => object.name === scene.obj_name)) throw new Error(`Unknown OBJ: ${scene.obj_name}`);
  if (!Array.isArray(scene.qpos) || scene.qpos.length !== model.joints.length) throw new Error('Invalid qpos length');
  scene.qpos.forEach((value, index) => {
    const [lower, upper] = model.joints[index].range;
    if (!Number.isFinite(value) || value < lower - 1e-9 || value > upper + 1e-9) {
      throw new Error(`qpos[${index}] (${model.joints[index].name}) is outside its joint range`);
    }
  });
  const object = model.objects.find((item) => item.name === scene.obj_name);
  if (scene.obj_sha256 !== object.sha256) throw new Error('Scene OBJ hash does not match the selected local OBJ');
  if (!Array.isArray(scene.rods) || scene.rods.length !== 2) throw new Error('Scene must contain two rods');
  const rodNames = new Set();
  for (const rod of scene.rods) {
    if (!Object.values(ROD_NAMES).includes(rod.name)) throw new Error(`Invalid rod name: ${rod.name}`);
    if (rodNames.has(rod.name)) throw new Error(`Duplicate rod: ${rod.name}`);
    rodNames.add(rod.name);
    if (!Array.isArray(rod.position) || rod.position.length !== 3 || !rod.position.every(Number.isFinite)) {
      throw new Error(`Invalid position for ${rod.name}`);
    }
    if (!Array.isArray(rod.quat_wxyz) || rod.quat_wxyz.length !== 4 || !rod.quat_wxyz.every(Number.isFinite)) {
      throw new Error(`Invalid quaternion for ${rod.name}`);
    }
  }
}

async function applyScene(scene, frame = false) {
  validateClientScene(scene);
  currentObj = model.objects.find((object) => object.name === scene.obj_name);
  $('obj-select').value = currentObj.name;
  updateObjHash();
  qpos = scene.qpos.map(Number);
  setJointControls();
  setRenderInputs(scene.render || {});
  for (const rod of scene.rods) {
    const key = rod.name === ROD_NAMES.A ? 'A' : 'B';
    const object = rodObjects[key];
    object.position.fromArray(rod.position).multiplyScalar(SCALE);
    const [w, x, y, z] = rod.quat_wxyz;
    object.quaternion.set(x, y, z, w).normalize();
    object.scale.set(1, 1, 1);
  }
  await loadObj(currentObj.name);
  await refreshPose();
  setSelection(selected);
  updateTransformFields();
  if (frame) requestAnimationFrame(frameView);
}

function updateObjHash() {
  $('obj-hash').textContent = currentObj ? `SHA-256 ${currentObj.sha256}` : '';
}

function setRenderInputs(render) {
  for (const key of ['frames', 'fps', 'width', 'height']) {
    if (render[key] !== undefined) $(key).value = String(render[key]);
  }
  $('camera-distance').value = render.camera_distance == null ? '' : String(render.camera_distance);
}

function readRenderSettings() {
  const cameraDistance = $('camera-distance').value.trim();
  return {
    frames: Number($('frames').value), fps: Number($('fps').value),
    width: Number($('width').value), height: Number($('height').value),
    camera_distance: cameraDistance === '' ? null : Number(cameraDistance),
  };
}

function currentScene() {
  const rods = ['A', 'B'].map((key) => rodToScene(ROD_NAMES[key], rodObjects[key]));
  return {
    format: 'chopstick-pose-scene/v1', disclaimer: model.disclaimer,
    obj_name: currentObj.name, obj_sha256: currentObj.sha256,
    qpos: [...qpos], rods, render: readRenderSettings(),
  };
}

function setSelection(selection) {
  selected = selection;
  transform.detach();
  document.querySelectorAll('[data-select]').forEach((button) => {
    button.classList.toggle('active', button.dataset.select === selection);
  });
  if (selection === 'pair') {
    pairProxy.position.copy(rodObjects.A.position).add(rodObjects.B.position).multiplyScalar(0.5);
    pairProxy.quaternion.identity();
    pairProxy.scale.set(1, 1, 1);
    pairProxy.updateMatrixWorld(true);
    transform.attach(pairProxy);
    transform.setSpace('world');
    $('space-button').textContent = 'World';
    $('space-button').disabled = true;
    $('selection-label').textContent = 'Pair selected — gizmo moves/rotates both around their common center; relative placement is preserved.';
  } else {
    transform.attach(rodObjects[selection]);
    $('space-button').disabled = false;
    $(`selection-label`).textContent = `Chopstick ${selection} selected — numeric fields and gizmo edit this OBJ only.`;
  }
  updateTransformFields();
}

function setMode(mode) {
  transform.setMode(mode);
  document.querySelectorAll('[data-mode]').forEach((button) => {
    button.classList.toggle('active', button.dataset.mode === mode);
  });
}

function onDraggingChanged(event) {
  orbit.enabled = !event.value;
  if (event.value) {
    scene3d.updateMatrixWorld(true);
    dragStart = {
      proxy: pairProxy.matrixWorld.clone(),
      A: rodObjects.A.matrixWorld.clone(), B: rodObjects.B.matrixWorld.clone(),
    };
  } else {
    dragStart = null;
    updateTransformFields();
  }
}

function onTransformChange() {
  if (selected === 'pair' && dragStart) applyPairDelta(pairProxy, dragStart, rodObjects);
  updateTransformFields();
}

function updateTransformFields() {
  const disabled = selected === 'pair';
  for (const axis of ['x', 'y', 'z']) {
    $(`pos-${axis}`).disabled = disabled;
    $(`rot-${axis}`).disabled = disabled;
  }
  if (disabled) {
    for (const axis of ['x', 'y', 'z']) {
      $(`pos-${axis}`).value = '';
      $(`rot-${axis}`).value = '';
    }
    return;
  }
  const object = rodObjects[selected];
  ['x', 'y', 'z'].forEach((axis) => { $(`pos-${axis}`).value = object.position[axis].toFixed(2); });
  const euler = new THREE.Euler().setFromQuaternion(object.quaternion, 'XYZ');
  ['x', 'y', 'z'].forEach((axis) => {
    $(`rot-${axis}`).value = THREE.MathUtils.radToDeg(euler[axis]).toFixed(2);
  });
}

function editNumericTransform() {
  if (selected === 'pair') return;
  const object = rodObjects[selected];
  for (const axis of ['x', 'y', 'z']) {
    const value = Number($(`pos-${axis}`).value);
    if (Number.isFinite(value)) object.position[axis] = value;
  }
  const euler = new THREE.Euler(
    THREE.MathUtils.degToRad(Number($('rot-x').value)),
    THREE.MathUtils.degToRad(Number($('rot-y').value)),
    THREE.MathUtils.degToRad(Number($('rot-z').value)), 'XYZ');
  if ([euler.x, euler.y, euler.z].every(Number.isFinite)) object.quaternion.setFromEuler(euler);
  object.updateMatrixWorld(true);
}

function onDoubleClick(event) {
  const rect = renderer.domElement.getBoundingClientRect();
  const pointer = new THREE.Vector2(
    ((event.clientX - rect.left) / rect.width) * 2 - 1,
    -((event.clientY - rect.top) / rect.height) * 2 + 1);
  const raycaster = new THREE.Raycaster();
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects([rodObjects.A, rodObjects.B], true);
  if (!hits.length) return;
  let object = hits[0].object;
  while (object && !object.userData.rodKey) object = object.parent;
  if (object) setSelection(object.userData.rodKey);
}

function frameView() {
  scene3d.updateMatrixWorld(true);
  skeletonLines.geometry.computeBoundingBox();
  skeletonPoints.geometry.computeBoundingBox();
  const box = new THREE.Box3();
  for (const object of [contactGroup, skeletonLines, skeletonPoints, tipsGroup, rodObjects.A, rodObjects.B]) {
    if (object.visible) box.expandByObject(object);
  }
  if (box.isEmpty()) box.setFromCenterAndSize(new THREE.Vector3(), new THREE.Vector3(200, 200, 200));
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const distance = Math.max(150, size.length() * 1.35);
  const direction = new THREE.Vector3(1, -1.5, 0.8).normalize();
  camera.position.copy(center).addScaledVector(direction, distance);
  camera.near = Math.max(0.1, distance / 1000);
  camera.far = Math.max(5000, distance * 20);
  camera.updateProjectionMatrix();
  orbit.target.copy(center);
  orbit.update();
  grid.position.set(center.x, center.y, box.min.z - 15);
  axes.position.copy(center);
}

function downloadScene() {
  try {
    const blob = new Blob([JSON.stringify(currentScene(), null, 2) + '\n'], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'chopstick-scene.json';
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setStatus('Scene JSON downloaded. The cloud bundle also includes this file and the OBJ.', 'success');
  } catch (error) {
    setStatus(error.message, 'error');
  }
}

async function exportBundle() {
  const button = $('export-bundle');
  button.disabled = true;
  setStatus('Validating scene and building local ZIP…');
  try {
    const response = await fetch('/api/export', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ scene: currentScene() }),
    });
    const result = await responseJSON(response);
    const status = $('export-status');
    status.className = 'success';
    status.textContent = `Bundle created. Scene SHA-256 ${result.scene_sha256}. No job was started.`;
    const link = document.createElement('a');
    link.href = result.bundle_url;
    link.textContent = 'Download cloud CPU bundle (.zip)';
    status.appendChild(link);
    link.click();
    const sceneLink = document.createElement('a');
    sceneLink.href = result.scene_url;
    sceneLink.textContent = 'Download scene.json separately';
    status.appendChild(sceneLink);
    const command = document.createElement('pre');
    command.textContent = `# After extracting, review job.env, then:\n${result.run_command}`;
    status.appendChild(command);
  } catch (error) {
    setStatus(error.message, 'error');
  } finally {
    button.disabled = false;
  }
}

async function importScene(event) {
  const file = event.target.files[0];
  if (!file) return;
  try {
    const scene = JSON.parse(await file.text());
    await applyScene(scene, true);
    setStatus(`Imported ${file.name}. Review the pose, then export a new bundle.`, 'success');
  } catch (error) {
    setStatus(`Import failed: ${error.message}`, 'error');
  } finally {
    event.target.value = '';
  }
}

function animate() {
  requestAnimationFrame(animate);
  orbit.update();
  renderer.render(scene3d, camera);
}

init();
