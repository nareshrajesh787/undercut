export const COMPOUND_COLOR: Record<string, string> = {
  SOFT: "#b45309",
  MEDIUM: "#6d28d9",
  HARD: "#374151",
};
export const COMPOUND_LETTER: Record<string, string> = { SOFT: "S", MEDIUM: "M", HARD: "H" };
export const colorOf = (c: string): string => COMPOUND_COLOR[c] ?? "#57534e";
export const letterOf = (c: string): string => COMPOUND_LETTER[c] ?? c.slice(0, 1);
