import * as THREE from "three";
import "./style.css";
import { type Story, type Town, type World, clamp } from "./common.ts";
import { find } from "./find.ts";
import { chart, drawBits, drawStatic, says } from "./flat.ts";
import { landing } from "./land.ts";
import { measure } from "./measure.ts";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const json = async <T>(name: string) => (await (await fetch(`data/${name}`)).json()) as T;

const [story, town, grid] = await Promise.all([
  json<Story>("story.json"), json<Town>("town.json"),
  fetch("data/landscape.bin").then(async (r) => new Float32Array(await r.arrayBuffer())),
  document.fonts.load('750 20px "Bricolage Grotesque Variable"'),
]);

/** Without 3D the page keeps its words, the bits and the chart. */
function start() {
  try {
    const renderer = new THREE.WebGLRenderer({ canvas: $("space"), antialias: true });
    renderer.shadowMap.enabled = true;
    renderer.setScissorTest(true);
    return renderer;
  } catch {
    document.documentElement.classList.add("no-space");
    return null;
  }
}
const renderer = start();

// Only the picture on screen is made, and the next one a little before it is needed.
const makers: Record<string, () => World> = {
  find: () => find(story, grid, $("peaks")),
  measure: () => measure(story, $("ranges")),
  land: () => landing(story, town, $("roof")),
};
const worlds = new Map<string, World>();
const speak = says($("says"), story);
chart($("chart"));

let width = 0, height = 0;
function draw() {
  const canvas = $("space");
  if (canvas.clientWidth !== width || canvas.clientHeight !== height) {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    renderer?.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer?.setSize(width, height, false);
    chart($("chart"));
  }
  for (const section of document.querySelectorAll<HTMLElement>("section:not(.plain)")) {
    const box = section.getBoundingClientRect(), stage = section.firstElementChild!.getBoundingClientRect();
    if (box.bottom < -height || box.top > 2 * height) continue;
    const progress = clamp(-box.top / Math.max(box.height - stage.height, 1));
    const seen = stage.bottom > 0 && stage.top < innerHeight;
    if (section.id === "static" && seen) drawStatic($("line"), story, progress);
    if (section.id === "read" && seen) drawBits($("bits"), story, progress), speak(progress);
    const make = makers[section.id];
    if (!make || !renderer) continue;
    let world = worlds.get(section.id);
    if (!world) worlds.set(section.id, (world = make()));
    if (!seen) continue;
    const { camera, scene } = world;
    camera.aspect = stage.width / stage.height;
    camera.updateProjectionMatrix();
    world.show(progress, stage.width, stage.height);
    camera.updateMatrixWorld();
    const y = height - stage.bottom;
    renderer.setViewport(stage.left, y, stage.width, stage.height);
    renderer.setScissor(stage.left, y, stage.width, stage.height);
    renderer.render(scene, camera);
  }
}

let asked = false;
const ask = () => {
  if (asked) return;
  asked = true;
  requestAnimationFrame(() => ((asked = false), draw()));
};
addEventListener("scroll", ask, { passive: true });
addEventListener("resize", ask);
draw();
ask();
Object.assign(window, { nsoromma: { draw } });
