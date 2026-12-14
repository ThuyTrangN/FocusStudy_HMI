import React, { useEffect, useRef, useState } from "react";
import { BarChart3, CheckCircle2, Coffee, Pause, Play, Plus, Square } from "lucide-react";
import { ApiError } from "./api";
import { useApiScope } from "./useApiScope";
import {
  states,
  actions,
  actionNames,
  elapsed,
  clock,
  commandBody,
} from "./sessionView";
import DocumentsPanel from "./DocumentsPanel";
import PdfViewer from "./PdfViewer";
import { useInteractionTracking } from "./useInteractionTracking";
import WebcamSupport from "./WebcamSupport";
export default function StudyPanel({
  sessionId,
  onOpen,
  onEvaluation,
  onReport,
  onChanged,
}) {
  const { api, alive } = useApiScope();
  const lock = useRef(false),
    generation = useRef(0);
  const [snapshot, setSnapshot] = useState(null),
    [links, setLinks] = useState(null),
    [names, setNames] = useState({}),
    [received, setReceived] = useState(0),
    [now, setNow] = useState(performance.now());
  const [sessions, setSessions] = useState([]),
    [cursor, setCursor] = useState(null),
    [busy, setBusy] = useState(false),
    [loading, setLoading] = useState(true),
    [message, setMessage] = useState(""),
    [pending, setPending] = useState(null),
    [uncertain, setUncertain] = useState(false);
  async function list(next = null) {
    const page = await api(
      "/sessions?limit=20" +
        (next ? "&cursor=" + encodeURIComponent(next) : ""),
    );
    setSessions((old) =>
      next
        ? [...old, ...page.items.filter((x) => !old.some((y) => x.id === y.id))]
        : page.items,
    );
    setCursor(page.next_cursor);
  }
  function accept(s) {
    setSnapshot(s);
    setReceived(performance.now());
  }
  async function refresh() {
    const token = ++generation.current;
    if (!sessionId) {
      await list();
      return;
    }
    let current, l;
    for (let attempt = 0; attempt < 3; attempt++) {
      [current, l] = await Promise.all([
        api("/sessions/" + sessionId),
        api("/sessions/" + sessionId + "/documents"),
      ]);
      if (token !== generation.current) return;
      if (current.state_version === l.state_version) break;
    }
    if (current.state_version !== l.state_version)
      throw new ApiError(
        "Phiên đang thay đổi ở nơi khác. Hãy cập nhật lại.",
        409,
      );
    accept(current);
    setLinks(l);
    const metadata = await Promise.all(
      l.items.map(async (d) => {
        try {
          return [d.document_id, await api("/documents/" + d.document_id)];
        } catch (e) {
          if (e.status === 404)
            return [d.document_id, { filename: "Tài liệu không còn khả dụng" }];
          throw e;
        }
      }),
    );
    if (token === generation.current) setNames(Object.fromEntries(metadata));
  }
  async function run(fn) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setMessage("");
    try {
      await fn();
    } catch (e) {
      if (alive() && e.name !== "AbortError") {
        setMessage(e.message);
        if (e.status === 404) {
          setSnapshot(null);
          setLinks(null);
          setNames({});
        }
        if (e.status === 409) {
          try {
            await refresh();
            setMessage(
              "Trạng thái phiên đã thay đổi. Đã tải lại; hãy kiểm tra trước khi thao tác tiếp.",
            );
          } catch {
            setMessage(
              "Trạng thái đã thay đổi; chưa tải lại được. Bấm Cập nhật phiên.",
            );
          }
        }
      }
    } finally {
      lock.current = false;
      if (alive()) {
        setBusy(false);
        setLoading(false);
      }
    }
  }
  useEffect(() => {
    run(refresh);
    return () => {
      generation.current++;
    };
  }, [sessionId]);
  useEffect(() => {
    const timer = setInterval(() => setNow(performance.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    if (!sessionId) return;
    const sync = () => {
      if (!lock.current && !pending) run(refresh);
    };
    const timer = setInterval(sync, 15000);
    const visible = () => { if (!document.hidden) sync(); };
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("focus", sync);
    window.addEventListener("focusstudy:document-deleted", sync);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("focus", sync);
      window.removeEventListener("focusstudy:document-deleted", sync);
    };
  }, [sessionId, pending]);
  async function command(action, retry = false) {
    const requested = retry ? pending?.action : action;
    if (["pause", "break", "finish", "cancel"].includes(requested))
      window.dispatchEvent(new CustomEvent("focusstudy:stop-camera", { detail: { sessionId } }));
    await run(async () => {
      const s = retry ? null : await api("/sessions/" + sessionId);
      if (s) accept(s);
      const attempt = retry ? pending : { action, body: commandBody(s) };
      setPending(attempt);
      try {
        await api(
          "/sessions/" + sessionId + "/" + attempt.action,
          "POST",
          attempt.body,
        );
        setPending(null);
        await refresh();
        onChanged();
        setMessage("Đã cập nhật phiên.");
      } catch (e) {
        if (e.status && e.status < 500) setPending(null);
        throw e;
      }
    });
  }
  async function mutateDocument(path, method) {
    if (lock.current) throw new Error("Phiên đang xử lý thao tác khác.");
    lock.current = true;
    setBusy(true);
    setMessage("");
    try {
      const result = await api(path, method);
      setLinks(result);
      await refresh();
      onChanged();
    } catch (e) {
      if (alive()) {
        if (e.status === 409) {
          await refresh();
          setMessage("Phiên đã thay đổi; đã tải lại trạng thái mới.");
        } else setMessage(e.message);
      }
      throw e;
    } finally {
      lock.current = false;
      if (alive()) setBusy(false);
    }
  }
  function create(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    run(async () => {
      setUncertain(true);
      try {
        const s = await api("/sessions", "POST", {
          goal: f.get("goal"),
          planned_duration_ms: Number(f.get("minutes")) * 60000,
          activity_mode: "reading",
          condition: "A",
        });
        setUncertain(false);
        onOpen(s.id);
      } catch (e) {
        if (e.status && e.status < 500) setUncertain(false);
        await list();
        throw e;
      }
    });
  }
  const tracking = useInteractionTracking({ sessionId, snapshot });
  const terminal =
    snapshot && ["completed", "cancelled"].includes(snapshot.status);
  return (
    <section className="study" aria-labelledby="study-title">
      <div className="section-heading">
        <div>
          <p className="eyebrow">TỪNG PHIÊN, TỪNG BƯỚC</p>
          <h2 id="study-title">Không gian học</h2>
        </div>
        <button disabled={busy} onClick={() => run(refresh)}>
          {sessionId ? "Cập nhật phiên" : "Tải lại phiên học"}
        </button>
      </div>
      <p role="status">{message}</p>
      {loading && <p role="status">Đang tải phiên học…</p>}
      {!sessionId && (
        <>
          <div className="card">
            <h3>Tiếp tục phiên đã có</h3>
            <ul className="session-list">
              {sessions.map((s) => (
                <li key={s.id}>
                  <div>
                    <strong>{s.goal || "Phiên học"}</strong>
                    <small>
                      {states[s.status]}
                      {s.evaluation_id ? " · Lượt " + s.condition : ""}
                    </small>
                  </div>
                  <button disabled={busy} onClick={() => onOpen(s.id)}>
                    Mở phiên học
                  </button>
                </li>
              ))}
            </ul>
            {!loading && !sessions.length && (
              <p>Chưa có phiên học. Bạn có thể tạo phiên đầu tiên bên dưới.</p>
            )}
            {cursor && (
              <button disabled={busy} onClick={() => run(() => list(cursor))}>
                Thêm phiên
              </button>
            )}
          </div>
          <form className="card" onSubmit={create}>
            <h3>Bắt đầu một phiên riêng</h3>
            <p>Phiên đọc thông thường, không thuộc buổi đánh giá A/B.</p>
            <fieldset disabled={busy || uncertain}>
              <legend>Kế hoạch học</legend>
              <label>
                Mục tiêu
                <input name="goal" required maxLength={500} />
              </label>
              <label>
                Số phút dự kiến
                <input
                  name="minutes"
                  type="number"
                  min="1"
                  max="1440"
                  defaultValue="25"
                  required
                />
              </label>
              <button className="btn-soft-green"><Plus size={16} strokeWidth={2} aria-hidden="true" />Tạo phiên học</button>
            </fieldset>
            {uncertain && (
              <p role="alert">
                Chưa xác nhận được kết quả tạo phiên. Hãy tải lại danh sách và
                mở phiên đã có trước khi tạo tiếp.
              </p>
            )}
          </form>
        </>
      )}
      {sessionId && !snapshot && !loading && (
        <button onClick={() => onOpen("")}>Về danh sách phiên</button>
      )}
      {snapshot && (
        <>
          <div className="session-hero">
            <div>
              <span className="badge">{states[snapshot.status]}</span>
              <h3>{snapshot.goal || "Phiên học"}</h3>
              <p>
                {snapshot.evaluation_id
                  ? `Thuộc buổi đánh giá · Lượt ${snapshot.condition}`
                  : "Phiên học thông thường"}
              </p>
              <p>
                Dự kiến {Math.round(snapshot.planned_duration_ms / 60000)} phút
              </p>
            </div>
            <div className="timer">
              <span>Thời gian học</span>
              <strong aria-label="Thời gian học">
                {clock(elapsed(snapshot, received, now))}
              </strong>
              <small>
                Tạm dừng {clock(snapshot.paused_ms)} · Nghỉ{" "}
                {clock(snapshot.break_ms)}
              </small>
            </div>
          </div>
          <div className="actions">
            {actions[snapshot.status].map((action) => {
              const tone = action === "start" || action === "resume" || action === "finish"
                ? "btn-soft-green"
                : action === "pause" || action === "break"
                  ? "btn-soft-amber"
                  : action === "cancel"
                    ? "btn-soft-red"
                    : "";
              const ActionIcon = action === "start" || action === "resume" ? Play
                : action === "pause" ? Pause
                  : action === "break" ? Coffee
                    : action === "finish" ? CheckCircle2
                      : action === "cancel" ? Square
                        : null;
              return (
                <button
                  className={tone}
                  key={action}
                  disabled={busy || Boolean(pending)}
                  onClick={() => command(action)}
                >
                  {ActionIcon && <ActionIcon size={16} strokeWidth={1.9} aria-hidden="true" />}
                  {actionNames[action]}
                </button>
              );
            })}
            {pending && (
              <button
                disabled={busy}
                onClick={() => command(pending.action, true)}
              >
                Thử lại: {actionNames[pending.action]}
              </button>
            )}
            <button
              disabled={busy || Boolean(pending)}
              onClick={() => onOpen("")}
            >
              Danh sách phiên
            </button>
            <button className="btn-soft-blue" disabled={busy} onClick={() => onReport(snapshot.id)}>
              <BarChart3 size={16} strokeWidth={1.9} aria-hidden="true" />
              Xem báo cáo phiên
            </button>
            {snapshot.evaluation_id && (
              <button
                disabled={busy}
                className={snapshot.status === "completed" ? "primary" : ""}
                onClick={() =>
                  onEvaluation({
                    evaluationId: snapshot.evaluation_id,
                    sessionId: snapshot.id,
                    openSurvey: snapshot.status === "completed",
                  })
                }
              >
                {snapshot.status === "completed"
                  ? "Điền / xem khảo sát sau phiên"
                  : "Về buổi đánh giá"}
              </button>
            )}
          </div>
          {pending && (
            <p role="alert">
              Chưa xác nhận được kết quả thao tác. Thử lại sẽ dùng đúng mã lệnh
              cũ.
            </p>
          )}
          {terminal && (
            <p className="notice">
              Phiên đã kết thúc. Bạn có thể đọc PDF đang chọn và xem báo cáo;
              tài liệu của phiên được giữ ở chế độ chỉ xem.
            </p>
          )}
          <p className="muted" aria-label="Trạng thái thu tương tác">{tracking.message} Thao tác bên trong trình đọc PDF hoặc tab riêng không được trang này quan sát đầy đủ.</p>
          <WebcamSupport key={snapshot.id} api={api} snapshot={snapshot} onSnapshot={accept} />
          <div className="study-grid">
            <div>
              <section className="card">
                <h3>Tài liệu trong phiên</h3>
                <ul className="document-list">
                  {links?.items.map((d) => (
                    <li key={d.document_id}>
                      <div>
                        <strong>
                          {names[d.document_id]?.filename ||
                            "Đang tải tên tài liệu…"}
                        </strong>
                        {snapshot.document_id === d.document_id && (
                          <small>Đang đọc</small>
                        )}
                      </div>
                      <div className="actions">
                        <button
                          disabled={
                            terminal ||
                            busy ||
                            Boolean(pending) ||
                            snapshot.document_id === d.document_id
                          }
                          onClick={() =>
                            mutateDocument(
                              "/sessions/" +
                                sessionId +
                                "/active-document/" +
                                d.document_id,
                              "PUT",
                            ).catch(() => {})
                          }
                        >
                          Đọc
                        </button>
                        <button
                          disabled={terminal || busy || Boolean(pending)}
                          onClick={() =>
                            mutateDocument(
                              "/sessions/" +
                                sessionId +
                                "/documents/" +
                                d.document_id,
                              "DELETE",
                            ).catch(() => {})
                          }
                        >
                          Gỡ khỏi phiên
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
                {!links?.items.length && (
                  <p>
                    Chưa gắn PDF. Bạn vẫn có thể học mà không dùng tài liệu.
                  </p>
                )}
                <p className="muted">
                  Gỡ khỏi phiên vẫn giữ PDF trong thư viện.
                </p>
              </section>
              {!terminal && (
                <DocumentsPanel
                  disabled={busy || Boolean(pending)}
                  linkedIds={links?.items.map((d) => d.document_id) || []}
                  onAttach={(d) =>
                    mutateDocument(
                      "/sessions/" + sessionId + "/documents/" + d.id,
                      "PUT",
                    )
                  }
                />
              )}
            </div>
            <div>
              {snapshot.document_id ? (
                <PdfViewer
                  key={snapshot.document_id}
                  documentId={snapshot.document_id}
                  name={names[snapshot.document_id]?.filename}
                />
              ) : (
                <div className="reader reader-empty">
                  <h3>Sẵn sàng cho bài đọc tiếp theo</h3>
                  <p>
                    {terminal
                      ? "Phiên này không có PDF đang được chọn."
                      : "Gắn tài liệu từ thư viện, rồi bấm Đọc để mở tại đây."}
                  </p>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
