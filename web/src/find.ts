// The landscape of the search: 32 codes, 64 columns over one code, and more and more milliseconds.
import * as THREE from "three";
import { BLUE, Labels, STAR, type Story, type World, clamp, ease, mix, sun } from "./common.ts";

const HIGH = 0.3;  // height of one times the average noise

export function find(story: Story, grid: Float32Array, box: HTMLElement): World {
  const rows = 32, columns = story.columns, moments = story.moments;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(BLUE);
  const camera = new THREE.PerspectiveCamera(30, 1, 1, 400);
  const light = sun(scene, 3.2, -30, 40, 26, 0x2038c0);
  light.castShadow = true;
  light.shadow.mapSize.set(2048, 2048);
  Object.assign(light.shadow.camera, { left: -45, right: 45, top: 40, bottom: -30, near: 1, far: 130 });
  light.shadow.bias = -0.0008;
  light.shadow.normalBias = 0.06;

  const wide = 0.86, deep = 1.05;
  const shape = new THREE.BoxGeometry(wide * 0.94, 1, deep * 0.72).translate(0, 0.5, 0);
  const bars = new THREE.InstancedMesh(shape, new THREE.MeshStandardMaterial({ roughness: 0.55 }), rows * columns);
  bars.castShadow = bars.receiveShadow = true;
  bars.frustumCulled = false;
  scene.add(bars);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(400, 400).rotateX(-Math.PI / 2),
    new THREE.ShadowMaterial({ color: 0x0a1a80, opacity: 0.45 }));
  floor.receiveShadow = true;
  scene.add(floor);

  const at = (m: number, r: number, c: number) => grid[(m * rows + r) * columns + c]!;
  const x = (c: number) => (c - (columns - 1) / 2) * wide, z = (r: number) => (r - (rows - 1) / 2) * deep;
  const quiet = new THREE.Color(0x5f7dff), loud = new THREE.Color(STAR), color = new THREE.Color();
  const move = new THREE.Matrix4(), tip = new THREE.Vector3(), labels = new Labels(box);
  const heard = document.querySelector("#heard")!, count = document.querySelector("#count")!;
  let last = -1;

  return {
    scene, camera, yaw: 0,
    show(progress, width, height) {
      const step = clamp((progress - 0.08) / 0.8) * (moments.length - 1);
      const m = Math.min(Math.floor(step), moments.length - 2), t = step - m;
      const value = (r: number, c: number) => mix(at(m, r, c), at(m + 1, r, c), t);
      const best = Array.from({ length: rows }, (_, r) => {
        let top = 0, where = 0;
        for (let c = 0; c < columns; c++) if (value(r, c) > top) (top = value(r, c)), (where = c);
        return { top, where };
      });
      const noise = Math.max(...best.filter((_, r) => !story.found.includes(r + 1)).map((b) => b.top));
      if (step !== last) {
        for (let r = 0; r < rows; r++)
          for (let c = 0; c < columns; c++) {
            const v = value(r, c), k = r * columns + c;
            bars.setMatrixAt(k, move.makeScale(1, v * HIGH, 1).setPosition(x(c), 0, z(r)));
            const own = story.found.includes(r + 1) && v > noise;
            bars.setColorAt(k, color.copy(quiet).lerp(loud, own ? clamp((v / noise - 1) * 6) : 0));
          }
        bars.instanceMatrix.needsUpdate = true;
        bars.instanceColor!.needsUpdate = true;
        last = step;
      }
      const turn = mix(-0.62, 0.3, ease(progress, 0, 1)) + this.yaw, tall = width < height;
      const far = tall ? 235 : 96;
      camera.position.set(Math.sin(turn) * far, far * mix(0.5, 0.34, progress), Math.cos(turn) * far);
      const aside = tall ? 0 : -9;
      camera.lookAt(Math.cos(turn) * aside, tall ? 6 : 10, -Math.sin(turn) * aside);
      const ms = moments[m]! * (moments[m + 1]! / moments[m]!) ** t;
      heard.textContent = ms < 1 ? ms.toFixed(2) : ms < 9.95 ? ms.toFixed(1) : ms.toFixed(0);
      let seen = 0;
      for (const s of story.found) {
        const b = best[s - 1]!, over = b.top / noise;
        if (over > 1) seen++;
        tip.set(x(b.where), b.top * HIGH, z(s - 1));
        labels.put(`${s}`, `${s}`, tip, this, width, height, clamp((over - 1.02) * 8), 0.6);
      }
      count.textContent = `${seen}`;
    },
  };
}
