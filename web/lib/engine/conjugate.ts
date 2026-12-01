// Exact Gaussian conjugate update in precision form, batch after batch
// (src/undercut/export/golden.py `conjugate_update`; SPEC §6.1).

export type Matrix = number[][];

/** Inverse by Gauss-Jordan elimination with partial pivoting. */
export function invert(a: Matrix): Matrix {
  const n = a.length;
  const m: Matrix = a.map((row, i) => [...row, ...Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))]);
  for (let col = 0; col < n; col++) {
    let piv = col;
    for (let r = col + 1; r < n; r++)
      if (Math.abs((m[r] as number[])[col] as number) > Math.abs((m[piv] as number[])[col] as number)) piv = r;
    const pr = m[piv] as number[];
    if (Math.abs(pr[col] as number) < 1e-300) throw new Error("singular matrix");
    m[piv] = m[col] as number[];
    m[col] = pr;
    const d = pr[col] as number;
    for (let j = 0; j < 2 * n; j++) pr[j] = (pr[j] as number) / d;
    for (let r = 0; r < n; r++) {
      if (r === col) continue;
      const row = m[r] as number[];
      const f = row[col] as number;
      if (f === 0) continue;
      for (let j = 0; j < 2 * n; j++) row[j] = (row[j] as number) - f * (pr[j] as number);
    }
  }
  return m.map((row) => row.slice(n));
}

export function matVec(a: Matrix, v: number[]): number[] {
  return a.map((row) => row.reduce((s, x, j) => s + x * (v[j] as number), 0));
}

export interface Batch {
  x: number[][];
  y: number[];
}

export function conjugateUpdate(
  priorMean: number[],
  priorCov: Matrix,
  sigmaS: number,
  batches: Batch[],
): { mean: number[]; cov: Matrix } {
  const k = priorMean.length;
  const prec = invert(priorCov).map((r) => [...r]);
  const eta = matVec(prec, priorMean);
  const s2 = sigmaS ** 2;
  for (const { x, y } of batches) {
    for (let r = 0; r < x.length; r++) {
      const xr = x[r] as number[];
      for (let i = 0; i < k; i++) {
        (eta as number[])[i] = (eta[i] as number) + ((xr[i] as number) * (y[r] as number)) / s2;
        for (let j = 0; j < k; j++)
          ((prec[i] as number[])[j]) = ((prec[i] as number[])[j] as number) + ((xr[i] as number) * (xr[j] as number)) / s2;
      }
    }
  }
  const cov = invert(prec);
  return { mean: matVec(cov, eta), cov };
}
