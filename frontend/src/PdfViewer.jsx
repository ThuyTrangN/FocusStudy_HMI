import React, { useEffect, useRef, useState } from "react";
import { request } from "./api";
import PdfPages from "./PdfPages";

export default function PdfViewer({ documentId, name, sessionId, pageCount, readOnly = false }) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [position, setPosition] = useState(null);
  const [draft, setDraft] = useState({ page: "1" });
  const [positionError, setPositionError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(Boolean(sessionId));
  const [saving, setSaving] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const endpoint = sessionId ? "/sessions/" + sessionId + "/documents/" + documentId + "/position" : null;
  const scope = useRef(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [target, setTarget] = useState(null);
  const pending = useRef(null), writing = useRef(false), timer = useRef(null);
  const latest = useRef({ position, readOnly, endpoint });
  latest.current = { position, readOnly, endpoint };
  useEffect(() => () => { clearTimeout(timer.current); pending.current = null; }, [endpoint]);
  async function persist(page) {
    const context = scope.current;
    if (!context || context.signal.aborted || latest.current.readOnly || !latest.current.position) return;
    pending.current = page;
    if (writing.current) return;
    writing.current = true;
    setSaving(true);
    try {
      while (pending.current !== null && !context.signal.aborted) {
        const value = pending.current;
        pending.current = null;
        const saved = await request(latest.current.endpoint, { method: "PUT",
          body: { page_number: value, zoom: latest.current.position.zoom }, signal: context.signal });
        if (context.signal.aborted) return;
        latest.current.position = saved;
        setPosition(saved);
        setPositionError("");
        setMessage("Đã tự động lưu trang đang học.");
      }
    } catch (e) {
      if (!context.signal.aborted) setPositionError(e.status === 409 ? "Phiên đã kết thúc. Không thể lưu thêm vị trí." : e.message);
    } finally {
      writing.current = false;
      if (!context.signal.aborted) setSaving(false);
    }
  }
  function pageChanged(page) {
    setCurrentPage(page);
    setDraft({ page: String(page) });
    clearTimeout(timer.current);
    if (!latest.current.readOnly && latest.current.position && latest.current.position.page_number !== page) {
      setMessage("Đang chờ lưu trang đang học…");
      timer.current = setTimeout(() => persist(page), 500);
    }
  }

  useEffect(() => {
    const c = new AbortController();
    let objectUrl = "";
    setUrl("");
    setError("");
    request("/documents/" + documentId + "/file", { signal: c.signal, responseType: "blob" })
      .then((blob) => {
        if (c.signal.aborted) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch((e) => { if (!c.signal.aborted) setError(e.message); });
    return () => {
      c.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [documentId, retry]);

  useEffect(() => {
    const c = new AbortController();
    scope.current = c;
    setPosition(null);
    setLoading(Boolean(endpoint));
    setSaving(false);
    setPositionError("");
    setMessage("");
    setDraft({ page: "1" });
    if (endpoint) request(endpoint, { signal: c.signal })
      .then((p) => {
        if (c.signal.aborted) return;
        setPosition(p);
        latest.current.position = p;
        setCurrentPage(p.page_number);
        setTarget({ page: p.page_number });
        setDraft({ page: String(p.page_number) });
        setMessage(p.updated_at ? "Đã khôi phục vị trí từ máy chủ." : "Chưa lưu vị trí. Đang dùng trang 1.");
      })
      .catch((e) => { if (!c.signal.aborted) setPositionError(e.message); })
      .finally(() => { if (!c.signal.aborted) setLoading(false); });
    return () => c.abort();
  }, [endpoint, refresh]);

  async function apply(event) {
    event.preventDefault();
    if (readOnly || saving || loading || !position) return;
    const controller = scope.current;
    const page = Number(draft.page);
    if (!Number.isInteger(page) || page < 1 || (pageCount && page > pageCount)) {
      setPositionError("Nhập số trang hợp lệ.");
      return;
    }
    clearTimeout(timer.current);
    setTarget({ page });
    setCurrentPage(page);
    await persist(page);
  }

  const fragment = position ? "#page=" + position.page_number + "&toolbar=0" : "";
  return (
    <section className="reader" aria-label="Vùng đọc PDF">
      <div className="reader-heading">
        <h3>{name || "Tài liệu đang đọc"}</h3>
        <a href={"/api/v1/documents/" + documentId + "/file" + fragment} target="_blank" rel="noreferrer">
          Mở PDF ở tab riêng
        </a>
      </div>
      {endpoint && <section className="reading-position" aria-label="Vị trí đọc PDF">
        <div className="reading-position-heading">
          <strong>Tiếp tục đúng trang bạn đã đọc</strong>
          <span className="badge">{readOnly ? "Chỉ đọc" : "Lưu theo phiên và tài liệu"}</span>
        </div>
        <form onSubmit={apply} className="reading-position-controls">
          <label>Trang PDF
            <input type="number" min="1" max={pageCount || undefined} step="1"
              value={draft.page} disabled={readOnly || loading || !position}
              onChange={(e) => setDraft({ ...draft, page: e.target.value })} required />
          </label>
          <span className="reading-page-count">/ {pageCount || "—"} trang</span>
          <button className="primary" disabled={readOnly || loading || !position}>
            Đi đến và lưu
          </button>
          <button type="button" disabled={loading || saving} onClick={() => setRefresh((n) => n + 1)}>
            Đọc lại vị trí đã lưu
          </button>
        </form>
        {loading && <p role="status">Đang đọc vị trí từ máy chủ…</p>}
        {message && <p role="status" className="reading-position-message">{message}</p>}
        {positionError && <p role="alert">{positionError}</p>}
        <p data-testid="current-page">Đang học trang <strong>{currentPage}</strong>{saving ? " · Đang lưu…" : ""}</p>
        {position && <p className="reading-position-summary" data-testid="saved-position">
          {position.updated_at ? "Vị trí đã lưu" : "Vị trí mặc định"}:
          {" "}trang <strong>{position.page_number}</strong>.
          {" "}{position.updated_at
            ? <>Cập nhật: <time dateTime={position.updated_at}>{new Date(position.updated_at).toLocaleString("vi-VN")}</time>.</>
            : "Chưa có thời điểm lưu."}
        </p>}
        {readOnly && <p>Phiên đã kết thúc. Bạn có thể xem vị trí đã lưu nhưng không thay đổi.</p>}
        <small>Trang đang xem được tự động lưu sau khi bạn dừng cuộn.</small>
      </section>}
      {error ? (
        <div role="alert">
          <p>{error}</p>
          <button onClick={() => setRetry((n) => n + 1)}>Thử tải lại PDF</button>
        </div>
      ) : url ? (
        <PdfPages key={url} url={url} target={target || (!endpoint ? { page: 1 } : null)} onPage={pageChanged} onError={setError} />
      ) : <p role="status">Đang tải PDF…</p>}
      <p className="muted">Bạn có thể cuộn hoặc nhập số trang để tiếp tục học. PDF mở ở tab riêng không đồng bộ vị trí với phiên học.</p>
    </section>
  );
}
