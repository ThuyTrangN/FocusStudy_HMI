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
    if (options.cleanup && method === "POST" && /^\/sessions\/[^/]+\/calibrations\/[^/]+\/cancel$/.test(path)) return request(path, { method, body, headers, notifyAuth: false });
    const c = scope.current;
    if (!c || c.signal.aborted) throw new DOMException("Aborted", "AbortError");
    const result = await request(path, {
      method,
      body,
      headers,
      signal: options.signal ? AbortSignal.any([c.signal, options.signal]) : c.signal,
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
