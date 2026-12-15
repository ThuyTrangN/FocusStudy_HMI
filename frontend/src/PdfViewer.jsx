import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Minus, Plus, Maximize, Minimize, ExternalLink } from "lucide-react";
import { request } from "./api";
import { fetchPdfBlob } from "./pdfFile";
import PdfPages from "./PdfPages";

export default function PdfViewer({ documentId, name, sessionId, pageCount, readOnly = false, active = true }) {
  const endpoint = sessionId ? `/sessions/${sessionId}/documents/${documentId}/position` : null;
  const [url, setUrl] = useState(""), [error, setError] = useState(""), [retry, setRetry] = useState(0), [position, setPosition] = useState(null), [loading, setLoading] = useState(Boolean(endpoint)), [saving, setSaving] = useState(false), [message, setMessage] = useState(""), [positionError, setPositionError] = useState("");
  const [currentPage, setCurrentPage] = useState(1), [draft, setDraft] = useState("1"), [target, setTarget] = useState({ page: 1 }), [zoom, setZoom] = useState(100), [fit, setFit] = useState(true), [count, setCount] = useState(pageCount || 0), [fullscreen, setFullscreen] = useState(false), [refresh, setRefresh] = useState(0);
  const scope = useRef(null), pending = useRef(null), writing = useRef(false), timer = useRef(null), visible = useRef(1), scale = useRef(100), viewer = useRef(null), blocked = useRef(false);
  const latest = useRef({ position, readOnly, endpoint }); latest.current = { position, readOnly, endpoint };
  useEffect(() => () => { clearTimeout(timer.current); pending.current = null; }, [endpoint]);
  useEffect(() => {
    if (!active && latest.current.position && !latest.current.readOnly) {
      clearTimeout(timer.current); persist(visible.current, scale.current);
    }
  }, [active]);
  async function persist(page, zoomValue = scale.current) {
    const c = scope.current;
    if (!c || c.signal.aborted || latest.current.readOnly || !latest.current.position || blocked.current || !latest.current.endpoint) return;
    pending.current = { page_number: page, zoom: zoomValue };
    if (writing.current) return;
    writing.current = true; setSaving(true);
    try {
      while (pending.current && !c.signal.aborted && !latest.current.readOnly) {
        const value = pending.current; pending.current = null;
        if (latest.current.position.page_number === value.page_number && latest.current.position.zoom === value.zoom) continue;
        const saved = await request(latest.current.endpoint, { method: "PUT", body: value, signal: c.signal });
        if (c.signal.aborted) return;
        latest.current.position = saved; setPosition(saved); setPositionError("");
        setMessage(visible.current === saved.page_number && scale.current === saved.zoom ? "Đã tự động lưu trang đang học." : "Đang chờ lưu trang đang học…");
      }
    } catch (e) { if (!c.signal.aborted) { if (e.status === 409) blocked.current = true; setPositionError(e.status === 409 ? "Phiên đã kết thúc hoặc tài liệu đã đổi. Không thể lưu thêm vị trí; hãy cập nhật phiên." : e.message); } }
    finally { writing.current = false; if (!c.signal.aborted) setSaving(false); }
  }
  function queueSave(page) {
    clearTimeout(timer.current);
    const saved = latest.current.position;
    if (!latest.current.readOnly && saved && !blocked.current && (saved.page_number !== page || saved.zoom !== scale.current || writing.current)) {
      setMessage("Đang chờ lưu trang đang học…"); timer.current = setTimeout(() => persist(page), 500);
    }
  }
  function pageChanged(page) { visible.current = page; setCurrentPage(page); setDraft(String(page)); queueSave(page); }
  function scaleChanged(value) { if (scale.current !== value) { scale.current = value; setZoom(value); queueSave(visible.current); } }
  useEffect(() => {
    const c = new AbortController(); let objectUrl = ""; setUrl(""); setError("");
    fetchPdfBlob(documentId, { signal: c.signal }).then(blob => {
      if (c.signal.aborted) return;
      objectUrl = URL.createObjectURL(blob); setTarget({ page: visible.current }); setUrl(objectUrl);
    }).catch(e => { if (!c.signal.aborted && e?.name !== "AbortError") setError(e?.message || "Không thể tải tệp PDF."); });
    return () => { c.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [documentId, retry]);
  useEffect(() => {
    const c = new AbortController(); scope.current = c; setPosition(null); setLoading(Boolean(endpoint)); setSaving(false); setPositionError(""); setMessage(""); blocked.current = false;
    if (endpoint) request(endpoint, { signal: c.signal }).then(p => {
      if (c.signal.aborted) return;
      latest.current.position = p; setPosition(p); visible.current = p.page_number; setCurrentPage(p.page_number); setDraft(String(p.page_number)); setTarget({ page: p.page_number }); scale.current = p.zoom; setZoom(p.zoom); setFit(!p.updated_at); setMessage(p.updated_at ? "Đã khôi phục vị trí từ máy chủ." : "Chưa lưu vị trí. Đang dùng trang 1.");
    }).catch(e => { if (!c.signal.aborted) setPositionError(e.message); }).finally(() => { if (!c.signal.aborted) setLoading(false); });
    return () => c.abort();
  }, [endpoint, refresh]);
  useEffect(() => { const changed = () => setFullscreen(document.fullscreenElement === viewer.current); document.addEventListener("fullscreenchange", changed); return () => document.removeEventListener("fullscreenchange", changed); }, []);
  async function jump(page) {
    if (!Number.isInteger(page) || page < 1 || (count && page > count)) { setPositionError("Nhập số trang hợp lệ."); return; }
    clearTimeout(timer.current); visible.current = page; setCurrentPage(page); setDraft(String(page)); setTarget({ page }); await persist(page);
  }
  function changeZoom(next) { const value = Math.max(25, Math.min(400, next)); setFit(false); setZoom(value); scale.current = value; queueSave(visible.current); }
  return <section ref={viewer} hidden={!active} data-document-id={documentId} data-active={active} className="reader pdf-viewer-v3" aria-label="Vùng đọc PDF"><div className="reader-heading"><h3>{name || "Tài liệu đang đọc"}</h3><a href={`/api/v1/documents/${documentId}/file#page=${currentPage}`} target="_blank" rel="noreferrer"><ExternalLink size={14}/>Mở PDF ở tab riêng</a></div><section className="reading-position" aria-label="Vị trí đọc PDF"><form onSubmit={e => { e.preventDefault(); jump(Number(draft)); }} className="pdf-toolbar"><div className="pdf-toolbar-pages"><button type="button" className="icon-button" aria-label="Trang trước" disabled={loading || currentPage <= 1} onClick={() => jump(currentPage - 1)}><ChevronLeft size={18}/></button><label>Trang PDF<input type="number" min="1" max={count || undefined} step="1" value={draft} onChange={e => setDraft(e.target.value)} required disabled={loading}/></label><span>/ {count || "—"} trang</span><button type="button" className="icon-button" aria-label="Trang sau" disabled={loading || !count || currentPage >= count} onClick={() => jump(currentPage + 1)}><ChevronRight size={18}/></button><button type="submit" disabled={loading}>{endpoint && !readOnly ? "Đi đến và lưu" : "Đi đến trang"}</button></div><div className="pdf-toolbar-zoom"><button type="button" className="icon-button" aria-label="Thu nhỏ PDF" disabled={zoom <= 25} onClick={() => changeZoom(zoom - 25)}><Minus size={17}/></button><select aria-label="Mức thu phóng PDF" value={fit ? "fit" : String(zoom)} onChange={e => e.target.value === "fit" ? setFit(true) : changeZoom(Number(e.target.value))}><option value="fit">Vừa chiều rộng</option>{[...new Set([25,50,75,100,125,150,200,300,400,zoom])].sort((a,b) => a-b).map(value => <option key={value} value={value}>{value}%</option>)}</select><button type="button" className="icon-button" aria-label="Phóng to PDF" disabled={zoom >= 400} onClick={() => changeZoom(zoom + 25)}><Plus size={17}/></button><button type="button" className="icon-button" aria-label={fullscreen ? "Thoát toàn màn hình PDF" : "Toàn màn hình PDF"} onClick={async () => { try { if (document.fullscreenElement === viewer.current) await document.exitFullscreen(); else await viewer.current.requestFullscreen(); } catch { setPositionError("Trình duyệt chưa cho phép toàn màn hình PDF."); } }}>{fullscreen ? <Minimize size={18}/> : <Maximize size={18}/>}</button></div></form>
    {loading && <p role="status">Đang đọc vị trí từ máy chủ…</p>}{endpoint && message && <p role="status" className="reading-position-message">{message}</p>}{positionError && <p role="alert">{positionError}{endpoint && <button type="button" onClick={() => { if(!position){setRefresh(n=>n+1);return;} blocked.current = false; persist(visible.current); }}>{position?"Thử lưu lại vị trí":"Thử đọc lại vị trí"}</button>}</p>}<p data-testid="current-page">Đang học trang <strong>{currentPage}</strong>{saving ? " · Đang lưu…" : ""}</p>{position && <p className="reading-position-summary" data-testid="saved-position" role="status">{position.updated_at ? "Vị trí đã lưu" : "Vị trí mặc định"}: trang <strong>{position.page_number}</strong> · {position.zoom}%. {position.updated_at ? <time dateTime={position.updated_at}>Cập nhật {new Date(position.updated_at).toLocaleString("vi-VN")}</time> : "Chưa có thời điểm lưu."}</p>}{endpoint && <button type="button" className="text-button pdf-reload-position" disabled={loading || saving} onClick={() => setRefresh(n => n + 1)}>Đọc lại vị trí đã lưu</button>}{readOnly && <small>Phiên đã kết thúc. Xem và zoom tại đây không ghi thêm vị trí.</small>}{!endpoint && <small>Đang xem từ thư viện, không lưu vị trí vào phiên học.</small>}</section>
    {error ? <div className="pdf-load-error" role="alert"><h3>Chưa tải được tài liệu</h3><p>{error}</p><button onClick={() => setRetry(n => n + 1)}>Thử tải lại PDF</button></div> : url ? <PdfPages key={url} active={active} url={url} target={endpoint && !position ? null : target} onPage={pageChanged} onError={setError} zoom={zoom} fit={fit} onScale={scaleChanged} onLoaded={setCount}/> : <p role="status">Đang tải PDF…</p>}<p className="muted">{endpoint ? "Trang và zoom được lưu theo từng PDF trong phiên. " : ""}Tab riêng không đồng bộ vị trí với ứng dụng.</p></section>;
}
