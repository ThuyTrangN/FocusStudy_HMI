import {useCallback,useEffect,useRef,useState} from 'react';
import {request} from './api';
export function useDocumentList({paged=false}={}){
 const [query,setQueryValue]=useState(''),[items,setItems]=useState([]),[cursor,setCursor]=useState(null),[busy,setBusy]=useState(true),[error,setError]=useState(''),[revision,setRevision]=useState(0),[pageIndex,setPageIndex]=useState(0),[totalPages,setTotalPages]=useState(0);
 const controller=useRef(null),loading=useRef(false);
 const reload=useCallback(()=>setRevision(v=>v+1),[]);
 const setQuery=useCallback(value=>{setPageIndex(0);setQueryValue(value);},[]);
 async function load(next=null){
  controller.current?.abort();const c=new AbortController();controller.current=c;loading.current=true;setBusy(true);setError('');
  if(!next||paged){setItems([]);setCursor(null);}
  const params=new URLSearchParams({query,limit:'10'});if(paged)params.set('page',String(pageIndex+1));else if(next)params.set('cursor',next);
  try{const data=await request('/documents?'+params,{signal:c.signal});if(c.signal.aborted)return;
   if(paged){if(!Number.isInteger(data.total_pages))throw new Error('Chưa tải được thông tin phân trang. Hãy thử lại.');setTotalPages(data.total_pages);if(data.page!==pageIndex+1){setPageIndex(data.page-1);return;}}
   setItems(old=>next&&!paged?[...old,...data.items.filter(d=>!old.some(o=>o.id===d.id))]:data.items);setCursor(data.next_cursor);
  }catch(e){if(!c.signal.aborted)setError(e.message);}finally{if(!c.signal.aborted){loading.current=false;setBusy(false);}}
 }
 useEffect(()=>{load();return()=>controller.current?.abort();},[query,revision,pageIndex,paged]);
 const go=n=>{if(!loading.current&&Number.isInteger(n)&&n>=1&&n<=totalPages)setPageIndex(n-1);};
 return {items,cursor,busy,error,query,setQuery,reload,page:pageIndex+1,totalPages,go,previous:()=>go(pageIndex),next:()=>go(pageIndex+2),more:()=>{if(!loading.current&&cursor)load(cursor);}};
}
