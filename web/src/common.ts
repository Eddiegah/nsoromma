import * as THREE from "three";

export const INK = 0x14110f, STAR = 0xffc400, BLUE = 0x1f3fe0, CORAL = 0xff5a3c, SKY = 0xa9dcff, SAND = 0xf2e6d0;

export interface Satellite {
  satellite: number; strength: number; place: number[]; path: number[][];
  elevation: number; azimuth: number; distance: number; frequency: number;
}
export interface Story {
  columns: number; moments: number[]; found: number[]; static: number[]; sky: Satellite[]; answers: number[][];
  bits: { satellite: number; i: number[]; q: number[]; bits: string; words: string[]; time: number; week: number };
}
export interface Play {
  satellites: Record<string, { at: number[][]; refused: number[] }>;
  noise: { added: number; read: number; at: number[][] }[];
}
export interface Town {
  roads: number[][]; houses: number[][]; green: number[][]; water: number[][]; rails: number[][]; coast: number[][];
}

/** One picture in space. `show` gets how far the reader has come through the section, from 0 to 1. */
export interface World {
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  /** How far the reader has turned the picture, in radians. */
  yaw: number;
  /** True while something still moves, so that another frame is needed. */
  show(progress: number, width: number, height: number): boolean | void;
}

export const clamp = (x: number, low = 0, high = 1) => Math.min(Math.max(x, low), high);
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;
/** 0 before `from`, 1 after `to`, smooth in between. */
export const ease = (x: number, from: number, to: number) => {
  const t = clamp((x - from) / (to - from));
  return t * t * (3 - 2 * t);
};

/** Words that stay beside a point in space. */
export class Labels {
  private spans = new Map<string, HTMLElement>();
  private v = new THREE.Vector3();
  constructor(private box: HTMLElement, private tap?: (key: string) => void) {}

  put(key: string, text: string, at: THREE.Vector3, world: World, width: number, height: number, seen: number, lift = 0.5) {
    let span = this.spans.get(key);
    if (!span) {
      this.spans.set(key, (span = this.box.appendChild(document.createElement(this.tap ? "button" : "span"))));
      span.addEventListener("click", () => this.tap?.(key));
    }
    if (span.textContent !== text) span.textContent = text;
    world.camera.updateMatrixWorld();
    this.v.copy(at).project(world.camera);
    const x = (this.v.x / 2 + 0.5) * width, y = (0.5 - this.v.y / 2) * height;
    const inside = this.v.z < 1 && x > 0 && x < width && y > 0 && y < height;
    span.style.opacity = String(inside ? seen : 0);
    span.style.visibility = inside && seen > 0.05 ? "visible" : "hidden";
    const half = span.offsetWidth / 2;
    const left = clamp(x, half + 8, Math.max(width - half - 8, half + 8));
    span.style.transform = `translate(${left.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,${-100 * lift - 50}%)`;
  }
}

export function sun(scene: THREE.Scene, strength: number, x: number, y: number, z: number, ground: number) {
  const light = new THREE.DirectionalLight(0xffffff, strength);
  light.position.set(x, y, z);
  scene.add(light, light.target, new THREE.HemisphereLight(0xffffff, ground, 1.6));
  return light;
}
