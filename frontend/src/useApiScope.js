import { useEffect, useRef, useCallback } from "react";
import { request } from "./api";
// Every panel owns its requests. Unmount aborts reads and suppresses late responses.
export function useApiScope() {
  const scope = useRef(null);
  useEffect(() => {
    const c = new AbortController();
    scope.current = c;
    return () => c.abort();
  }, []);
  const api = useCallback(async (path, method = "GET", body, headers = {}, options = {}) => {
    const c = scope.current;
    if (!c || c.signal.aborted) throw new DOMException("Aborted", "AbortError");
    const result = await request(path, {
      method,
      body,
      headers,
      signal: c.signal,
      responseType: options.responseType,
    });
    if (c.signal.aborted) throw new DOMException("Aborted", "AbortError");
    return result;
  }, []);
  return {
    api,
    alive: () => Boolean(scope.current && !scope.current.signal.aborted),
  };
}
