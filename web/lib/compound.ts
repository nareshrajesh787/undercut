// Own tyre-compound scheme (not any series' colours). Each fill has >= 4.5:1 contrast with
// the dark page and with INK_ON_FILL, so chips and bars stay readable (WCAG 2.1 AA).
export const COMPOUND_COLOR: Record<string, string> = {
  SOFT: "#ff4d8d",
  MEDIUM: "#ffb020",
  HARD: "#86b9ea",
};
export const COMPOUND_LETTER: Record<string, string> = { SOFT: "S", MEDIUM: "M", HARD: "H" };
export const COMPOUND_NAME: Record<string, string> = { SOFT: "Soft", MEDIUM: "Medium", HARD: "Hard" };
export const INK_ON_FILL = "#10141B";
export const colorOf = (c: string): string => COMPOUND_COLOR[c] ?? "#A6A59D";
export const letterOf = (c: string): string => COMPOUND_LETTER[c] ?? c.slice(0, 1);
export const nameOf = (c: string): string => COMPOUND_NAME[c] ?? c;

export const THEME = {
  page: "#10141B",
  panel: "#171C25",
  raise: "#1F2631",
  ink: "#ECE8DF",
  muted: "#A6A59D",
  line: "#323A47",
  kerb: "#C8233B",
  kerbWhite: "#F7F5F0",
  amber: "#F2B91D",
  teal: "#5ccfb4",
  violet: "#a99bf2",
} as const;
