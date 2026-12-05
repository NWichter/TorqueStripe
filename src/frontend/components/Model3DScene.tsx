"use client";

// Loaded lazily by Model3DModal and the inline answer viewer; the only file that imports three.
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import { OBJLoader } from "three/examples/jsm/loaders/OBJLoader.js";
import type { ModelTarget, ParamSpec } from "../lib/model3d";
import { reducedMotion } from "../lib/model3d";

export type SceneInfo = { size: [number, number, number]; unit: "mm" | "m" | null };
type Props = { target: ModelTarget; wire: boolean; box: boolean; resetKey: number; onInfo: (i: SceneInfo) => void; onError: (m: string) => void; inline?: boolean };

const METAL = 0x9aa5ad;

function mat(color: number, rough = 0.38, metal = 0.65) {
  return new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal });
}

class Helix extends THREE.Curve<THREE.Vector3> {
  constructor(private r: number, private y0: number, private len: number, private turns: number) {
    super();
  }
  getPoint(t: number, out = new THREE.Vector3()) {
    const a = t * this.turns * Math.PI * 2;
    return out.set(this.r * Math.cos(a), this.y0 + t * this.len, this.r * Math.sin(a));
  }
}

// Axis along Y: head underside at y=0, tip at y=-L. Only sheet values set sizes;
// thread pitch, head height and tip length are schematic.
function buildParam(s: ParamSpec): THREE.Group {
  const g = new THREE.Group();
  const L = s.length.value;
  const r = s.diameter.value / 2;
  const add = (geo: THREE.BufferGeometry, m: THREE.Material, y = 0) => {
    const mesh = new THREE.Mesh(geo, m);
    mesh.position.y = y;
    g.add(mesh);
    return mesh;
  };
  if (s.kind === "sleeve") {
    add(new THREE.CylinderGeometry(r, r * 0.8, L, 48), mat(0xd9d6cf, 0.7, 0.05), -L / 2);
  } else {
    const tip = Math.min(L * 0.15, s.diameter.value * 1.6);
    const tl = s.thread_length?.value ?? 0;
    const core = tl ? r * 0.78 : r;
    add(new THREE.CylinderGeometry(core, core, L - tip, 32), mat(METAL), -(L - tip) / 2);
    add(new THREE.ConeGeometry(core, tip, 32), mat(METAL), -(L - tip / 2)).rotation.x = Math.PI;
    if (tl) {
      const pitch = s.diameter.value * 0.45;
      const turns = Math.max(2, tl / pitch);
      const tr = r * 0.13;
      const curve = new Helix(r - tr, -L + tip * 0.6, tl - tip * 0.6, turns);
      add(new THREE.TubeGeometry(curve, Math.ceil(turns * 22), tr, 6, false), mat(0xc3cbd1, 0.3, 0.8));
    }
  }
  if (s.head) {
    const R = s.head.value / 2;
    const h = s.kind === "sleeve" ? Math.max(0.6, R * 0.06) : R * 0.7;
    if (s.kind === "sleeve") {
      add(new THREE.CylinderGeometry(R, R, h, 48), mat(0xcfcbc2), h / 2);
    } else {
      const rim = h * 0.3;
      const pts = [new THREE.Vector2(0, 0), new THREE.Vector2(R, 0), new THREE.Vector2(R, rim)];
      for (let i = 1; i <= 12; i++) {
        const a = (i / 12) * (Math.PI / 2);
        pts.push(new THREE.Vector2(R * Math.cos(a), rim + (h - rim) * Math.sin(a)));
      }
      const hm = mat(0x7f8a92);
      hm.side = THREE.DoubleSide;
      add(new THREE.LatheGeometry(pts, 48), hm);
      if (s.drive) add(new THREE.CylinderGeometry(R * 0.4, R * 0.4, 0.2, 6), mat(0x2b3338, 0.8, 0.2), rim + (h - rim) * 0.917);
    }
  }
  g.rotation.z = Math.PI / 2;
  return g;
}

async function loadFile(url: string, format: string): Promise<THREE.Object3D> {
  const res = await fetch(url);
  if (!res.ok) throw new Error("The model file is not available on this server.");
  const buf = await res.arrayBuffer();
  const base = mat(0xb5bec5, 0.5, 0.2);
  base.side = THREE.DoubleSide;
  if (format === "glb" || format === "gltf") {
    const gltf = await new Promise<{ scene: THREE.Group }>((ok, bad) =>
      new GLTFLoader().parse(format === "glb" ? buf : new TextDecoder().decode(buf), "", ok, (e) => bad(e)),
    );
    return gltf.scene;
  }
  if (format === "stl") {
    const geo = new STLLoader().parse(buf);
    geo.computeVertexNormals();
    return new THREE.Mesh(geo, base);
  }
  if (format === "obj") {
    const grp = new OBJLoader().parse(new TextDecoder().decode(buf));
    grp.traverse((o) => {
      const m = o as THREE.Mesh;
      if (m.isMesh) {
        if (!m.geometry.getAttribute("normal")) m.geometry.computeVertexNormals();
        m.material = base;
      }
    });
    return grp;
  }
  throw new Error("Unsupported 3D format.");
}

export default function Model3DScene({ target, wire, box, resetKey, onInfo, onError, inline }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const api = useRef<{ wire: (b: boolean) => void; box: (b: boolean) => void; reset: () => void } | null>(null);
  const latest = useRef({ wire, box });
  latest.current = { wire, box };

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let dead = false;
    let raf = 0;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.appendChild(renderer.domElement);
    renderer.domElement.style.display = "block";
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 1000);
    scene.add(new THREE.HemisphereLight(0xffffff, 0x6b7680, 1.5));
    const sun = new THREE.DirectionalLight(0xffffff, 2.2);
    sun.position.set(3, 5, 4);
    scene.add(sun);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.autoRotate = !reducedMotion();
    controls.autoRotateSpeed = inline ? 1.6 : 1.2;
    if (inline) {
      controls.enableZoom = false;
      controls.enablePan = false;
    }
    controls.addEventListener("start", () => (controls.autoRotate = false));
    let obj: THREE.Object3D | null = null;
    let helper: THREE.Box3Helper | null = null;
    let home = { pos: new THREE.Vector3(), target: new THREE.Vector3() };

    const resize = () => {
      const w = el.clientWidth || 300;
      const h = el.clientHeight || 300;
      renderer.setSize(w, h);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    const ro = new ResizeObserver(() => {
      resize();
      renderer.render(scene, camera);
    });
    ro.observe(el);
    resize();

    const setWire = (b: boolean) =>
      obj?.traverse((o) => {
        const m = (o as THREE.Mesh).material;
        if (m) (Array.isArray(m) ? m : [m]).forEach((x) => ((x as THREE.MeshStandardMaterial).wireframe = b));
      });

    api.current = {
      wire: setWire,
      box: (b) => {
        if (helper) helper.visible = b;
      },
      reset: () => {
        camera.position.copy(home.pos);
        controls.target.copy(home.target);
        controls.update();
      },
    };

    (async () => {
      try {
        const o = target.type === "param" ? buildParam(target.spec) : await loadFile(`/api/models3d/${target.doc.id}/file`, target.doc.format);
        if (dead) return;
        obj = o;
        scene.add(o);
        const bb = new THREE.Box3().setFromObject(o);
        const size = bb.getSize(new THREE.Vector3());
        const center = bb.getCenter(new THREE.Vector3());
        if (!isFinite(size.x + size.y + size.z) || size.length() === 0) throw new Error("The model has no geometry.");
        o.position.sub(center);
        helper = new THREE.Box3Helper(bb.clone().translate(center.clone().negate()), 0x2b4c5e);
        helper.visible = latest.current.box;
        scene.add(helper);
        const tanV = Math.tan((camera.fov * Math.PI) / 360);
        const fit = Math.max(size.y / 2 / tanV, size.x / 2 / (tanV * camera.aspect), size.z / 2 / tanV);
        const dist = fit * 1.25 + size.z / 2;
        const R = size.length() / 2;
        camera.near = R / 100;
        camera.far = R * 100;
        camera.position.set(dist * (target.type === "param" ? 0.2 : 0.55), dist * 0.3, dist * 0.85);
        camera.updateProjectionMatrix();
        controls.target.set(0, 0, 0);
        controls.update();
        home = { pos: camera.position.clone(), target: controls.target.clone() };
        setWire(latest.current.wire);
        const fmt = target.type === "file" ? target.doc.format : "";
        onInfo({ size: [size.x, size.y, size.z], unit: target.type === "param" ? "mm" : fmt === "glb" || fmt === "gltf" ? "m" : null });
        const loop = () => {
          raf = requestAnimationFrame(loop);
          if (controls.update() || controls.autoRotate) renderer.render(scene, camera);
        };
        renderer.render(scene, camera);
        controls.addEventListener("change", () => renderer.render(scene, camera));
        loop();
      } catch (e) {
        if (!dead) onError(e instanceof Error && e.message ? e.message : "The model could not be read.");
      }
    })();

    return () => {
      dead = true;
      cancelAnimationFrame(raf);
      ro.disconnect();
      controls.dispose();
      scene.traverse((o) => {
        const m = o as THREE.Mesh;
        m.geometry?.dispose?.();
        const mm = m.material;
        if (mm) (Array.isArray(mm) ? mm : [mm]).forEach((x) => x.dispose());
      });
      renderer.dispose();
      renderer.domElement.remove();
      api.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target]);

  useEffect(() => {
    api.current?.wire(wire);
  }, [wire]);
  useEffect(() => {
    api.current?.box(box);
  }, [box]);
  useEffect(() => {
    if (resetKey) api.current?.reset();
  }, [resetKey]);

  return <div ref={host} className="m3-canvas" />;
}
