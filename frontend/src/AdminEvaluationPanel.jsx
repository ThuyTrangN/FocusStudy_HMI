import React,{useEffect,useState} from 'react';
import {useAdminApi} from './useAdminApi';
import {useAdminPage} from './useAdminPage';
import {adminDefaults} from './adminUi';
import AdminOverview from './AdminOverview';
import AdminDetail from './AdminDetail';
import AdminFeedback from './AdminFeedback';
import AdminExport from './AdminExport';
export default function AdminEvaluationPanel({page='overview',onPage,onAccessLost}){
 const [pickerNotice,setPickerNotice]=useState('');
 const api=useAdminApi(onAccessLost),[catalog,setCatalog]=useState(null),[error,setError]=useState(''),[revision,setRevision]=useState(0),[id,setId]=useState(''),[origin,setOrigin]=useState('overview'),[exportFilters,setExportFilters]=useState(null);
 const overview=useAdminPage(api,'/admin/evaluations',{...adminDefaults,sort_by:'created_at',sort_order:'asc'});
 const inbox=useAdminPage(api,'/admin/feedback',{...adminDefaults,sort_by:'submitted_at',sort_order:'desc'});
 useEffect(()=>{const c=new AbortController();setError('');api('/evaluation-questionnaires',{signal:c.signal}).then(r=>{if(!c.signal.aborted)setCatalog(r);}).catch(e=>{if(!c.signal.aborted)setError(e.message);});return()=>c.abort();},[api,revision]);
 useEffect(()=>{const c=new AbortController();let checking=false;const check=async()=>{if(checking||document.hidden)return;checking=true;try{const me=await api('/auth/me',{signal:c.signal});if(!c.signal.aborted&&me.role!=='admin')onAccessLost(403);}catch{}finally{checking=false;}};const timer=setInterval(check,15000);window.addEventListener('focus',check);return()=>{c.abort();clearInterval(timer);window.removeEventListener('focus',check);};},[api]);
 useEffect(()=>{if(page==='evaluations'){if(id)onPage('detail');else{setPickerNotice('Chọn một buổi trong bảng tổng quan để xem chi tiết.');onPage('overview');}}},[page,id,onPage]);
 function open(eid){setPickerNotice('');setId(eid);setOrigin(page);onPage('detail');}
 function exportFromList(){setExportFilters(Object.fromEntries(Object.keys(adminDefaults).map(key=>[key,overview.filters[key]||''])));onPage('export');}
 return <div className="admin-v7">{pickerNotice&&page==="overview"&&<p role="status" className="admin-v7-notice">{pickerNotice}</p>}{error&&<p role="alert">{error} <button onClick={()=>setRevision(n=>n+1)}>Thử tải lại nhãn khảo sát</button></p>}{page==='detail'&&id?<AdminDetail id={id} api={api} catalog={catalog} onSaved={()=>{overview.refresh();inbox.refresh();}} onBack={()=>onPage(origin==='detail'?'overview':origin)}/>:page==='feedback'?<AdminFeedback list={inbox} api={api} catalog={catalog} onOpen={open}/>:page==='export'?<AdminExport api={api} catalog={catalog} initial={exportFilters}/>:<AdminOverview list={overview} catalog={catalog} title="Quản lý thử nghiệm" onOpen={open} onExport={exportFromList}/>}</div>;
}
