import React, { useEffect, useRef, useState } from "react";
import { Trash2, Upload } from "lucide-react";
import { useApiScope } from "./useApiScope";
export default function DocumentsPanel({
  onAttach,
  linkedIds = [],
  disabled = false,
}) {
  const { api, alive } = useApiScope();
  const lock = useRef(false),
    sequence = useRef(0);
  const [items, setItems] = useState([]),
    [query, setQuery] = useState(""),
    [cursor, setCursor] = useState(null),
    [message, setMessage] = useState(""),
    [busy, setBusy] = useState(false),
    [retry, setRetry] = useState(null);
  async function load(next = null) {
    const token = ++sequence.current;
    const page = await api(
      "/documents?limit=20&query=" +
        encodeURIComponent(query) +
        (next ? "&cursor=" + encodeURIComponent(next) : ""),
    );
    if (token !== sequence.current) return;
    setItems((old) =>
      next
        ? [...old, ...page.items.filter((x) => !old.some((y) => y.id === x.id))]
        : page.items,
    );
    setCursor(page.next_cursor);
  }
  async function run(fn) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setMessage("");
    try {
      await fn();
    } catch (e) {
      if (alive() && e.name !== "AbortError") setMessage(e.message);
    } finally {
      lock.current = false;
      if (alive()) setBusy(false);
    }
  }
  useEffect(() => {
    run(() => load());
  }, []);
  async function attach(doc) {
    try {
      await onAttach(doc);
      if (!alive()) return;
      setRetry(null);
      setMessage("Đã gắn tài liệu vào phiên. Chọn Đọc để mở.");
    } catch (e) {
      if (alive()) {
        setRetry(doc);
        setMessage(
          "PDF vẫn được giữ trong thư viện. Gắn vào phiên chưa thành công: " +
            e.message,
        );
      }
    }
  }
  async function upload(e) {
    e.preventDefault();
    const data = new FormData(e.currentTarget),
      form = e.currentTarget;
    await run(async () => {
      const doc = await api("/documents", "POST", data);
      if (!alive()) return;
      setItems((old) => [doc, ...old.filter((x) => x.id !== doc.id)]);
      form.reset();
      setMessage("Đã lưu PDF trong thư viện.");
      if (onAttach) await attach(doc);
    });
  }
  async function remove(doc) {
    await run(async () => {
      const usage = await api("/documents/" + doc.id + "/usage");
      if (
        !window.confirm(
          `Xóa “${doc.filename}” khỏi thư viện? Tại thời điểm kiểm tra, có ${usage.session_count} phiên dùng tài liệu. Khi xóa sẽ gỡ tất cả liên kết hiện có. Phiên học và khảo sát được giữ lại.`,
        )
      )
        return;
      let notice = "Đã xóa khỏi thư viện.";
      try {
        await api("/documents/" + doc.id, "DELETE");
      } catch (e) {
        if (e.details?.deletion_committed) notice = e.message;
        else if (e.status === 404) notice = "Tài liệu không còn trong thư viện hoặc không còn khả dụng.";
        else throw e;
      }
      window.dispatchEvent(new CustomEvent("focusstudy:document-deleted", { detail: doc.id }));
      setItems((old) => old.filter((d) => d.id !== doc.id));
      setMessage(notice);
      try { await load(); }
      catch (e) {
        if (alive() && e.name !== "AbortError") setMessage(notice + " Chưa tải lại được danh sách: " + e.message);
      }
    });
  }
  return (
    <section className="library">
      <h2>{onAttach ? "Thêm tài liệu vào phiên" : "Thư viện PDF"}</h2>
      <p>Chọn lại tài liệu đã lưu hoặc tải PDF mới, tối đa 100 MB.</p>
      <fieldset disabled={busy || disabled}>
        <legend>Tài liệu của bạn</legend>
        <form onSubmit={upload}>
          <label>
            Tải PDF mới
            <input
              aria-label="Chọn PDF mới"
              name="file"
              type="file"
              accept="application/pdf"
              required
            />
          </label>
          <button className="btn-soft-green"><Upload size={16} strokeWidth={1.9} aria-hidden="true" />{onAttach ? "Tải lên và gắn" : "Tải lên"}</button>
        </form>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run(() => load());
          }}
        >
          <label>
            Tìm tài liệu
            <input value={query} onChange={(e) => setQuery(e.target.value)} />
          </label>
          <button>Tìm / làm mới</button>
        </form>
        {retry && onAttach && (
          <button onClick={() => run(() => attach(retry))}>
            Thử gắn lại {retry.filename}
          </button>
        )}
        <ul className="document-list">
          {items.map((d) => (
            <li key={d.id}>
              <div>
                <strong>{d.filename}</strong>
                <small>{d.page_count} trang</small>
              </div>
              {onAttach ? (
                <button
                  disabled={linkedIds.includes(d.id)}
                  onClick={() => run(() => attach(d))}
                >
                  {linkedIds.includes(d.id) ? "Đã gắn" : "Gắn vào phiên"}
                </button>
              ) : (
                <>
                  <a
                    href={"/api/v1/documents/" + d.id + "/file"}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Mở PDF
                  </a>
                  <button className="btn-soft-red" onClick={() => remove(d)}><Trash2 size={16} strokeWidth={1.9} aria-hidden="true" />Xóa khỏi thư viện</button>
                </>
              )}
            </li>
          ))}
        </ul>
        {cursor && (
          <button onClick={() => run(() => load(cursor))}>
            Tải thêm tài liệu
          </button>
        )}
      </fieldset>
      {busy && <p role="status">Đang xử lý tài liệu…</p>}
      {!busy && !items.length && <p>Chưa có tài liệu phù hợp.</p>}
      <p role="status">{message}</p>
    </section>
  );
}
