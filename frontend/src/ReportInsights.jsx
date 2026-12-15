import React,{useState} from 'react';
import {measuredTime,dateTime,compactActivityItems} from './reportUi';
import {eventNames,feedbackNames} from './reportView';
import {reportReason,reportSource} from './reportLabels';
const consistent=(value,n,d)=>Number.isFinite(value)&&value>=0&&value<=1&&Math.abs(value-n/d)<0.000001;
const percent=v=>`${(v*100).toLocaleString('vi-VN',{maximumFractionDigits:1})}%`;
const eventLabel=e=>eventNames[e.type]||({session_calibration:'Hiệu chỉnh camera',support_prompt:'Nhắc học'}[e.type])||(e.category==='observation'?'Dấu hiệu khác được ghi nhận':'Hoạt động khác trong phiên');

export function ReportObservation({report}){
 const coverage=report.availability?.coverage==='available';
 return <article className="report-card report-observation"><h2>Quan sát trong lúc học</h2><dl className="report-time-grid">
  {[["Có dữ liệu từ camera",coverage?report.summary.observed_ms:null],["Chưa có dữ liệu từ camera",coverage?report.summary.unknown_ms:null],["Có dấu hiệu được ghi nhận",report.availability?.events==='available'?report.quality?.any_event_ms:null]].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{measuredTime(value)}</dd></div>)}
 </dl><p className="report-footnote">Các dấu hiệu chỉ để tham khảo, không kết luận bạn mất tập trung.</p><details className="report-reading-note"><summary>Cách tính thời gian</summary><p>Chỉ tính trong thời gian học thực tế. Có dữ liệu nghĩa là nhận được tín hiệu dùng được từ đầu hoặc hướng nhìn, khác với thời gian bật camera. Khi nhiều dấu hiệu cùng xuất hiện, khoảng thời gian đó chỉ được tính một lần.</p></details></article>;
}

export function ReportEvents({report,events,cursor}){
 const [filter,setFilter]=useState('');
 const rows=compactActivityItems(report,events,filter);
 return <article className="report-card report-events"><h2>Dấu hiệu đã ghi nhận</h2>
  {report.availability?.events!=='available'?<p>Chưa có dữ liệu dấu hiệu cho phiên này.</p>:report.event_totals.length?<div className="history-table-scroll" role="region" aria-label="Thống kê dấu hiệu" tabIndex={0}><table className="history-table"><thead><tr>{['Dấu hiệu','Số lần','Thời gian khi học'].map(t=><th key={t} scope="col">{t}</th>)}</tr></thead><tbody>{report.event_totals.map(row=><tr key={row.type}><td><button type="button" aria-pressed={filter===row.type} onClick={()=>setFilter(filter===row.type?'':row.type)}>{eventLabel({...row,category:'observation'})}</button></td><td>{row.count}</td><td>{measuredTime(row.duration_ms)}</td></tr>)}</tbody></table></div>:<p>Không ghi nhận dấu hiệu trong dữ liệu hiện có.</p>}
  <p className="report-footnote">Chọn một dấu hiệu để xem các lần đã ghi nhận. Các khoảng cùng lúc không cộng thêm vào tổng thời gian.</p>
  <details className="report-extra-events" open={filter?true:undefined}><summary>{filter?'Các lần ghi nhận đã tải':'Xem hoạt động chi tiết'} ({rows.length})</summary>
   {filter&&<button type="button" onClick={()=>setFilter('')}>Bỏ lọc dấu hiệu</button>}
   {cursor&&<p>Mới hiển thị một phần hoạt động. Chọn “Tải thêm diễn biến” để xem tiếp.</p>}
   {filter&&<p className="report-footnote">Danh sách này chỉ lọc những hoạt động đã tải; bảng phía trên tính đến thời điểm cập nhật báo cáo.</p>}
   {!rows.length&&<p>Chưa có hoạt động phù hợp trong phần đã tải.</p>}
   <ul className="report-event-details">{rows.map(e=>{
    if(e.kind==='prompt'){
     const reason=reportReason(e.quality||(e.reason?{reason:e.reason}:null));
     const ratingText=e.helpful===true?'Hữu ích':e.helpful===false?'Chưa hữu ích':'';
     return <li key={e.id}><strong>Nhắc học</strong>
      <p>{dateTime(e.start)}</p>
      {reason&&<p className="report-event-reason">Lý do: {reason}</p>}
      {e.feedback&&<p>Phản hồi của bạn: <strong>{feedbackNames[e.feedback]||'Đã phản hồi'}</strong>{ratingText?` · Đánh giá: ${ratingText}`:''}</p>}
      {!e.feedback&&ratingText&&<p>Đánh giá: {ratingText}</p>}
     </li>;
    }
    if(e.kind==='feedback'){
     return <li key={e.id}><strong>Phản hồi lời nhắc</strong>
      <p>{dateTime(e.start)}</p>
      <p>Lựa chọn: <strong>{feedbackNames[e.feedback]||'Đã phản hồi'}</strong></p>
     </li>;
    }
    const start=Date.parse(e.start),end=Math.min(Date.parse(e.end||report.as_of),Date.parse(report.as_of)),instant=e.end===e.start,reason=reportReason(e.quality);
    return <li key={e.id}><strong>{eventLabel(e)}</strong>
     <p>{instant?dateTime(e.start):`${dateTime(e.start)} – ${e.source_end_open||!e.end?'Chưa kết thúc · ghi nhận đến ':''}${dateTime(e.end||report.as_of)}`}{!instant&&<> · {measuredTime(Number.isFinite(start)&&Number.isFinite(end)?Math.max(0,end-start):null)}</>}</p>
     {reason&&<p className="report-event-reason">Thông tin ghi nhận: {reason}</p>}
     {e.category==='observation'&&<small>Nhận diện từ: {reportSource(e.source)}</small>}
    </li>;
   })}</ul>
  </details>
 </article>;
}

export function PromptSummary({report}){
 const p=report.prompt_stats||{},r=report.rating_stats||{};
 const responseOK=Number.isInteger(p.answered)&&Number.isInteger(p.shown)&&p.answered>=0&&p.answered<=p.shown;
 const helpfulOK=Number.isInteger(r.helpful)&&Number.isInteger(r.rated)&&r.helpful>=0&&r.helpful<=r.rated;
 return <><dl className="report-time-grid">{[['shown','Lời nhắc đã hiện'],['answered','Bạn đã phản hồi']].map(([k,t])=><div key={k}><dt>{t}</dt><dd>{p[k]??'Chưa có dữ liệu'}</dd></div>)}<div><dt>Được bạn đánh giá hữu ích</dt><dd>{helpfulOK&&r.rated>0?`${r.helpful} / ${r.rated}`:'Chưa có đánh giá'}</dd></div></dl>
  <p><strong>Tỷ lệ phản hồi: </strong>{responseOK?p.shown===0?'Chưa có lời nhắc được hiển thị để tính tỷ lệ':`${p.answered} / ${p.shown} lời nhắc đã hiển thị · ${consistent(report.response_rate,p.answered,p.shown)?percent(report.response_rate):'Chưa đủ dữ liệu để tính tỷ lệ'}`:'Chưa đủ dữ liệu'}</p>
  <p><strong>Tỷ lệ hữu ích: </strong>{helpfulOK?r.rated===0?'Chưa có đánh giá hữu ích':`${r.helpful} / ${r.rated} lượt đã đánh giá · ${consistent(r.helpful_ratio,r.helpful,r.rated)?percent(r.helpful_ratio):'Chưa đủ dữ liệu để tính tỷ lệ'}`:'Chưa đủ dữ liệu'}</p>
  <details className="report-reading-note"><summary>Xem thêm về lời nhắc</summary><dl className="report-time-grid">{[['eligible','Đủ điều kiện nhắc'],['sent','Đã gửi'],['shown','Đã hiển thị'],['answered','Đã phản hồi']].map(([k,t])=><div key={k}><dt>{t}</dt><dd>{p[k]??'Chưa có dữ liệu'}</dd></div>)}</dl>
   <p>Một lời nhắc có thể đã gửi, đã hiện và đã được phản hồi. Các số này không cộng thành tổng.</p>
   <h3>Trạng thái lời nhắc</h3><dl className="report-time-grid">{[['pending','Đang chờ'],['shown','Đã hiển thị'],['answered','Đã trả lời'],['expired','Hết hạn'],['cancelled','Đã hủy']].map(([k,t])=><div key={k}><dt>{t}</dt><dd>{p['status_'+k]??'Chưa có dữ liệu'}</dd></div>)}</dl>
   <p>Độ hữu ích chỉ tính những lượt bạn đã đánh giá. Chưa đánh giá không có nghĩa là không hữu ích.</p>
  </details>
 </>;
}
