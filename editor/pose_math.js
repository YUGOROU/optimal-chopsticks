import * as THREE from 'three';

export const SCALE = 1000;

export function setWorldTransform(object, transformData, scale = SCALE) {
  object.position.fromArray(transformData.position).multiplyScalar(scale);
  const [w, x, y, z] = transformData.quat_wxyz;
  object.quaternion.set(x, y, z, w).normalize();
}

export function applyPairDelta(pairProxy, dragStart, rodObjects) {
  pairProxy.updateMatrixWorld(true);
  const inverse = dragStart.proxy.clone().invert();
  const delta = new THREE.Matrix4().multiplyMatrices(pairProxy.matrixWorld, inverse);
  for (const key of ['A', 'B']) {
    const matrix = new THREE.Matrix4().multiplyMatrices(delta, dragStart[key]);
    matrix.decompose(rodObjects[key].position, rodObjects[key].quaternion, rodObjects[key].scale);
    rodObjects[key].quaternion.normalize();
    rodObjects[key].updateMatrixWorld(true);
  }
}

export function rodToScene(name, object, scale = SCALE) {
  const quaternion = object.quaternion.clone().normalize();
  return {
    name,
    position: object.position.clone().multiplyScalar(1 / scale).toArray(),
    quat_wxyz: [quaternion.w, quaternion.x, quaternion.y, quaternion.z],
  };
}
