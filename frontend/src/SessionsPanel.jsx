import React, { useEffect, useRef, useState } from "react";
import { request } from "./api";
import { Icon } from "./Brand";
import { LoadError, SessionRow } from "./StudyCards";
import NumberedPagination from "./NumberedPagination";
import { openStatuses } from "./studyUi";

export default function SessionsPanel({ onOpen, onReport, onCreate, onHistory }) {
  const [pageNumber,setPageNumber]=useState(1),[group, setGroup] = useState("open"), [draft, setDraft] = useState(""), [search, setSearch] = useState(""), [sort, setSort] = useState("desc"), [revision, setRevision] = useState(0);
  const [page, setPage] = useState({ items: [], next_cursor: null }), [busy, setBusy] = useState(true), [error, setError] = useState("");
  const controller = useRef(null), moreLock = useRef(false);
  async function load() {
    controller.current?.abort(); const c = new AbortController(); controller.current = c;
    setBusy(true); setError("");
    setPage(old=>({...old,items:[]}));
    const query = new URLSearchParams({ limit: "10", page:String(pageNumber), sort_by: "created_at", sort_order: sort });
    if (search) query.set("q", search);
    (group === "open" ? openStatuses : [group]).forEach(s => query.append("status", s));
    try {
      const next = await request("/sessions?" + query, { signal: c.signal });
      if(!c.signal.aborted){if(pageNumber>Math.max(1,next.total_pages)){setPageNumber(Math.max(1,next.total_pages));return;}setPage(next);}
    } catch (e) { if (!c.signal.aborted) setError(e.message); }
    finally { if (!c.signal.aborted) { setBusy(false); moreLock.current = false; } }
  }
  useEffect(() => { moreLock.current = false; load(); return () => controller.current?.abort(); }, [group, search, sort, revision, pageNumber]);
  return <section className="sessions-page"><div className="fs-page-heading"><div><h1>Phiên học</h1><p>Bắt đầu hoặc tiếp tục các phiên học chưa kết thúc.</p></div><button className="primary" onClick={onCreate}><Icon name="plus"/>Tạo phiên học</button></div><div className="session-tabs" role="group" aria-label="Nhóm trạng thái phiên">{[["open", "Tất cả phiên chưa kết thúc"], ["ready", "Chờ bắt đầu"], ["running", "Đang học"], ["paused", "Tạm dừng"], ["break", "Đang nghỉ"]].map(([key, label]) => <button key={key} aria-pressed={group === key} onClick={() => {setPageNumber(1);setGroup(key);}}>{label}</button>)}</div><div className="sessions-toolbar"><form className="session-search" onSubmit={e => { e.preventDefault(); const next = draft.trim(); setPageNumber(1);setSearch(next); if (next === search) setRevision(v => v + 1); }}><label className="sr-only" htmlFor="session-query">Tìm mục tiêu hoặc mã phiên</label><div className="input-icon"><Icon name="search"/><input id="session-query" value={draft} onChange={e => setDraft(e.target.value)} maxLength={200} placeholder="Tìm theo mục tiêu học tập…"/></div><button type="submit">Tìm kiếm</button></form><label className="sort-label"><span className="sr-only">Sắp xếp ngày tạo</span><select aria-label="Sắp xếp ngày tạo" value={sort} onChange={e => {setPageNumber(1);setSort(e.target.value);}}><option value="desc">Mới nhất trước</option><option value="asc">Cũ nhất trước</option></select></label><button className="icon-button" aria-label="Làm mới danh sách phiên" disabled={busy} onClick={() => setRevision(v => v + 1)}><Icon name="refresh"/></button></div>
    {search && <p className="search-summary">Kết quả cho “{search}” <button className="text-button" onClick={() => { setDraft(""); setPageNumber(1);setSearch(""); }}>Xóa tìm kiếm</button></p>}{error && <LoadError message={error} onRetry={() => setRevision(v => v + 1)}/>}{busy && <p role="status">Đang tải phiên học…</p>}
    <p className="search-summary">{!busy && !error ? `${page.total_items ?? 0} phiên chưa kết thúc theo bộ lọc` : ""} <button className="text-button" onClick={onHistory}>Xem lịch sử học tập</button></p><ul className="fs-session-list sessions-cards">{page.items.map(s => <SessionRow key={s.id} session={s} onOpen={onOpen} onReport={onReport}/>)}</ul>{!busy && !error && !page.items.length && <div className="fs-card session-empty"><span className="empty-symbol"><Icon name="book" size={36}/></span><h3>{search || group !== "open" ? "Không có phiên phù hợp" : "Không có phiên học đang chờ"}</h3><p>{search || group !== "open" ? "Thử từ khóa khác hoặc chọn nhóm trạng thái khác." : "Các phiên đã hoàn tất hoặc đã hủy nằm trong Lịch sử học tập."}</p>{!search && group === "open" && <button className="primary" onClick={onCreate}><Icon name="plus"/>Bắt đầu phiên mới</button>}</div>}{!error&&<NumberedPagination label="phiên học" page={pageNumber} totalPages={page.total_pages} busy={busy} onPage={setPageNumber}/>}<small className="list-timezone">Ngày giờ hiển thị theo Asia/Ho_Chi_Minh.</small>
  </section>;
}
