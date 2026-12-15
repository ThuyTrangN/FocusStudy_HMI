import React,{useEffect,useRef,useState} from "react";
import {ArrowLeft,Download,Trash2,BookOpen,ExternalLink,RefreshCw} from "lucide-react";
import {request} from "./api";
import {StatusBadge} from "./StudyCards";
import {ReportTimeline,CameraHistoryCard,CoverageCard,ReportSupport} from "./ReportBlocks";
import {dateTime,measuredTime} from "./reportUi";
import {useReportExport} from "./useReportCsv";
import {ReportObservation,ReportEvents} from "./ReportInsights";
import ReportSurveyLink from "./ReportSurveyLink";
import PdfViewer from "./PdfViewer";
export default function SessionReport({sid,onBack,onDelete,onSurvey}){
  const [report,setReport]=useState(null),[events,setEvents]=useState([]),[cursor,setCursor]=useState(null),[busy,setBusy]=useState(true),[error,setError]=useState(""),[eventError,setEventError]=useState(""),[eventBusy,setEventBusy]=useState(false),[revision,setRevision]=useState(0),[view,setView]=useState(null);
  const scope=useRef(null),lock=useRef(false),loaded=useRef(0);const exporter=useReportExport();
  useEffect(()=>{
    if(view)return;
    let alive=true,timer,final=false;const c=new AbortController();scope.current=c;
    setBusy(true);setReport(null);setEvents([]);setCursor(null);setError("");setEventError("");setView(null);lock.current=false;setEventBusy(false);
    async function refresh(initial=false){
      if(lock.current){timer=setTimeout(()=>refresh(),1000);return;}
      lock.current=true;
      let next;
      try{
        next=await request(`/sessions/${sid}/report`,{signal:c.signal});
        const p=new URLSearchParams({as_of:next.as_of,expected_state_version:next.state_version,limit:100});
        let timeline=await request(`/sessions/${sid}/events?${p}`,{signal:c.signal});
        let items=[...timeline.items];
        while(!initial&&timeline.next_cursor&&items.length<loaded.current){timeline=await request(`/sessions/${sid}/events?cursor=${encodeURIComponent(timeline.next_cursor)}&limit=100`,{signal:c.signal});items.push(...timeline.items);}
        timeline={...timeline,items};
        if(!alive||c.signal.aborted)return;
        final=next.is_final;setReport(next);setEvents(timeline.items);setCursor(timeline.next_cursor);setError("");setEventError("");
      }catch(e){if(alive&&!c.signal.aborted){if(initial&&next){setReport(next);setEventError(e.message);}else setError(initial?(e.status===404?"Phiên học không còn tồn tại hoặc không thể truy cập.":e.message):"Chưa cập nhật được. Bạn đang xem dữ liệu ở lần cập nhật trước.");}}
      finally{lock.current=false;if(alive&&!c.signal.aborted){setBusy(false);if(!final)timer=setTimeout(()=>{if(!document.hidden&&!final)refresh();},10000);}}
    }
    function visible(){clearTimeout(timer);if(!document.hidden&&!final)refresh();}
    document.addEventListener('visibilitychange',visible);refresh(true);
    return()=>{alive=false;c.abort();clearTimeout(timer);document.removeEventListener('visibilitychange',visible);};
  },[sid,revision,Boolean(view)]);
  async function more(){if(lock.current||!cursor)return;lock.current=true;setEventBusy(true);setEventError("");const c=scope.current;try{const p=await request(`/sessions/${sid}/events?cursor=${encodeURIComponent(cursor)}&limit=100`,{signal:c.signal});if(!c.signal.aborted){setEvents(old=>{const values=[...old,...p.items.filter(e=>!old.some(x=>x.id===e.id))];loaded.current=values.length;return values;});setCursor(p.next_cursor);}}catch(e){if(!c.signal.aborted)setEventError(e.message);}finally{lock.current=false;if(!c.signal.aborted)setEventBusy(false);}}
  if(view)return <section className="report-document-view"><div className="fs-page-heading"><div><h1>{view.filename}</h1><p>Tài liệu đang liên kết · Xem từ báo cáo, không ghi vị trí vào phiên.</p></div><button type="button" onClick={()=>setView(null)}>Quay lại báo cáo</button></div><PdfViewer key={view.document_id} documentId={view.document_id} name={view.filename}/></section>;
  return <section className="session-report-v5"><div className="fs-page-heading"><div><h1>Báo cáo phiên học</h1><p>Thời gian, diễn biến và dữ liệu đã ghi nhận của phiên.</p></div><div className="report-actions"><button type="button" onClick={onBack}><ArrowLeft size={16}/>Quay lại</button>{report&&<><button type="button" disabled={!report.is_final||exporter.busy} onClick={()=>exporter.download(sid,"xlsx")}><Download size={16}/>{exporter.busy?"Đang xuất…":"Xuất Excel"}</button><button type="button" className="danger-outline" onClick={()=>onDelete({id:sid,goal:report.goal,created_at:report.created_at})}><Trash2 size={16}/>Xóa phiên</button></>}<button type="button" aria-label="Cập nhật báo cáo" disabled={busy} onClick={()=>setRevision(v=>v+1)}><RefreshCw size={16}/></button></div></div>{busy&&<p role="status">Đang tải báo cáo…</p>}{error&&<p role="alert">{error} <button type="button" onClick={()=>setRevision(v=>v+1)}>Thử tải lại báo cáo</button></p>}{exporter.error&&<p role="alert">{exporter.error}</p>}
    {report&&<><p className="report-as-of">{report.is_final?"Báo cáo phiên đã kết thúc":"Số liệu tạm thời, phiên chưa kết thúc"} · Cập nhật đến {dateTime(report.as_of)} · Giờ Việt Nam (UTC+7)</p>{report.is_final&&<p className="report-footnote">{{time_limit:"Phiên kết thúc vì đã hết thời gian.",user_finish:"Bạn đã kết thúc phiên học.",user_cancel:"Bạn đã hủy phiên học."}[report.end_reason]||"Chưa có thông tin nguyên nhân kết thúc."}</p>}{!report.is_final&&<p className="history-warning">Chỉ xuất báo cáo Excel khi phiên đã hoàn tất hoặc bị hủy.</p>}<div className="report-grid"><div className="report-primary"><article className="report-card report-goal"><div className="report-goal-title"><BookOpen size={23}/><div><small>Mục tiêu học</small><h2>{report.goal||"Phiên học"}</h2></div><StatusBadge status={report.status}/></div>{report.metadata&&<p className="report-footnote">{{reading:"Đọc tài liệu",exercise:"Làm bài tập",watching:"Xem bài học"}[report.metadata.activity_mode]||"Phiên học"}{report.metadata.session_kind==="evaluation"?` · Lượt ${report.metadata.condition} trong buổi đánh giá`:" · Tự học"}</p>}<dl className="report-time-grid">{[["Bắt đầu",dateTime(report.started_at)],["Kết thúc",report.ended_at?dateTime(report.ended_at):"Chưa kết thúc"],["Học thực tế",measuredTime(report.summary.active_ms)],["Tạm dừng",measuredTime(report.summary.paused_ms)],["Nghỉ",measuredTime(report.summary.break_ms)],["Hiệu chỉnh",measuredTime(report.summary.calibration_ms)],["Đã trôi qua",measuredTime(report.summary.elapsed_ms)]].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl><details className="report-reading-note"><summary>Về thời gian hiệu chỉnh</summary><p className="report-footnote" data-testid="calibration-time-note">{report.summary.calibration_ms == null ? "Chưa có dữ liệu thời gian hiệu chỉnh cho phiên này; không coi là 0 phút. " : "Thời gian hiệu chỉnh được hiển thị riêng để tham khảo. "}Hiệu chỉnh được tách khỏi thời gian học ở các lượt mới; tổng thời gian đã trôi qua đã bao gồm khoảng này, không cộng thêm lần nữa. Các lượt cũ trước khi tách cách tính có thể vẫn bao gồm hiệu chỉnh trong thời gian học đã ghi nhận.</p></details></article><ReportObservation report={report}/><ReportTimeline report={report} events={events} cursor={cursor} busy={eventBusy} error={eventError} onMore={more}/>{eventError&&<button type="button" onClick={()=>setRevision(v=>v+1)}>Tải lại báo cáo và diễn biến</button>}<article className="report-card"><h2><BookOpen size={18}/>Tài liệu đang liên kết ({report.linked_documents?.length??0})</h2>{report.linked_documents?.length>0?<ul className="report-linked-files">{report.linked_documents.map(d=><li key={d.document_id}><button type="button" onClick={()=>setView(d)}><BookOpen size={17}/>{d.filename}</button><a href={`/api/v1/documents/${d.document_id}/file`} target="_blank" rel="noreferrer" aria-label={"Mở tab riêng "+d.filename}><ExternalLink size={17}/></a></li>)}</ul>:<p>Phiên hiện không có tài liệu liên kết.</p>}<p className="report-footnote">Các tài liệu đã gỡ khỏi phiên không xuất hiện ở đây.</p></article><ReportEvents report={report} events={events} cursor={cursor}/><ReportSupport report={report}/>{onSurvey&&<ReportSurveyLink sid={sid} onOpen={target=>onSurvey(sid,target)}/>}</div><aside className="report-secondary" aria-label="Camera và chất lượng dữ liệu"><CameraHistoryCard camera={report.camera}/><CoverageCard report={report}/></aside></div></>}
  </section>;
}
