import React, { useEffect, useRef, useState } from "react";
import { useApiScope } from "./useApiScope";

const sessionQuestions = [
  ["annoyance", "Bạn cảm thấy phiền đến mức nào?"],
  ["helpfulness", "Bạn thấy lời nhắc hữu ích đến mức nào?"],
  ["control", "Bạn cảm thấy có thể kiểm soát phiên học đến mức nào?"],
  ["self_reported_focus", "Bạn tự đánh giá mức tập trung của mình thế nào?"],
];
const sus = [
  "Tôi muốn sử dụng hệ thống này thường xuyên.",
  "Tôi thấy hệ thống phức tạp quá mức cần thiết.",
  "Tôi thấy hệ thống dễ sử dụng.",
  "Tôi nghĩ mình cần người có chuyên môn hỗ trợ để sử dụng hệ thống.",
  "Tôi thấy các chức năng phối hợp tốt với nhau.",
  "Tôi thấy hệ thống có nhiều điểm thiếu nhất quán.",
  "Tôi nghĩ đa số mọi người sẽ học cách dùng hệ thống rất nhanh.",
  "Tôi thấy việc sử dụng hệ thống khá rườm rà.",
  "Tôi cảm thấy tự tin khi sử dụng hệ thống.",
  "Tôi cần học nhiều thứ trước khi có thể sử dụng hệ thống.",
];
const states = {
  ready: "Chờ bắt đầu",
  running: "Đang học",
  paused: "Tạm dừng",
  break: "Đang nghỉ",
  completed: "Đã hoàn tất",
  cancelled: "Đã hủy",
};

function Questionnaire({ final, saved, submit }) {
  const fields = final
    ? sus.map((question, i) => [String(i), question])
    : sessionQuestions;
  function send(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const values = fields.map(([key]) =>
      form.get(key) === "na" ? null : Number(form.get(key)),
    );
    submit(
      final
        ? {
            questionnaire_version: "sus-vi-pilot-v1",
            sus_answers: values,
            comments: form.get("comments"),
          }
        : {
            questionnaire_version: "session-pilot-v1",
            answers: Object.fromEntries(
              fields.map(([key], i) => [key, values[i]]),
            ),
          },
    );
  }
  return (
    <form onSubmit={send}>
      <h3>
        {final ? "Khảo sát cuối buổi về toàn bộ web" : "Khảo sát sau phiên"}
      </h3>
      <p>
        {final
          ? "1 = hoàn toàn không đồng ý, 5 = hoàn toàn đồng ý."
          : "1 = rất thấp, 5 = rất cao."}
      </p>
      {fields.map(([key, question], i) => (
        <p key={key}>
          <label>
            {question}{" "}
            <select
              required
              name={key}
              defaultValue={
                final
                  ? (saved?.sus_answers[i] ?? "")
                  : (saved?.answers[key] ??
                    (saved && key === "helpfulness" ? "na" : ""))
              }
            >
              <option value="">Chọn mức</option>
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n}>{n}</option>
              ))}
              {key === "helpfulness" && (
                <option value="na">Chưa đủ trải nghiệm lời nhắc</option>
              )}
            </select>
          </label>
        </p>
      ))}
      {final && (
        <label>
          Nhận xét (tùy chọn){" "}
          <textarea
            name="comments"
            maxLength={2000}
            defaultValue={saved?.comments || ""}
          />
        </label>
      )}
      <button>Lưu câu trả lời</button>
    </form>
  );
}

export default function EvaluationPanel({ target, onOpenSession }) {
  const { api, alive } = useApiScope();
  const lock = useRef(false),
    selection = useRef(0);
  const [rows, setRows] = useState([]),
    [eid, select] = useState(target?.evaluationId || ""),
    [busy, setBusy] = useState(false);
  const [message, notify] = useState(""),
    [form, setForm] = useState(null);
  const [documents, setDocuments] = useState([]),
    [documentId, setDocumentId] = useState("");
  const [pendingCreate, setPendingCreate] = useState(null);
  const [surveyVersion, setSurveyVersion] = useState(0);
  const [sessionUnknown, setSessionUnknown] = useState(false);
  const row = rows.find((r) => r.id === eid);
  async function refresh() {
    setRows(await api("/evaluations"));
    setSessionUnknown(false);
  }
  async function run(action, success) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    notify("Đang xử lý…");
    try {
      const result = await action();
      if (alive() && result !== false) notify(success);
    } catch (error) {
      if (alive() && error.name !== "AbortError") {
        notify(error.message);
        if (error.status === 409) {
          await refresh().catch(() => {});
          notify(
            "Trạng thái đã thay đổi. Đã yêu cầu tải lại tiến độ; hãy kiểm tra trước khi tiếp tục.",
          );
        }
      }
    } finally {
      lock.current = false;
      if (alive()) setBusy(false);
    }
  }
  useEffect(() => {
    run(async () => {
      await refresh();
      if (target?.openSurvey) {
        const progress = await api("/evaluations/" + target.evaluationId);
        const session = progress.sessions.find(
          (s) => s.id === target.sessionId,
        );
        if (session?.status === "completed") {
          const path = "/sessions/" + session.id + "/survey";
          setForm({
            path,
            final: false,
            saved: session.surveyed ? await api(path) : null,
          });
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
      consent: true,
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
  function openSurvey(path, exists, final = false) {
    const token = selection.current;
    run(
      async () => {
        const saved = exists ? await api(path) : null;
        if (token !== selection.current) return false;
        setForm({ path, final, saved });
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
      <fieldset disabled={busy}>
        <legend>Thiết lập và tiến độ</legend>
        <details>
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
            <label>
              <input required type="checkbox" /> Tôi đồng ý tham gia pilot và
              cho phép ghi số lượt tương tác trong web.
            </label>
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
            {row.next_condition && (
              <button
                disabled={sessionUnknown}
                onClick={() =>
                  run(async () => {
                    setSessionUnknown(true);
                    const code =
                      row.document_codes[
                        row.next_condition === row.order[0] ? 0 : 1
                      ];
                    const created = await api("/sessions", "POST", {
                      evaluation_id: eid,
                      condition: row.next_condition,
                      activity_mode: "reading",
                      goal: "Đọc tài liệu " + code,
                      planned_duration_ms: 1500000,
                      document_id: documentId || null,
                    });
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
        {form && (
          <Questionnaire
            key={form.path + "-" + surveyVersion}
            final={form.final}
            saved={form.saved}
            submit={(body) =>
              run(async () => {
                const saved = await api(form.path, "PUT", body);
                setForm({ ...form, saved });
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
        )}
      </fieldset>
    </section>
  );
}
