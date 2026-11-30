import React, { useEffect, useRef, useState } from "react";
import { request } from "./api";

const statuses = {not_started:"Chưa bắt đầu",in_progress:"Đang thực hiện",incomplete:"Thiếu phiên hoặc khảo sát",awaiting_final:"Chờ khảo sát cuối buổi",complete:"Đủ cặp và đã nộp cuối buổi"};
const sessionStates = {ready:"Chờ bắt đầu",running:"Đang học",paused:"Tạm dừng",break:"Nghỉ",completed:"Hoàn tất",cancelled:"Đã hủy"};
const text = value => value === null || value === undefined ? "Không trả lời / chưa ghi nhận" : typeof value === "object" ? JSON.stringify(value) : String(value);
const date = value => value ? new Date(value).toLocaleString("vi-VN") : "Chưa ghi nhận";
const query = filters => new URLSearchParams(Object.entries(filters).filter(([,v]) => v !== "" && v !== null && v !== undefined)).toString();

function Answers({ survey, final = false, catalog }) {
  if (!survey || survey.status === "not_submitted") return <p>Chưa nộp khảo sát.</p>;
  const version = survey.questionnaire_version;
  const versions = final ? catalog.final_versions : catalog.session_versions;
  if (!versions.includes(version)) return <div><p>Chưa hỗ trợ phiên bản: {text(version)}. Không diễn giải bằng câu hỏi khác.</p><pre>{JSON.stringify(survey.payload,null,2)}</pre></div>;
  const payload = survey.payload || {};
  const v2 = version.endsWith("-v2");
  const fields = final ? catalog.sus_questions.map((label,i) => [i,label]) : catalog.session_questions;
  return <div className="admin-answers">
    <p>Phiên bản: {version}{v2 ? " · Bộ câu hỏi đề xuất, chưa duyệt nghiên cứu" : ""}</p>
    {survey.status === "invalid_payload" && <p role="alert">Payload không hợp lệ; không tự điền câu trả lời thiếu.</p>}
    <dl>{fields.map(([key,label]) => <React.Fragment key={key}><dt>{label}</dt><dd>{!final && key === "helpfulness" && payload.answers?.[key] === null ? "Chưa đủ trải nghiệm để đánh giá" : text(final ? payload.sus_answers?.[key] : payload.answers?.[key])}</dd></React.Fragment>)}</dl>
    {final && <p>Nhận xét: {text(payload.comments)}</p>}
    {v2 && <dl>{(final ? ["improvement_priority"] : ["difficulty_steps","actual_experience","expected_experience","prompt_exposure","prompt_timeliness","prompt_clarity"]).map(key => {
      const options = catalog[key]; const value = payload[key];
      const label = v => options?.find(([k]) => k===v)?.[1] || text(v);
      return <React.Fragment key={key}><dt>{catalog.feedback_labels[key]}</dt><dd>{Array.isArray(value) ? value.map(label).join(", ") : label(value)}</dd></React.Fragment>;
    })}</dl>}
  </div>;
}

export default function AdminEvaluationPanel({ onAccessLost }) {
  const [draft,setDraft] = useState({}), [filters,setFilters] = useState({});
  const [rows,setRows] = useState([]), [summary,setSummary] = useState(null), [cursor,setCursor] = useState(null);
  const [detail,setDetail] = useState(null), [history,setHistory] = useState(null), [catalog,setCatalog] = useState(null);
  const [busy,setBusy] = useState(false), [error,setError] = useState("");
  const controller = useRef(null), generation = useRef(0), working = useRef(false), mounted = useRef(true);
  const view = useRef({ filters, detail }); view.current = { filters, detail };
  function clear() { setRows([]);setSummary(null);setCursor(null);setDetail(null);setHistory(null);setCatalog(null); }
  async function run(action) {
    controller.current?.abort(); const c = new AbortController(); controller.current=c;
    const n=++generation.current; working.current=true;setBusy(true);setError("");
    const active=()=>mounted.current && !c.signal.aborted && n===generation.current;
    const api=(path,options={})=>request(path,{...options,signal:c.signal});
    try { await action(api,active); }
    catch(e) {
      if (!active()) return;
      if (e.status===401 || e.status===403) { clear(); c.abort(); onAccessLost(e.status); }
      else { setError(e.message); if(e.status===409) {setRows([]);setSummary(null);setCursor(null);} }
    } finally { if(mounted.current && n===generation.current) {working.current=false;setBusy(false);} }
  }
  function load(nextFilters=filters,next=null) {
    if (!next) {setRows([]);setSummary(null);setCursor(null);}
    setDetail(null);setHistory(null);setFilters(nextFilters);
    run(async(api,active)=>{
      const params=query({...nextFilters,limit:20,...(next?{cursor:next}:{})});
      const page=await api("/admin/evaluations?"+params);
      const [stats,labels]=await Promise.all([api("/admin/evaluations/summary?"+query({...nextFilters,as_of:page.as_of})), catalog || api("/evaluation-questionnaires")]);
      if(!active()) return;
      setRows(old=>next?[...old,...page.items]:page.items);setCursor(page.next_cursor);setSummary(stats);setCatalog(labels);
    });
  }
  function open(id) {
    setDetail(null);setHistory(null);
    run(async(api,active)=>{const result=await api("/admin/evaluations/"+id);if(active())setDetail(result);});
  }
  function readHistory(path,final,next=null) {
    if(!next)setHistory(null);
    run(async(api,active)=>{
      const result=await api(path+"?limit=20"+(next?"&cursor="+next:""));
      if(active())setHistory(old=>({path,final,items:next?[...(old?.items||[]),...result.items]:result.items,next:result.next_cursor}));
    });
  }
  function download() {
    run(async(api,active)=>{
      const blob=await api("/admin/evaluations/export.csv?"+query(filters),{responseType:"blob"});
      if(!active())return;
      const url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="focusstudy-evaluations.csv";a.click();URL.revokeObjectURL(url);
    });
  }
  useEffect(()=>{
    mounted.current=true;load({});
    const refresh=()=>{if(!working.current){
      const v=view.current;
      run(async(api,active)=>{const stats=await api("/admin/evaluations/summary?"+query(v.filters));if(active())setSummary(stats);});
    }};
    window.addEventListener("focus",refresh);const timer=setInterval(refresh,15000);
    return()=>{mounted.current=false;controller.current?.abort();generation.current++;clearInterval(timer);window.removeEventListener("focus",refresh);};
  },[]);
  function apply(e) {
    e.preventDefault(); const values={...draft};
    for(const k of ["created_from","created_to"]) if(values[k]) values[k]=new Date(values[k]).toISOString();
    load(values);
  }
  const edit=(key,value)=>setDraft(old=>({...old,[key]:value}));
  return <section className="admin-evaluation">
    <h2>Quản trị buổi thử</h2>
    <p>Chỉ đọc dữ liệu thử nghiệm. Số buổi không phải số người duy nhất. Không suy ra hiệu quả AI từ A/B.</p>
    <form className="admin-filters" onSubmit={apply}>
      <label>Mã người tham gia (khớp chính xác)<input maxLength={32} value={draft.participant_code||""} onChange={e=>edit("participant_code",e.target.value)} /></label>
      <label>Trạng thái buổi<select value={draft.status||""} onChange={e=>edit("status",e.target.value)}><option value="">Tất cả</option>{Object.entries(statuses).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
      <label>Thứ tự A/B<select value={draft.order||""} onChange={e=>edit("order",e.target.value)}><option value="">Tất cả</option><option value="A_FIRST">A rồi B</option><option value="B_FIRST">B rồi A</option></select></label>
      <label>Protocol<input value={draft.protocol_version||""} onChange={e=>edit("protocol_version",e.target.value)} /></label>
      <label>Loại khảo sát lọc<select value={draft.questionnaire_scope||""} onChange={e=>edit("questionnaire_scope",e.target.value)}><option value="">Không lọc version</option><option value="session">Sau phiên</option><option value="final">Cuối buổi (SUS)</option></select></label>
      <label>Version khảo sát<input list="admin-versions" value={draft.questionnaire_version||""} onChange={e=>edit("questionnaire_version",e.target.value)} /></label>
      <datalist id="admin-versions">{[...(catalog?.session_versions||[]),...(catalog?.final_versions||[])].map(v=><option key={v} value={v}/>)}</datalist>
      <label>Từ thời điểm (giờ máy)<input type="datetime-local" value={draft.created_from||""} onChange={e=>edit("created_from",e.target.value)} /></label>
      <label>Đến thời điểm (giờ máy)<input type="datetime-local" value={draft.created_to||""} onChange={e=>edit("created_to",e.target.value)} /></label>
      <button disabled={busy}>Áp dụng bộ lọc</button>
    </form>
    <button disabled={busy} onClick={()=>load(filters)}>Tải lại danh sách</button>
    <button disabled={busy || !summary} onClick={download}>Tải CSV theo bộ lọc đã áp dụng</button>
    <p className="muted">Phạm vi tối đa 1.000 buổi / 5.000 phiên. CSV: một dòng mỗi buổi, đáp án hiện tại; không gồm revision. Thời gian API/CSV là UTC.</p>
    {busy && <p role="status">Đang tải dữ liệu quản trị…</p>}
    {error && <p role="alert">{error}</p>}
    {summary && <section aria-label="Thống kê buổi thử" className="admin-summary">
      <h3>Trong phạm vi đã lọc: {summary.total_evaluations} buổi</h3>
      <p>Đủ cặp: {summary.pair_complete}/{summary.total_evaluations}; chưa đủ cặp: {summary.pair_incomplete}/{summary.total_evaluations}. Đã nộp cuối buổi: {summary.final_submitted}/{summary.total_evaluations}; chưa nộp: {summary.final_not_submitted}.</p>
      <ul>{Object.entries(summary.status_counts).map(([k,v])=><li key={k}>{statuses[k]}: {v} buổi</li>)}</ul>
      <p>Khảo sát sau phiên (bản hiện tại): {Object.entries(summary.session_surveys_by_version).map(([k,v])=>`${k}: ${v}`).join("; ") || "Chưa có"}</p>
      <p>Khảo sát cuối buổi (bản hiện tại): {Object.entries(summary.final_surveys_by_version).map(([k,v])=>`${k}: ${v}`).join("; ") || "Chưa có"}</p>
      <h4>Điểm SUS về khả dụng (0–100)</h4>
      {summary.sus_by_version.length ? summary.sus_by_version.map(g=><p key={g.version}>{g.version}: trung bình {g.mean_score===null?"chưa tính được":g.mean_score.toFixed(2)}; mẫu hợp lệ {g.sample_size}/{g.submitted} bản đã nộp, không tính được {g.not_calculable}.</p>):<p>Chưa có khảo sát cuối buổi; chưa có điểm SUS.</p>}
    </section>}
    {!detail && <>
      <ul className="admin-list">{rows.map(r=><li key={r.id}><div><strong>{r.participant_code}</strong><p>{r.order==="A_FIRST"?"A → B":"B → A"} · {statuses[r.status]} · {date(r.created_at)}</p></div><button disabled={busy} onClick={()=>open(r.id)}>Xem buổi {r.participant_code}</button></li>)}</ul>
      {!busy && !rows.length && !error && <p>Không có buổi phù hợp.</p>}
      {cursor && <button disabled={busy} onClick={()=>load(filters,cursor)}>Trang tiếp</button>}
    </>}
    {detail && catalog && <section className="admin-detail">
      <button disabled={busy} onClick={()=>{setDetail(null);setHistory(null);}}>Quay về danh sách</button>
      <h3>Buổi {detail.participant_code}</h3>
      <p>{detail.protocol_version} · {detail.order==="A_FIRST"?"A → B":"B → A"} · {statuses[detail.status]}</p>
      <p>{detail.consent_status==="legacy"?"Đã ghi đồng ý theo dữ liệu cũ; chưa ghi nhận phiên bản thông báo/thời điểm xác nhận.":detail.consent_status==="versioned"?`Đồng ý: ${detail.consent_version} · ${date(detail.consented_at)}`:"Chưa có dữ liệu consent."}</p>
      <p>Đủ cặp: {detail.pair_complete?"Có":"Chưa"}; khảo sát cuối buổi: {detail.final_submitted?"Đã nộp":"Chưa nộp"}.</p>
      {!detail.sessions.length && <p>Chưa có phiên liên kết.</p>}
      {detail.sessions.map((s,i)=><article key={s.id}><h4>Lần {i+1} · Điều kiện {s.condition} · {sessionStates[s.status]||s.status}</h4>
        <p>Bắt đầu: {date(s.started_at)}; kết thúc: {date(s.ended_at)}. Kế hoạch: {Number((s.planned_duration_ms/60000).toFixed(2))} phút (không phải thời gian học thực tế).</p>
        <Answers survey={s.survey} catalog={catalog}/>
        <button disabled={busy} onClick={()=>readHistory(`/admin/sessions/${s.id}/survey/history`,false)}>Lịch sử khảo sát lần {i+1}</button>
      </article>)}
      <article><h4>Khảo sát cuối buổi</h4>
        <p>Điểm SUS về khả dụng (0–100): {detail.sus.status==="available"?detail.sus.score:detail.sus.status==="not_submitted"?"Chưa nộp":"Chưa tính được (version hoặc đáp án không hợp lệ)"}</p>
        <Answers survey={detail.final_survey} final catalog={catalog}/>
        <button disabled={busy} onClick={()=>readHistory(`/admin/evaluations/${detail.id}/survey/history`,true)}>Lịch sử khảo sát cuối buổi</button>
      </article>
      {history && <section aria-label="Lịch sử sửa"><h4>Lịch sử sửa khảo sát</h4>{!history.items.length && <p>Chưa có revision được ghi nhận; không dựng lại các lần sửa trước khi triển khai.</p>}
        {history.items.map(r=><article key={r.revision}><h5>Revision {r.revision} · {r.questionnaire_version}</h5>
          {r.provenance==="legacy_snapshot"?<p>Snapshot dữ liệu cũ. Chụp lúc {date(r.captured_at)}; thời điểm sửa/người sửa gốc không được ghi nhận. Mốc nộp gốc đã lưu: {date(r.original_submitted_at)}.</p>:<p>Sửa lúc {date(r.edited_at)} · Mã người sửa: {text(r.editor_id)}</p>}
          <Answers survey={{status:"available",questionnaire_version:r.questionnaire_version,payload:r.payload}} final={history.final} catalog={catalog}/>
        </article>)}
        {history.next && <button disabled={busy} onClick={()=>readHistory(history.path,history.final,history.next)}>Tải thêm revision</button>}
      </section>}
    </section>}
  </section>;
}
