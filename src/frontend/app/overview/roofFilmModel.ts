import * as THREE from "three";

const ROOF_HEIGHT = 27;
const FIXING_EDGE = 27;
const CORE_WIDTH = 108;
const CORE_DEPTH = 72;
const FIXING_XS = [-30, 0, 30] as const;

function surface(color: number, roughness: number, metalness = 0) {
  return new THREE.MeshStandardMaterial({ color, roughness, metalness });
}

function grain(strength: number) {
  const tile = document.createElement("canvas");
  tile.width = tile.height = 112;
  const context = tile.getContext("2d")!;
  const data = context.createImageData(tile.width, tile.height);
  let seed = 7;
  for (let index = 0; index < data.data.length; index += 4) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    const value = 248 - strength * seed / 4294967296;
    data.data.set([value, value, value, 255], index);
  }
  context.putImageData(data, 0, 0);
  const texture = new THREE.CanvasTexture(tile);
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  return texture;
}

function addMesh(
  group: THREE.Group,
  geometry: THREE.BufferGeometry,
  material: THREE.Material,
  x: number,
  y: number,
  z: number,
) {
  const mesh = new THREE.Mesh(geometry, material);
  mesh.position.set(x, y, z);
  group.add(mesh);
  return mesh;
}

function box(group: THREE.Group, material: THREE.Material, w: number, h: number, d: number, x: number, y: number, z: number) {
  return addMesh(group, new THREE.BoxGeometry(w, h, d), material, x, y, z);
}

function layer(height: number, holes: boolean) {
  const left = -CORE_WIDTH / 2;
  const front = -FIXING_EDGE;
  const shape = new THREE.Shape();
  shape.moveTo(left, front);
  if (holes) {
    for (const x of FIXING_XS) {
      shape.lineTo(x - 5.3, front);
      shape.absarc(x, front, 5.3, Math.PI, 0, true);
    }
  }
  shape.lineTo(-left, front);
  shape.lineTo(-left, front + CORE_DEPTH);
  shape.lineTo(left, front + CORE_DEPTH);
  shape.closePath();
  const geometry = new THREE.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false, curveSegments: 14 });
  geometry.rotateX(-Math.PI / 2);
  const uv = geometry.getAttribute("uv");
  for (let index = 0; index < uv.count; index++) uv.setXY(index, uv.getX(index) / 25, uv.getY(index) / 25);
  return geometry;
}

class Thread extends THREE.Curve<THREE.Vector3> {
  constructor() { super(); }
  getPoint(t: number, out = new THREE.Vector3()) {
    const angle = t * Math.PI * 26;
    return out.set(Math.sin(angle) * 1.06, -29.3 + t * 13.2, Math.cos(angle) * 1.06);
  }
}

export function createRoofFilmModel() {
  const roof = new THREE.Group();
  const surroundings = new THREE.Group();
  const cutaway = new THREE.Group();
  const hardware = new THREE.Group();
  roof.add(surroundings, cutaway, hardware);

  const deck = surface(0x849498, 0.9);
  const insulation = surface(0xc0a36a, 0.93);
  const board = surface(0xc2bfb0, 0.86);
  const membrane = surface(0x3d565c, 0.87);
  const barrier = surface(0x4e6570, 0.82);
  const sleeve = surface(0x205988, 0.61);
  const recess = surface(0x1d3d56, 0.74);
  sleeve.side = THREE.DoubleSide;
  const metal = surface(0xcedce4, 0.29, 0.83);
  const thread = surface(0xaebfc9, 0.35, 0.77);
  const outside = [surface(0x93a4a8, 0.8), surface(0x3b5158, 0.87), surface(0x4a6169, 0.69), surface(0x263a43, 0.6)];
  outside.forEach((material) => { material.transparent = true; });
  const [walls, roofFinish, edge, seams] = outside;

  for (const [material, noise, bump] of [[deck, 92, .42], [insulation, 112, .85], [board, 72, .35], [membrane, 37, .24]] as const) {
    const map = grain(noise);
    material.map = map.clone();
    material.map.colorSpace = THREE.SRGBColorSpace;
    material.bumpMap = map;
    material.bumpScale = bump;
  }

  // The surrounding building and the sample share the same roof elevation.
  box(surroundings, walls, 278, 45, 184, 0, -30.5, -5);
  box(surroundings, edge, 280, 3, 185, 0, -6, -5);
  box(surroundings, roofFinish, 86, 32, 186, -97, 11, -5);
  box(surroundings, roofFinish, 86, 32, 186, 97, 11, -5);
  box(surroundings, roofFinish, 108, 32, 53, 0, 11, -71.5);
  box(surroundings, roofFinish, 108, 32, 61, 0, 11, 57.5);
  for (const [w, d, x, z] of [[284, 4, 0, -99], [284, 4, 0, 89], [4, 184, -140, -5], [4, 184, 140, -5]]) {
    box(surroundings, edge, w, 7, d, x, 30.5, z);
    box(surroundings, walls, w + .8, .5, d + .8, x, 34.1, z);
  }
  for (const offset of [-63, -32, 0, 30, 61]) {
    box(surroundings, seams, 82, .28, .52, -98, 27.12, offset);
    box(surroundings, seams, 82, .28, .52, 98, 27.12, offset);
  }
  for (let i = -125; i <= 125; i += 25) {
    box(surroundings, edge, 15, 12, .65, i, -29, 87.25);
  }

  const sections = [
    { material: deck, y: -7, height: 7, cut: false, lift: 0 },
    { material: barrier, y: 0, height: .55, cut: false, lift: 0 },
    { material: insulation, y: .55, height: 18.95, cut: true, lift: 1 },
    { material: board, y: 19.5, height: 5.5, cut: true, lift: 3 },
    { material: membrane, y: 25, height: 2, cut: true, lift: 6 },
  ].map(({ material, y, height, cut, lift }) => ({
    y, lift, mesh: addMesh(cutaway, layer(height, cut), material, 0, y, 0),
  }));

  // The flange is one continuous part in both the roof view and the cutaway.
  const ring = [[6.2, -0.5], [6.5, -.25], [6.3, .15], [2.25, .19], [1.95, -.24], [1.95, -.65], [6.2, -.5]];
  const profile = [[1.25, -19.5], [2.15, -19.5], [2.7, -17.8], [3.05, -2.1], [3.35, -.52], [1.95, -.52], [1.85, -15], [1.25, -16], [1.25, -19.5]];
  const sleeveRing = new THREE.LatheGeometry(ring.map(([r, y]) => new THREE.Vector2(r, y)), 42);
  const sleeveSection = new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r, y)), 35, Math.PI / 2, Math.PI);
  const shaft = new THREE.CylinderGeometry(.94, .94, 13.9, 16);
  const point = new THREE.ConeGeometry(.94, 3.15, 16);
  const screwThread = new THREE.TubeGeometry(new Thread(), 156, .24, 6);
  const screwHead = new THREE.CylinderGeometry(1.83, 1.53, 1.15, 24);
  const drive = new THREE.CylinderGeometry(.77, .77, .04, 6);

  for (const x of FIXING_XS) {
    const fixing = new THREE.Group();
    fixing.position.set(x, ROOF_HEIGHT, FIXING_EDGE);
    hardware.add(fixing);
    addMesh(fixing, sleeveRing, sleeve, 0, 0, 0);
    addMesh(fixing, sleeveSection, sleeve, 0, 0, 0);
    addMesh(fixing, shaft, metal, 0, -22.75, 0);
    addMesh(fixing, point, metal, 0, -31.275, 0).rotation.z = Math.PI;
    addMesh(fixing, screwThread, thread, 0, 0, 0);
    addMesh(fixing, screwHead, metal, 0, -15.68, 0);
    addMesh(fixing, drive, recess, 0, -15.08, 0);
  }

  function pose(open: number, separation: number) {
    for (const material of outside) {
      material.opacity = 1 - open;
      material.depthWrite = open < 0.03;
    }
    surroundings.visible = open < .997;
    surroundings.position.y = -14 * open;
    for (const { y, lift, mesh } of sections) mesh.position.y = y + lift * separation;
  }

  function dispose() {
    const geometries = new Set<THREE.BufferGeometry>();
    const materials = new Set<THREE.Material>();
    const textures = new Set<THREE.Texture>();
    roof.traverse((node) => {
      if (!(node instanceof THREE.Mesh)) return;
      geometries.add(node.geometry);
      materials.add(node.material);
      if (node.material instanceof THREE.MeshStandardMaterial) {
        if (node.material.map) textures.add(node.material.map);
        if (node.material.bumpMap) textures.add(node.material.bumpMap);
      }
    });
    geometries.forEach((item) => item.dispose());
    materials.forEach((item) => item.dispose());
    textures.forEach((item) => item.dispose());
  }
  return { roof, pose, dispose };
}
