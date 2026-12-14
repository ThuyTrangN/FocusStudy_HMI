import {useCallback,useEffect,useRef} from 'react';
import {request} from './api';
export function useAdminApi(onAccessLost){
 const lost=useRef(onAccessLost),controllers=useRef(new Set()),denied=useRef(false);lost.current=onAccessLost;
 useEffect(()=>()=>controllers.current.forEach(c=>c.abort()),[]);
 return useCallback(async(path,options={})=>{const c=new AbortController();controllers.current.add(c);try{return await request(path,{...options,signal:options.signal?AbortSignal.any([c.signal,options.signal]):c.signal});}catch(e){if((e.status===401||e.status===403)&&!denied.current){denied.current=true;controllers.current.forEach(v=>v.abort());lost.current(e.status);}throw e;}finally{controllers.current.delete(c);}},[]);
}
