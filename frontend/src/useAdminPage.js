import {useEffect,useRef,useState} from 'react';
import {adminQuery} from './adminUi';
export function useAdminPage(api,path,initialFilters){
 const [filters,setFilters]=useState(initialFilters),[page,setPage]=useState(1),[limit,setLimit]=useState(10),[data,setData]=useState(null),[busy,setBusy]=useState(true),[error,setError]=useState(''),[notice,setNotice]=useState(''),[revision,setRevision]=useState(0);
 const token=useRef(null),recovered=useRef(false);
 function reset(next=filters){token.current=null;recovered.current=false;setFilters(next);setPage(1);setData(null);setRevision(n=>n+1);}
 useEffect(()=>{const c=new AbortController();setBusy(true);setData(null);setError('');
  api(path+'?'+adminQuery({...filters,page,limit,snapshot_token:token.current}),{signal:c.signal}).then(r=>{if(c.signal.aborted)return;token.current=r.snapshot_token;recovered.current=false;if(r.total_pages>0&&page>r.total_pages){setPage(r.total_pages);return;}setData(r);}).catch(e=>{if(c.signal.aborted)return;if(e.status===409&&!recovered.current){recovered.current=true;token.current=null;setPage(1);setNotice('Dữ liệu đã thay đổi. Danh sách được tải lại từ trang 1.');setRevision(n=>n+1);}else setError(e.message);}).finally(()=>{if(!c.signal.aborted)setBusy(false);});return()=>c.abort();
 },[api,path,filters,page,limit,revision]);
 return {filters,apply:next=>{setNotice('');reset(next);},page,setPage,limit,setLimit:n=>{token.current=null;setPage(1);setLimit(n);setRevision(v=>v+1);},data,busy,error,notice,refresh:()=>reset()};
}
