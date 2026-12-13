import React,{useEffect,useState,useRef} from 'react';
import {request} from './api';
export default function ConnectionNotice(){
 const [offline,setOffline]=useState(!navigator.onLine),[status,setStatus]=useState(''),[busy,setBusy]=useState(false);const scope=useRef(null);
 useEffect(()=>{const off=()=>{setOffline(true);setStatus('');};const on=()=>{setOffline(false);setStatus('Kết nối trình duyệt đã trở lại. Có thể thử tải lại dữ liệu.');};window.addEventListener('offline',off);window.addEventListener('online',on);return()=>{window.removeEventListener('offline',off);window.removeEventListener('online',on);scope.current?.abort();};},[]);
 async function check(){if(busy)return;const c=new AbortController();scope.current=c;setBusy(true);try{await request('/health',{signal:c.signal});if(!c.signal.aborted){setOffline(false);setStatus('Đã kết nối được máy chủ. Thử lại tại phần dữ liệu đang lỗi.');}}catch{if(!c.signal.aborted)setStatus('Chưa kết nối được máy chủ. Kiểm tra mạng rồi thử lại.');}finally{if(!c.signal.aborted)setBusy(false);}}
 if(!offline&&!status)return null;
 return <div className="connection-notice" role="status"><span>{status||'Trình duyệt báo đang ngoại tuyến. Chưa xác minh được kết nối máy chủ.'}</span><button disabled={busy} onClick={check}>{busy?'Đang kiểm tra…':'Kiểm tra kết nối'}</button>{!offline&&<button aria-label="Đóng thông báo kết nối" onClick={()=>setStatus('')}>Đóng</button>}</div>;
}
