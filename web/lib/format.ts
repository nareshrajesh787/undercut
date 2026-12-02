/** Display a stored number without altering it. */
export function fmt(x: number | null | undefined): string {
  return x === null || x === undefined ? "n/a" : String(x);
}
