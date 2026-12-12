import React, { useEffect, useRef, useState } from "react";
import { request } from "./api";
import { Icon } from "./Brand";
import { LoadError, SessionRow } from "./StudyCards";
import { openStatuses, closedStatuses } from "./studyUi";

export default function SessionsPanel({ onOpen, onReport, onCreate }) {
  const [group, setGroup] = useState("all"), [draft, setDraft] = useState(""), [search, setSearch] = useState(""), [sort, setSort] = useState("desc"), [revision, setRevision] = useState(0);
  const [page, setPage] = useState({ items: [], next_cursor: null }), [busy, setBusy] = useState(true), [error, setError] = useState("");
  const controller = useRef(null), moreLock = useRef(false);
  async function load(cursor = null) {
    controller.current?.abort(); const c = new AbortController(); controller.current = c;
    setBusy(true); setError("");
    if (!cursor) setPage({ items: [], next_cursor: null });
    const query = new URLSearchParams({ limit: "10", sort_by: "created_at", sort_order: sort });
    if (search) query.set("q", search);
    (group === "open" ? openStatuses : group === "closed" ? closedStatuses : []).forEach(s => query.append("status", s));
    if (cursor) query.set("cursor", cursor);
    try {
      const next = await request("/sessions?" + query, { signal: c.signal });
      if (!c.signal.aborted) setPage(old => ({ ...next, items: cursor ? [...old.items, ...next.items.filter(s => !old.items.some(o => o.id === s.id))] : next.items }));
    } catch (e) { if (!c.signal.aborted) setError(e.message); }
    finally { if (!c.signal.aborted) { setBusy(false); moreLock.current = false; } }
  }
  useEffect(() => { moreLock.current = false; load(); return () => controller.current?.abort(); }, [group, search, sort, revision]);
  return <section className="sessions-page"><div className="fs-page-heading"><div><h1>Phiên học</h1><p>Quản lý và xem lại các phiên học của bạn.</p></div><button className="primary" onClick={onCreate}><Icon name="plus"/>Tạo phiên học</button></div><div className="session-tabs" role="group" aria-label="Nhóm trạng thái phiên">{[["all", "Tất cả"], ["open", "Đang học"], ["closed", "Đã kết thúc"]].map(([key, label]) => <button key={key} aria-pressed={group === key} onClick={() => setGroup(key)}>{label}</button>)}</div><div className="sessions-toolbar"><form className="session-search" onSubmit={e => { e.preventDefault(); const next = draft.trim(); setSearch(next); if (next === search) setRevision(v => v + 1); }}><label className="sr-only" htmlFor="session-query">Tìm mục tiêu hoặc mã phiên</label><div className="input-icon"><Icon name="search"/><input id="session-query" value={draft} onChange={e => setDraft(e.target.value)} maxLength={200} placeholder="Tìm theo mục tiêu học tập…"/></div><button type="submit">Tìm kiếm</button></form><label className="sort-label"><span className="sr-only">Sắp xếp ngày tạo</span><select aria-label="Sắp xếp ngày tạo" value={sort} onChange={e => setSort(e.target.value)}><option value="desc">Mới nhất trước</option><option value="asc">Cũ nhất trước</option></select></label><button className="icon-button" aria-label="Làm mới danh sách phiên" disabled={busy} onClick={() => setRevision(v => v + 1)}><Icon name="refresh"/></button></div>
    {search && <p className="search-summary">Kết quả cho “{search}” <button className="text-button" onClick={() => { setDraft(""); setSearch(""); }}>Xóa tìm kiếm</button></p>}{error && <LoadError message={error} onRetry={() => setRevision(v => v + 1)}/>}{busy && <p role="status">Đang tải phiên học…</p>}
    <ul className="fs-session-list sessions-cards">{page.items.map(s => <SessionRow key={s.id} session={s} onOpen={onOpen} onReport={onReport}/>)}</ul>{!busy && !error && !page.items.length && <div className="fs-card session-empty"><span className="empty-symbol"><Icon name="book" size={36}/></span><h3>{search || group !== "all" ? "Không có phiên phù hợp" : "Chưa có phiên học"}</h3><p>{search || group !== "all" ? "Thử từ khóa khác hoặc chọn nhóm trạng thái khác." : "Bắt đầu bằng một mục tiêu nhỏ và thời lượng phù hợp với bạn."}</p>{!search && group === "all" && <button className="primary" onClick={onCreate}><Icon name="plus"/>Tạo phiên đầu tiên</button>}</div>}{page.next_cursor && !error && <button className="load-more" disabled={busy} onClick={() => { if (!moreLock.current) { moreLock.current = true; load(page.next_cursor); } }}>Tải thêm phiên</button>}<small className="list-timezone">Ngày giờ hiển thị theo Asia/Ho_Chi_Minh.</small>
  </section>;
}
