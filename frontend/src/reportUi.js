export const HISTORY_ZONE = "Asia/Ho_Chi_Minh";
export const dateTime = value => value ? new Date(value).toLocaleString("vi-VN", { timeZone:HISTORY_ZONE }) : "Chưa có";
export const shortTime = value => value ? new Date(value).toLocaleTimeString("vi-VN", { timeZone:HISTORY_ZONE, hour:"2-digit",minute:"2-digit",second:"2-digit" }) : "Chưa có";
export function measuredTime(ms) {
  if (ms == null || !Number.isFinite(ms) || ms < 0) return "Chưa có dữ liệu";
  if (ms > 0 && ms < 1000) return "dưới 1 giây";
  const seconds = Math.floor(ms/1000), hours = Math.floor(seconds/3600), minutes = Math.floor(seconds%3600/60), rest = seconds%60;
  return [hours ? `${hours} giờ` : "", minutes ? `${minutes} phút` : "", rest || !hours && !minutes ? `${rest} giây` : ""].filter(Boolean).join(" ");
}
export const cameraUsed = camera => camera?.used === true ? "Đã sử dụng camera" : camera?.used === false ? "Không sử dụng camera" : "Chưa có thông tin";
export const endReasons = { off:"Người dùng tắt camera", user_or_session:"Camera đã tắt", disconnected:"Mất kết nối", disconnect:"Mất kết nối", connection_timeout:"Hết thời gian chờ kết nối", stream_replaced:"Thay kết nối camera", pause:"Tạm dừng phiên", break:"Bắt đầu nghỉ", finish:"Kết thúc phiên", cancel:"Hủy phiên" };
export function historyParams(filter) {
  const p=new URLSearchParams({page:String(filter.page),limit:String(filter.limit),tz:HISTORY_ZONE,date_field:"created_at",sort_by:"created_at",sort_order:"desc"});
  if(filter.q) p.set("q",filter.q); (filter.status ? [filter.status] : ["completed","cancelled"]).forEach(status=>p.append("status",status)); if(filter.from) p.set("date_from",filter.from); if(filter.to) p.set("date_to",filter.to); if(filter.asOf) p.set("as_of",filter.asOf); return p;
}
export function csvFilename(header, sid) {
  let name=header?.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  try { if(name) name=decodeURIComponent(name); } catch { name=null; }
  name ||= header?.match(/filename="([^"]+)"/i)?.[1] || header?.match(/filename=([^;]+)/i)?.[1];
  name=name?.split(/[\\/]/).at(-1)?.replace(/[<>:"|?*\x00-\x1f]/g,"_").trim().slice(0,150);
  return name?.toLowerCase().endsWith(".csv") ? name : `focusstudy-${sid}.csv`;
}
export function timelineSegments(report, events) {
  const start=Date.parse(report.started_at), end=Date.parse(report.as_of), span=end-start;
  if(!Number.isFinite(span) || span<=0) return [];
  return events.filter(e=>["session_active","session_paused","session_break","session_calibration"].includes(e.type)&&e.source==="sessions").map(e=>{
    const a=Math.max(start,Date.parse(e.start)), b=Math.min(end,Date.parse(e.end || report.as_of));
    return {...e, duration:b-a,left:(a-start)/span*100,width:(b-a)/span*100};
  }).filter(e=>Number.isFinite(e.duration)&&e.duration>=0);
}
