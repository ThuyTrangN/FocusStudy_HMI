import React, { useEffect, useId, useRef, useState } from "react";
import { Check, ChevronDown, Download, RefreshCw, SlidersHorizontal, X } from "lucide-react";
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
    <div className="admin-stat-item"><span className="admin-stat-label">Phiên bản</span><span className="admin-stat-box">{version}</span>{v2 && <span className="muted">Bộ câu hỏi đề xuất, chưa duyệt nghiên cứu</span>}</div>
    {survey.status === "invalid_payload" && <p role="alert">Payload không hợp lệ; không tự điền câu trả lời thiếu.</p>}
    <dl>{fields.map(([key,label]) => <React.Fragment key={key}><dt>{label}</dt><dd className="admin-stat-box">{!final && key === "helpfulness" && payload.answers?.[key] === null ? "Chưa đủ trải nghiệm để đánh giá" : text(final ? payload.sus_answers?.[key] : payload.answers?.[key])}</dd></React.Fragment>)}</dl>
    {final && <div className="admin-stat-item"><span className="admin-stat-label">Nhận xét</span><span className="admin-stat-box">{text(payload.comments)}</span></div>}
    {v2 && <dl>{(final ? ["improvement_priority"] : ["difficulty_steps","actual_experience","expected_experience","prompt_exposure","prompt_timeliness","prompt_clarity"]).map(key => {
      const options = catalog[key]; const value = payload[key];
      const label = v => options?.find(([k]) => k===v)?.[1] || text(v);
      return <React.Fragment key={key}><dt>{catalog.feedback_labels[key]}</dt><dd className="admin-stat-box">{Array.isArray(value) ? value.map(label).join(", ") : label(value)}</dd></React.Fragment>;
    })}</dl>}
  </div>;
}

function SurveyHistory({ history, catalog, busy, onMore }) {
  if (!history) return null;
  return <section aria-label="Lịch sử sửa" className="admin-history-inline">
    <h5>Lịch sử sửa khảo sát</h5>
    {!history.items.length && <p className="muted">Chưa có revision được ghi nhận; không dựng lại các lần sửa trước khi triển khai.</p>}
    {history.items.map(r=><div key={r.revision} className="admin-history-item">
      <strong>Revision {r.revision} · {r.questionnaire_version}</strong>
      {r.provenance==="legacy_snapshot"?<p className="muted">Snapshot dữ liệu cũ. Chụp lúc {date(r.captured_at)}; thời điểm sửa/người sửa gốc không được ghi nhận. Mốc nộp gốc đã lưu: {date(r.original_submitted_at)}.</p>:<p className="muted">Sửa lúc {date(r.edited_at)} · Mã người sửa: {text(r.editor_id)}</p>}
      <Answers survey={{status:"available",questionnaire_version:r.questionnaire_version,payload:r.payload}} final={history.final} catalog={catalog}/>
    </div>)}
    {history.next && <button type="button" disabled={busy} onClick={onMore}>Tải thêm revision</button>}
  </section>;
}

export default function AdminEvaluationPanel({ onAccessLost }) {
  const filterPopoverId = useId();
  const detailTitleId = useId();
  const [draft,setDraft] = useState({}), [filters,setFilters] = useState({});
  const [rows,setRows] = useState([]), [summary,setSummary] = useState(null), [cursor,setCursor] = useState(null);
  const [detail,setDetail] = useState(null), [histories,setHistories] = useState({}), [catalog,setCatalog] = useState(null);
  const [busy,setBusy] = useState(false), [error,setError] = useState("");
  const controller = useRef(null), generation = useRef(0), working = useRef(false), mounted = useRef(true);
  const filterPopoverRef = useRef(null), detailDialogRef = useRef(null);
  const view = useRef({ filters, detail }); view.current = { filters, detail };
  function clear() { setRows([]);setSummary(null);setCursor(null);setDetail(null);setHistories({});setCatalog(null); }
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
    setDetail(null);setHistories({});setFilters(nextFilters);
    run(async(api,active)=>{
      const params=query({...nextFilters,limit:20,...(next?{cursor:next}:{})});
      const page=await api("/admin/evaluations?"+params);
      const [stats,labels]=await Promise.all([api("/admin/evaluations/summary?"+query({...nextFilters,as_of:page.as_of})), catalog || api("/evaluation-questionnaires")]);
      if(!active()) return;
      setRows(old=>next?[...old,...page.items]:page.items);setCursor(page.next_cursor);setSummary(stats);setCatalog(labels);
    });
  }
  function open(id) {
    setDetail(null);setHistories({});
    run(async(api,active)=>{
      const result=await api("/admin/evaluations/"+id);
      if(!active()) return;
      const targets = [
        ...result.sessions.map(s => [`/admin/sessions/${s.id}/survey/history`, false]),
        [`/admin/evaluations/${result.id}/survey/history`, true],
      ];
      const loaded = await Promise.all(
        targets.map(async ([path, final]) => {
          const page = await api(path + "?limit=20");
          return [path, { path, final, items: page.items, next: page.next_cursor }];
        })
      );
      if(!active()) return;
      setDetail(result);
      setHistories(Object.fromEntries(loaded));
    });
  }
  function loadMoreHistory(path,final,next) {
    run(async(api,active)=>{
      const result=await api(path+"?limit=20&cursor="+next);
      if(active())setHistories(old=>({...old,[path]:{path,final,items:[...(old[path]?.items||[]),...result.items],next:result.next_cursor}}));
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
  useEffect(()=>{
    const dialog = detailDialogRef.current;
    if (!dialog) return;
    if (detail && catalog) {
      if (!dialog.open) dialog.showModal();
    } else if (dialog.open) {
      dialog.close();
    }
  }, [detail, catalog]);
  useEffect(()=>{
    const dialog = detailDialogRef.current;
    if (!dialog || "closedBy" in HTMLDialogElement.prototype) return;
    const onBackdropClick = event => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const inside = rect.top <= event.clientY && event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX && event.clientX <= rect.left + rect.width;
      if (!inside) dialog.close();
    };
    dialog.addEventListener("click", onBackdropClick);
    return () => dialog.removeEventListener("click", onBackdropClick);
  }, []);
  function apply(e) {
    e.preventDefault(); const values={...draft};
    for(const k of ["created_from","created_to"]) if(values[k]) values[k]=new Date(values[k]).toISOString();
    filterPopoverRef.current?.hidePopover?.();
    load(values);
  }
  function closeDetail() {
    setDetail(null); setHistories({});
    if (detailDialogRef.current?.open) detailDialogRef.current.close();
  }
  const edit=(key,value)=>setDraft(old=>({...old,[key]:value}));
  return <section className="admin-evaluation">
    <h2>Quản trị buổi thử</h2>
    <p>Chỉ đọc dữ liệu thử nghiệm. Số buổi không phải số người duy nhất. Không suy ra hiệu quả AI từ A/B.</p>
    <div className="admin-filter-actions">
      <button type="button" popoverTarget={filterPopoverId} className="admin-filter-toggle btn-soft-green">
        <SlidersHorizontal size={16} strokeWidth={1.9} aria-hidden="true" />
        Bộ lọc
        <ChevronDown size={15} strokeWidth={2} aria-hidden="true" />
      </button>
      <button type="button" className="btn-soft-green" disabled={busy} onClick={()=>load(filters)}>
        <RefreshCw size={16} strokeWidth={1.9} aria-hidden="true" />
        Tải lại danh sách
      </button>
      <button type="button" className="btn-soft-blue" disabled={busy || !summary} onClick={download}>
        <Download size={16} strokeWidth={1.9} aria-hidden="true" />
        Tải CSV theo bộ lọc đã áp dụng
      </button>
    </div>
    <div id={filterPopoverId} popover="auto" ref={filterPopoverRef} className="admin-filter-popover">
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
        <div className="admin-filter-popover-footer">
          <button type="submit" className="btn-soft-green" disabled={busy}><Check size={16} strokeWidth={2} aria-hidden="true" />Áp dụng</button>
        </div>
      </form>
    </div>
    <p className="muted">Phạm vi tối đa 1.000 buổi / 5.000 phiên. CSV: một dòng mỗi buổi, đáp án hiện tại; không gồm revision. Thời gian API/CSV là UTC.</p>
    {busy && <p role="status">Đang tải dữ liệu quản trị…</p>}
    {error && <p role="alert">{error}</p>}
    {summary && <section aria-label="Thống kê buổi thử" className="admin-summary">
      <div className="admin-summary-header">
        <h3>Trong phạm vi đã lọc</h3>
        <span className="admin-stat-box admin-stat-box--accent">{summary.total_evaluations} buổi</span>
      </div>
      <div className="admin-stat-grid">
        <div className="admin-stat-item"><span className="admin-stat-label">Đủ cặp</span><span className="admin-stat-box">{summary.pair_complete}/{summary.total_evaluations}</span></div>
        <div className="admin-stat-item"><span className="admin-stat-label">Chưa đủ cặp</span><span className="admin-stat-box">{summary.pair_incomplete}/{summary.total_evaluations}</span></div>
        <div className="admin-stat-item"><span className="admin-stat-label">Đã nộp cuối buổi</span><span className="admin-stat-box">{summary.final_submitted}/{summary.total_evaluations}</span></div>
        <div className="admin-stat-item"><span className="admin-stat-label">Chưa nộp cuối buổi</span><span className="admin-stat-box">{summary.final_not_submitted}</span></div>
      </div>
      <div className="admin-summary-row">
        <span className="admin-stat-label">Theo trạng thái buổi</span>
        <div className="admin-stat-boxes">
          {Object.entries(summary.status_counts).length
            ? Object.entries(summary.status_counts).map(([k,v])=><span key={k} className="admin-stat-box"><span className="admin-stat-sublabel">{statuses[k]}:</span> <strong>{v} buổi</strong></span>)
            : <span className="admin-stat-box">Chưa có</span>}
        </div>
      </div>
      <div className="admin-summary-row">
        <span className="admin-stat-label">Khảo sát sau phiên (bản hiện tại)</span>
        <div className="admin-stat-boxes">
          {Object.entries(summary.session_surveys_by_version).length
            ? Object.entries(summary.session_surveys_by_version).map(([k,v])=><span key={k} className="admin-stat-box"><span className="admin-stat-sublabel">{k}:</span> <strong>{v}</strong></span>)
            : <span className="admin-stat-box">Chưa có</span>}
        </div>
      </div>
      <div className="admin-summary-row">
        <span className="admin-stat-label">Khảo sát cuối buổi (bản hiện tại)</span>
        <div className="admin-stat-boxes">
          {Object.entries(summary.final_surveys_by_version).length
            ? Object.entries(summary.final_surveys_by_version).map(([k,v])=><span key={k} className="admin-stat-box"><span className="admin-stat-sublabel">{k}:</span> <strong>{v}</strong></span>)
            : <span className="admin-stat-box">Chưa có</span>}
        </div>
      </div>
      <div className="admin-summary-row">
        <h4>Điểm SUS về khả dụng (0–100)</h4>
        {summary.sus_by_version.length
          ? <div className="admin-sus-grid">{summary.sus_by_version.map(g=><div key={g.version} className="admin-stat-box admin-sus-card">
              <div className="admin-stat-sublabel">{g.version}</div>
              <div>Trung bình: <strong>{g.mean_score===null?"chưa tính được":g.mean_score.toFixed(2)}</strong></div>
              <div>Mẫu hợp lệ: <strong>{g.sample_size}/{g.submitted}</strong> bản đã nộp</div>
              <div>Không tính được: <strong>{g.not_calculable}</strong></div>
            </div>)}</div>
          : <span className="admin-stat-box">Chưa có khảo sát cuối buổi; chưa có điểm SUS.</span>}
      </div>
    </section>}
    <h3 className="admin-list-heading">Các buổi thử</h3>
    <ul className="admin-list">{rows.map(r=><li key={r.id}><div><strong>{r.participant_code}</strong><p>{r.order==="A_FIRST"?"A → B":"B → A"} · {statuses[r.status]} · {date(r.created_at)}</p></div><button disabled={busy} onClick={()=>open(r.id)}>Xem buổi {r.participant_code}</button></li>)}</ul>
    {!busy && !rows.length && !error && <p>Không có buổi phù hợp.</p>}
    {cursor && <button disabled={busy} onClick={()=>load(filters,cursor)}>Trang tiếp</button>}
    <dialog ref={detailDialogRef} closedby="any" aria-labelledby={detailTitleId} className="admin-detail-dialog" onClose={closeDetail}>
      {detail && catalog && <div className="admin-detail-dialog-body">
        <div className="admin-detail-dialog-header">
          <h3 id={detailTitleId}>Buổi {detail.participant_code}</h3>
          <button type="button" disabled={busy} onClick={closeDetail}><X size={16} strokeWidth={2} aria-hidden="true" />Đóng</button>
        </div>
        <section className="admin-detail">
          <div className="admin-detail-meta">
            <div className="admin-stat-grid">
              <div className="admin-stat-item"><span className="admin-stat-label">Protocol</span><span className="admin-stat-box">{detail.protocol_version}</span></div>
              <div className="admin-stat-item"><span className="admin-stat-label">Thứ tự A/B</span><span className="admin-stat-box">{detail.order==="A_FIRST"?"A → B":"B → A"}</span></div>
              <div className="admin-stat-item"><span className="admin-stat-label">Trạng thái</span><span className="admin-stat-box">{statuses[detail.status]}</span></div>
              <div className="admin-stat-item"><span className="admin-stat-label">Đủ cặp</span><span className="admin-stat-box">{detail.pair_complete?"Có":"Chưa"}</span></div>
              <div className="admin-stat-item"><span className="admin-stat-label">Khảo sát cuối buổi</span><span className="admin-stat-box">{detail.final_submitted?"Đã nộp":"Chưa nộp"}</span></div>
            </div>
            <div className="admin-summary-row">
              <span className="admin-stat-label">Đồng ý tham gia</span>
              <span className="admin-stat-box">{detail.consent_status==="legacy"?"Đã ghi đồng ý theo dữ liệu cũ; chưa ghi nhận phiên bản thông báo/thời điểm xác nhận.":detail.consent_status==="versioned"?`${detail.consent_version} · ${date(detail.consented_at)}`:"Chưa có dữ liệu consent."}</span>
            </div>
          </div>
          {!detail.sessions.length && <p className="muted">Chưa có phiên liên kết.</p>}
          {detail.sessions.map((s,i)=>{
            const historyPath = `/admin/sessions/${s.id}/survey/history`;
            return <article key={s.id}>
              <div className="admin-summary-header">
                <h4>Lần {i+1} · Điều kiện {s.condition}</h4>
                <span className="admin-stat-box admin-stat-box--accent">{sessionStates[s.status]||s.status}</span>
              </div>
              <div className="admin-stat-grid">
                <div className="admin-stat-item"><span className="admin-stat-label">Bắt đầu</span><span className="admin-stat-box">{date(s.started_at)}</span></div>
                <div className="admin-stat-item"><span className="admin-stat-label">Kết thúc</span><span className="admin-stat-box">{date(s.ended_at)}</span></div>
                <div className="admin-stat-item"><span className="admin-stat-label">Kế hoạch</span><span className="admin-stat-box">{Number((s.planned_duration_ms/60000).toFixed(2))} phút</span></div>
              </div>
              <p className="muted">Thời lượng kế hoạch không phải thời gian học thực tế.</p>
              <Answers survey={s.survey} catalog={catalog}/>
              <SurveyHistory history={histories[historyPath]} catalog={catalog} busy={busy} onMore={()=>loadMoreHistory(historyPath,false,histories[historyPath].next)}/>
            </article>;
          })}
          <article><h4>Khảo sát cuối buổi</h4>
            <div className="admin-stat-item admin-detail-sus">
              <span className="admin-stat-label">Điểm SUS về khả dụng (0–100)</span>
              <span className={detail.sus.status==="available" ? "admin-stat-box admin-stat-box--accent" : "admin-stat-box"}>{detail.sus.status==="available"?detail.sus.score:detail.sus.status==="not_submitted"?"Chưa nộp":"Chưa tính được (version hoặc đáp án không hợp lệ)"}</span>
            </div>
            <Answers survey={detail.final_survey} final catalog={catalog}/>
            <SurveyHistory history={histories[`/admin/evaluations/${detail.id}/survey/history`]} catalog={catalog} busy={busy} onMore={()=>loadMoreHistory(`/admin/evaluations/${detail.id}/survey/history`,true,histories[`/admin/evaluations/${detail.id}/survey/history`].next)}/>
          </article>
        </section>
      </div>}
    </dialog>
  </section>;
}
