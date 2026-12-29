// The town, and every answer of the receiver on it. Lengths are metres, east is x and north is -z.
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { CORAL, INK, Labels, SAND, STAR, type Story, type Town, type World, ease, mix, sun } from "./common.ts";

const pairs = (line: number[], from = 0) => {
  const out: THREE.Vector2[] = [];
  for (let k = from; k + 1 < line.length; k += 2) out.push(new THREE.Vector2(line[k]! / 10, line[k + 1]! / 10));
  return out;
};

function flat(shapes: THREE.Vector2[][], y: number, color: number) {
  const parts = shapes.filter((s) => s.length > 2).map((s) => new THREE.ShapeGeometry(new THREE.Shape(s)));
  const mesh = new THREE.Mesh(mergeGeometries(parts).rotateX(-Math.PI / 2).translate(0, y, 0), new THREE.MeshStandardMaterial({ color, roughness: 1 }));
  mesh.receiveShadow = true;
  return mesh;
}

function ribbons(lines: { line: THREE.Vector2[]; width: number }[], y: number, color: number) {
  const points: number[] = [];
  const add = (...v: number[]) => { for (let k = 0; k < v.length; k += 2) points.push(v[k]!, y, -v[k + 1]!); };
  for (const { line, width } of lines) {
    const w = width / 2;
    line.forEach((a, k) => {
      for (let i = 0; i < 8; i++) {  // a round joint
        const p = (i / 8) * 2 * Math.PI, q = ((i + 1) / 8) * 2 * Math.PI;
        add(a.x, a.y, a.x + w * Math.cos(p), a.y + w * Math.sin(p), a.x + w * Math.cos(q), a.y + w * Math.sin(q));
      }
      const b = line[k + 1];
      if (!b) return;
      const n = new THREE.Vector2(a.y - b.y, b.x - a.x).normalize().multiplyScalar(w);
      add(a.x - n.x, a.y - n.y, b.x - n.x, b.y - n.y, b.x + n.x, b.y + n.y);
      add(a.x - n.x, a.y - n.y, b.x + n.x, b.y + n.y, a.x + n.x, a.y + n.y);
    });
  }
  const g = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
  g.computeVertexNormals();
  const mesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color, roughness: 1 }));
  mesh.receiveShadow = true;
  return mesh;
}

const GUESS = 8, ROOF = 13;

export function landing(story: Story, town: Town, box: HTMLElement): World {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(SAND);
  scene.fog = new THREE.Fog(SAND, 2600, 4200);
  const camera = new THREE.PerspectiveCamera(32, 1, 2, 9000);
  const light = sun(scene, 2.8, -260, 420, 240, 0xd8c8a8);
  light.castShadow = true;
  light.shadow.mapSize.set(4096, 4096);
  light.shadow.bias = -0.0006;
  light.shadow.normalBias = 0.5;

  const ground = new THREE.Mesh(new THREE.PlaneGeometry(20000, 20000).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({ color: SAND, roughness: 1 }));
  ground.position.y = -0.6;
  ground.receiveShadow = true;
  scene.add(ground);
  const shore = town.coast.map((l) => pairs(l)).sort((a, b) => a[0]!.x - b[0]!.x).flat();
  if (shore.length > 2) {
    const first = shore[0]!, last = shore.at(-1)!;
    scene.add(flat([[...shore, new THREE.Vector2(last.x + 6000, last.y), new THREE.Vector2(last.x + 6000, -9000), new THREE.Vector2(first.x - 6000, -9000), new THREE.Vector2(first.x - 6000, first.y)]], 0.2, 0x7cc4f5));
  }
  scene.add(flat(town.green.map((l) => pairs(l)), 0.4, 0xb9dc9a), flat(town.water.map((l) => pairs(l)), 0.7, 0x7cc4f5));
  scene.add(ribbons(town.roads.map((l) => ({ width: l[0]! + 1, line: pairs(l, 1) })), 1, 0xd9c7a6));
  scene.add(ribbons(town.rails.map((l) => ({ width: 3, line: pairs(l) })), 1.3, 0x8d7f6b));

  const house = (line: number[], height: number) =>
    new THREE.ExtrudeGeometry(new THREE.Shape(pairs(line, 2)), { depth: height, bevelEnabled: false }).rotateX(-Math.PI / 2);
  const plain = town.houses.filter((h) => !h[1]).map((h) => house(h, (h[0] || GUESS * 10) / 10));
  const houses = new THREE.Mesh(mergeGeometries(plain), new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.9 }));
  const mark = new THREE.Mesh(house(town.houses.find((h) => h[1])!, ROOF), new THREE.MeshStandardMaterial({ color: STAR, roughness: 0.6 }));
  for (const m of [houses, mark]) m.castShadow = m.receiveShadow = true;
  scene.add(houses, mark);

  // Small discs lie on the roof. The heights of the answers are less sure and are not drawn.
  const dots = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.42, 0.42, 0.35, 20), new THREE.MeshStandardMaterial({ color: CORAL, roughness: 0.5 }), story.answers.length);
  dots.castShadow = true;
  dots.frustumCulled = false;
  scene.add(dots);
  const mean = new THREE.Mesh(new THREE.ConeGeometry(2.4, 7, 40).rotateX(Math.PI).translate(0, 3.5, 0), new THREE.MeshStandardMaterial({ color: INK, roughness: 0.4 }));
  mean.castShadow = true;
  scene.add(mean);

  const move = new THREE.Matrix4(), labels = new Labels(box), tip = new THREE.Vector3(0, ROOF + 10, 0), wall = new THREE.Vector3(2, ROOF, -26);
  const text = document.querySelector("#landing")!, title = document.querySelector("#landed")!;
  return {
    scene, camera,
    show(progress, width, height) {
      const tall = width < height, down = ease(progress, 0, 0.62), n = story.answers.length;
      const far = Math.exp(mix(Math.log(3000), Math.log(tall ? 215 : 150), down));
      const turn = mix(0.1, -0.55, ease(progress, 0.05, 1)), tilt = mix(1.35, 0.72, ease(progress, 0.15, 0.75));
      camera.position.set(Math.sin(turn) * Math.cos(tilt) * far, Math.sin(tilt) * far, Math.cos(turn) * Math.cos(tilt) * far);
      const aside = tall ? 0 : far * 0.13;
      camera.lookAt(-Math.cos(turn) * aside, tall ? far * 0.05 : 8 * down, Math.sin(turn) * aside);
      const reach = Math.min(far * 1.3, 1500), s = light.shadow.camera;
      Object.assign(s, { left: -reach, right: reach, top: reach, bottom: -reach, near: 10, far: 6000 });
      light.position.set(-260, 420, 240).multiplyScalar(Math.max(reach / 330, 1));
      s.updateProjectionMatrix();

      const shown = Math.round(ease(progress, 0.6, 0.88) * n);
      story.answers.forEach(([x, y], k) => {
        const fall = (1 - ease(progress, 0.57 + (k / n) * 0.28, 0.6 + (k / n) * 0.28)) * 60;
        dots.setMatrixAt(k, move.makeScale(1, 1, 1).setPosition(x!, k <= shown ? ROOF + 0.2 + fall : -50, -y!));
      });
      dots.instanceMatrix.needsUpdate = true;
      const end = ease(progress, 0.86, 0.94);
      mean.position.y = ROOF + mix(90, 0.6, end);
      mean.visible = progress > 0.86;
      labels.put("roof", "41.274835 N, 1.987695 E", tip, this, width, height, end > 0.9 ? 1 : 0, 0.8);
      labels.put("name", "CTTC", wall, this, width, height, ease(progress, 0.3, 0.36) * (1 - ease(progress, 0.8, 0.84)), 0.9);
      const done = progress > 0.88;
      title.textContent = done ? "On the right roof." : "Castelldefels, Spain.";
      text.textContent = done
        ? "All 197 answers lie on the building of CTTC, the research centre that made the recording. The receiver has no map. It only had the static."
        : shown ? `${shown} of 197 answers, one every half second.` : "The seven distances meet in a town on the coast, south of Barcelona.";
    },
  };
}
