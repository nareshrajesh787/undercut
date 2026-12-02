// Own tyre-compound scheme (not any series' colours). Each fill has >= 4.5:1 contrast with
// the dark page and with INK_ON_FILL, so chips and bars stay readable (WCAG 2.1 AA).
export const COMPOUND_COLOR: Record<string, string> = {
  SOFT: "#ff4d8d",
  MEDIUM: "#ffb020",
  HARD: "#86b9ea",
};
export const COMPOUND_LETTER: Record<string, string> = { SOFT: "S", MEDIUM: "M", HARD: "H" };
export const COMPOUND_NAME: Record<string, string> = { SOFT: "Soft", MEDIUM: "Medium", HARD: "Hard" };
export const INK_ON_FILL = "#0a0e1c";
export const colorOf = (c: string): string => COMPOUND_COLOR[c] ?? "#a4aecb";
export const letterOf = (c: string): string => COMPOUND_LETTER[c] ?? c.slice(0, 1);
export const nameOf = (c: string): string => COMPOUND_NAME[c] ?? c;

export const THEME = {
  page: "#080c18",
  panel: "#0f1630",
  raise: "#17214a",
  ink: "#eef2fb",
  muted: "#a4aecb",
  line: "#2a3668",
  lime: "#b8f23a",
  hot: "#ff3d7f",
} as const;
