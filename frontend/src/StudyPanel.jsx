import React, { useEffect, useRef, useState } from "react";
import { ApiError } from "./api";
import { useApiScope } from "./useApiScope";
import { actionNames, actions, clock, commandBody, elapsed } from "./sessionView";
import { breakRemaining, studyRemaining, timerText } from "./studyTimers";
import { Icon } from "./Brand";
import { StatusBadge } from "./StudyCards";
import SessionSetup from "./SessionSetup";
import { AddDocumentsDialog, RemoveDocumentDialog } from "./DocumentDialogs";
import { DocumentMenu } from "./DocumentUi";
import { ExternalLink, Trash2 } from "lucide-react";
import PdfTabs from "./PdfTabs";
import WebcamSupport from "./WebcamSupport";
import { useInteractionTracking } from "./useInteractionTracking";
import { readSetup } from "./setupRecovery";

export default function StudyPanel({ sessionId, userId, cameraRequested = false, onOpen, onSessions, onReport, onEvaluation, onChanged, registerLeave }) {
  const { api, alive } = useApiScope();
  const [snapshot, setSnapshot] = useState(null), [links, setLinks] = useState(null), [names, setNames] = useState({}), [loading, setLoading] = useState(true), [busy, setBusy] = useState(false), [message, setMessage] = useState(""), [pending, setPending] = useState(null);
  const [received, setReceived] = useState(0), [now, setNow] = useState(performance.now()), [addDocuments, setAddDocuments] = useState(false), [removeId, setRemoveId] = useState(null), [breakMinutes, setBreakMinutes] = useState("5"), [fullscreen, setFullscreen] = useState(false);
  const lock = useRef(false), generation = useRef(0), current = useRef(null), finishDialog = useRef(null), breakDialog = useRef(null), finishTrigger = useRef(null), breakTrigger = useRef(null), section = useRef(null);
  function accept(s) { current.current = s; setSnapshot(s); const stamp = performance.now(); setReceived(stamp); setNow(stamp); }
  async function refresh() {
    if (!sessionId) return;
    const token = ++generation.current;
    let s, docs;
    for (let n = 0; n < 3; n++) {
      [s, docs] = await Promise.all([api("/sessions/" + sessionId), api(`/sessions/${sessionId}/documents`)]);
      if (token !== generation.current) return;
      if (s.state_version === docs.state_version) break;
    }
    if (s.state_version !== docs.state_version) throw new ApiError("Phiên đang thay đổi. Hãy cập nhật lại.", 409);
    accept(s); setLinks(docs);
    const metadata = await Promise.all(docs.items.map(async d => {
      try { return [d.document_id, await api("/documents/" + d.document_id)]; }
      catch (e) { if (e.status === 404) return [d.document_id, { filename: "PDF không còn khả dụng" }]; throw e; }
    }));
    if (token === generation.current) setNames(Object.fromEntries(metadata));
  }
  async function run(fn) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setMessage("");
    try { await fn(); }
    catch (e) {
      if (alive() && e.name !== "AbortError") {
        setMessage(e.message);
        if (e.status === 404) { current.current = null; setSnapshot(null); setLinks(null); setNames({}); }
        if (e.status === 409) { try { await refresh(); setMessage("Trạng thái phiên đã thay đổi. Đã tải lại; hãy kiểm tra trước khi thao tác tiếp."); } catch { setMessage("Chưa tải lại được trạng thái. Bấm Cập nhật phiên."); } }
      }
    } finally { lock.current = false; if (alive()) { setBusy(false); setLoading(false); } }
  }
  useEffect(() => { if (sessionId) run(refresh); else setLoading(false); return () => { generation.current++; }; }, [sessionId]);
  useEffect(() => { const timer = setInterval(() => setNow(performance.now()), 250); return () => clearInterval(timer); }, []);
  useEffect(() => {
    if (!sessionId) return;
    const sync = () => { if (!lock.current && !pending) run(refresh); };
    const visible = () => { if (!document.hidden) sync(); };
    const timer = setInterval(sync, 15000);
    document.addEventListener("visibilitychange", visible); window.addEventListener("focus", sync); window.addEventListener("online", sync); window.addEventListener("focusstudy:document-deleted", sync);
    return () => { clearInterval(timer); document.removeEventListener("visibilitychange", visible); window.removeEventListener("focus", sync); window.removeEventListener("online", sync); window.removeEventListener("focusstudy:document-deleted", sync); };
  }, [sessionId, pending]);
  useEffect(() => { const changed = () => setFullscreen(Boolean(document.fullscreenElement)); document.addEventListener("fullscreenchange", changed); return () => document.removeEventListener("fullscreenchange", changed); }, []);
  function stopCamera() { window.dispatchEvent(new CustomEvent("focusstudy:stop-camera", { detail: { sessionId } })); }
  async function command(action, retry = false, extra = {}) {
    if (lock.current) return;
    const requested = retry ? pending?.action : action;
    if (["pause", "break", "finish", "cancel"].includes(requested)) stopCamera();
    await run(async () => {
      // Persisted command retries keep the original event_id and payload. GET first
      // reconciles an already committed terminal command without repeating it.
      const latest = await api("/sessions/" + sessionId); accept(latest);
      const attempt = retry ? pending : { action, body: { ...commandBody(latest), ...extra } };
      if (!attempt) return;
      const expectedStatus = { finish: "completed", cancel: "cancelled" }[attempt.action];
      if (retry && latest.status === expectedStatus) { setPending(null); if (attempt.action === "finish") onReport(sessionId,{completed:true}); return; }
      setPending(attempt);
      try {
        await api(`/sessions/${sessionId}/${attempt.action}`, "POST", attempt.body);
        const confirmed = await api("/sessions/" + sessionId); accept(confirmed);
        setPending(null); onChanged?.();
        if (attempt.action === "finish" && confirmed.status === "completed") { finishDialog.current?.close(); onReport(sessionId,{completed:true}); return; }
        await refresh(); setMessage("");
      } catch (e) { if (e.status && e.status < 500) setPending(null); throw e; }
    });
  }
  async function mutateDocument(path, method) {
    if (lock.current || pending) throw new Error("Phiên đang xử lý thao tác khác.");
    lock.current = true; setBusy(true); setMessage("");
    try { await api(path, method); await refresh(); onChanged?.(); }
    catch (e) { if (alive() && e.name !== "AbortError") { setMessage(e.message); if (e.status === 409) await refresh(); } throw e; }
    finally { lock.current = false; if (alive()) setBusy(false); }
  }
  const leaveAttempt=useRef(null), leaveHandler=useRef(null);
  leaveHandler.current=async()=>{
    if(!sessionId)return;
    if(lock.current || pending)throw new Error("Phiên đang xử lý thao tác. Hãy chờ xác nhận trước khi rời màn học.");
    lock.current=true;setBusy(true);stopCamera();
    try{
      let s=await api("/sessions/"+sessionId);accept(s);
      if(!["running","break"].includes(s.status)){leaveAttempt.current=null;return;}
      const body=leaveAttempt.current||commandBody(s);leaveAttempt.current=body;
      try{
        const paused=await api(`/sessions/${sessionId}/pause`,"POST",body);
        accept(paused);leaveAttempt.current=null;
      }catch(error){
        if(error.status && error.status<500)leaveAttempt.current=null;
        // A lost successful response must not keep the user trapped or create
        // another lifecycle event. Read before an explicit retry.
        try{s=await api("/sessions/"+sessionId);accept(s);}catch{throw new Error("Chưa xác nhận được phiên đã tạm dừng. Kiểm tra kết nối rồi thử rời màn học lại.");}
        if(["running","break"].includes(s.status))throw new Error("Chưa tạm dừng được phiên. Bạn vẫn ở màn học; kiểm tra kết nối rồi thử lại.");
        leaveAttempt.current=null;
      }
      onChanged?.();
    }finally{lock.current=false;if(alive())setBusy(false);}
  };
  useEffect(()=>{registerLeave?.(()=>leaveHandler.current());return()=>registerLeave?.(null);},[registerLeave]);
  useEffect(() => {
    if (snapshot?.status !== "running") return;
    if (studyRemaining(snapshot, received, now) === 0 && !lock.current && !pending) {
      stopCamera();
      run(async () => { const value = await api("/sessions/" + sessionId); accept(value); });
    }
  }, [snapshot?.status, now, received, pending]);
  const tracking = useInteractionTracking({ sessionId, snapshot });
  const terminal = snapshot && ["completed", "cancelled"].includes(snapshot.status);
  const remaining = snapshot ? studyRemaining(snapshot, received, now) : 0, rest = snapshot ? breakRemaining(snapshot, received, now) : null;
  function dialogFocus(e) { if (e.key !== "Tab") return; const nodes = e.currentTarget.querySelectorAll('button:not([disabled]),input:not([disabled])'); const first = nodes[0], last = nodes[nodes.length - 1]; if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); } else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); } }
  if (!sessionId) return <SessionSetup userId={userId} onOpen={onOpen} onSessions={onSessions || (() => onOpen(""))}/>;
  return <section ref={section} className={`study study-workspace workspace-${snapshot?.status || "loading"}`} aria-labelledby="study-title"><div className="workspace-heading"><div><div className="workspace-title"><h1 id="study-title">Không gian học của bạn</h1>{snapshot && <StatusBadge status={snapshot.status}/>}</div><p>{snapshot?.goal || "Đang mở phiên học…"}</p></div><div className="workspace-heading-actions"><button disabled={busy} onClick={() => run(refresh)}>Cập nhật phiên</button><button onClick={async () => { try { if (document.fullscreenElement) await document.exitFullscreen(); else await section.current.requestFullscreen(); } catch { setMessage("Trình duyệt chưa cho phép toàn màn hình."); } }}>{fullscreen ? "Thoát toàn màn hình" : "Chế độ toàn màn hình"}</button></div></div>
    {readSetup(userId)?.sid === sessionId && <div className="setup-recovery"><p>Phiên này còn kế hoạch chuẩn bị được lưu trên trình duyệt.</p><button onClick={() => onOpen("")}>Tiếp tục chuẩn bị tài liệu</button></div>}
    {message && <p className="workspace-message" role="alert">{message}</p>}{loading && <p role="status">Đang tải phiên học…</p>}{!snapshot && !loading && <button onClick={onSessions}>Về danh sách phiên</button>}
    {snapshot && <><div className="workspace-grid"><div className="workspace-reading"><div className="workspace-doc-tabs" role="group" aria-label="Tài liệu trong phiên">{links?.items.map(d => <div key={d.document_id} className={snapshot.document_id === d.document_id ? "active" : ""}><button aria-pressed={snapshot.document_id === d.document_id} disabled={busy || Boolean(pending) || (terminal && snapshot.document_id !== d.document_id)} onClick={() => { if (snapshot.document_id !== d.document_id) mutateDocument(`/sessions/${sessionId}/active-document/${d.document_id}`, "PUT").catch(() => {}); }}><Icon name="pdf" size={16}/><span>{names[d.document_id]?.filename || "Đang tải tên PDF…"}</span></button><DocumentMenu name={names[d.document_id]?.filename || "PDF"}><a href={`/api/v1/documents/${d.document_id}/file`} target="_blank" rel="noreferrer"><ExternalLink size={16}/>Mở tab riêng</a>{!terminal && <button disabled={busy || Boolean(pending)} onClick={() => setRemoveId(d.document_id)}><Trash2 size={16}/>Gỡ khỏi phiên</button>}</DocumentMenu></div>)}{!terminal && <button disabled={busy || Boolean(pending)} onClick={() => setAddDocuments(v => !v)} aria-expanded={addDocuments}><Icon name="plus" size={16}/>Thêm PDF</button>}</div>
      {removeId && <RemoveDocumentDialog name={names[removeId]?.filename || "Tài liệu PDF"} onClose={() => setRemoveId(null)} onRemove={() => mutateDocument(`/sessions/${sessionId}/documents/${removeId}`, "DELETE")}/>}
      {addDocuments && !terminal && <AddDocumentsDialog sessionId={sessionId} onClose={() => { setAddDocuments(false); run(refresh); }} onUpdated={refresh}/>}
      <div className="workspace-pdf-stage"><PdfTabs sessionId={snapshot.id} items={links?.items||[]} activeId={snapshot.document_id} names={names} readOnly={terminal}/>{!snapshot.document_id && <div className="workspace-pdf-empty"><Icon name="book" size={45}/><h3>Không gian cho mục tiêu của bạn</h3><p>Học không PDF hoặc thêm tài liệu từ thư viện.</p>{!terminal && <button onClick={() => setAddDocuments(true)}><Icon name="plus"/>Thêm tài liệu</button>}</div>}
      {snapshot.status === "paused" && <div className="paused-overlay"><div><span className="pause-emblem">Ⅱ</span><h3>Phiên đang tạm dừng</h3><p>Nội dung và thời gian học được giữ nguyên.</p><button className="primary" disabled={busy || Boolean(pending)} onClick={() => command("resume")}><Icon name="play"/>Tiếp tục học</button></div></div>}</div>
      <p className="workspace-tracking" aria-label="Trạng thái thu tương tác">{tracking.message} PDF hoặc tab riêng không được quan sát đầy đủ.</p>
    </div><aside className="workspace-sidebar"><article className="fs-card workspace-timer"><p className="timer-label">{snapshot.status === "break" ? "THỜI GIAN NGHỈ" : "THỜI GIAN CÒN LẠI"}</p><div className="workspace-clock"><strong aria-label={snapshot.status === "break" ? "Thời gian nghỉ còn lại" : "Thời gian học còn lại"}>{snapshot.status === "break" ? rest === null ? "— : —" : timerText(rest) : timerText(remaining)}</strong><small>Phiên {Math.round(snapshot.planned_duration_ms / 60000)} phút</small></div><progress max={snapshot.status === "break" ? snapshot.break_duration_ms || 1 : snapshot.planned_duration_ms} value={snapshot.status === "break" ? rest || 0 : remaining} aria-label={snapshot.status === "break" ? "Tiến độ nghỉ" : "Thời gian học còn lại"}/>
      {snapshot.status === "break" && <div className="break-note"><Icon name="clock"/><div><strong>{rest === 0 ? "Đã hết thời gian nghỉ" : "Một chút nghỉ ngơi cho bạn"}</strong><p>{rest === null ? "Phiên nghỉ cũ chưa ghi nhận kế hoạch đếm ngược. Thời gian nghỉ thực tế vẫn được tính riêng." : rest === 0 ? "Chọn Tiếp tục học khi bạn sẵn sàng." : "Thư giãn, hít thở và sẵn sàng quay lại học."}</p></div></div>}
      {snapshot.status === "running" && remaining === 0 && <p className="timer-end-note">Đã hết thời gian học. Đang xác nhận kết thúc phiên với máy chủ.</p>}
      {!terminal && <div className="workspace-lifecycle">{actions[snapshot.status].includes("start") && <button className="primary wide" disabled={busy || Boolean(pending)} onClick={() => command("start")}><Icon name="play"/>Bắt đầu học</button>}{actions[snapshot.status].includes("pause") && !snapshot.calibration_active && <button className="primary wide" disabled={busy || Boolean(pending)} onClick={() => command("pause")}><span aria-hidden="true">Ⅱ</span> Tạm dừng</button>}{(actions[snapshot.status].includes("resume") || snapshot.status === "running" && snapshot.calibration_active) && <button className="primary wide" disabled={busy || Boolean(pending)} onClick={() => command("resume")}><Icon name="play"/>Tiếp tục học</button>}<div>{actions[snapshot.status].includes("break") && <button ref={breakTrigger} disabled={busy || Boolean(pending)} onClick={() => breakDialog.current.showModal()}><Icon name="clock" size={16}/>Nghỉ một chút</button>}{actions[snapshot.status].includes("finish") && <button className="danger-outline" ref={finishTrigger} disabled={busy || Boolean(pending)} onClick={() => finishDialog.current.showModal()}>Kết thúc</button>}</div></div>}
      {snapshot.calibration_active && <p role="status" className="timer-end-note">Đang hiệu chỉnh camera — giờ học được giữ. Đóng hiệu chỉnh rồi bấm Tiếp tục học khi sẵn sàng.</p>}<small className="workspace-elapsed">Đã học <span aria-label="Thời gian học">{clock(elapsed(snapshot, received, now))}</span> · Tạm dừng {clock(snapshot.paused_ms)} · Nghỉ {clock(snapshot.break_ms)}</small>
      {pending && <div className="command-uncertain" role="alert"><p>Chưa xác nhận kết quả. Giữ trạng thái cuối đã biết; thử lại dùng đúng mã lệnh cũ.</p><button disabled={busy} onClick={() => command(pending.action, true)}>Thử lại: {actionNames[pending.action]}</button></div>}
      {terminal && <p>Phiên đã kết thúc. PDF được giữ ở chế độ chỉ xem.</p>}</article>
      {cameraRequested && snapshot.status === "running" && <p className="camera-request-note">Bạn đã chọn dùng camera. Bấm Bật webcam bên dưới khi sẵn sàng cấp quyền.</p>}<WebcamSupport key={snapshot.id} userId={userId} api={api} snapshot={snapshot} onSnapshot={accept}/><article className="workspace-goal"><Icon name="target" size={25}/><div><h3>Mục tiêu phiên học</h3><p>{snapshot.goal}</p></div></article><div className="workspace-secondary"><button onClick={onSessions}>Danh sách phiên</button><button disabled={busy} onClick={() => onReport(snapshot.id)}>Xem báo cáo phiên</button>{!terminal && <button disabled={busy || Boolean(pending)} onClick={() => { if (window.confirm("Hủy phiên học này? PDF trong thư viện vẫn được giữ.")) command("cancel"); }}>Hủy phiên</button>}{snapshot.evaluation_id && <button disabled={busy} onClick={() => onEvaluation({ evaluationId: snapshot.evaluation_id, sessionId: snapshot.id, openSurvey: snapshot.status === "completed" })}>{snapshot.status === "completed" ? "Điền / xem khảo sát sau phiên" : "Về buổi đánh giá"}</button>}</div></aside></div>
    <dialog ref={breakDialog} className="study-dialog" aria-labelledby="break-heading" onKeyDown={dialogFocus} onCancel={() => breakTrigger.current?.focus()}><h2 id="break-heading">Nghỉ một chút</h2><p>Chọn thời lượng nghỉ. Phiên chỉ tiếp tục khi bạn chủ động chọn Tiếp tục học.</p><form onSubmit={e => { e.preventDefault(); breakDialog.current.close(); command("break", false, { duration_ms: Number(breakMinutes) * 60000 }); }}><label>Thời lượng nghỉ (phút)<input type="number" min="1" max="1440" step="1" required value={breakMinutes} onChange={e => setBreakMinutes(e.target.value)} autoFocus/></label><small>Mặc định backend: 5 phút. Cho phép từ 1 đến 1440 phút.</small><div className="dialog-actions"><button type="button" onClick={() => { breakDialog.current.close(); breakTrigger.current?.focus(); }}>Quay lại</button><button className="primary">Bắt đầu nghỉ</button></div></form></dialog>
    <dialog ref={finishDialog} className="study-dialog" aria-labelledby="finish-heading" onKeyDown={dialogFocus} onCancel={() => finishTrigger.current?.focus()}><h2 id="finish-heading">Kết thúc phiên học?</h2><div className="finish-summary"><small>Mục tiêu học tập</small><strong>{snapshot.goal}</strong><small>Thời gian học thực tế hiện tại</small><strong>{clock(elapsed(snapshot, received, now))}</strong></div><p>Phiên đã kết thúc sẽ không tiếp tục ghi thời gian. Tài liệu vẫn được giữ.</p><div className="dialog-actions"><button autoFocus onClick={() => { finishDialog.current.close(); finishTrigger.current?.focus(); }}>Quay lại</button><button className="primary" disabled={busy || Boolean(pending)} onClick={() => { finishDialog.current.close(); command("finish"); }}>Kết thúc và xem báo cáo</button></div></dialog>
    </>}
  </section>;
}
