import React, { useEffect, useRef, useState } from "react";
import { Bell, Target, PencilLine, BookOpen, Clock3, Coffee, ThumbsUp, ThumbsDown, X } from "lucide-react";
import { newEvent } from "./cameraUi";
import { reportReason } from "./reportLabels";
const messages = {
  camera_no_face: "Bạn có muốn kiểm tra vị trí camera?",
  head_turned: "Bạn muốn quay lại mục tiêu học tập?",
  looking_down: "Bạn đang ghi chép hay muốn quay lại mục tiêu?",
  gaze_away: "Bạn muốn tiếp tục với mục tiêu học tập thế nào?",
};
const choices = {
  return_to_study: ["Quay lại mục tiêu", Target], taking_notes: ["Đang ghi chép", PencilLine],
  studying_elsewhere: ["Đang học ngoài web", BookOpen], snooze: ["Nhắc sau", Clock3], take_break: ["Nghỉ một chút", Coffee],
};
function PromptCard({ prompt, api, snapshot, onSnapshot, stopCamera, onDismiss, floating }) {
  const [shown, setShown] = useState(false), [saved, setSaved] = useState(null), [rating, setRating] = useState(null), [busy, setBusy] = useState(false), [error, setError] = useState(""), [ratingError, setRatingError] = useState(""), [ratingBusy, setRatingBusy] = useState(false), [expired, setExpired] = useState(Date.parse(prompt.expires_at) <= Date.now());
  const alive = useRef(true), latest = useRef(snapshot), lock = useRef(false), rateLock = useRef(false), pending = useRef(null), shownBody = useRef({ event_id: newEvent(), client_at: new Date().toISOString() }), rateAttempt = useRef(null);
  latest.current = snapshot; const sid = snapshot.id;
  const live = () => alive.current && latest.current.id === sid;
  async function acknowledge() {
    if (lock.current) return; lock.current = true; setBusy(true); setError("");
    try { await api(`/sessions/${sid}/prompts/${prompt.id}/shown`, "POST", shownBody.current); if (live()) setShown(true); }
    catch { if (live()) setError("Lời nhắc đã hiển thị nhưng chưa xác nhận được với máy chủ."); }
    finally { lock.current = false; if (live()) setBusy(false); }
  }
  useEffect(() => { alive.current = true; acknowledge(); const deadline = Date.parse(prompt.expires_at); const timer = Number.isFinite(deadline) ? setTimeout(() => setExpired(true), Math.max(0, deadline - Date.now())) : null; return () => { alive.current = false; clearTimeout(timer); }; }, [prompt.id]);
  async function answer(choice) {
    if (!shown || lock.current || latest.current.status !== "running" || (expired && !pending.current)) return;
    const attempt = pending.current || { event_id: newEvent(), choice }; pending.current = attempt;
    if (["take_break", "studying_elsewhere"].includes(attempt.choice)) stopCamera();
    lock.current = true; setBusy(true); setError("");
    try {
      const result = await api(`/sessions/${sid}/prompts/${prompt.id}/feedback`, "POST", attempt);
      if (!live()) return;
      pending.current = null; setSaved(attempt.choice);
      if (result.effects?.close_camera) stopCamera();
      if (result.snapshot?.id === sid && result.snapshot.state_version >= latest.current.state_version) onSnapshot(result.snapshot);
    } catch (e) { if (live()) { if ([403,404,409].includes(e.status)) pending.current = null; setError(e.status === 409 ? "Lời nhắc hoặc phiên đã thay đổi. Cập nhật phiên trước khi phản hồi tiếp." : "Chưa đồng bộ phản hồi. Thử lại sẽ dùng đúng yêu cầu và lời nhắc này."); } }
    finally { lock.current = false; if (live()) setBusy(false); }
  }
  async function rate(value) {
    if (!shown || rateLock.current || ["completed", "cancelled"].includes(latest.current.status)) return;
    rateLock.current = true; rateAttempt.current = value; setRatingBusy(true); setRatingError("");
    try { await api(`/sessions/${sid}/prompts/${prompt.id}/rating`, "PUT", { helpful: value }); if (live()) { setRating(value); rateAttempt.current = null; } }
    catch { if (live()) setRatingError("Chưa lưu được đánh giá hữu ích. Bạn có thể thử lại."); }
    finally { rateLock.current = false; if (live()) setRatingBusy(false); }
  }
  const terminal = ["completed", "cancelled"].includes(snapshot.status);
  const reason = reportReason({reason: prompt.reason || (prompt.message_key === "camera_no_face" ? "no_face" : prompt.message_key)});
  const reasonId = `prompt-reason-${prompt.id}`;
  return <aside className={floating ? "support-prompt-v4 support-prompt-floating" : "support-prompt-v4"} aria-label="Lời nhắc học tập" aria-describedby={reasonId} onKeyDown={event => { if (floating && event.key === "Escape" && !busy && !ratingBusy) { event.stopPropagation(); onDismiss(); } }}><header><Bell size={20}/><div><small>Nhắc nhẹ cho phiên học</small><h3>{messages[prompt.message_key] || "Bạn muốn tiếp tục phiên học thế nào?"}</h3></div><button type="button" className="icon-button" aria-label="Đóng lời nhắc" disabled={busy || ratingBusy} onClick={onDismiss}><X size={17}/></button></header>
    <p id={reasonId} className="prompt-reason">{reason ? `Lý do nhắc: ${reason}` : "Lời nhắc giúp bạn kiểm tra lại mục tiêu học hiện tại."}</p>
    {!saved && !expired && <div className="prompt-choice-grid">{(prompt.choices || []).filter(name => choices[name]).map(name => { const [label, Icon] = choices[name]; return <button type="button" key={name} disabled={!shown || busy || snapshot.status !== "running" || Boolean(pending.current)} onClick={() => answer(name)}><Icon size={19}/>{label}</button>; })}</div>}
    {saved && <p role="status">Đã ghi nhận: {choices[saved]?.[0]}. Bạn có thể tiếp tục học.</p>}{expired && !saved && <p role="status">Lời nhắc đã hết hạn. Bạn vẫn có thể đánh giá lời nhắc này.</p>}
    {error && <p role="alert">{error}</p>}{!shown && !busy && <button type="button" onClick={acknowledge}>Thử xác nhận lời nhắc</button>}{pending.current && !busy && <button type="button" disabled={snapshot.status !== "running"} onClick={() => answer(pending.current.choice)}>Thử đồng bộ phản hồi</button>}
    <div className="prompt-rating"><span>Lời nhắc này có hữu ích với bạn?</span><div><button type="button" disabled={!shown || ratingBusy || terminal} aria-pressed={rating === true} onClick={() => rate(true)}><ThumbsUp size={15}/>Hữu ích</button><button type="button" disabled={!shown || ratingBusy || terminal} aria-pressed={rating === false} onClick={() => rate(false)}><ThumbsDown size={15}/>Không hữu ích</button></div></div>{ratingBusy && <p role="status">Đang lưu đánh giá…</p>}{rating !== null && <p role="status">Đã lưu đánh giá hữu ích.</p>}{ratingError && <p role="alert">{ratingError} <button type="button" disabled={ratingBusy || terminal} onClick={() => rate(rateAttempt.current)}>Thử lưu đánh giá</button></p>}
  </aside>;
}
export default function SupportPrompts({ prompt, api, snapshot, onSnapshot, stopCamera }) {
  const [prompts, setPrompts] = useState({ items: [], floatingId: null });

  useEffect(() => {
    if (!prompt) return;
    setPrompts(current => current.items.some(item => item.id === prompt.id)
      ? current
      : { items: [...current.items, prompt], floatingId: prompt.id });
  }, [prompt?.id]);

  function dismiss(id) {
    setPrompts(current => ({
      items: current.items.filter(item => item.id !== id),
      floatingId: current.floatingId === id ? null : current.floatingId,
    }));
  }

  return <div className="support-prompts-v4">
    {prompts.items.map(item => (
      <PromptCard key={item.id} prompt={item} api={api} snapshot={snapshot}
        onSnapshot={onSnapshot} stopCamera={stopCamera}
        floating={item.id === prompts.floatingId && snapshot.support.enabled
          && !snapshot.calibration_active && !["completed", "cancelled"].includes(snapshot.status)}
        onDismiss={() => dismiss(item.id)} />
    ))}
  </div>;
}
