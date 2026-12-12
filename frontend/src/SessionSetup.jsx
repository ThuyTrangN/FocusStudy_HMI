import React, { useEffect, useRef, useState } from "react";
import { request } from "./api";
import { commandBody } from "./sessionView";
import { Icon } from "./Brand";
import { readSetup, saveSetup } from "./setupRecovery";

const modes = [["reading", "Đọc tài liệu", "book"], ["exercise", "Làm bài tập", "pdf"], ["watching", "Xem bài giảng", "play"]];
export default function SessionSetup({ userId, onOpen, onSessions }) {
  const initial = useRef(readSetup(userId));
  const [goal, setGoal] = useState(initial.current?.goal || ""), [preset, setPreset] = useState(initial.current?.preset || "25"), [minutes, setMinutes] = useState(initial.current?.minutes || "30"), [mode, setMode] = useState(initial.current?.mode || "reading");
  const [selected, setSelected] = useState(initial.current?.documents || []), [recovery, setRecovery] = useState(initial.current), [linked, setLinked] = useState([]), [existing, setExisting] = useState(null);
  const [items, setItems] = useState([]), [query, setQuery] = useState(""), [filter, setFilter] = useState(""), [cursor, setCursor] = useState(null), [listError, setListError] = useState(""), [listBusy, setListBusy] = useState(false), [listRevision, setListRevision] = useState(0);
  const [busy, setBusy] = useState(false), [uploadBusy, setUploadBusy] = useState(false), [uploadUnknown, setUploadUnknown] = useState(false), [message, setMessage] = useState(""), [stage, setStage] = useState("");
  const controller = useRef(null), readController = useRef(null), uploadController = useRef(null), lock = useRef(false), file = useRef(null), search = useRef(null), alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; controller.current?.abort(); readController.current?.abort(); uploadController.current?.abort(); }; }, []);
  function persist(value) { saveSetup(userId, value); if (alive.current) setRecovery(value); }
  async function load(next = null) {
    readController.current?.abort(); const c = new AbortController(); readController.current = c;
    setListBusy(true); setListError(""); if (!next) setItems([]);
    const params = new URLSearchParams({ limit: "10", query: filter }); if (next) params.set("cursor", next);
    try { const page = await request("/documents?" + params, { signal: c.signal }); if (!c.signal.aborted) { setItems(old => next ? [...old, ...page.items.filter(d => !old.some(o => o.id === d.id))] : page.items); setCursor(page.next_cursor); } }
    catch (e) { if (!c.signal.aborted) setListError(e.message); }
    finally { if (!c.signal.aborted) setListBusy(false); }
  }
  useEffect(() => { load(); return () => readController.current?.abort(); }, [filter, listRevision]);
  async function upload(e) {
    const node = e.currentTarget, chosen = node.files?.[0];
    if (!chosen || uploadBusy || uploadUnknown || busy || recovery) return;
    if (!chosen.name.toLowerCase().endsWith(".pdf")) { setMessage("Chỉ hỗ trợ tệp PDF."); node.value = ""; return; }
    if (chosen.size > 100 * 1024 * 1024) { setMessage("PDF không được vượt quá 100 MB."); node.value = ""; return; }
    setUploadBusy(true); setMessage(""); const c = new AbortController(); uploadController.current = c;
    const form = new FormData(); form.append("file", chosen);
    try { const doc = await request("/documents", { method: "POST", body: form, signal: c.signal }); if (alive.current && !c.signal.aborted) { setSelected(old => [...old.filter(d => d.id !== doc.id), doc]); setItems(old => [doc, ...old.filter(d => d.id !== doc.id)]); setMessage("Đã tải PDF và chọn tài liệu. Tệp được giữ trong thư viện."); } }
    catch (e) { if (!c.signal.aborted) { setMessage(e.message + (!e.status || e.status >= 500 ? " Chưa xác nhận kết quả tải. Kiểm tra thư viện trước khi tải lại." : "")); if (!e.status || e.status >= 500) setUploadUnknown(true); } }
    finally { node.value = ""; if (alive.current && !c.signal.aborted) setUploadBusy(false); }
  }
  async function launch(e) {
    e?.preventDefault(); if (lock.current || uploadBusy) return;
    const duration = Number(preset === "custom" ? minutes : preset);
    if (!recovery && (!goal.trim() || goal.trim().length > 500 || !Number.isInteger(duration) || duration < 1 || duration > 1440)) { setMessage("Nhập mục tiêu tối đa 500 ký tự và thời lượng từ 1 đến 1440 phút."); return; }
    lock.current = true; setBusy(true); setMessage(""); setExisting(null);
    const c = new AbortController(); controller.current = c;
    const api = (path, method = "GET", body) => request(path, { method, body, signal: c.signal });
    let work = recovery || { goal: goal.trim(), preset, minutes, mode, documents: selected.map(d => ({ id: d.id, filename: d.filename, file_size: d.file_size, page_count: d.page_count })), sid: null, createUncertain: false, startCommand: null };
    persist(work);
    try {
      if (!work.sid && work.createUncertain) {
        setStage("Kiểm tra phiên đã tạo…");
        const params = new URLSearchParams({ limit: "100" }); ["ready", "running", "paused", "break"].forEach(s => params.append("status", s));
        const page = await api("/sessions?" + params);
        if (page.items.length) { setExisting(page.items[0].id); throw new Error("Kết quả tạo trước chưa chắc chắn. Mở và kiểm tra phiên đang có; ứng dụng sẽ không tự nhận đó là phiên mới."); }
        // Only a successful server read establishes there is no open session.
        work = { ...work, createUncertain: false }; persist(work);
      }
      if (!work.sid) {
        setStage("Đang tạo phiên…"); work = { ...work, createUncertain: true }; persist(work);
        let s;
        try { s = await api("/sessions", "POST", { goal: work.goal, planned_duration_ms: duration * 60000, activity_mode: work.mode, condition: "A" }); }
        catch (e) { if (e.status && e.status < 500) { persist(null); if (e.code === "ACTIVE_SESSION_EXISTS") setExisting(e.details?.active_session_id || "list"); } throw e; }
        work = { ...work, sid: s.id, createUncertain: false }; persist(work);
      }
      let snapshot = await api("/sessions/" + work.sid);
      if (snapshot.status !== "ready") {
        if (snapshot.status === "running" && work.startCommand) { persist(null); onOpen(work.sid); return; }
        throw new Error("Phiên đã đổi trạng thái. Hãy mở phiên để kiểm tra trước khi thao tác tiếp.");
      }
      setStage("Đối chiếu tài liệu trong phiên…");
      let links = await api(`/sessions/${work.sid}/documents`);
      setLinked(links.items.map(d => d.document_id));
      for (const doc of work.documents) {
        if (links.items.some(d => d.document_id === doc.id)) continue;
        setStage("Đang gắn “" + doc.filename + "”…");
        links = await api(`/sessions/${work.sid}/documents/${doc.id}`, "PUT");
        if (alive.current) setLinked(links.items.map(d => d.document_id));
      }
      if (work.documents.length && links.active_document_id !== work.documents[0].id) {
        setStage("Chọn tài liệu đầu tiên…"); await api(`/sessions/${work.sid}/active-document/${work.documents[0].id}`, "PUT");
      }
      snapshot = await api("/sessions/" + work.sid);
      if (snapshot.status !== "ready") throw new Error("Phiên đã thay đổi trong lúc chuẩn bị. Mở phiên để kiểm tra.");
      setStage("Đang bắt đầu phiên…");
      const attempt = work.startCommand || commandBody(snapshot);
      work = { ...work, startCommand: attempt }; persist(work);
      await api(`/sessions/${work.sid}/start`, "POST", attempt);
      const confirmed = await api("/sessions/" + work.sid);
      if (confirmed.status !== "running") throw new Error("Chưa xác nhận phiên đang học. Mở phiên để kiểm tra.");
      persist(null); if (alive.current && !c.signal.aborted) onOpen(work.sid);
    } catch (e) { if (alive.current && !c.signal.aborted) { setMessage((e.code === "ACTIVE_SESSION_EXISTS" ? "Bạn đang có một phiên học chưa kết thúc. Hãy tiếp tục hoặc kết thúc phiên đó trước khi tạo phiên mới." : e.message) + (work.sid ? " Giữ nguyên phiên vừa tạo; thử lại sẽ đối chiếu tài liệu và chỉ tiếp tục bước còn thiếu." : "")); setStage(""); } }
    finally { lock.current = false; if (alive.current && !c.signal.aborted) setBusy(false); }
  }
  async function useExisting() {
    if (!existing || existing === "list" || !recovery || busy) return;
    const c = new AbortController(); controller.current = c; setBusy(true);
    try {
      const s = await request("/sessions/" + existing, { signal: c.signal });
      if (s.status !== "ready" || s.evaluation_id) throw new Error("Chỉ có thể tiếp tục chuẩn bị trên phiên thường đang chờ bắt đầu. Hãy mở phiên để kiểm tra.");
      if (window.confirm(`Tiếp tục gắn các PDF đã chọn vào phiên “${s.goal}”? Ứng dụng giữ nguyên mục tiêu và thời lượng của phiên này.`)) {
        const restored = { ...recovery, sid: s.id, goal: s.goal, mode: s.activity_mode, preset: "custom", minutes: String(s.planned_duration_ms / 60000), createUncertain: false };
        persist(restored); setGoal(s.goal); setMode(s.activity_mode); setPreset("custom"); setMinutes(restored.minutes); setExisting(null); setMessage("Đã chọn phiên để phục hồi. Bấm Thử lại chuẩn bị và bắt đầu để tiếp tục.");
      }
    } catch (e) { if (!c.signal.aborted) setMessage(e.message); }
    finally { if (alive.current && !c.signal.aborted) setBusy(false); }
  }
  const frozen = busy || Boolean(recovery), duration = preset === "custom" ? minutes : preset;
  return <section className="setup-page"><div className="fs-page-heading"><div><h1>Tạo phiên học</h1><p>Thiết lập nội dung và cách học cho phiên mới.</p></div><button onClick={onSessions}><Icon name="book"/>Danh sách phiên</button></div>
    {recovery && <div className="setup-recovery"><Icon name="refresh"/><div><strong>Tiếp tục chuẩn bị phiên</strong><p>{recovery.sid ? `Phiên đã tạo: ${recovery.sid}. Không tạo lại hay tải lại PDF.` : "Đang giữ yêu cầu tạo trước để kiểm tra kết quả an toàn."}</p></div>{recovery.sid && <button disabled={busy} onClick={() => onOpen(recovery.sid)}>Mở phiên đã tạo</button>}</div>}
    <form id="session-setup-form" onSubmit={launch}><div className="setup-grid"><article className="fs-card setup-fields"><fieldset disabled={frozen}><label htmlFor="setup-goal">Mục tiêu học tập <span className="required">*</span></label><textarea id="setup-goal" value={goal} onChange={e => setGoal(e.target.value)} required maxLength={500} placeholder="Bạn muốn hoàn thành điều gì trong phiên này?" rows={3}/><fieldset className="duration-options"><legend>Thời lượng học <span className="required">*</span></legend>{[["25", "25 phút"], ["50", "50 phút"], ["custom", "Tùy chỉnh"]].map(([key, label]) => <label key={key} className={preset === key ? "selected" : ""}><input type="radio" name="setup-duration" value={key} checked={preset === key} onChange={() => setPreset(key)}/><Icon name="clock" size={16}/>{label}</label>)}</fieldset>{preset === "custom" && <label>Số phút dự kiến<input type="number" min="1" max="1440" step="1" required value={minutes} onChange={e => setMinutes(e.target.value)}/></label>}<fieldset className="activity-options"><legend>Hoạt động chính <span className="required">*</span></legend>{modes.map(([value, label, icon]) => <label key={value} className={mode === value ? "selected" : ""}><input type="radio" name="activity" value={value} checked={mode === value} onChange={() => setMode(value)}/><Icon name={icon} size={25}/><span>{label}</span></label>)}</fieldset></fieldset></article>
    <article className="fs-card setup-documents"><div className="card-heading"><h3>Tài liệu học <span className="muted">(đã chọn {selected.length})</span></h3><Icon name="pdf"/></div><p>Chọn các tệp PDF bạn sẽ sử dụng trong phiên học.</p><div className="setup-search input-icon"><Icon name="search"/><input ref={search} aria-label="Tìm tài liệu thiết lập" value={query} onChange={e => setQuery(e.target.value)} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); setFilter(query); setListRevision(v => v + 1); } }} placeholder="Tìm trong thư viện…"/><button type="button" onClick={() => { setFilter(query); setListRevision(v => v + 1); }}>Tìm</button></div>
    {listError && <div role="alert">{listError}<button type="button" onClick={() => setListRevision(v => v + 1)}>Thử lại thư viện</button></div>}{listBusy && <p role="status">Đang tải tài liệu…</p>}<div className="setup-document-list">{items.map(doc => <label key={doc.id} className="setup-document"><input type="checkbox" disabled={frozen || uploadBusy} checked={selected.some(d => d.id === doc.id)} onChange={e => setSelected(old => e.target.checked ? [...old, doc] : old.filter(d => d.id !== doc.id))}/><span className="pdf-mini"><Icon name="pdf"/></span><span><strong>{doc.filename}</strong><small>{doc.page_count} trang · {(doc.file_size / 1024 / 1024).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} MB</small></span>{linked.includes(doc.id) && <small>Đã gắn</small>}</label>)}</div>{!listBusy && !listError && !items.length && <div className="setup-empty"><Icon name="pdf" size={32}/><p>{filter ? "Không tìm thấy PDF phù hợp." : "Thư viện chưa có PDF. Bạn có thể tải tài liệu hoặc học không PDF."}</p></div>}{cursor && <button type="button" disabled={listBusy} onClick={() => load(cursor)}>Tải thêm tài liệu</button>}
    <div className="setup-document-actions"><button type="button" onClick={() => search.current?.focus()}><Icon name="book"/>Thêm từ thư viện</button><button type="button" disabled={frozen || uploadBusy || uploadUnknown} onClick={() => file.current?.click()}><Icon name="plus"/>{uploadBusy ? "Đang tải PDF…" : "Tải PDF mới"}</button><input className="sr-only" ref={file} type="file" accept="application/pdf" aria-label="Tải PDF thiết lập" onChange={upload}/></div>{uploadUnknown && <p role="alert">Chưa xác nhận kết quả upload. Kiểm tra thư viện để tránh tải trùng.</p>}{selected.length > 0 && <div className="setup-selection"><strong>Đã chọn {selected.length} PDF</strong>{selected.map(doc => <div key={doc.id}><span>{doc.filename}</span><small>{linked.includes(doc.id) ? "Đã gắn" : "Chờ gắn"}</small>{!frozen && <button type="button" className="icon-button" aria-label={"Bỏ chọn " + doc.filename} onClick={() => setSelected(old => old.filter(d => d.id !== doc.id))}><Icon name="close" size={15}/></button>}</div>)}</div>}</article></div>
    <div className="setup-summary fs-card"><span className="stat-symbol"><Icon name="target"/></span><div><strong>Tóm tắt phiên học</strong><p>{goal.trim() || "Chưa nhập mục tiêu"}</p><small>{duration} phút · {modes.find(m => m[0] === mode)?.[1]} · {selected.length} PDF</small></div><button className="primary" disabled={busy || uploadBusy} type="submit"><Icon name="play"/>{busy ? "Đang chuẩn bị…" : recovery ? "Thử lại chuẩn bị và bắt đầu" : "Tạo và bắt đầu"}</button></div></form>
    {stage && <p role="status" className="setup-stage">{stage}</p>}{message && <div className={`setup-message ${message.startsWith("Đã tải PDF") ? "setup-success" : ""}`} role={message.startsWith("Đã tải PDF") ? "status" : "alert"}>{message}</div>}{existing && recovery?.createUncertain && existing !== "list" && <button disabled={busy} onClick={useExisting}>Dùng phiên này để tiếp tục chuẩn bị</button>}{existing && <button onClick={() => existing === "list" ? onSessions() : onOpen(existing)}>Mở phiên hiện có</button>}{recovery && !busy && <div className="setup-recovery-options"><button onClick={() => { persist(null); setLinked([]); setMessage("Đã bỏ kế hoạch trên trình duyệt. Phiên/PDF trên máy chủ vẫn được giữ; kiểm tra danh sách trước khi tạo tiếp."); }}>Bỏ kế hoạch trên trình duyệt</button><button onClick={onSessions}>Kiểm tra danh sách phiên</button></div>}
  </section>;
}
