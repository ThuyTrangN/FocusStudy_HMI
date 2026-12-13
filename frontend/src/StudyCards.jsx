import React, { useEffect, useRef, useState } from "react";
import { request } from "./api";
import { Icon } from "./Brand";
import { stateLabels, isOpen, studyTime, sessionDate } from "./studyUi";

export function StatusBadge({ status }) { return <span className={`status-pill status-${status}`}><span/>{stateLabels[status] || status}</span>; }
export function LoadError({ message, onRetry }) { return <div className="load-error" role="alert"><Icon name="alert"/><span>{message}</span><button onClick={onRetry}><Icon name="refresh" size={16}/>Thử lại</button></div>; }
export function SessionRow({ session, onOpen, onReport, timezone, compact = false }) {
  const open = isOpen(session);
  return <li className={`fs-session-row ${compact ? "compact" : ""}`}><span className={`session-symbol ${session.status === "cancelled" ? "cancelled" : ""}`}><Icon name={open ? "play" : session.status === "cancelled" ? "close" : "check"}/></span><div className="session-row-copy"><strong>{session.goal || "Phiên chưa đặt mục tiêu"}</strong><div className="session-meta"><span><Icon name="calendar" size={14}/>{sessionDate(session.created_at, timezone)}</span><span><Icon name="clock" size={14}/>{Math.round(session.planned_duration_ms / 60000)} phút dự kiến</span>{compact && <span>Đã học {studyTime(session.active_ms)}</span>}</div></div><StatusBadge status={session.status}/><button className={open ? "primary" : ""} onClick={() => open ? onOpen(session.id) : onReport(session.id)}><Icon name={open ? "play" : "history"} size={16}/>{open ? session.status === "ready" ? "Mở phiên" : "Tiếp tục học" : "Xem báo cáo"}</button></li>;
}

export function QuickCreate({ onOpen, onSessions, suggestedGoal }) {
  const [preset, setPreset] = useState("25"), [busy, setBusy] = useState(false), [error, setError] = useState(""), [existing, setExisting] = useState(null), [uncertain, setUncertain] = useState(false);
  const controller = useRef(null), lock = useRef(false), goalInput = useRef(null);
  const [goalDraft, setGoalDraft] = useState("");
  useEffect(() => { if (suggestedGoal && !lock.current) { setGoalDraft(suggestedGoal.text); goalInput.current?.focus(); } }, [suggestedGoal]);
  useEffect(() => () => controller.current?.abort(), []);
  async function create(e) {
    e.preventDefault(); if (lock.current || uncertain) return;
    const values = new FormData(e.currentTarget), goal = String(values.get("goal")).trim(), minutes = preset === "custom" ? Number(values.get("minutes")) : Number(preset);
    if (!goal || !Number.isInteger(minutes) || minutes < 1 || minutes > 1440) { setError("Nhập mục tiêu và thời lượng từ 1 đến 1440 phút."); return; }
    lock.current = true; setBusy(true); setError(""); setExisting(null);
    const c = new AbortController(); controller.current = c;
    try {
      const s = await request("/sessions", { method: "POST", body: { goal, planned_duration_ms: minutes * 60000, activity_mode: "reading", condition: "A" }, signal: c.signal });
      if (!c.signal.aborted) onOpen(s.id);
    } catch (e) {
      if (c.signal.aborted) return;
      if (e.code === "ACTIVE_SESSION_EXISTS") {
        setError("Bạn đang có một phiên chưa kết thúc. Hãy mở lại phiên đó trước khi tạo phiên mới.");
        if (e.details?.active_session_id) setExisting(e.details.active_session_id);
      } else if (!e.status || e.status >= 500) { setUncertain(true); setError("Chưa xác nhận được kết quả tạo phiên. Hãy kiểm tra danh sách trước khi tạo lại để tránh trùng phiên."); }
      else setError(e.message);
    } finally { lock.current = false; if (!c.signal.aborted) setBusy(false); }
  }
  return <article className="fs-card quick-create"><h3>Bắt đầu phiên học mới</h3><form onSubmit={create}><fieldset disabled={busy || uncertain}><label htmlFor="quick-goal">Mục tiêu học tập</label><div className="input-icon"><Icon name="target"/><input ref={goalInput} id="quick-goal" name="goal" value={goalDraft} onChange={e => setGoalDraft(e.target.value)} required placeholder="Bạn muốn hoàn thành điều gì?"/></div><fieldset className="duration-options"><legend>Thời lượng phiên học</legend>{[["25", "25 phút"], ["50", "50 phút"], ["custom", "Tùy chỉnh"]].map(([value, label]) => <label key={value} className={preset === value ? "selected" : ""}><input type="radio" name="duration" value={value} checked={preset === value} onChange={() => setPreset(value)}/><Icon name="clock" size={16}/>{label}</label>)}</fieldset>{preset === "custom" && <label className="custom-minutes">Số phút<input name="minutes" type="number" min="1" max="1440" step="1" defaultValue="30" required/></label>}<button className="primary wide"><Icon name="play" size={17}/>{busy ? "Đang tạo phiên…" : "Tạo phiên học"}</button></fieldset></form>{error && <div className="quick-error"><p role="alert">{error}</p>{existing ? <button onClick={() => onOpen(existing)}>Mở phiên hiện có</button> : <button onClick={onSessions}>Kiểm tra danh sách phiên</button>}</div>}<small className="quick-note">Phiên được tạo ở trạng thái chờ. Bạn chọn Bắt đầu khi sẵn sàng.</small></article>;
}
