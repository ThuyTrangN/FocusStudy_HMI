import React, { useEffect, useState } from "react";
import { request } from "./api";
import { Icon } from "./Brand";
import { QuickCreate, LoadError, SessionRow, StatusBadge } from "./StudyCards";
import { studyTime, sessionDate } from "./studyUi";

function ResumeCard({ session, onOpen }) {
  const [document, setDocument] = useState(null);
  useEffect(() => {
    setDocument(null); if (!session.document_id) return;
    const c = new AbortController();
    request("/documents/" + session.document_id, { signal: c.signal }).then(d => { if (!c.signal.aborted) setDocument(d); }).catch(() => {});
    return () => c.abort();
  }, [session.id, session.document_id]);
  return <div className="resume-item"><div className="resume-top"><StatusBadge status={session.status}/><span className="muted">Đã học {studyTime(session.active_ms)}</span></div><div className="resume-content"><span className="document-symbol"><Icon name={document ? "pdf" : "book"} size={30}/></span><div>{document && <strong className="resume-filename">{document.filename}</strong>}<p>{session.goal || "Phiên chưa đặt mục tiêu"}</p><small><Icon name="clock" size={14}/>{Math.round(session.planned_duration_ms / 60000)} phút dự kiến</small></div></div><button className="wide resume-button" onClick={() => onOpen(session.id)}><Icon name="play"/>{session.status === "ready" ? "Mở phiên học" : "Tiếp tục học"}</button></div>;
}
export default function DashboardPanel({ onOpen, onReport, onSessions, onDocuments }) {
  const [suggestedGoal, setSuggestedGoal] = useState(null);
  const [data, setData] = useState(null), [loading, setLoading] = useState(true), [error, setError] = useState(""), [revision, setRevision] = useState(0);
  useEffect(() => {
    const c = new AbortController(); setLoading(true); setError(""); setData(null);
    request("/sessions/dashboard?days=7&recent_limit=3", { signal: c.signal }).then(d => { if (!c.signal.aborted) setData(d); }).catch(e => { if (!c.signal.aborted) setError(e.message); }).finally(() => { if (!c.signal.aborted) setLoading(false); });
    return () => c.abort();
  }, [revision]);
  const sessions = data?.resumable_sessions || (data?.resumable_session ? [data.resumable_session] : []);
  const maximum = Math.max(60000, ...(data?.daily_stats || []).map(d => d.active_ms));
  return <section className="overview-page"><div className="fs-page-heading"><div><h1>Vào nhịp học của bạn.</h1><p>Tổ chức phiên học, quản lý tài liệu và theo dõi quá trình học tập.</p></div><button className="icon-button" aria-label="Làm mới tổng quan" disabled={loading} onClick={() => setRevision(v => v + 1)}><Icon name="refresh"/></button></div>
    <div className="overview-top"><QuickCreate onOpen={onOpen} onSessions={onSessions} suggestedGoal={suggestedGoal}/><article className="fs-card resume-card"><div className="card-heading"><h3>{data ? (sessions.length ? "Tiếp tục phiên học" : "Gợi ý cho phiên học mới") : "Phiên học của bạn"}</h3><Icon name="book"/></div>{loading && <p role="status">Đang tải phiên có thể tiếp tục…</p>}{error && <LoadError message={error} onRetry={() => setRevision(v => v + 1)}/>}{data && (sessions.length ? sessions.map(s => <ResumeCard key={s.id} session={s} onOpen={onOpen}/>) : <div className="empty-inline"><span className="empty-symbol"><Icon name="book" size={30}/></span><h4>Một khởi đầu mới</h4><p>Bạn chưa có phiên đang mở. Chọn một mục tiêu để điền nhanh vào form bên cạnh.</p><div className="goal-suggestions" role="group" aria-label="Gợi ý mục tiêu học tập">{["Đọc và ghi chú một chương", "Ôn lại nội dung bài học", "Hoàn thành bài tập đang dở"].map(text => <button key={text} type="button" onClick={() => setSuggestedGoal({ text })}><Icon name="target" size={14}/>{text}</button>)}</div><div className="empty-card-links"><button onClick={onDocuments}><Icon name="pdf" size={16}/>Mở thư viện PDF</button><button onClick={onSessions}><Icon name="book" size={16}/>Xem các phiên học</button></div><small>Thêm tài liệu trong thư viện hoặc xem lại các phiên đã tạo.</small></div>)}</article></div>
    {loading && <p role="status">Đang tải thống kê học tập…</p>}
    {data && <><div className="overview-stats"><article className="fs-card stat-card"><span className="stat-symbol"><Icon name="clock" size={24}/></span><div><small>Thời gian học hôm nay</small><strong>{studyTime(data.today_active_ms)}</strong><small>{data.today.completed_count} phiên hoàn tất</small></div></article><article className="fs-card stat-card"><span className="stat-symbol"><Icon name="layers" size={24}/></span><div><small>Thời gian học tuần này</small><strong>{studyTime(data.week_active_ms)}</strong><small>{data.week_start} – {data.week_end}</small></div></article></div>
      <div className="overview-bottom"><article className="fs-card chart-card"><div className="card-heading"><h3>Nhịp học 7 ngày gần nhất</h3><small>Phút học thực tế</small></div><div className="study-chart" role="list" aria-label="Thời gian học từng ngày">{data.daily_stats.map(day => { const label = `${day.date}: ${studyTime(day.active_ms)}`; return <div className="chart-day" key={day.date} role="listitem" aria-label={label} title={label}><span className="chart-value" aria-hidden="true">{Number((day.active_ms / 60000).toFixed(1))}</span><div className="chart-track" aria-hidden="true"><div style={{ height: `${day.active_ms / maximum * 100}%`, minHeight: day.active_ms ? 3 : 0 }}/></div><span className="chart-date" aria-hidden="true">{day.date.slice(8)}/{day.date.slice(5, 7)}</span></div>; })}</div><small>Tạm dừng và nghỉ được tính riêng, không cộng vào thời gian học.</small></article><article className="fs-card recent-card"><div className="card-heading"><h3>Phiên học gần đây</h3><button className="text-button" onClick={onSessions}>Xem tất cả<Icon name="right" size={15}/></button></div>{data.recent_sessions.length ? <ul className="fs-session-list">{data.recent_sessions.map(s => <SessionRow key={s.id} session={s} onOpen={onOpen} onReport={onReport} timezone={data.timezone} compact/>)}</ul> : <div className="empty-inline"><Icon name="history" size={28}/><p>Chưa có phiên học. Tạo phiên đầu tiên để bắt đầu hành trình.</p></div>}</article></div><small className="dashboard-updated">Cập nhật {sessionDate(data.as_of, data.timezone)} · {data.timezone}</small></>}
  </section>;
}
