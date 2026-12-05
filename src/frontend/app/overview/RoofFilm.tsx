"use client";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { createRoofFilmModel } from "./roofFilmModel";
import styles from "./overview.module.css";

const DURATION = 10;

type Shot = {
  time: number;
  camera: [number, number, number];
  target: [number, number, number];
};

const shots: Shot[] = [
  { time: 0, camera: [150, 250, 342], target: [0, -5, -8] },
  { time: 1.15, camera: [137, 223, 302], target: [0, 4, -1] },
  { time: 2.8, camera: [90, 144, 218], target: [0, 10, 11] },
  { time: 4.35, camera: [49, 66, 155], target: [0, 11, 22] },
  { time: 6.55, camera: [18, 33, 127], target: [0, 10, 24] },
  { time: 7.4, camera: [31, 48, 139], target: [0, 11, 19] },
  { time: 8.75, camera: [104, 163, 241], target: [0, 5, 3] },
  { time: 10, camera: [150, 250, 342], target: [0, -5, -8] },
];

function easing(start: number, end: number, time: number) {
  const t = THREE.MathUtils.clamp((time - start) / (end - start), 0, 1);
  return t * t * (3 - 2 * t);
}

// Time-weighted tangents keep the camera moving through the intermediate shots.
function sampleShot(out: THREE.Vector3, key: "camera" | "target", index: number, time: number) {
  const from = shots[index - 1];
  const to = shots[index];
  const before = shots[index - 2];
  const after = shots[index + 1];
  const duration = to.time - from.time;
  const t = THREE.MathUtils.clamp((time - from.time) / duration, 0, 1);
  const t2 = t * t;
  const t3 = t2 * t;
  for (let axis = 0; axis < 3; axis++) {
    const start = from[key][axis];
    const end = to[key][axis];
    const inTangent = before ? (end - before[key][axis]) * duration / (to.time - before.time) : 0;
    const outTangent = after ? (after[key][axis] - start) * duration / (after.time - from.time) : 0;
    out.setComponent(axis,
      (2 * t3 - 3 * t2 + 1) * start + (t3 - 2 * t2 + t) * inTangent
      + (-2 * t3 + 3 * t2) * end + (t3 - t2) * outTangent,
    );
  }
}

function contactShadow() {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 128;
  const context = canvas.getContext("2d")!;
  const falloff = context.createRadialGradient(64, 64, 12, 64, 64, 64);
  falloff.addColorStop(0, "rgba(27,45,60,0.46)");
  falloff.addColorStop(.56, "rgba(27,45,60,0.21)");
  falloff.addColorStop(1, "rgba(27,45,60,0)");
  context.fillStyle = falloff;
  context.fillRect(0, 0, 128, 128);
  const texture = new THREE.CanvasTexture(canvas);
  const material = new THREE.MeshBasicMaterial({ map: texture, transparent: true, depthWrite: false, toneMapped: false });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(420, 300), material);
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.set(2, -54, 1);
  return { mesh, dispose: () => { texture.dispose(); material.dispose(); mesh.geometry.dispose(); } };
}

export default function RoofFilm() {
  const host = useRef<HTMLDivElement>(null);
  const [fallback, setFallback] = useState(false);

  useEffect(() => {
    const frame = host.current;
    if (!frame) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      setFallback(true);
      return;
    }
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.13;
    renderer.setClearColor(0x000000, 0);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.8));
    const canvas = renderer.domElement;
    canvas.dataset.testid = "roof-film-canvas";
    canvas.setAttribute("aria-hidden", "true");
    frame.append(canvas);

    const model = createRoofFilmModel();
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(32, 1, .5, 1800);
    const shadow = contactShadow();
    scene.add(model.roof, shadow.mesh);
    const studio = new RoomEnvironment();
    const pmrem = new THREE.PMREMGenerator(renderer);
    const lighting = pmrem.fromScene(studio, 0.065);
    scene.environment = lighting.texture;
    scene.environmentIntensity = 0.83;
    studio.dispose();
    pmrem.dispose();
    scene.add(new THREE.HemisphereLight(0xe6f2ff, 0xafb3ae, 1.55));
    const key = new THREE.DirectionalLight(0xfff4df, 2.1);
    key.position.set(-130, 190, 130);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0xcfedf6, 0.8);
    rim.position.set(110, 60, -100);
    scene.add(rim);

    const grid = new THREE.GridHelper(640, 32, 0x718b9d, 0x9aafb8);
    grid.position.y = -54.2;
    grid.material.transparent = true;
    grid.material.depthWrite = false;
    scene.add(grid);

    let frameId = 0;
    let start = performance.now();
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const target = new THREE.Vector3();
    let phase = "";

    function paint(time: number) {
      const nextShot = shots.findIndex((shot) => shot.time > time);
      const index = nextShot > 0 ? nextShot : shots.length - 1;
      sampleShot(camera.position, "camera", index, time);
      sampleShot(target, "target", index, time);
      const fit = Math.max(1, 1.52 / camera.aspect);
      camera.position.sub(target).multiplyScalar(fit).add(target);
      camera.lookAt(target);

      const open = easing(2.7, 4.55, time) * (1 - easing(7.3, 9, time));
      const separate = easing(3.5, 4.8, time) * (1 - easing(5.2, 6.0, time));
      model.pose(open, separate);
      shadow.mesh.material.opacity = 1 - open * .6;
      grid.material.opacity = .26 * (1 - open * .75);

      const next = time < 1.1 ? "roof" : time < 3.7 ? "approach" : time < 7.3 ? "section" : "return";
      if (next !== phase) {
        phase = next;
        if (frame) frame.dataset.phase = phase;
      }
      renderer.render(scene, camera);
    }

    function animate(now: number) {
      paint(((now - start) / 1000) % DURATION);
      frameId = requestAnimationFrame(animate);
    }

    function resize() {
      if (!frame || !frame.clientWidth || !frame.clientHeight) return;
      renderer.setSize(frame.clientWidth, frame.clientHeight);
      camera.aspect = frame.clientWidth / frame.clientHeight;
      camera.updateProjectionMatrix();
      if (motion.matches) paint(6.15);
    }

    function restart() {
      cancelAnimationFrame(frameId);
      if (motion.matches) {
        paint(6.15);
      } else {
        start = performance.now();
        paint(0);
        frameId = requestAnimationFrame(animate);
      }
    }

    const observer = new ResizeObserver(resize);
    observer.observe(frame);
    motion.addEventListener("change", restart);
    resize();
    restart();

    return () => {
      motion.removeEventListener("change", restart);
      observer.disconnect();
      cancelAnimationFrame(frameId);
      model.dispose();
      shadow.dispose();
      grid.geometry.dispose();
      grid.material.dispose();
      lighting.dispose();
      renderer.dispose();
      canvas.remove();
    };
  }, []);

  return (
    <div className={styles.film} ref={host} role="img" aria-label="A 3D animation travels from a flat roof into its cross-section, revealing the roof layers, sleeves and threaded fasteners.">
      {fallback && <Image src="/overview/roof-cutaway.png" alt="Flat-roof cutaway showing blue sleeves and metal fasteners" width={1008} height={586} priority />}
    </div>
  );
}
