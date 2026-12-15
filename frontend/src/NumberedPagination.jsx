import React from 'react';
import {ChevronLeft,ChevronRight} from 'lucide-react';
export default function NumberedPagination({page,totalPages,busy,onPage,label}){
 if(!Number.isInteger(totalPages)||totalPages<1)return null;
 const pages=totalPages<=7?Array.from({length:totalPages},(_,i)=>i+1):[...new Set([1,2,3,page-1,page,page+1,totalPages])].filter(n=>n>0&&n<=totalPages).sort((a,b)=>a-b);
 return <nav className="numbered-pagination" aria-label={`Phân trang ${label}`}><button type="button" aria-label={`Trang ${label} trước`} disabled={busy||page<=1} onClick={()=>onPage(page-1)}><ChevronLeft size={18}/></button>{pages.map((n,i)=><React.Fragment key={n}>{i>0&&n>pages[i-1]+1&&<span aria-hidden="true">…</span>}<button type="button" aria-label={`Trang ${label} ${n}`} aria-current={page===n?'page':undefined} disabled={busy} onClick={()=>onPage(n)}>{n}</button></React.Fragment>)}<button type="button" aria-label={`Trang ${label} sau`} disabled={busy||page>=totalPages} onClick={()=>onPage(page+1)}><ChevronRight size={18}/></button></nav>;
}
