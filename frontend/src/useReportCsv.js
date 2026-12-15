import { useEffect, useRef, useState } from "react";
import { request } from "./api";
import { exportFilename } from "./reportUi";
const XLSX_MIME = /^application\/vnd\.openxmlformats-officedocument\.spreadsheetml\.sheet(?:;|$)/i;
const CSV_MIME = /^text\/csv(?:;|$)/i;
export function useReportExport() {
  const [busy,setBusy]=useState(false),[error,setError]=useState("");const active=useRef(null),alive=useRef(true),urls=useRef(new Set()),timers=useRef(new Set());
  useEffect(()=>()=>{alive.current=false;active.current?.abort();timers.current.forEach(clearTimeout);urls.current.forEach(URL.revokeObjectURL);},[]);
  async function download(sid, format = "xlsx"){
    if(active.current)return;const c=new AbortController();active.current=c;setBusy(true);setError("");
    const ext = format === "csv" ? "csv" : "xlsx";
    try{
      const response=await request(`/sessions/${sid}/export.${ext}`,{signal:c.signal,responseType:"response"});
      if(!response)throw new Error(ext==="xlsx"?"Máy chủ chưa trả về tệp Excel hợp lệ. Hãy thử lại.":"Máy chủ chưa trả về tệp CSV hợp lệ. Hãy thử lại.");
      const contentType=response.headers.get("Content-Type")||"";
      if(!(ext==="xlsx"?XLSX_MIME:CSV_MIME).test(contentType))throw new Error(ext==="xlsx"?"Máy chủ chưa trả về tệp Excel hợp lệ. Hãy thử lại.":"Máy chủ chưa trả về tệp CSV hợp lệ. Hãy thử lại.");
      const blob=await response.blob();
      if(!(blob instanceof Blob)||blob.size===0)throw new Error(ext==="xlsx"?"Tệp Excel trống hoặc không hợp lệ. Hãy thử lại.":"Tệp CSV trống hoặc không hợp lệ. Hãy thử lại.");
      if(c.signal.aborted||!alive.current)return;
      const url=URL.createObjectURL(blob);urls.current.add(url);
      const a=document.createElement("a");a.href=url;a.download=exportFilename(response.headers.get("Content-Disposition"),sid,ext);
      document.body.appendChild(a);a.click();a.remove();
      const timer=setTimeout(()=>{URL.revokeObjectURL(url);urls.current.delete(url);timers.current.delete(timer);},1000);timers.current.add(timer);
    }catch(e){if(!c.signal.aborted&&alive.current)setError(e.message);}finally{active.current=null;if(alive.current)setBusy(false);}
  }
  return {busy,error,download};
}
export function useReportCsv() {
  return useReportExport();
}
