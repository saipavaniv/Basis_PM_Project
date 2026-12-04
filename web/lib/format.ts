/** Number and date formatting used across the app. Percentages always come with their counts nearby. */

export const pct = (x: number | null | undefined, digits = 1) =>
  x === null || x === undefined || Number.isNaN(x) ? "—" : `${(x * 100).toFixed(digits)}%`;

export const num = (x: number | null | undefined) =>
  x === null || x === undefined ? "—" : x.toLocaleString("en-IN");

export const fixed = (x: number | null | undefined, digits = 2) =>
  x === null || x === undefined || Number.isNaN(x) ? "—" : x.toFixed(digits);

export const ratio = (x: number | null | undefined) => (x === null || x === undefined ? "—" : `×${x.toFixed(2)}`);

export const pval = (p: number | null | undefined) =>
  p === null || p === undefined ? "—" : p < 0.001 ? "p < 0.001" : `p = ${p.toFixed(3)}`;

export const stars = (x: number | null | undefined, digits = 2) =>
  x === null || x === undefined ? "—" : `${x.toFixed(digits)}★`;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function date(iso: string | null | undefined, withYear = true) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}${withYear ? ` ${d.getUTCFullYear()}` : ""}`;
}

export function shortWeek(iso: string) {
  const d = new Date(iso);
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`;
}

export function ago(iso: string | null | undefined) {
  if (!iso) return "—";
  const s = (Date.now() - new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z").getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86400 * 30) return `${Math.floor(s / 86400)} d ago`;
  return date(iso);
}

export const LANGS: Record<string, string> = {
  en: "English", hi: "Hindi", hinglish: "Hinglish", ta: "Tamil", te: "Telugu", mr: "Marathi", bn: "Bengali",
  kn: "Kannada", ml: "Malayalam", gu: "Gujarati", pa: "Punjabi", ur: "Urdu", or: "Odia", es: "Spanish",
  und: "Undetermined", tl: "Tagalog",
};
export const langName = (code: string | null | undefined) => (code ? LANGS[code] ?? code : "Unknown");

export const VERDICT_LABEL: Record<string, string> = {
  supported: "Supported",
  partially_supported: "Partially supported",
  not_supported: "Not supported",
  inconclusive: "Inconclusive",
  holds: "Finding holds",
  partly_explained: "Partly explained",
  alternative_more_likely: "Alternative fits better",
};

/** "ios-27.8.1" → "iOS 27.8.1"; Android versions are shown as they are. */
export const ver = (v: string | null | undefined) => (!v ? "—" : v.startsWith("ios-") ? `iOS ${v.slice(4)}` : v);
