import React, { useEffect, useRef, useState } from "react";
import { useApiScope } from "./useApiScope";

import Questionnaire from "./Questionnaire";

const states = {
  ready: "Chờ bắt đầu",
  running: "Đang học",
  paused: "Tạm dừng",
  break: "Đang nghỉ",
  completed: "Đã hoàn tất",
  cancelled: "Đã hủy",
};

export default function EvaluationPanel({ target, onOpenSession }) {
  const { api, alive } = useApiScope();
  const lock = useRef(false),
    selection = useRef(0),
    createDetailsRef = useRef(null);
  const [rows, setRows] = useState([]),
    [eid, select] = useState(target?.evaluationId || ""),
    [busy, setBusy] = useState(false);
  const [message, notify] = useState(""),
    [form, setForm] = useState(null);
  const [documents, setDocuments] = useState([]),
    [documentId, setDocumentId] = useState("");
  const [catalog, setCatalog] = useState(null);
  const [fieldErrors, setFieldErrors] = useState([]);
  const [pendingCreate, setPendingCreate] = useState(null);
  const [surveyVersion, setSurveyVersion] = useState(0);
  const [sessionUnknown, setSessionUnknown] = useState(false);
  const [sessionError, setSessionError] = useState(null);
  const row = rows.find((r) => r.id === eid);
  async function refresh() {
    setRows(await api("/evaluations"));
    setSessionUnknown(false);
  }
  async function run(action, success) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setFieldErrors([]);
    notify("Đang xử lý…");
    try {
      const result = await action();
      if (alive() && result !== false) notify(success);
    } catch (error) {
      if (alive() && error.name !== "AbortError") {
        if (error.handledInline) {
          notify("");
        } else {
          notify(error.message);
        }
        if (error.status === 422) setFieldErrors(error.details?.issues || []);
        if (error.status === 409) {
          await refresh().catch(() => {});
          if (!error.handledInline) {
            notify(
              error.code === "ACTIVE_SESSION_EXISTS"
                ? "Bạn đang có một phiên học chưa kết thúc. Hãy hoàn tất hoặc hủy phiên đó trước khi tạo phiên mới."
                : error.message || "Trạng thái đã thay đổi. Đã yêu cầu tải lại tiến độ; hãy kiểm tra trước khi tiếp tục.",
            );
          }
        }
      }
    } finally {
      lock.current = false;
      if (alive()) setBusy(false);
    }
  }
  useEffect(() => {
    run(async () => {
      setCatalog(await api("/evaluation-questionnaires"));
      await refresh();
      if (target?.openSurvey) {
        const progress = await api("/evaluations/" + target.evaluationId);
        const session = progress.sessions.find(
          (s) => s.id === target.sessionId,
        );
        if (session?.status === "completed") {
          const path = "/sessions/" + session.id + "/survey";
          const loaded = session.surveyed ? await readSurvey(path) : { saved: null, etag: '"none"' };
          setForm({ path, final: false, ...loaded });
        }
      }
    }, "Đã tải tiến độ buổi đánh giá.");
    return () => {
      selection.current++;
    };
  }, []);
  async function loadDocuments() {
    let cursor = null;
    const items = [];
    do {
      const page = await api(
        "/documents?limit=100" +
          (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""),
      );
      items.push(...page.items);
      cursor = page.next_cursor;
    } while (cursor);
    setDocuments(items);
  }
  function create(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const body = {
      participant_code: values.get("code"),
      order: values.get("order"),
      document_codes: [values.get("d1"), values.get("d2")],
      consent: values.get("consent") === "on",
      consent_version: catalog.consent.version,
    };
    const attempt = pendingCreate || { body, requestId: crypto.randomUUID() };
    setPendingCreate(attempt);
    run(async () => {
      const created = await api("/evaluations", "POST", attempt.body, {
        "X-Idempotency-Key": attempt.requestId,
      });
      setRows((old) => [
        created,
        ...old.filter((item) => item.id !== created.id),
      ]);
      select(created.id);
      setForm(null);
      setPendingCreate(null);
      setSessionError(null);
      if (createDetailsRef.current) createDetailsRef.current.open = false;
      try {
        await refresh();
      } catch {
        notify(
          "Buổi đã tạo. Chưa tải được danh sách; bấm Tải lại tiến độ để thử lại.",
        );
        return false;
      }
    }, "Đã tạo buổi đánh giá.");
  }
  async function readSurvey(path) {
    const response = await api(path, "GET", undefined, {}, { responseType: "response" });
    const saved = await response.json();
    if (!alive()) throw new DOMException("Aborted", "AbortError");
    return { saved, etag: response.headers.get("ETag") };
  }
  function reopen() {
    const token = selection.current;
    run(async () => {
      let loaded;
      try { loaded = await readSurvey(form.path); }
      catch (e) {
        if (e.status !== 404) throw e;
        loaded = { saved: null, etag: '"none"' };
      }
      if (token !== selection.current) return false;
      setForm({ ...form, ...loaded });
      setFieldErrors([]);
      setSurveyVersion(v => v + 1);
    }, "Đã mở lại bản lưu từ máy chủ; các thay đổi chưa lưu được bỏ.");
  }
  function openSurvey(path, exists, final = false) {
    const token = selection.current;
    run(
      async () => {
        const loaded = exists ? await readSurvey(path) : { saved: null, etag: '"none"' };
        if (token !== selection.current) return false;
        setFieldErrors([]);
        setForm({ path, final, ...loaded });
        setSurveyVersion((v) => v + 1);
      },
      exists ? "Đã đọc câu trả lời đã lưu." : "Có thể điền khảo sát.",
    );
  }
  return (
    <section>
      <h2>Buổi đánh giá</h2>
      <p>
        Bản thử pilot. Hiệu quả hỗ trợ ở A/B cần được kiểm chứng khi tích hợp
        Support.
      </p>
      <p role="status">{message}</p>
      {!catalog && <div>
        <p role="status">{busy ? "Đang tải nội dung câu hỏi và thông báo tham gia…" : "Chưa tải được nội dung khảo sát."}</p>
        <button disabled={busy} onClick={() => run(async () => {
          setCatalog(await api("/evaluation-questionnaires"));
          await refresh();
        }, "Đã tải nội dung khảo sát và tiến độ.")}>Tải lại nội dung khảo sát</button>
      </div>}
      {fieldErrors.length > 0 && <div role="alert"><p>Kiểm tra các trường sau:</p><ul>{fieldErrors.map((e,i) => <li key={i}>{catalog?.feedback_labels[e.loc?.at(-1)] || e.loc?.at(-1)}: Giá trị thiếu, vượt giới hạn hoặc không phù hợp với câu trả lời liên quan.</li>)}</ul></div>}
      <fieldset disabled={busy || !catalog}>
        <legend>Thiết lập và tiến độ</legend>
        <details ref={createDetailsRef}>
          <summary>Tạo buổi đánh giá</summary>
          <form onSubmit={create}>
            {pendingCreate && (
              <p>
                Chưa xác nhận được yêu cầu tạo buổi. Bấm “Thử lại tạo buổi” để
                kiểm tra bằng cùng mã yêu cầu.
              </p>
            )}
            <label>
              Mã người tham gia{" "}
              <input required name="code" pattern="[A-Za-z0-9_\\-]{1,32}" />
            </label>
            <label>
              Thứ tự{" "}
              <select name="order">
                <option value="A_FIRST">A rồi B</option>
                <option value="B_FIRST">B rồi A</option>
              </select>
            </label>
            {["d1", "d2"].map((key, i) => (
              <label key={key}>
                Mã tài liệu lượt {i + 1}{" "}
                <input name={key} required maxLength={64} />
              </label>
            ))}
            {catalog && <div><h4>{catalog.consent.title}</h4><p>{catalog.consent.text}</p><p>Phiên bản thông báo: {catalog.consent.version}</p></div>}
            <label><input required name="consent" type="checkbox" /> Tôi đã đọc thông báo và chủ động đồng ý tham gia thử demo theo phiên bản trên.</label>
            <button>{pendingCreate ? "Thử lại tạo buổi" : "Tạo buổi"}</button>
          </form>
        </details>
        <label>
          Chọn buổi{" "}
          <select
            aria-label="Chọn buổi"
            value={eid}
            onChange={(e) => {
              selection.current++;
              setSessionError(null);
              select(e.target.value);
              setForm(null);
              setDocumentId("");
            }}
          >
            <option value="">Chọn buổi đánh giá</option>
            {rows.map((r) => (
              <option key={r.id} value={r.id}>
                {r.participant_code} · {r.order[0]} trước · {r.id.slice(0, 8)}
              </option>
            ))}
          </select>
        </label>
        <button onClick={() => run(refresh, "Đã cập nhật tiến độ.")}>
          Tải lại tiến độ
        </button>
        {row && (
          <>
            <p>{row.consent_version && row.consented_at
              ? `Đã đồng ý: ${row.consent_version} · ${new Date(row.consented_at).toLocaleString("vi-VN")} (thời điểm server)`
              : "Đã ghi đồng ý theo dữ liệu cũ; chưa ghi nhận phiên bản thông báo/thời điểm xác nhận."}</p>
            <h3>Tiến độ {row.order === "A_FIRST" ? "A → B" : "B → A"}</h3>
            <p>
              {row.pair_complete
                ? "Đã đủ hai phiên và khảo sát."
                : "Chưa đủ hai phiên và khảo sát."}
            </p>
            {row.sessions.map((s) => (
              <div key={s.id}>
                <strong>
                  Phiên {s.condition} · {states[s.status]}
                </strong>{" "}
                <button onClick={() => onOpenSession(s.id)}>
                  Mở phiên học
                </button>
                {s.status === "completed" && (
                  <button
                    onClick={() =>
                      openSurvey("/sessions/" + s.id + "/survey", s.surveyed)
                    }
                  >
                    {s.surveyed
                      ? "Xem / sửa khảo sát"
                      : "Điền khảo sát sau phiên"}
                  </button>
                )}
              </div>
            ))}
            {!row.next_condition &&
              !row.pair_complete &&
              row.sessions.every(
                (s) => s.status === "cancelled" || s.surveyed,
              ) && (
                <p>
                  Thiếu phiên trước trong cặp đã thực hiện. Hãy tạo buổi mới để
                  giữ đúng thứ tự thử.
                </p>
              )}
            {row.next_condition && (
              <div>
                <button
                  onClick={() => run(loadDocuments, "Đã tải danh sách PDF.")}
                >
                  Chọn từ tài liệu đã tải lên
                </button>
                <label>
                  PDF dùng cho lượt này{" "}
                  <select
                    value={documentId}
                    onChange={(e) => setDocumentId(e.target.value)}
                  >
                    <option value="">Dùng mã tài liệu, chưa gắn PDF</option>
                    {documents.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.filename}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}
            {sessionUnknown && (
              <p role="alert">
                Chưa xác nhận được phiên đã tạo. Tải lại tiến độ trước khi tạo
                tiếp.
              </p>
            )}
            {sessionError && (
              <div role="alert" className="session-create-alert">
                <p>{sessionError.text}</p>
                {sessionError.activeId && (
                  <button
                    type="button"
                    className="btn-soft-red"
                    onClick={() => onOpenSession(sessionError.activeId)}
                  >
                    Mở phiên đang chạy/chờ
                  </button>
                )}
              </div>
            )}
            {row.next_condition && (
              <button
                disabled={busy || sessionUnknown}
                onClick={() =>
                  run(async () => {
                    const code =
                      row.document_codes[
                        row.next_condition === row.order[0] ? 0 : 1
                      ];
                    let created;
                    try {
                      created = await api("/sessions", "POST", {
                        evaluation_id: eid,
                        condition: row.next_condition,
                        activity_mode: "reading",
                        goal: "Đọc tài liệu " + code,
                        planned_duration_ms: 1500000,
                        document_id: documentId || null,
                      });
                    } catch (err) {
                      if (err.name !== "AbortError") {
                        if (!err.status || err.status >= 500) {
                          setSessionUnknown(true);
                        } else if (err.code === "ACTIVE_SESSION_EXISTS") {
                          setSessionError({
                            text: "Bạn đang có một phiên học chưa kết thúc ở Không gian học. Hãy hoàn tất hoặc hủy phiên đó trước khi tạo phiên mới.",
                            activeId: err.details?.active_session_id || null,
                          });
                          err.handledInline = true;
                        } else {
                          setSessionError({ text: err.message, activeId: null });
                          err.handledInline = true;
                        }
                      }
                      throw err;
                    }
                    setSessionError(null);
                    onOpenSession(created.id);
                  }, "Đã tạo phiên đọc 25 phút.")
                }
              >
                Tạo phiên {row.next_condition} · đọc{" "}
                {
                  row.document_codes[
                    row.next_condition === row.order[0] ? 0 : 1
                  ]
                }{" "}
                (25 phút)
              </button>
            )}
            {row.pair_complete && (
              <button
                onClick={() =>
                  openSurvey(
                    "/evaluations/" + eid + "/survey",
                    row.final_submitted,
                    true,
                  )
                }
              >
                {row.final_submitted
                  ? "Xem / sửa khảo sát cuối buổi"
                  : "Điền khảo sát cuối buổi"}
              </button>
            )}
          </>
        )}
        {form && catalog && (<>
          <button type="button" onClick={reopen}>Mở lại bản đã lưu (bỏ thay đổi chưa lưu)</button>
          <Questionnaire
            catalog={catalog}
            key={form.path + "-" + surveyVersion}
            final={form.final}
            saved={form.saved}
            submit={(body) =>
              run(async () => {
                const response = await api(form.path, "PUT", body, { "If-Match": form.etag || '"none"' }, { responseType: "response" });
                const saved = await response.json();
                if (!alive()) return false;
                setFieldErrors([]);
                setForm({ ...form, saved, etag: response.headers.get("ETag") });
                setSurveyVersion((v) => v + 1);
                notify("Đã lưu câu trả lời.");
                try {
                  await refresh();
                } catch {
                  notify(
                    "Đã lưu câu trả lời. Chưa tải được tiến độ; bấm Tải lại tiến độ để thử lại.",
                  );
                  return false;
                }
              }, "Đã lưu câu trả lời.")
            }
          />
        </>)}
      </fieldset>
    </section>
  );
}
