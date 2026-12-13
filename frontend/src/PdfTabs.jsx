import React,{useEffect,useState} from 'react';
import PdfViewer from './PdfViewer';

// Only instantiate visited PDFs; keep each reader (and its write queue) alive
// while linked. No PDF bytes, private state or object URLs survive this workspace.
export default function PdfTabs({sessionId,items,activeId,names,readOnly}){
 const [visited,setVisited]=useState([]);
 useEffect(()=>{
  const linked=new Set(items.map(d=>d.document_id));
  setVisited(old=>[...new Set([...old.filter(id=>linked.has(id)),...(activeId?[activeId]:[])])]);
 },[activeId,items]);
 const ids=items.map(d=>d.document_id).filter(id=>visited.includes(id)||id===activeId);
 if(activeId&&!ids.includes(activeId))ids.push(activeId);
 return ids.map(id=><PdfViewer key={id} active={id===activeId} documentId={id} sessionId={sessionId} pageCount={names[id]?.page_count} readOnly={readOnly} name={names[id]?.filename}/>);
}
