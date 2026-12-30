// The three small experiments: circles that have to meet, a pattern in the static, and eight bits.
import { type Story, clamp } from "./common.ts";
import { ready } from "./flat.ts";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const FONT = '"Bricolage Grotesque Variable", sans-serif';
const INK = "#14110f", STAR = "#ffc400", CORAL = "#ff5a3c", BLUE = "#1f3fe0";

/** A row of buttons of which one is pressed. */
function choices(box: HTMLElement, names: string[], first: number, pick: (k: number) => void) {
  const buttons = names.map((name, k) => {
    const b = box.appendChild(document.createElement("button"));
    b.textContent = name;
    b.addEventListener("click", () => press(k));
    return b;
  });
  const press = (k: number) => {
    buttons.forEach((b, i) => b.setAttribute("aria-pressed", String(i === k)));
    pick(k);
  };
  press(first);
}

export function circles() {
  const canvas = $<HTMLCanvasElement>("circles"), clock = $<HTMLInputElement>("clock"), says = $("idea-says");
  // On paper: the phone and three satellites, in parts of the picture's shorter side, counted from its middle.
  const phone = [0.05, 0.13], posts = [[-0.36, -0.27], [0.4, -0.2], [-0.12, 0.42]];
  const far = () => posts.map(([x, y]) => Math.hypot(x! - phone[0]!, y! - phone[1]!));
  let many = 1, held = -1;
  const scale = (w: number, h: number) => Math.min(w / 1.96, h / 1.76);
  const wrong = () => (+clock.value - 24) / 1000;  // the clock is right at 24, and nobody tells
  const solved = () => many === 3 && Math.abs(wrong()) < 0.004;

  function draw() {
    const { c, w, h } = ready(canvas), size = scale(w, h), away = far(), X = (x: number) => w / 2 + x * size, Y = (y: number) => h / 2 + y * size;
    const radius = (k: number) => away[k]! + (many === 3 ? wrong() : 0), done = solved();
    c.lineWidth = Math.max(size * 0.018, 4);
    for (let k = 0; k < many; k++) {
      c.strokeStyle = done ? INK : "#fff";
      c.beginPath();
      c.arc(X(posts[k]![0]!), Y(posts[k]![1]!), radius(k) * size, 0, 7);
      c.stroke();
    }
    const spot = (x: number, y: number, r: number, color: string) => {
      c.fillStyle = color;
      c.strokeStyle = INK;
      c.lineWidth = 3;
      c.beginPath();
      c.arc(X(x), Y(y), r, 0, 7);
      c.fill();
      c.stroke();
    };
    if (many === 2) {
      // The two places where the first two circles cross.
      const [a, b] = [posts[0]!, posts[1]!], dx = b[0]! - a[0]!, dy = b[1]! - a[1]!, d = Math.hypot(dx, dy);
      const along = (away[0]! ** 2 - away[1]! ** 2 + d * d) / (2 * d), off = Math.sqrt(Math.max(away[0]! ** 2 - along ** 2, 0));
      for (const s of [-1, 1]) spot(a[0]! + (along * dx - s * off * dy) / d, a[1]! + (along * dy + s * off * dx) / d, 11, STAR);
    }
    if (done) spot(phone[0]!, phone[1]!, 17, CORAL);
    for (let k = 0; k < many; k++) {
      const x = X(posts[k]![0]!), y = Y(posts[k]![1]!), u = Math.max(size * 0.04, 9);
      c.fillStyle = BLUE;
      c.fillRect(x - 3.4 * u, y - 0.75 * u, 6.8 * u, 1.5 * u);
      c.fillStyle = STAR;
      c.strokeStyle = INK;
      c.lineWidth = 3;
      c.fillRect(x - u, y - u, 2 * u, 2 * u);
      c.strokeRect(x - u, y - u, 2 * u, 2 * u);
    }
    const off = +clock.value - 24;
    $("clock-out").textContent = done ? "is right now" : off > 0 ? "every circle is too big" : "every circle is too small";
    $("clock-box").hidden = many < 3;
    says.textContent = many === 1 ? "One satellite: you could be anywhere on this circle. Drag the satellite to move it."
      : many === 2 ? "Two satellites: only two places lie on both circles."
      : done ? "They meet. You found the place, and the exact time as well. That is all a GPS receiver does. On paper three satellites are enough. In real space there is also height, so it takes four."
      : "Three satellites, but the circles do not meet in one point. Your phone's clock is a little wrong, so every distance is wrong by the same amount. Turn the clock until all three meet.";
  }
  choices($("many"), ["1 satellite", "2 satellites", "3 satellites"], 0, (k) => ((many = k + 1), draw()));
  clock.addEventListener("input", draw);

  const point = (e: { clientX: number; clientY: number }) => {
    const box = canvas.getBoundingClientRect(), size = scale(box.width, box.height);
    return [(e.clientX - box.left - box.width / 2) / size, (e.clientY - box.top - box.height / 2) / size, 34 / size] as const;
  };
  const hit = (e: { clientX: number; clientY: number }) => {
    const [x, y, near] = point(e);
    return posts.findIndex((p, k) => k < many && Math.hypot(p[0]! - x, p[1]! - y) < near);
  };
  // A finger on a satellite moves it. Anywhere else it scrolls the page.
  canvas.addEventListener("touchstart", (e) => { if (hit(e.touches[0]!) >= 0) e.preventDefault(); }, { passive: false });
  canvas.addEventListener("pointerdown", (e) => {
    held = hit(e);
    if (held >= 0) canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (held < 0) return;
    const [x, y] = point(e);
    // As far as the finger went, but its circle has to stay in the picture.
    for (let t = 1; t > 0; t -= 0.02) {
      const at = [phone[0]! + (x - phone[0]!) * t, phone[1]! + (y - phone[1]!) * t], r = Math.hypot(at[0]! - phone[0]!, at[1]! - phone[1]!) + 0.08;
      if (Math.abs(at[0]!) + r > 0.97 || Math.abs(at[1]!) + r > 0.87) continue;
      posts[held] = at;
      break;
    }
    draw();
  });
  for (const end of ["pointerup", "pointercancel"] as const) canvas.addEventListener(end, () => (held = -1));
  return draw;
}

/** The same row of chance numbers for everybody. */
function dice(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function slider() {
  const canvas = $<HTMLCanvasElement>("slider"), input = $<HTMLInputElement>("slide"), says = $("slide-says"), button = $<HTMLButtonElement>("sweep");
  const LONG = 96, TRIES = +input.max + 1, HIDDEN = 61, roll = dice(11);
  const pattern = Array.from({ length: LONG }, () => (roll() < 0.5 ? -1 : 1));
  const bell = () => Math.sqrt(-2 * Math.log(1 - roll())) * Math.cos(2 * Math.PI * roll());
  const air = Array.from({ length: LONG + TRIES - 1 }, (_, k) => bell() * 1.7 + (pattern[k - HIDDEN] ?? 0));
  const fit = Array.from({ length: TRIES }, (_, s) => pattern.reduce((a, p, k) => a + p * air[s + k]!, 0) / LONG);
  const loud = Math.max(...air.map(Math.abs)), best = Math.max(...fit);
  const seen = new Set<number>([0]);
  let running = 0;

  function draw() {
    const { c, w, h } = ready(canvas), at = +input.value, step = w / air.length, found = seen.has(HIDDEN);
    const room = h * 0.17, top = 26 + room, tall = room / loud, strip = top + room + 40, thick = h * 0.04;
    const third = strip + 2 * thick + 36, floor = h - 2, high = (floor - third - 14) / best;
    c.fillStyle = "#fff";
    c.font = `650 15px ${FONT}`;
    c.fillText("The static", 0, 15);
    c.fillText("The pattern", 0, strip - 12);
    c.fillText("How well it fits, at every position tried", 0, third);
    air.forEach((v, k) => {
      const inside = k >= at && k < at + LONG, helps = inside && v * pattern[k - at]! > 0;
      c.fillStyle = at === HIDDEN && helps ? STAR : inside ? "#fff" : "#8ea2ff";
      c.fillRect(k * step + 0.5, v > 0 ? top - v * tall : top, Math.max(step - 1, 1), Math.abs(v) * tall);
    });
    pattern.forEach((p, k) => {
      c.fillStyle = p > 0 ? STAR : "#0a1a80";
      c.fillRect((at + k) * step, p > 0 ? strip : strip + thick, step + 0.5, thick);
    });
    for (const s of seen) {
      const size = Math.max(Math.abs(fit[s]!) * high, 2);
      c.fillStyle = s === HIDDEN ? STAR : s === at ? "#fff" : "#8ea2ff";
      c.fillRect((s / TRIES) * w, floor - size, w / TRIES - 1, size);
    }
    $("slide-out").textContent = `${at} steps`;
    says.textContent = at === HIDDEN ? `There it is. Everywhere else the noise cancels itself out. Here every piece fits, so it adds up. You slid ${at} steps, and that tells how late the call arrived.`
      : found ? "You found it at 61. Compare: nothing else comes close." : seen.size > 12 ? "Keep going. Most positions fit a little, by pure luck. One fits far better." : "Nothing special here. Slide on.";
  }
  const stop = () => {
    cancelAnimationFrame(running);
    running = 0;
    button.textContent = "Try every position for me";
  };
  let last = 0;
  input.addEventListener("input", () => {
    stop();
    const now = +input.value;
    for (let s = Math.min(last, now); s <= Math.max(last, now); s++) seen.add(s);
    last = now;
    draw();
  });
  button.addEventListener("click", () => {
    if (running) return stop();
    button.textContent = "Stop";
    let s = 0, frame = 0;
    const go = () => {
      if (frame++ % 2 === 0) {
        input.value = `${(last = s)}`;
        seen.add(s++);
        draw();
      }
      if (s < TRIES) return void (running = requestAnimationFrame(go));
      stop();
      input.value = `${(last = HIDDEN)}`;
      draw();
    };
    running = requestAnimationFrame(go);
  });
  return draw;
}

export function eight(story: Story) {
  const { i, bits } = story.bits, box = $("eight"), says = $("tap-says"), read: string[] = Array(8).fill("?");
  const boxes = read.map((_, b) => {
    const button = box.appendChild(document.createElement("button")), canvas = button.appendChild(document.createElement("canvas")), out = button.appendChild(document.createElement("b"));
    button.addEventListener("click", () => {
      read[b] = read[b] === "0" ? "1" : "0";
      draw();
    });
    return { button, canvas, out };
  });
  function draw() {
    boxes.forEach(({ button, canvas, out }, b) => {
      const { c, w, h } = ready(canvas), step = w / 20;
      c.fillStyle = "rgb(20 17 15 / 0.35)";
      c.fillRect(0, h / 2 - 1, w, 2);
      for (let k = 0; k < 20; k++) {
        const v = clamp(i[b * 20 + k]!, -1.25, 1.25) * h * 0.38;
        c.fillStyle = v > 0 ? INK : "#fff";
        c.fillRect(k * step, v > 0 ? h / 2 - v : h / 2, step + 0.5, Math.abs(v));
      }
      out.textContent = read[b]!;
      button.dataset["state"] = read[b] === "?" ? "" : read[b] === bits[b] ? "right" : "wrong";
      button.setAttribute("aria-label", `Bit ${b + 1}, the signal is ${bits[b] === "0" ? "up" : "down"}, you read ${read[b] === "?" ? "nothing yet" : read[b]}`);
    });
    const right = read.filter((r, b) => r === bits[b]).length, open = read.includes("?");
    says.textContent = right === 8
      ? "You just read a satellite. Every part of the message begins with the same mark, 10001011. Yours is its exact opposite, so the receiver knows that it sees everything upside down, and turns the rest over."
      : !open ? "Almost. One of them does not match its picture. Tap it again." : right ? `${right} of 8 read.` : "Tap the first one.";
  }
  return draw;
}
