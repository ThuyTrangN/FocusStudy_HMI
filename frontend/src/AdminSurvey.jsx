import React from 'react';
import {TechnicalDetails} from './AdminIdentifiers';
import {display,adminDate,adminVersion} from './adminUi';
export function FeedbackFields({payload,catalog}){
 const keys=['difficulty_steps','actual_experience','expected_experience','prompt_exposure','prompt_timeliness','prompt_clarity','comments','improvement_priority'];
 const entries=keys.filter(k=>Object.hasOwn(payload||{},k));return entries.length?<dl className="admin-v7-answers">{entries.map(key=>{const value=payload[key],options=catalog?.[key];const label=v=>Array.isArray(options)?options.find(([id])=>id===v)?.[1]??display(v):display(v);return <React.Fragment key={key}><dt>{catalog?.feedback_labels?.[key]||(key==='comments'?'Nhận xét':key)}</dt><dd>{Array.isArray(value)?value.length?value.map(label).join(', '):'Không có lựa chọn':label(value)}</dd></React.Fragment>;})}</dl>:<p>Chưa có góp ý trong nguồn này.</p>;
}
export function AdminAnswers({survey,final=false,catalog}){
 if(!survey||survey.status==='not_submitted')return <p>Chưa có khảo sát.</p>;
 if(!catalog)return <p>Đang chờ nhãn câu hỏi theo phiên bản khảo sát.</p>;
 const versions=(final?catalog?.final_versions:catalog?.session_versions)||[];
 if(survey.status!=='available'||!versions.includes(survey.questionnaire_version))return <><p>Chưa thể diễn giải bản khảo sát này. Bạn có thể mở thông tin gốc để đối chiếu.</p><details className="admin-technical-details"><summary>Thông tin gốc của khảo sát</summary><p>{display(survey.questionnaire_version)} · {survey.status}</p><pre className="admin-v7-json">{JSON.stringify(survey.payload,null,2)}</pre></details></>;
 const payload=survey.payload||{},questions=final?(catalog?.sus_questions||[]).map((label,n)=>[n,label]):catalog?.session_questions||[];
 return <><p><strong>{adminVersion(survey.questionnaire_version)}</strong></p><TechnicalDetails entries={[["Mã phiên bản khảo sát",survey.questionnaire_version]]}/><small>Nộp lần đầu: {adminDate(survey.submitted_at)}</small>{survey.questionnaire_version.endsWith('-v2')&&<p className="admin-v7-note">Các trường mở rộng v2 là đề xuất thử nghiệm, chưa được duyệt cho nghiên cứu chính thức.</p>}<dl className="admin-v7-answers">{questions.map(([key,label])=>{const value=final?payload.sus_answers?.[key]:payload.answers?.[key];return <React.Fragment key={key}><dt>{final?`${Number(key)+1}. `:''}{label}</dt><dd>{!final&&key==='helpfulness'&&value===null?'Chưa đủ trải nghiệm để đánh giá hữu ích':value===undefined?'Chưa trả lời':value===null?'Không trả lời':`${value} / 5`}</dd></React.Fragment>;})}</dl><FeedbackFields payload={payload} catalog={catalog}/></>;
}
