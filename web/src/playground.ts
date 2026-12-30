// The last step: the reader takes satellites away, makes one lie or adds noise. Every answer shown was really given by
// the receiver, for the recording changed in this way.
import type { Play, Town } from "./common.ts";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

export interface Shown { at: number[][] | null }  // null: all answers of the untouched recording

export function playground(play: Play, town: Town, changed: () => void): Shown {
  const names = [1, 11, 13, 17, 20, 23, 32], state = new Map(names.map((n) => [n, "on"]));
  const shown: Shown = { at: null }, noise = $<HTMLInputElement>("noise"), says = $("play-says");
  const outline = town.houses.find((h) => h[1])!.slice(2);
  const inside = ([x, y]: number[]) => {
    let odd = false;
    for (let k = 0, j = outline.length - 2; k < outline.length; j = k, k += 2) {
      const ax = outline[k]!, ay = outline[k + 1]!, bx = outline[j]!, by = outline[j + 1]!;
      if (ay > y! !== by > y! && x! < ax + ((y! - ay) / (by - ay)) * (bx - ax)) odd = !odd;
    }
    return odd;
  };
  const metres = (at: number[][]) => {
    const far = at.map(([x, y]) => Math.hypot(x!, y!) / 10).sort((a, b) => a - b)[Math.floor(at.length / 2)]!;
    return far < 10 ? far.toFixed(1) : far < 1000 ? `${Math.round(far)}` : `${(Math.round(far / 100) * 100).toLocaleString("en")}`;
  };
  const where = (at: number[][]) => `Half of the answers are within ${metres(at)} metres of the usual place, and ${at.filter(inside).length} of ${at.length} are on the building.`;

  const buttons = names.map((n) => {
    const b = $("crew").appendChild(document.createElement("button"));
    b.addEventListener("click", () => {
      noise.value = "0";
      const now = state.get(n)!;
      if (now === "on") for (const [k, v] of state) if (v === "lies") state.set(k, "on");  // one liar at most
      state.set(n, now === "on" ? "lies" : now === "lies" ? "off" : "on");
      update();
    });
    return b;
  });

  function update() {
    const level = play.noise[+noise.value]!;
    if (level.added) for (const n of names) state.set(n, "on");
    buttons.forEach((b, k) => {
      const s = state.get(names[k]!)!;
      b.dataset["state"] = s;
      b.innerHTML = `${names[k]}<small>${s}</small>`;
      b.setAttribute("aria-label", `Satellite ${names[k]} ${s}. Press to change`);
    });
    $("noise-out").textContent = level.added ? `${Math.round(10 ** (level.added / 10))} times the usual noise` : "none";
    const used = names.filter((n) => state.get(n) !== "off"), liar = names.find((n) => state.get(n) === "lies");
    if (level.added) {
      shown.at = level.at;
      says.textContent = level.at.length ? `It still hears ${level.read} satellites. ${where(level.at)}` : `It hears only ${level.read} satellites now. That is not enough, so it gives no answer.`;
    } else if (used.length < 4) {
      shown.at = [];
      says.textContent = `${used.length} satellites are not enough for a place, a height and the time. It gives no answer.`;
    } else {
      const { at, refused } = play.satellites[used.join(",") + (liar ? `-${liar}` : "")]!;
      shown.at = !liar && used.length === 7 ? null : at;
      if (!at.length) says.textContent = `Satellite ${liar} is 300 metres wrong. With five satellites the receiver notices that something does not fit, but not which one is wrong. So it says nothing.`;
      else if (liar && refused.length === 1 && refused[0] === liar) says.textContent = `Satellite ${liar} is 300 metres wrong. It does not fit the others, so the receiver leaves it out. ${where(at)}`;
      else if (liar) says.textContent = `Satellite ${liar} is 300 metres wrong, and ${used.length === 4 ? "with four satellites nobody can notice" : refused.length ? "here the receiver does not always blame the right one" : "here it is not always noticed"}. ${where(at)}`;
      else says.textContent = used.length === 7 ? "All seven are on. Tap a satellite once to make it lie by 300 metres, and again to switch it off." : `${used.length} satellites. ${where(at)}`;
    }
    changed();
  }
  noise.addEventListener("input", update);
  update();
  return shown;
}
