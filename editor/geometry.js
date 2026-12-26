import * as THREE from 'three';
import { SCALE } from './pose_math.js';

export function contactGeometry(geom, scale = SCALE) {
  const [a, b, c] = geom.size.map((value) => value * scale);
  let geometry;
  if (geom.type === 'capsule') {
    geometry = new THREE.CapsuleGeometry(a, Math.max(0, 2 * b), 6, 16);
    geometry.rotateX(Math.PI / 2); // Three capsule Y axis -> MuJoCo Z axis
  } else if (geom.type === 'ellipsoid') {
    geometry = new THREE.SphereGeometry(1, 20, 14);
    geometry.scale(a, b, c);
  } else if (geom.type === 'sphere') {
    geometry = new THREE.SphereGeometry(a, 20, 14);
  } else if (geom.type === 'cylinder') {
    geometry = new THREE.CylinderGeometry(a, a, Math.max(0.001, 2 * b), 20);
    geometry.rotateX(Math.PI / 2);
  } else if (geom.type === 'box') {
    geometry = new THREE.BoxGeometry(2 * a, 2 * b, 2 * c);
  } else {
    throw new Error(`Unsupported editor geom type: ${geom.type}`);
  }
  return geometry;
}
