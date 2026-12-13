import React, { useEffect, useRef, useState } from "react";
import { UploadCloud, X, RefreshCw } from "lucide-react";
import { request } from "./api";
import { PdfSymbol, fileSize } from "./DocumentUi";
const labels = { queued: "Chờ tải", uploading: "Đang tải lên…", success: "Đã lưu trong thư viện", error: "Tải chưa thành công", invalid: "Tệp không hợp lệ", uncertain: "Chưa xác nhận kết quả" };
const validate = f => !f.name.toLowerCase().endsWith(".pdf") ? "Chỉ hỗ trợ tệp PDF." : f.size > 100 * 1024 * 1024 ? "Tệp vượt quá giới hạn 100 MB." : f.size === 0 ? "Tệp không có nội dung." : "";
export default function PdfUploadQueue({ onUploaded, onCheckLibrary, disabled = false, onBusyChange }) {
  const [rows, setRows] = useState([]), [busy, setBusy] = useState(false), [drag, setDrag] = useState(false);
  const state = useRef([]), pick = useRef(null), replace = useRef(null), replacing = useRef(null), lock = useRef(false), controller = useRef(null), alive = useRef(true), callback = useRef(onUploaded);
  callback.current = onUploaded;
  useEffect(() => { alive.current = true; return () => { alive.current = false; controller.current?.abort(); }; }, []);
  function update(fn) { state.current = fn(state.current); if (alive.current) setRows(state.current); }
  function add(files) {
    if (disabled || lock.current) return;
    update(old => [...old, ...Array.from(files).filter(f => !old.some(r => r.file.name === f.name && r.file.size === f.size && r.file.lastModified === f.lastModified)).map(file => { const error = validate(file); return { id: crypto.randomUUID(), file, status: error ? "invalid" : "queued", error }; })]);
  }
  async function upload(ids = null) {
    if (lock.current || disabled) return;
    lock.current = true; setBusy(true);
    const eligible = state.current.filter(r => ["queued", "error"].includes(r.status) && (!ids || ids.includes(r.id)));
    for (const row of eligible) {
      if (!alive.current) break;
      const c = new AbortController(); controller.current = c;
      update(old => old.map(r => r.id === row.id ? { ...r, status: "uploading", error: "" } : r));
      const form = new FormData(); form.append("file", row.file);
      let uploaded;
      try { uploaded = await request("/documents", { method: "POST", body: form, signal: c.signal }); }
      catch (e) {
        if (!alive.current) break;
        update(old => old.map(r => r.id === row.id ? { ...r, status: !e.status || e.status >= 500 || c.signal.aborted ? "uncertain" : "error", error: c.signal.aborted ? "Đã ngừng chờ ở trình duyệt. File có thể đã được lưu; kiểm tra thư viện trước khi tải lại." : e.message } : r));
      }
      if (uploaded && alive.current) {
        update(old => old.map(r => r.id === row.id ? { ...r, status: "success", document: uploaded, error: "" } : r));
        callback.current?.(uploaded);
      }
    }
    lock.current = false; if (alive.current) setBusy(false);
  }
  useEffect(() => { onBusyChange?.(busy); }, [busy, onBusyChange]);
  const eligible = rows.filter(r => ["queued", "error"].includes(r.status)).length;
  return <section className="pdf-upload-queue" aria-label="Tải PDF"><button type="button" className={`pdf-drop-zone ${drag ? "drag-over" : ""}`} disabled={disabled || busy} onClick={() => pick.current.click()} onDragOver={e => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={e => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files); }}><UploadCloud size={30}/><span><strong>Kéo và thả tệp PDF vào đây để tải lên</strong><small>hoặc nhấn để chọn tệp · tối đa 100 MB mỗi PDF</small></span></button><input className="document-file-input" ref={pick} type="file" multiple accept="application/pdf" aria-label="Chọn PDF tải lên" onChange={e => { add(e.target.files); e.target.value = ""; }}/><input className="document-file-input" ref={replace} type="file" accept="application/pdf" aria-label="Thay tệp PDF" onChange={e => { const file = e.target.files?.[0]; if (file) { const error = validate(file); update(old => old.map(r => r.id === replacing.current ? { ...r, file, status: error ? "invalid" : "queued", error } : r)); } e.target.value = ""; }}/>
    {rows.length > 0 && <ul className="upload-queue-list">{rows.map(r => <li key={r.id} className={`upload-${r.status}`}><PdfSymbol/><div><strong>{r.file.name}</strong><small>{fileSize(r.file.size)} · {labels[r.status]}</small>{r.status === "uploading" && <progress aria-label={"Đang tải " + r.file.name}/>}<p className="upload-file-error">{r.error}</p>{r.status === "uncertain" && <small>Kiểm tra thư viện trước khi chọn tải lại tệp này.</small>}</div><div className="upload-row-actions">{r.status === "uploading" ? <button type="button" onClick={() => controller.current?.abort()}>Ngừng chờ tải</button> : r.status === "error" ? <button type="button" disabled={busy} onClick={() => upload([r.id])}><RefreshCw size={15}/>Thử lại tệp</button> : null}{["invalid", "error"].includes(r.status) && <button type="button" disabled={busy} onClick={() => { replacing.current = r.id; replace.current.click(); }}>Thay tệp</button>}{r.status !== "uploading" && <button type="button" disabled={busy} className="icon-button" aria-label={"Bỏ tệp " + r.file.name + " khỏi danh sách tải"} onClick={() => update(old => old.filter(o => o.id !== r.id))}><X size={16}/></button>}</div></li>)}</ul>}
    <div className="upload-queue-actions">{eligible > 0 && <button type="button" className="primary" disabled={busy || disabled} onClick={() => upload()}>Tải {eligible} tệp PDF</button>}{rows.some(r => r.status === "uncertain") && <button type="button" onClick={onCheckLibrary}>Kiểm tra thư viện</button>}{busy && <span role="status">Đang tải từng tệp. Đóng hộp thoại có thể không hủy phần đã được máy chủ nhận.</span>}</div>
  </section>;
}
