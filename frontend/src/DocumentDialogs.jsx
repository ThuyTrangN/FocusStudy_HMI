import React, { useEffect, useRef, useState } from "react";
import { AlertTriangle, BookOpen, Upload, Search, Trash2 } from "lucide-react";
import { request } from "./api";
import { Modal, PdfSymbol, fileSize, uploadedDate } from "./DocumentUi";
import { useDocumentList } from "./useDocumentList";
import PdfUploadQueue from "./PdfUploadQueue";

export function DeleteDocumentDialog({ doc, onClose, onDeleted }) {
  const [usage, setUsage] = useState(null), [error, setError] = useState(""), [checking, setChecking] = useState(true), [busy, setBusy] = useState(false), [revision, setRevision] = useState(0);
  const write = useRef(null), alive = useRef(true), lock = useRef(false), uncertain = useRef(false);
  useEffect(() => () => { alive.current = false; write.current?.abort(); }, []);
  useEffect(() => {
    const c = new AbortController(); setChecking(true); setUsage(null); setError("");
    request(`/documents/${doc.id}/usage`, { signal: c.signal }).then(v => { if (!c.signal.aborted) setUsage(v.session_count); }).catch(e => { if (!c.signal.aborted) setError(e.message); }).finally(() => { if (!c.signal.aborted) setChecking(false); });
    return () => c.abort();
  }, [doc.id, revision]);
  function committed(notice) { window.dispatchEvent(new CustomEvent("focusstudy:document-deleted", { detail: doc.id })); onDeleted(doc, notice); }
  async function remove() {
    if (lock.current || usage === null) return;
    lock.current = true; setBusy(true); setError(""); const c = new AbortController(); write.current = c;
    try {
      if (uncertain.current) {
        try { await request("/documents/" + doc.id, { signal: c.signal }); }
        catch (e) { if (e.status === 404) { committed("Tài liệu không còn trong thư viện."); return; } throw e; }
      }
      uncertain.current = true;
      await request("/documents/" + doc.id, { method: "DELETE", signal: c.signal });
      uncertain.current = false; if (alive.current) committed("Đã xóa tài liệu khỏi thư viện và các liên kết liên quan.");
    } catch (e) {
      if (!alive.current || c.signal.aborted) return;
      if (e.details?.deletion_committed || e.status === 404) { committed(e.details?.deletion_committed ? e.message : "Tài liệu không còn trong thư viện."); return; }
      if (!e.status || e.status >= 500) {
        try { await request("/documents/" + doc.id, { signal: c.signal }); setError("Chưa xác nhận xóa. Tài liệu vẫn còn khi kiểm tra lại; bạn có thể thử lại."); }
        catch (check) { if (check.status === 404) { committed("Đã xác nhận tài liệu không còn trong thư viện."); return; } setError("Chưa kiểm tra được kết quả xóa. Thử lại sẽ kiểm tra trạng thái trước."); }
      } else { uncertain.current = false; setError(e.message); }
    } finally { lock.current = false; if (alive.current) setBusy(false); }
  }
  return <Modal title="Xóa tài liệu khỏi thư viện?" onClose={onClose}><div className="dialog-document"><PdfSymbol/><strong>{doc.filename}</strong></div>{checking && <p role="status">Đang kiểm tra số phiên liên quan…</p>}{usage !== null && <div className="document-warning"><AlertTriangle size={21}/><div><p>Tài liệu đang gắn với <strong>{usage} phiên học</strong>. Xóa tệp sẽ gỡ tài liệu khỏi các phiên liên quan. Phiên học và khảo sát vẫn được giữ.</p><small>Số lượng tại thời điểm kiểm tra, có thể thay đổi trước khi xóa.</small></div></div>}{error && <p role="alert">{error}</p>}{usage === null && !checking && <button type="button" onClick={() => setRevision(v => v + 1)}>Thử lại kiểm tra liên kết</button>}<footer className="document-dialog-actions"><button type="button" onClick={onClose}>Hủy</button><button type="button" className="document-danger" disabled={busy || checking || usage === null} onClick={remove}><Trash2 size={16}/>{busy ? "Đang xóa…" : "Xóa tài liệu"}</button></footer></Modal>;
}

export function RemoveDocumentDialog({ name, onClose, onRemove }) {
  const [busy, setBusy] = useState(false), [error, setError] = useState(""); const lock = useRef(false), alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);
  return <Modal title="Gỡ tài liệu khỏi phiên này?" onClose={onClose}><div className="dialog-document"><PdfSymbol/><strong>{name}</strong></div><p>Tệp vẫn được giữ trong thư viện. Thao tác này chỉ gỡ liên kết với phiên học hiện tại.</p>{error && <p role="alert">{error}</p>}<footer className="document-dialog-actions"><button type="button" onClick={onClose}>Hủy</button><button type="button" className="danger-outline" disabled={busy} onClick={async () => { if (lock.current) return; lock.current = true; setBusy(true); setError(""); try { await onRemove(); if (alive.current) onClose(); } catch (e) { if (alive.current) setError(e.message); } finally { lock.current = false; if (alive.current) setBusy(false); } }}>{busy ? "Đang gỡ…" : "Gỡ khỏi phiên"}</button></footer></Modal>;
}

export function AddDocumentsDialog({ sessionId, onClose, onUpdated }) {
  const list = useDocumentList();
  const [verified, setVerified] = useState(false), [uploadBusy, setUploadBusy] = useState(false), [checkRevision, setCheckRevision] = useState(0);
  const [tab, setTab] = useState("library"), [draft, setDraft] = useState(""), [known, setKnown] = useState([]), [selected, setSelected] = useState([]), [busy, setBusy] = useState(false), [checking, setChecking] = useState(true), [error, setError] = useState(""), [outcomes, setOutcomes] = useState({}), [terminal, setTerminal] = useState(false), [needsSync, setNeedsSync] = useState(false);
  const controller = useRef(null), lock = useRef(false), alive = useRef(true), terminalRef = useRef(false);
  useEffect(() => { alive.current = true; const c = new AbortController(); controller.current = c; setChecking(true); setVerified(false); reconcile(c.signal).catch(e => { if (!c.signal.aborted) setError(e.message); }).finally(() => { if (!c.signal.aborted) setChecking(false); }); return () => { alive.current = false; controller.current?.abort(); }; }, [sessionId, checkRevision]);
  async function reconcile(signal) {
    const [s, links] = await Promise.all([request("/sessions/" + sessionId, { signal }), request(`/sessions/${sessionId}/documents`, { signal })]);
    if (signal.aborted) throw new DOMException("Aborted", "AbortError");
    const ended = ["completed", "cancelled"].includes(s.status); terminalRef.current = ended; setTerminal(ended); setKnown(links.items.map(d => d.document_id)); setVerified(true); return links;
  }
  const remaining = selected.filter(d => !known.includes(d.id));
  async function attach() {
    if (lock.current || terminalRef.current) return;
    lock.current = true; setBusy(true); setError(""); setNeedsSync(false); controller.current?.abort(); const c = new AbortController(); controller.current = c; let changed = false;
    try {
      let links = await reconcile(c.signal);
      if (terminalRef.current) throw new Error("Phiên đã kết thúc. Chỉ có thể xem tài liệu.");
      const results = {}; let failed = false;
      for (const doc of selected) {
        if (links.items.some(d => d.document_id === doc.id)) { results[doc.id] = "Đã có trong phiên"; continue; }
        try { links = await request(`/sessions/${sessionId}/documents/${doc.id}`, { method: "PUT", signal: c.signal }); if (!alive.current || c.signal.aborted) return; changed = true; setKnown(links.items.map(d => d.document_id)); results[doc.id] = "Đã thêm"; setOutcomes({ ...results }); }
        catch (e) { if (c.signal.aborted) return; results[doc.id] = e.message; failed = true; setOutcomes({ ...results }); if ([401, 403, 409].includes(e.status)) { await reconcile(c.signal); break; } }
      }
      if (!terminalRef.current && !links.active_document_id) { const first = selected.find(doc => links.items.some(d => d.document_id === doc.id)); if (first) { await request(`/sessions/${sessionId}/active-document/${first.id}`, { method: "PUT", signal: c.signal }); changed = true; } }
      await reconcile(c.signal); if (changed) await onUpdated();
      if (failed) { setError("Một số tài liệu chưa thêm được. Thử lại chỉ xử lý các file còn thiếu."); setNeedsSync(true); } else onClose();
    } catch (e) { if (alive.current && !c.signal.aborted) { setError(e.message); setNeedsSync(true); try { await reconcile(c.signal); } catch {} if (changed) await onUpdated(); } }
    finally { lock.current = false; if (alive.current && !c.signal.aborted) { setBusy(false); setChecking(false); } }
  }
  return <Modal title="Thêm tài liệu vào phiên" onClose={onClose} wide><div className="document-picker-tabs" role="group" aria-label="Nguồn tài liệu"><button type="button" aria-pressed={tab === "library"} onClick={() => setTab("library")}><BookOpen size={17}/>Từ thư viện</button><button type="button" aria-pressed={tab === "upload"} onClick={() => setTab("upload")}><Upload size={17}/>Tải mới</button></div><div hidden={tab !== "library"}><form className="document-search" onSubmit={e => { e.preventDefault(); list.setQuery(draft.trim()); if (draft.trim() === list.query) list.reload(); }}><Search size={18}/><input aria-label="Tìm trong thư viện" value={draft} onChange={e => setDraft(e.target.value)} placeholder="Tìm trong thư viện…"/><button>Tìm</button></form>{list.busy && <p role="status">Đang tải thư viện…</p>}{list.error && <p role="alert">{list.error} <button type="button" onClick={list.reload}>Thử lại thư viện</button></p>}<div className="document-picker-list">{list.items.map(doc => { const linked = known.includes(doc.id); return <label className={`document-picker-row ${linked ? "already-linked" : ""}`} key={doc.id}><input type="checkbox" checked={linked || selected.some(d => d.id === doc.id)} disabled={checking || !verified || busy || terminal || linked} onChange={e => setSelected(old => e.target.checked ? [...old, doc] : old.filter(d => d.id !== doc.id))}/><PdfSymbol/><span><strong>{doc.filename}</strong><small>{doc.page_count} trang · {fileSize(doc.file_size)} · {uploadedDate(doc.created_at)}</small></span>{linked && <small>Đã có trong phiên</small>}</label>; })}</div>{!list.busy && !list.error && !list.items.length && <p>Chưa có tài liệu phù hợp.</p>}{list.cursor && <button type="button" disabled={list.busy} onClick={list.more}>Tải thêm tài liệu</button>}</div><div hidden={tab !== "upload"}><PdfUploadQueue onBusyChange={setUploadBusy} disabled={busy || terminal} onUploaded={doc => { list.reload(); setSelected(old => old.some(d => d.id === doc.id) ? old : [...old, doc]); }} onCheckLibrary={() => { list.reload(); setTab("library"); }}/></div>
    {selected.length > 0 && <div className="document-picked-summary"><strong>Đã chọn {remaining.length} tài liệu mới</strong>{selected.map(doc => <p key={doc.id}><span>{doc.filename}</span><small>{outcomes[doc.id] || (known.includes(doc.id) ? "Đã có trong phiên" : "Chờ thêm")}</small></p>)}</div>}{checking && <p role="status">Đang đối chiếu tài liệu trong phiên…</p>}{!verified && !checking && <button type="button" onClick={() => setCheckRevision(v => v + 1)}>Thử lại đối chiếu tài liệu</button>}{terminal && <p role="alert">Phiên đã kết thúc. Không thể thêm tài liệu.</p>}{error && <p role="alert">{error}</p>}{busy && <p role="status">Đang thêm và xác nhận tài liệu…</p>}<footer className="document-dialog-actions"><button type="button" onClick={onClose}>Hủy</button><button type="button" className="primary" disabled={busy || uploadBusy || checking || !verified || terminal || (!remaining.length && !needsSync)} onClick={attach}>{busy ? "Đang thêm…" : needsSync && !remaining.length ? "Đồng bộ tài liệu" : `Thêm ${remaining.length} tài liệu`}</button></footer><p className="document-privacy-note">Gỡ khỏi phiên vẫn giữ tài liệu trong thư viện. Tải PDF lên không tự bắt đầu phiên học.</p></Modal>;
}
