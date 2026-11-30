"use client";

import { useEffect, useState } from "react";
import { ApiError } from "@/api/client";

export type Loaded<T> =
  | { state: "loading" }
  | { state: "error"; error: ApiError }
  | { state: "ok"; data: T };

/** Load `fetcher()` whenever `key` changes (null key = nothing to load yet). */
export function useApi<T>(key: string | null, fetcher: () => Promise<T>): Loaded<T> {
  const [result, setResult] = useState<{ key: string | null; value: Loaded<T> }>({
    key: null,
    value: { state: "loading" },
  });

  useEffect(() => {
    if (key === null) return;
    let live = true;
    fetcher().then(
      (data) => live && setResult({ key, value: { state: "ok", data } }),
      (error) =>
        live &&
        setResult({
          key,
          value: {
            state: "error",
            error: error instanceof ApiError ? error : new ApiError(0, [String(error)]),
          },
        }),
    );
    return () => {
      live = false;
    };
    // fetcher changes every render; key says when the data changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return result.key === key ? result.value : { state: "loading" };
}
