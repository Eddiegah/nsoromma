// The pictures without depth: the static, the bits and the chart.
import { type Story, ease } from "./common.ts";

function ready(canvas: HTMLCanvasElement) {
  const ratio = Math.min(devicePixelRatio, 2), w = canvas.clientWidth, h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
  }
  const c = canvas.getContext("2d")!;
  c.setTransform(ratio, 0, 0, ratio, 0, 0);
  c.clearRect(0, 0, w, h);
  return { c, w, h };
}

export function drawStatic(canvas: HTMLCanvasElement, story: Story, progress: number) {
  const { c, w, h } = ready(canvas), all = story.static;
  const count = w < 700 ? 150 : 300, first = Math.floor(progress * (all.length - count));
  const top = Math.max(...all.map(Math.abs)), middle = h * (w < 700 ? 0.62 : 0.66), high = h * 0.1;
  c.lineWidth = w < 700 ? 2.5 : 4;
  c.lineJoin = "round";
  c.strokeStyle = "#14110f";
  c.beginPath();
  for (let k = 0; k <= count; k++) c.lineTo((k / count) * w, middle - (all[first + k]! / top) * high);
  c.stroke();
}

export function drawBits(canvas: HTMLCanvasElement, story: Story, progress: number) {
  const { c, w, h } = ready(canvas), { i, bits } = story.bits;
  const shown = w < 700 ? 340 : 700;  // milliseconds
  const from = ease(progress, 0.3, 1) * (i.length - shown);
  const seen = from + ease(progress, 0, 0.3) * shown, middle = h * 0.42, high = h * 0.3, step = w / shown;
  for (let ms = Math.floor(from); ms < Math.min(seen, i.length); ms++) {
    const x = (ms - from) * step, v = i[ms]!;
    c.fillStyle = v > 0 ? "#14110f" : "#fff";
    c.fillRect(x, v > 0 ? middle - v * high : middle, step + 0.5, Math.abs(v) * high);
  }
  c.font = `750 ${w < 700 ? 15 : Math.min(step * 17, 26)}px "Bricolage Grotesque Variable"`;
  c.textAlign = "center";
  for (let b = 0; b * 20 < i.length; b++) {
    const x = (b * 20 + 10 - from) * step;
    if ((b + 1) * 20 > seen || x < 0 || x > w) continue;
    c.fillStyle = bits[b] === "1" ? "#fff" : "#14110f";
    c.fillText(bits[b]!, x, h * 0.93);
  }
  if (seen >= 160) {  // the mark at the beginning
    c.fillStyle = "#14110f";
    c.fillRect(-from * step + 4, h - 4, 160 * step - 8, 4);
  }
}

export function says(box: HTMLElement, story: Story) {
  const { time, week, bits } = story.bits, day = Math.floor(time / 86400), s = time % 86400;
  const clock = [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60].map((n) => `${n}`.padStart(2, "0")).join(":");
  // The number of the week begins again after 1024 of them. The recording is from the second round.
  const date = new Date(Date.UTC(1980, 0, 6 + (week + 1024) * 7 + day));
  const rows = [
    [bits.slice(0, 8), "the mark at the start of every message, here upside down"],
    [`${clock}`, `on the clock of GPS, ${date.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })}`],
    ["My orbit", "26 numbers that say where the satellite is and what its clock is worth"],
  ];
  box.replaceChildren(...rows.map(([a, b]) => {
    const row = document.createElement("div"), text = document.createElement("span");
    text.textContent = b!;
    row.append(a!, text);
    return row;
  }));
  return (progress: number) => [...box.children].forEach((row, k) => ((row as HTMLElement).style.opacity = progress > 0.28 + k * 0.18 ? "1" : "0"));
}

const NOISE = [[0, 1.7, 3.8], [3, 2.1, 4.9], [6, 2.6, 6.9], [9, 3.3, 9.2], [12, 4.6, 16], [14, 6, 17.4], [16, 14.4, 58], [18]];

export function chart(box: HTMLElement) {
  const tall = box.clientWidth < 700, w = tall ? 380 : 1100, h = tall ? 330 : 400, left = 46, right = tall ? 24 : 130, low = h - 46;
  const x = (d: number) => left + 14 + (d / 18) * (w - left - right - 28), y = (m: number) => low - (m / 60) * (low - 20);
  const line = (k: 1 | 2) => NOISE.filter((n) => n.length > 1).map((n) => `${x(n[0]!)},${y(n[k]!)}`).join(" ");
  const words = (a: number, b: number, text: string, more = "") => `<text x="${a}" y="${b}" ${more}>${text}</text>`;
  const grid = [0, 20, 40, 60].map((m) => `<path d="M${left} ${y(m)}H${w - right}" stroke="#14110f" stroke-opacity="${m ? 0.13 : 1}"/>` + words(left - 8, y(m) + 5, m === 60 ? "60 m" : `${m}`, 'text-anchor="end"')).join("");
  const dots = NOISE.map(([d, a, b]) => a === undefined
    ? `<path d="M${x(d!)} ${low}V20" stroke="#14110f" stroke-width="2" stroke-dasharray="2 7" stroke-linecap="round"/>${words(...(tall ? [0, 0] : [x(d!) + 12, 34]) as [number, number], "no answer", `font-weight="750"${tall ? ` text-anchor="end" transform="translate(${x(d!) + 18} 22) rotate(-90)"` : ""}`)}`
    : `<g><title>${d} dB of added noise: half of the answers within ${a} m, the worst ${b} m away</title><rect x="${x(d!) - 16}" y="20" width="32" height="${low - 20}" fill="transparent"/><circle cx="${x(d!)}" cy="${y(b!)}" r="6" fill="#ff5a3c" stroke="#fff" stroke-width="2"/><circle cx="${x(d!)}" cy="${y(a)}" r="6" fill="#1f3fe0" stroke="#fff" stroke-width="2"/></g>`).join("");
  const names = tall
    ? `<circle cx="${left + 10}" cy="60" r="6" fill="#ff5a3c"/>${words(left + 22, 65, "worst answer")}<circle cx="${left + 10}" cy="84" r="6" fill="#1f3fe0"/>${words(left + 22, 89, "median")}`
    : words(x(16) - 16, y(58) + 5, "worst answer", 'text-anchor="end" font-weight="750"') + words(x(16) + 16, y(14.4) + 5, "median", 'font-weight="750"');
  const ticks = NOISE.filter((_, k) => !tall || [0, 2, 4, 7].includes(k)).map(([d]) => words(x(d!), low + 24, d ? `+${d}${d === 18 ? " dB" : ""}` : "none", 'text-anchor="middle"')).join("");
  box.innerHTML = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="Error against added noise. Half of the answers stay within 6 metres up to 14 dB of added noise. At 16 dB the worst is 58 metres away. At 18 dB there is no answer.">${grid}<polyline points="${line(2)}" fill="none" stroke="#ff5a3c" stroke-width="2.5"/><polyline points="${line(1)}" fill="none" stroke="#1f3fe0" stroke-width="2.5"/>${dots}${names}${ticks}</svg>`;
}
