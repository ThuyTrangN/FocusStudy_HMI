import React, { useState } from "react";

export default function Questionnaire({ final, saved, submit, catalog }) {
  const latest = final ? "sus-vi-pilot-v2" : "session-pilot-v2";
  const [version, setVersion] = useState(saved?.questionnaire_version || latest);
  const [exposure, setExposure] = useState(saved?.prompt_exposure || "");
  const [promptScores, setPromptScores] = useState({ prompt_timeliness: saved?.prompt_timeliness ?? "", prompt_clarity: saved?.prompt_clarity ?? "" });
  const v2 = version === latest;
  const fields = final ? catalog.sus_questions.map((q, i) => [String(i), q]) : catalog.session_questions;
  const labels = catalog.feedback_labels;
  function send(event) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const scores = fields.map(([key]) => data.get(key) === "na" ? null : Number(data.get(key)));
    const optionalText = (key) => String(data.get(key) || "").trim() || null;
    const choices = (key) => data.getAll(key).length ? data.getAll(key) : null;
    const body = final
      ? { questionnaire_version: version, sus_answers: scores, comments: data.get("comments") }
      : { questionnaire_version: version, answers: Object.fromEntries(fields.map(([k], i) => [k, scores[i]])) };
    if (v2 && final) body.improvement_priority = choices("improvement_priority");
    if (v2 && !final) Object.assign(body, {
      difficulty_steps: choices("difficulty_steps"),
      actual_experience: optionalText("actual_experience"),
      expected_experience: optionalText("expected_experience"),
      prompt_exposure: exposure || null,
      prompt_timeliness: exposure === "seen" ? Number(data.get("prompt_timeliness")) : null,
      prompt_clarity: exposure === "seen" ? Number(data.get("prompt_clarity")) : null,
    });
    submit(body);
  }
  const multi = (key) => <fieldset><legend>{labels[key]}</legend>
    {catalog[key].map(([value, label]) => <label key={value}>
      <input type="checkbox" name={key} value={value} defaultChecked={saved?.[key]?.includes(value) || false} /> {label}
    </label>)}
  </fieldset>;
  return <form onSubmit={send}>
    <h3>{final ? "Khảo sát cuối buổi về toàn bộ web" : "Khảo sát sau phiên"}</h3>
    <p>Phiên bản: {version}</p>
    {v2 ? <p role="note">Câu góp ý v2 là đề xuất để thử demo, chưa được nhóm duyệt để thu dữ liệu nghiên cứu chính thức. Có thể không trả lời góp ý; không trả lời khác với điểm thấp.</p>
      : <p>Đang đọc/sửa đúng bản v1. <button type="button" onClick={() => { setVersion(latest); setExposure(""); }}>Chuyển sang v2 (bản đề xuất)</button></p>}
    <p>{final ? "1 = hoàn toàn không đồng ý, 5 = hoàn toàn đồng ý." : "1 = rất thấp, 5 = rất cao."}</p>
    {fields.map(([key, question], i) => <p key={key}><label>{question}{" "}
      <select required name={key} defaultValue={final ? (saved?.sus_answers[i] ?? "") : (saved?.answers[key] ?? (saved && key === "helpfulness" ? "na" : ""))}>
        <option value="">Chọn mức</option>
        {[1,2,3,4,5].map(n => <option key={n}>{n}</option>)}
        {key === "helpfulness" && <option value="na">Chưa đủ trải nghiệm lời nhắc</option>}
      </select></label></p>)}
    {final && <label>Nhận xét (tùy chọn) <textarea name="comments" maxLength={2000} defaultValue={saved?.comments || ""} /></label>}
    {v2 && final && multi("improvement_priority")}
    {v2 && !final && <>
      {multi("difficulty_steps")}
      {["actual_experience", "expected_experience"].map(key => <label key={key}>{labels[key]} (tùy chọn, tối đa 2.000 ký tự)
        <textarea name={key} maxLength={2000} defaultValue={saved?.[key] || ""} />
      </label>)}
      <label>{labels.prompt_exposure}
        <select name="prompt_exposure" value={exposure} onChange={e => { setExposure(e.target.value); setPromptScores({ prompt_timeliness: "", prompt_clarity: "" }); }}>
          <option value="">Không trả lời</option>
          {catalog.prompt_exposure.map(([value,label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      {exposure === "seen" && ["prompt_timeliness", "prompt_clarity"].map(key => <label key={key}>{labels[key]}
        <select required name={key} value={promptScores[key]} onChange={e => setPromptScores(old => ({ ...old, [key]: e.target.value }))}>
          <option value="">Chọn mức</option>{[1,2,3,4,5].map(n => <option key={n}>{n}</option>)}
        </select>
      </label>)}
    </>}
    <button>Lưu câu trả lời</button>
  </form>;
}
