// The Earth, the seven satellites where their own messages put them, and the distances.
import * as THREE from "three";
import { feature } from "topojson-client";
import type { Topology } from "topojson-specification";
import land from "world-atlas/land-50m.json";
import { CORAL, INK, Labels, SKY, STAR, type Story, type World, ease, mix, sun } from "./common.ts";

const EARTH = 6371000;
/** The axes of the specification have north on z. Here it is y. One unit is the radius of the Earth. */
const turned = ([x, y, z]: number[], unit = EARTH) => new THREE.Vector3(x! / unit, z! / unit, -y! / unit);

export function onMap(latitude: number, longitude: number) {
  const a = THREE.MathUtils.degToRad(latitude), b = THREE.MathUtils.degToRad(longitude);
  return new THREE.Vector3(Math.cos(a) * Math.cos(b), Math.sin(a), -Math.cos(a) * Math.sin(b));
}

function earth() {
  const w = 4096, h = 2048, canvas = Object.assign(document.createElement("canvas"), { width: w, height: h });
  const c = canvas.getContext("2d")!;
  c.fillStyle = "#1f3fe0";
  c.fillRect(0, 0, w, h);
  c.fillStyle = "#fff6e2";
  const world = feature(land as unknown as Topology, (land as unknown as Topology).objects["land"]!);
  const shapes = "features" in world ? world.features : [world];
  c.beginPath();
  for (const s of shapes) {
    const g = s.geometry;
    const parts = g.type === "MultiPolygon" ? g.coordinates : g.type === "Polygon" ? [g.coordinates] : [];
    for (const ring of parts.flat()) {
      // Eastern Russia lies on both edges of the map. Follow the coast over the edge, and draw it once on each side.
      let turns = 0;
      const line = ring.map(([lon, lat], k) => {
        const jump = k ? lon! - ring[k - 1]![0]! : 0;
        turns += jump > 180 ? -1 : jump < -180 ? 1 : 0;
        return [lon! / 360 + 0.5 + turns, 0.5 - lat! / 180] as const;
      });
      for (const side of turns || line.some(([u]) => u < 0 || u > 1) ? [-1, 0, 1] : [0])
        line.forEach(([u, v], k) => c[k ? "lineTo" : "moveTo"]((u + side) * w, v * h));
    }
  }
  c.fill();
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  return new THREE.Mesh(new THREE.SphereGeometry(1, 128, 64), new THREE.MeshStandardMaterial({ map: texture, roughness: 0.6 }));
}

function satellite() {
  const group = new THREE.Group(), gold = new THREE.MeshStandardMaterial({ color: STAR, roughness: 0.35 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x1f3fe0, roughness: 0.3 });
  const body = new THREE.Mesh(new THREE.BoxGeometry(0.13, 0.13, 0.17), gold);
  const dish = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.04, 24).rotateX(Math.PI / 2).translate(0, 0, 0.1), dark);
  group.add(body, dish);
  for (const side of [-1, 1]) group.add(new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.12, 0.012).translate(side * 0.21, 0, 0), dark));
  return group;
}

export function measure(story: Story, box: HTMLElement, changed: () => void): World {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(SKY);
  const camera = new THREE.PerspectiveCamera(32, 1, 0.01, 60);
  const home = onMap(41.274835, 1.987695);
  sun(scene, 2.6, home.x * 5 + 3, 8, home.z * 5 + 5, 0x88a8d8);
  scene.add(earth());
  const pin = new THREE.Mesh(new THREE.SphereGeometry(0.028, 24, 16), new THREE.MeshStandardMaterial({ color: CORAL, roughness: 0.4 }));
  pin.position.copy(home);
  scene.add(pin);

  const up = new THREE.Vector3(0, 1, 0), card = document.querySelector("#card")!;
  let chosen = "";
  const labels = new Labels(box, (key) => {
    const s = story.sky.find((q) => `${q.satellite}` === key)!, late = s.distance / 299.792458;
    const where = s.elevation > 60 ? "high overhead" : s.elevation > 30 ? "halfway up the sky" : "low above the horizon";
    chosen = key;
    card.textContent = `Satellite ${key} was ${where}. Its call needed ${late.toFixed(1)} thousandths of a second, so it was ${s.distance.toLocaleString("en")} km away.`;
    changed();
  });
  const order = [...story.sky].sort((a, b) => a.distance - b.distance);
  const white = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true });
  const words = box.parentElement!.querySelector<HTMLElement>(".copy")!;
  const all = order.map((s) => {
    const place = turned(s.place), model = satellite();
    model.position.copy(place);
    model.lookAt(0, 0, 0);
    const path = new THREE.CatmullRomCurve3(s.path.map((p) => turned(p, EARTH / 1000)));
    const trail = new THREE.Mesh(new THREE.TubeGeometry(path, 90, 0.007, 6), white);
    const ray = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 1, 10).translate(0, 0.5, 0), new THREE.MeshBasicMaterial({ color: INK }));
    ray.position.copy(place);
    ray.quaternion.setFromUnitVectors(up, home.clone().sub(place).normalize());
    scene.add(model, trail, ray);
    return { s, model, place, ray, length: home.distanceTo(place), middle: place.clone().lerp(home, 0.34) };
  });

  const side = new THREE.Vector3().crossVectors(up, home).normalize(), look = new THREE.Vector3(), from = new THREE.Vector3();
  return {
    scene, camera, yaw: 0,
    show(progress, width, height) {
      const dive = ease(progress, 0.76, 1), tall = width < height;
      const far = tall ? 21 : 14, turn = mix(0.75, 0.35, ease(progress, 0, 0.76)) + this.yaw * (1 - dive);
      from.copy(home).applyAxisAngle(up, turn).multiplyScalar(far).addScaledVector(up, 1.5);
      // The way down is even in the logarithm of the distance, and the view turns to Spain on the way.
      const away = from.distanceTo(home), close = away * (0.5 / away) ** dive, left = (1 - dive) * (close / away);
      const above = home.clone().addScaledVector(up, -0.12).normalize();
      camera.position.copy(from).sub(home).normalize().lerp(above, dive).normalize().multiplyScalar(close).add(home);
      look.copy(home).multiplyScalar(mix(1, 1.6, left)).addScaledVector(side, tall ? 0 : -1.9 * left - 0.05 * dive);
      look.addScaledVector(up, (tall ? 0.6 : -0.55) * left);
      camera.up.copy(up);
      camera.lookAt(look);
      const thin = close / away;
      white.opacity = 1 - ease(progress, 0.76, 0.84);
      words.style.opacity = String(1 - ease(progress, 0.78, 0.86));
      all.forEach(({ s, model, ray, length, middle }, k) => {
        const grown = ease(progress, 0.06 + k * 0.075, 0.17 + k * 0.075);
        ray.scale.set(thin, Math.max(length * grown, 1e-4), thin);
        ray.visible = grown > 0;
        model.scale.setScalar(chosen === `${s.satellite}` ? 1.7 : 1);
        labels.put(`${s.satellite}`, `${s.distance.toLocaleString("en")} km`, middle, this, width, height, grown > 0.6 ? 1 - ease(progress, 0.74, 0.8) : 0, 0);
      });
      pin.scale.setScalar((tall ? 2.4 : 2) * (close / away) ** 0.8);
    },
  };
}
