import React from 'react';
import {measuredTime,dateTime} from './reportUi';
const labels={cooldown:'Giãn cách lời nhắc để tránh làm phiền',snooze:'Bạn đã chọn nhắc lại sau',taking_notes:'Hoãn nhắc nhìn xuống khi bạn đang ghi chép',disabled:'Bạn đã tắt lời nhắc',studying_elsewhere:'Bạn đang học ở nơi khác',calibrating:'Đang hiệu chỉnh camera',uncalibrated:'Chưa hiệu chỉnh camera',session_not_running:'Phiên học không chạy',open_prompt:'Đã có một lời nhắc chờ phản hồi'};
export default function SupportHistory({history}){
 if(!history)return null;
 return <details className="report-reading-note"><summary>Xem thời gian hoãn và lịch sử lời nhắc</summary>
 {history.total_active_ms==null?<p>Chưa có dữ liệu lịch sử hoãn cho phiên này.</p>:<><p>Thời gian học có áp dụng hoãn hoặc giãn cách lời nhắc: <strong>{measuredTime(history.total_active_ms)}</strong>.</p><p className="report-footnote">Các khoảng trùng nhau chỉ tính một lần. Chỉ gồm lịch sử đã ghi nhận.</p></>}
 {history.delays?.length>0&&<ul className="report-event-details">{history.delays.map(item=><li key={item.id}><strong>{labels[item.reason]||'Điều chỉnh lời nhắc'}</strong><p>{dateTime(item.started_at)} – {dateTime(item.counted_until)}</p><p>Trong thời gian học: {measuredTime(item.active_ms)}</p></li>)}</ul>}
 {history.decisions?.some(v=>v.outcome==='blocked')&&<details className="report-reading-note"><summary>Những lúc lời nhắc chưa được gửi</summary><ul>{history.decisions.filter(v=>v.outcome==='blocked').map(v=><li key={v.id}>{dateTime(v.at)} · {labels[v.reason]||'Chưa đủ điều kiện gửi lời nhắc'}</li>)}</ul><p className="report-footnote">Lịch sử ghi lại những lần thay đổi quyết định, không phải số lần bạn mất tập trung.</p></details>}
 </details>;
}
