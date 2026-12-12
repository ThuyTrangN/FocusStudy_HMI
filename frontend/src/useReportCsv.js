import { useEffect, useRef, useState } from "react";
import { request } from "./api";
import { csvFilename } from "./reportUi";
export function useReportCsv() {
  const [busy,setBusy]=useState(false),[error,setError]=useState("");const active=useRef(null),alive=useRef(true),urls=useRef(new Set()),timers=useRef(new Set());
  useEffect(()=>()=>{alive.current=false;active.current?.abort();timers.current.forEach(clearTimeout);urls.current.forEach(URL.revokeObjectURL);},[]);
  async function download(sid){
    if(active.current)return;const c=new AbortController();active.current=c;setBusy(true);setError("");
    try{const response=await request(`/sessions/${sid}/export.csv`,{signal:c.signal,responseType:"response"});if(!/^text\/csv(?:;|$)/i.test(response.headers.get("Content-Type")||""))throw new Error("Máy chủ chưa trả về tệp CSV hợp lệ. Hãy thử lại.");const blob=await response.blob();if(c.signal.aborted||!alive.current)return;const url=URL.createObjectURL(blob);urls.current.add(url);const a=document.createElement("a");a.href=url;a.download=csvFilename(response.headers.get("Content-Disposition"),sid);document.body.appendChild(a);a.click();a.remove();const timer=setTimeout(()=>{URL.revokeObjectURL(url);urls.current.delete(url);timers.current.delete(timer);},1000);timers.current.add(timer);}
    catch(e){if(!c.signal.aborted&&alive.current)setError(e.message);}finally{active.current=null;if(alive.current)setBusy(false);}
  }
  return {busy,error,download};
}
