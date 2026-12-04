/** Sequential "evidence heat" scale used by root-cause views: pale = weak evidence, deep red = strong. */
const STOPS: [number, [number, number, number]][] = [
  [0, [241, 243, 246]],
  [0.2, [253, 236, 206]],
  [0.45, [249, 180, 110]],
  [0.7, [229, 104, 49]],
  [1, [160, 38, 12]],
];

function mix(t: number): [number, number, number] {
  const x = Math.max(0, Math.min(1, t));
  for (let i = 1; i < STOPS.length; i++) {
    const [t1, c1] = STOPS[i];
    const [t0, c0] = STOPS[i - 1];
    if (x <= t1) {
      const f = (x - t0) / (t1 - t0 || 1);
      return [0, 1, 2].map((k) => Math.round(c0[k] + (c1[k] - c0[k]) * f)) as [number, number, number];
    }
  }
  return STOPS[STOPS.length - 1][1];
}

export const heat = (t: number) => `rgb(${mix(t).join(",")})`;
/** Readable text on top of heat(t). */
export const heatInk = (t: number) => (t > 0.58 ? "#ffffff" : "#161b26");
export const HEAT_GRADIENT = `linear-gradient(90deg, ${[0, 0.2, 0.45, 0.7, 1].map((t) => `${heat(t)} ${t * 100}%`).join(", ")})`;

/** Diverging scale for "who is ahead": teal = you lead, orange = they lead. t in [-1, 1]. */
export function diverge(t: number) {
  const x = Math.max(-1, Math.min(1, t));
  const base: [number, number, number] = [244, 245, 247];
  const pos: [number, number, number] = [214, 92, 38];
  const neg: [number, number, number] = [14, 107, 102];
  const c = x >= 0 ? pos : neg;
  const f = Math.abs(x);
  return `rgb(${[0, 1, 2].map((k) => Math.round(base[k] + (c[k] - base[k]) * f)).join(",")})`;
}
export const divergeInk = (t: number) => (Math.abs(t) > 0.6 ? "#ffffff" : "#161b26");
