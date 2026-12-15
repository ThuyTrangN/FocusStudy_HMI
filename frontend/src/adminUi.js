export const adminStatuses={not_started:'Chưa bắt đầu',in_progress:'Đang thực hiện',incomplete:'Chưa hoàn tất',awaiting_final:'Chờ SUS',complete:'Đã hoàn thành'};
export const adminDefaults={participant_code:'',status:'',order:'',protocol_version:'',questionnaire_version:'',questionnaire_scope:'',created_from:'',created_to:''};
export const display=value=>value===null||value===undefined?'Chưa ghi nhận':typeof value==='object'?JSON.stringify(value):String(value);
export const adminDate=value=>value?new Date(value).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'}):'Chưa ghi nhận';
export const reviewPath=(kind,id)=>kind==='session'?`/admin/sessions/${id}/survey/review`:`/admin/evaluations/${id}/survey/review`;
export function adminQuery(values){const p=new URLSearchParams();for(const [key,value]of Object.entries(values)){if(value===''||value===null||value===undefined)continue;if(Array.isArray(value)){value.forEach(v=>p.append(key,v));}else p.set(key,String(value));}return p.toString();}
export function applyAdminFilters(draft){
 const value={...draft};for(const key of ['participant_code','protocol_version','q','participant_query'])if(typeof value[key]==='string')value[key]=value[key].trim();
 if(Boolean(value.questionnaire_scope)!==Boolean(value.questionnaire_version))throw new Error('Chọn cả loại và phiên bản khảo sát, hoặc để trống cả hai.');
 // datetime-local is explicitly Vietnam time, independent of the device zone.
 for(const key of ['created_from','created_to'])if(value[key])value[key]=new Date(value[key]+':00+07:00').toISOString();
 if(value.created_from&&value.created_to&&value.created_from>value.created_to)throw new Error('Ngày bắt đầu không được sau ngày kết thúc.');
 return value;
}
export function missingData(e){const order=e.order==='B_FIRST'?['B','A']:['A','B'];const missing=[];for(const c of order){const s=e.sessions.find(s=>s.condition===c&&s.status!=='cancelled');if(!s)missing.push(`Phiên ${c}`);else{if(s.status!=='completed')missing.push(`Hoàn tất ${c}`);if(s.survey.status==='not_submitted')missing.push(`Khảo sát ${c}`);else if(s.survey.status!=='available')missing.push(`Kiểm tra khảo sát ${c}`);}}if(!e.final_submitted)missing.push('SUS');else if(e.final_survey.status!=='available')missing.push('Kiểm tra SUS');return missing;}

export function adminVersion(value){
 const names={'pilot-v1':'Quy trình thử nghiệm · Bản 1','session-pilot-v1':'Khảo sát sau phiên · Bản 1','session-pilot-v2':'Khảo sát sau phiên · Bản 2','sus-vi-pilot-v1':'Khảo sát cuối buổi (SUS) · Bản 1','sus-vi-pilot-v2':'Khảo sát cuối buổi (SUS) · Bản 2','participation-demo-v1':'Thông báo tham gia · Bản 1'};
 return !value?'Chưa ghi nhận phiên bản':Object.hasOwn(names,value)?names[value]:'Phiên bản khác';
}
