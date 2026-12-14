import React,{useEffect,useState} from 'react';
import {request} from './api';
export default function ReportSurveyLink({sid,onOpen}){
 const [data,setData]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(true),[revision,setRevision]=useState(0);
 useEffect(()=>{const c=new AbortController();setBusy(true);setData(null);setError('');(async()=>{try{const s=await request('/sessions/'+sid,{signal:c.signal});if(!s.evaluation_id){if(!c.signal.aborted)setData({regular:true});return;}const e=await request('/evaluations/'+s.evaluation_id,{signal:c.signal});const turn=e.sessions.find(t=>t.id===sid);if(!turn)throw new Error('Chưa xác minh được phiên thuộc buổi đánh giá.');if(!c.signal.aborted)setData({e,s,turn});}catch(err){if(!c.signal.aborted)setError(err.message);}finally{if(!c.signal.aborted)setBusy(false);}})();return()=>c.abort();},[sid,revision]);
 if(data?.regular)return null;
 return <article className="report-card"><h2>Khảo sát sau phiên đánh giá</h2>{busy?<p role="status">Đang kiểm tra tiến độ khảo sát…</p>:error?<p role="alert">{error} <button onClick={()=>setRevision(n=>n+1)}>Thử kiểm tra lại khảo sát</button></p>:<><p>Lượt {data.turn.condition} · {data.e.participant_code}</p>{data.turn.status==='completed'?<button onClick={()=>onOpen({evaluationId:data.e.id,sessionId:sid,openSurvey:true})}>{data.turn.surveyed?'Xem câu trả lời đã lưu':'Điền khảo sát sau phiên'}</button>:<p>Khảo sát mở khi lượt học hoàn tất. Phiên đang học hoặc đã hủy chưa đủ điều kiện.</p>}</>}</article>;
}
