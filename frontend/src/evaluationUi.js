export const SESSION_V2="session-pilot-v2";
export const SUS_DEFAULT="sus-vi-pilot-v2";
export const conditions=e=>e.order==="B_FIRST"?["B","A"]:["A","B"];
export const currentTurn=(e,c)=>e.sessions.find(s=>s.condition===c&&s.status!=="cancelled");
export function evaluationStatus(e){return e.pair_complete?(e.final_submitted?"Hoàn tất":"Chờ SUS"):!e.sessions.length?"Sẵn sàng":e.sessions.some(s=>s.status==="completed"&&!s.surveyed)?"Chờ khảo sát":e.sessions.some(s=>["ready","running","paused","break"].includes(s.status))?"Đang thực hiện":"Chưa hoàn tất";}
export function evaluationSteps(e){
 const out=[{label:"Chuẩn bị",done:e.consent===true,available:e.consent===true}];
 for(const c of conditions(e)){const s=currentTurn(e,c);out.push({label:`Phiên ${c}`,done:s?.status==="completed",available:Boolean(s)||e.next_condition===c});out.push({label:`Khảo sát ${c}`,done:Boolean(s?.surveyed),available:s?.status==="completed"});}
 out.push({label:"SUS",done:e.final_submitted,available:e.pair_complete});return out;
}
export function emptyAnswers(final,version,saved){
 if(saved)return structuredClone(saved);
 return final?{questionnaire_version:version,sus_answers:Array(10).fill(""),comments:"",...(version===SUS_DEFAULT?{improvement_priority:[]}: {})}:{questionnaire_version:version,answers:{annoyance:"",helpfulness:"",control:"",self_reported_focus:""},...(version===SESSION_V2?{difficulty_steps:[],actual_experience:"",expected_experience:"",prompt_exposure:null,prompt_timeliness:null,prompt_clarity:null}:{})};
}
export function surveyPayload(body){
 const value=structuredClone(body);
 for(const key of ["actual_experience","expected_experience","comments"])if(key in value)value[key]=value[key]?.trim()||null;
 for(const key of ["difficulty_steps","improvement_priority"])if(key in value)value[key]=value[key]?.length?value[key]:null;
 if(value.questionnaire_version===SESSION_V2&&value.prompt_exposure!=="seen"){value.prompt_timeliness=null;value.prompt_clarity=null;}
 return value;
}
export function surveyErrors(body,final){
 const errors={};const score=v=>Number.isInteger(v)&&v>=1&&v<=5;
 if(final){body.sus_answers.forEach((v,i)=>{if(!score(v))errors["sus_"+i]="Chọn mức từ 1 đến 5.";});}
 else for(const [key,v]of Object.entries(body.answers)){if(!(key==="helpfulness"&&v===null)&&!score(v))errors[key]="Chọn mức từ 1 đến 5 hoặc lựa chọn phù hợp.";}
 if(body.questionnaire_version===SESSION_V2&&body.prompt_exposure==="seen")for(const k of ["prompt_timeliness","prompt_clarity"])if(!score(body[k]))errors[k]="Cần đánh giá khi đã thấy lời nhắc.";
 for(const k of ["difficulty_steps","improvement_priority"])if(body[k]?.length>3)errors[k]="Chọn tối đa 3 mục.";
 return errors;
}
const canonical=v=>Array.isArray(v)?v.map(canonical):v&&typeof v==="object"?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k])])):v;
export const sameAnswers=(a,b)=>JSON.stringify(canonical(a))===JSON.stringify(canonical(b));
