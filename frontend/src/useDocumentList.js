import { useCallback, useEffect, useRef, useState } from "react";
import { request } from "./api";
export function useDocumentList({ paged = false } = {}) {
  const [query, setQuery] = useState(""), [items, setItems] = useState([]), [cursor, setCursor] = useState(null), [busy, setBusy] = useState(true), [error, setError] = useState(""), [revision, setRevision] = useState(0);
  const controller = useRef(null), loading = useRef(false);
  const [pageIndex, setPageIndex] = useState(0); const cursors = useRef([null]);
  const reload = useCallback(() => setRevision(v => v + 1), []);
  async function load(next = null, index = 0) {
    controller.current?.abort(); const c = new AbortController(); controller.current = c; loading.current = true; setBusy(true); setError("");
    if (!next) { setItems([]); setCursor(null); }
    const params = new URLSearchParams({ query, limit: "10" }); if (next) params.set("cursor", next);
    try { const page = await request("/documents?" + params, { signal: c.signal }); if (!c.signal.aborted) { setItems(old => next && !paged ? [...old, ...page.items.filter(d => !old.some(o => o.id === d.id))] : page.items); setCursor(page.next_cursor); setPageIndex(index); if (paged) cursors.current[index + 1] = page.next_cursor; } }
    catch (e) { if (!c.signal.aborted) setError(e.message); }
    finally { if (!c.signal.aborted) { loading.current = false; setBusy(false); } }
  }
  useEffect(() => { cursors.current = [null]; load(); return () => controller.current?.abort(); }, [query, revision]);
  return { items, cursor, busy, error, query, setQuery, reload, page: pageIndex + 1, previous: () => { if (!loading.current && pageIndex > 0) load(cursors.current[pageIndex - 1], pageIndex - 1); }, next: () => { if (!loading.current && cursor) load(cursor, pageIndex + 1); }, more: () => { if (!loading.current && cursor) load(cursor); } };
}
