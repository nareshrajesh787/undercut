"use client";
import { useEffect, useState } from "react";

export interface JsonState<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
}

/** Fetches a JSON file copied from site-data/ into public/site-data/ at build time. */
export function useSiteJson<T>(path: string | null): JsonState<T> {
  const [state, setState] = useState<JsonState<T>>({ data: null, error: null, loading: path !== null });
  useEffect(() => {
    if (path === null) return;
    let live = true;
    setState({ data: null, error: null, loading: true });
    fetch(`/site-data/${path}`)
      .then((r) => {
        if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
        return r.json() as Promise<T>;
      })
      .then((data) => live && setState({ data, error: null, loading: false }))
      .catch((e: unknown) => live && setState({ data: null, error: String(e), loading: false }));
    return () => {
      live = false;
    };
  }, [path]);
  return state;
}
