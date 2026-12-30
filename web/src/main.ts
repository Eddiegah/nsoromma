import * as THREE from "three";
import "./style.css";
import { type Play, type Story, type Town, type World, clamp } from "./common.ts";
import { find } from "./find.ts";
import { chart, drawBits, drawStatic, says } from "./flat.ts";
import { landing } from "./land.ts";
import { measure } from "./measure.ts";
import { playground } from "./playground.ts";
import { circles, eight, slider } from "./toys.ts";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const json = async <T>(name: string) => (await (await fetch(`data/${name}`)).json()) as T;

const [story, town, play, grid] = await Promise.all([
  json<Story>("story.json"), json<Town>("town.json"), json<Play>("play.json"),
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
  measure: () => measure(story, $("ranges"), () => ask()),
  land: () => landing(story, town, $("roof"), shown),
};
let asked = false, width = 0, height = 0;
const shown = playground(play, town, () => ask());
const worlds = new Map<string, World>();
const speak = says($("says"), story);
chart($("chart"));
const toys = [circles(), slider(), eight(story)];

function draw() {
  const canvas = $("space");
  if (canvas.clientWidth !== width || canvas.clientHeight !== height) {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    renderer?.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer?.setSize(width, height, false);
    chart($("chart"));
    for (const toy of toys) toy();
  }
  let more = false;
  const line = $("line").getBoundingClientRect();
  if (line.bottom > 0) drawStatic($("line"), story, clamp(scrollY / height));
  mark();
  for (const section of document.querySelectorAll<HTMLElement>("section[style]")) {
    const box = section.getBoundingClientRect(), stage = section.firstElementChild!.getBoundingClientRect();
    if (box.bottom < -height || box.top > 2 * height) continue;
    const progress = clamp(-box.top / Math.max(box.height - stage.height, 1));
    const seen = stage.bottom > 0 && stage.top < innerHeight;
    if (section.id === "read" && seen) drawBits($("bits"), story, progress), speak(progress);
    const make = makers[section.id];
    if (!make || !renderer) continue;
    let world = worlds.get(section.id);
    if (!world) worlds.set(section.id, (world = make()));
    if (!seen) continue;
    const { camera, scene } = world;
    camera.aspect = stage.width / stage.height;
    camera.updateProjectionMatrix();
    more = world.show(progress, stage.width, stage.height) === true || more;
    camera.updateMatrixWorld();
    const y = height - stage.bottom;
    renderer.setViewport(stage.left, y, stage.width, stage.height);
    renderer.setScissor(stage.left, y, stage.width, stage.height);
    renderer.render(scene, camera);
  }
  if (more) ask();
}

/** Shows in the list of steps where the reader is. */
const links = [...document.querySelectorAll<HTMLAnchorElement>("#steps a")];
function mark() {
  const tops = links.map((a) => $(a.hash.slice(1)).getBoundingClientRect().top);
  const at = tops.filter((t) => t < innerHeight / 2).length - 1, over = $("ask").getBoundingClientRect().top < innerHeight / 2;
  $("steps").hidden = at < 0 || over;
  links.forEach((a, k) => (k === at ? a.setAttribute("aria-current", "step") : a.removeAttribute("aria-current")));
}

// Drag sideways to turn a picture. Up and down stays with the page.
for (const stage of document.querySelectorAll<HTMLElement>(".space .stage")) {
  let from: number | null = null;
  stage.addEventListener("pointerdown", (e) => {
    if ((e.target as HTMLElement).closest("button, input, a, label")) return;
    from = e.clientX;
    stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener("pointermove", (e) => {
    const world = worlds.get(stage.parentElement!.id);
    if (from === null || !world) return;
    world.yaw -= (e.clientX - from) * 0.006;
    from = e.clientX;
    ask();
  });
  for (const end of ["pointerup", "pointercancel"] as const) stage.addEventListener(end, () => (from = null));
}

function ask() {
  if (asked) return;
  asked = true;
  requestAnimationFrame(() => ((asked = false), draw()));
}
addEventListener("scroll", ask, { passive: true });
addEventListener("resize", ask);
draw();
ask();
Object.assign(window, { nsoromma: { draw } });
