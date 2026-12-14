import React, { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import { request as apiRequest } from "./api";
import {
  duration,
  statuses,
  eventNames,
  feedbackNames,
  reportMessages,
} from "./reportView";

const date = (value) => new Date(value).toLocaleString("vi-VN");

export default function ReportsPanel({ initialSessionId = "" }) {
  const controller = useRef(null), detailController = useRef(null);
  function get(url, signal = controller.current?.signal) {
    return apiRequest(url, {
      responseType: "response",
      signal,
    });
  }
  const [sessions, setSessions] = useState([]),
    [sessionCursor, setSessionCursor] = useState(null);
  const [sid, setSid] = useState(""),
    [report, setReport] = useState(null);
  const [events, setEvents] = useState([]),
    [cursor, setCursor] = useState(null);
  const [error, setError] = useState(""),
    [listError, setListError] = useState("");
  const [busy, setBusy] = useState(false),
    [listBusy, setListBusy] = useState(false);
  const [eventBusy, setEventBusy] = useState(false),
    [downloadBusy, setDownloadBusy] = useState(false);
  const request = useRef(0),
    listRequest = useRef(0);
  async function list(next = null) {
    const token = ++listRequest.current;
    setListBusy(true);
    setListError("");
    try {
      const data = await (
        await get(
          "/api/v1/sessions?limit=20" +
            (next ? "&cursor=" + encodeURIComponent(next) : ""),
        )
      ).json();
      if (token !== listRequest.current) return;
      setSessions((old) =>
        next
          ? [
              ...old,
              ...data.items.filter((x) => !old.some((y) => y.id === x.id)),
            ]
          : data.items,
      );
      setSessionCursor(data.next_cursor);
    } catch (e) {
      if (token === listRequest.current) setListError(e.message);
    } finally {
      if (token === listRequest.current) setListBusy(false);
    }
  }
  async function open(id) {
    const token = ++request.current;
    detailController.current?.abort();
    const current = new AbortController();
    detailController.current = current;
    setSid(id);
    setReport(null);
    setEvents([]);
    setCursor(null);
    setError("");
    setEventBusy(false);
    setDownloadBusy(false);
    setBusy(Boolean(id));
    if (!id) return;
    try {
      const r = await (await get(`/api/v1/sessions/${id}/report`, current.signal)).json();
      if (token !== request.current) return;
      const params = new URLSearchParams({as_of:r.as_of, expected_state_version:r.state_version});
      const timeline = await (await get(`/api/v1/sessions/${id}/events?${params}`, current.signal)).json();
      if (token !== request.current) return;
      setReport(r);
      setEvents(timeline.items);
      setCursor(timeline.next_cursor);
    } catch (e) {
      if (token === request.current && e.name !== "AbortError") {
        setError(e.message);
        if ([401,403,404,409].includes(e.status)) {setReport(null);setEvents([]);setCursor(null);}
      }
    } finally {
      if (token === request.current) setBusy(false);
    }
  }
  async function more() {
    const token = request.current;
    setEventBusy(true);
    setError("");
    try {
      const page = await (
        await get(
          `/api/v1/sessions/${sid}/events?cursor=${encodeURIComponent(cursor)}`,
          detailController.current?.signal,
        )
      ).json();
      if (token !== request.current) return;
      setEvents((old) => [
        ...old,
        ...page.items.filter((x) => !old.some((y) => y.id === x.id)),
      ]);
      setCursor(page.next_cursor);
    } catch (e) {
      if (token === request.current && e.name !== "AbortError") {
        setError(e.message);
        if ([401,403,404,409].includes(e.status)) {setReport(null);setEvents([]);setCursor(null);}
      }
    } finally {
      if (token === request.current) setEventBusy(false);
    }
  }
  async function download() {
    const token = request.current;
    setDownloadBusy(true);
    setError("");
    try {
      const response = await get(`/api/v1/sessions/${sid}/export.csv`, detailController.current?.signal);
      const blob = await response.blob();
      if (token !== request.current) return;
      const url = URL.createObjectURL(blob),
        anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `focusstudy-${sid}.csv`;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      if (token === request.current && e.name !== "AbortError") {
        setError(e.message);
        if ([401,403,404,409].includes(e.status)) {setReport(null);setEvents([]);setCursor(null);}
      }
    } finally {
      if (token === request.current) setDownloadBusy(false);
    }
  }
  useEffect(() => {
    controller.current = new AbortController();
    list();
    if (initialSessionId) open(initialSessionId);
    return () => {
      controller.current.abort();
      detailController.current?.abort();
      request.current++;
      listRequest.current++;
    };
  }, [initialSessionId]);
  return (
    <section className="reports" aria-labelledby="report-title">
      <h2 id="report-title">Báo cáo phiên học</h2>
      <p>Xem lại thời gian học, diễn biến phiên và phản hồi của bạn.</p>
      <label htmlFor="report-session">Chọn phiên học</label>
      <select
        id="report-session"
        value={sid}
        onChange={(e) => open(e.target.value)}
      >
        <option value="">Chọn một phiên để xem</option>
        {sid && !sessions.some((s) => s.id === sid) && (
          <option value={sid}>
            {report?.goal || "Phiên đã chọn từ trang học"}
          </option>
        )}
        {sessions.map((s) => (
          <option key={s.id} value={s.id}>
            {s.goal || "Phiên học"} — {statuses[s.status]} — {s.id.slice(0, 8)}
          </option>
        ))}
      </select>
      <button onClick={() => list()} disabled={listBusy}>
        Tải lại danh sách
      </button>
      {sessionCursor && (
        <button onClick={() => list(sessionCursor)} disabled={listBusy}>
          Thêm phiên
        </button>
      )}
      {listBusy && <p role="status">Đang tải danh sách…</p>}
      {listError && <p role="alert">{listError}</p>}
      {!listBusy && !listError && !sessions.length && (
        <p>Bạn chưa có phiên học. Hãy tạo phiên để bắt đầu.</p>
      )}
      {busy && <p role="status">Đang tải báo cáo…</p>}
      {error && <p role="alert">{error}</p>}
      {sid && (
        <button onClick={() => open(sid)} disabled={busy}>
          Cập nhật báo cáo
        </button>
      )}
      {report && (
        <article className="report-detail-container">
          <h3>Tên phiên: {report.goal || "Phiên học"}</h3>
          <div className="admin-stat-grid report-meta-grid">
            <div className="admin-stat-item">
              <span className="admin-stat-label">Trạng thái</span>
              <span className="admin-stat-box admin-stat-box--accent">{statuses[report.status]}</span>
            </div>
            <div className="admin-stat-item">
              <span className="admin-stat-label">Cập nhật đến</span>
              <span className="admin-stat-box">{date(report.as_of)}</span>
            </div>
          </div>
          <dl className="report-metrics">
            {[
              ["Học", "active_ms"],
              ["Tạm dừng", "paused_ms"],
              ["Nghỉ", "break_ms"],
              ["Đã trôi qua", "elapsed_ms"],
            ].map(([label, key]) => (
              <div key={key}>
                <dt>{label}</dt>
                <dd>{duration(report.summary[key])}</dd>
              </div>
            ))}
          </dl>
          {reportMessages(report).map((m, i) => (
            <p className={"report-message " + m.kind} key={i}>
              {m.text}
            </p>
          ))}
          <p className="report-note">
            Thời gian hoạt động và dấu hiệu quan sát không phải phép đo mức độ
            tập trung.
          </p>
          {(report.availability.calibration === "available" || report.availability.coverage === "available") && (
            <div className="report-section-card">
              <div className="admin-stat-grid report-meta-grid">
                {report.availability.calibration === "available" && (
                  <div className="admin-stat-item">
                    <span className="admin-stat-label">Thời gian hiệu chỉnh (tính riêng)</span>
                    <span className="admin-stat-box">{duration(report.summary.calibration_ms)}</span>
                  </div>
                )}
                {report.availability.coverage === "available" && ["head", "gaze"].map((branch) => (
                  <div key={branch} className="admin-stat-item">
                    <span className="admin-stat-label">{branch === "head" ? "Hướng đầu" : "Hướng mắt"}</span>
                    <span className="admin-stat-box">
                      {duration(report.quality[branch].observed_ms)} · mẫu hợp lệ{" "}
                      {report.quality[branch].valid_ratio == null
                        ? "chưa xác định"
                        : Math.round(report.quality[branch].valid_ratio * 100) + "%"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
          <section className="report-section-card">
            <h3>Dấu hiệu quan sát</h3>
            {report.availability.events !== "available" ? (
              <span className="admin-stat-box">Dữ liệu sự kiện quan sát chưa khả dụng.</span>
            ) : report.event_totals.length ? (
              <div className="admin-stat-grid report-meta-grid">
                {report.event_totals.map((e) => (
                  <div key={e.type} className="admin-stat-item">
                    <span className="admin-stat-label">{eventNames[e.type] || "Dấu hiệu quan sát"}</span>
                    <span className="admin-stat-box">{e.count} lần · {duration(e.duration_ms)}</span>
                  </div>
                ))}
              </div>
            ) : (
              <span className="admin-stat-box">Không ghi nhận sự kiện trong khoảng dữ liệu đã quan sát.</span>
            )}
          </section>
          {Object.keys(report.feedback_counts).length > 0 && (
            <section className="report-section-card">
              <h3>Phản hồi của bạn</h3>
              <div className="admin-stat-grid report-meta-grid">
                {Object.entries(report.feedback_counts).map(([key, count]) => (
                  <div key={key} className="admin-stat-item">
                    <span className="admin-stat-label">{feedbackNames[key] || "Phản hồi khác"}</span>
                    <span className="admin-stat-box">{count} lần</span>
                  </div>
                ))}
              </div>
            </section>
          )}
          {report.availability.support === "available" && (
            <section className="report-section-card">
              <h3>Thông báo và đánh giá</h3>
              <div className="admin-stat-grid report-meta-grid">
                <div className="admin-stat-item">
                  <span className="admin-stat-label">Đã đủ điều kiện</span>
                  <span className="admin-stat-box">{report.prompt_stats.eligible || 0} lần</span>
                </div>
                <div className="admin-stat-item">
                  <span className="admin-stat-label">Đã hiện</span>
                  <span className="admin-stat-box">{report.prompt_stats.shown || 0} lần</span>
                </div>
                <div className="admin-stat-item">
                  <span className="admin-stat-label">Đã nhận phản hồi</span>
                  <span className="admin-stat-box">{report.prompt_stats.answered || 0} lần</span>
                </div>
                <div className="admin-stat-item">
                  <span className="admin-stat-label">Đánh giá hữu ích</span>
                  <span className="admin-stat-box">{report.rating_stats.rated || 0}</span>
                </div>
                <div className="admin-stat-item">
                  <span className="admin-stat-label">Được đánh giá hữu ích</span>
                  <span className="admin-stat-box">{report.rating_stats.helpful || 0} lần</span>
                </div>
              </div>
            </section>
          )}
          <section className="report-section-card">
            <h3>Tài liệu hiện còn liên kết</h3>
            <p className="report-note">Danh sách tại lúc truy vấn, không phải toàn bộ PDF từng đọc hay thời lượng đọc từng PDF. Tải CSV sau có thể thấy danh sách khác.</p>
            {report.linked_documents?.length ? (
              <div className="admin-stat-boxes">
                {report.linked_documents.map((d) => (
                  <span key={d.document_id} className="admin-stat-box">{d.filename}</span>
                ))}
              </div>
            ) : (
              <span className="admin-stat-box">Không có tài liệu hiện còn liên kết.</span>
            )}
          </section>
          <section className="report-section-card">
            <h3>Diễn biến phiên</h3>
            {events.length ? (
              <ol className="report-timeline">
                {events.map((e) => (
                  <li key={e.id}>
                    <time className="admin-stat-box" dateTime={e.start}>{date(e.start)}</time>{" "}
                    <span>
                      {eventNames[e.type] ||
                        (e.category === "system"
                          ? "Thay đổi trạng thái phiên"
                          : "Dấu hiệu quan sát")}
                      {e.end && e.end !== e.start ? ` (đến ${date(e.end)})` : ""}
                      {e.source_end_open ? " · Sự kiện nguồn còn mở; hiển thị đến mốc báo cáo" : ""}
                    </span>
                  </li>
                ))}
              </ol>
            ) : (
              <span className="admin-stat-box">Chưa có diễn biến được ghi nhận.</span>
            )}
          </section>
          {cursor && (
            <button onClick={more} disabled={eventBusy}>
              {eventBusy ? "Đang tải…" : "Xem thêm diễn biến"}
            </button>
          )}
          <div className="report-actions">
            <button
              className="btn-soft-blue"
              onClick={download}
              disabled={!report.is_final || downloadBusy}
            >
              <Download size={16} strokeWidth={1.9} aria-hidden="true" />
              {downloadBusy ? "Đang tải…" : "Tải CSV"}
            </button>
            <button onClick={() => open("")}>Quay lại chọn phiên</button>
          </div>
          {!report.is_final && (
            <p>CSV có thể tải sau khi phiên kết thúc hoặc bị hủy.</p>
          )}
        </article>
      )}
    </section>
  );
}
