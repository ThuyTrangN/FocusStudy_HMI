import React,{useState} from 'react';
export function ParticipantCode({value}){
 return <span className="admin-participant-code" title={value||undefined}>{value||'Chưa có mã người tham gia'}</span>;
}
export function TechnicalDetails({entries}){
 const [copied,setCopied]=useState('');
 async function copy(label,value){try{await navigator.clipboard.writeText(String(value));setCopied(label);}catch{setCopied('Không sao chép được. Bạn có thể chọn mã bên dưới để sao chép.');}}
 return <details className="admin-technical-details"><summary>Thông tin kỹ thuật</summary><p className="report-footnote">Mã gốc dùng để tìm kiếm và đối chiếu với Excel/CSV.</p><dl>{entries.filter(([,value])=>value!==null&&value!==undefined&&value!=='').map(([label,value])=><div key={label}><dt>{label}</dt><dd><code>{String(value)}</code><button type="button" aria-label={'Sao chép '+label} onClick={()=>copy(label,value)}>Sao chép</button></dd></div>)}</dl>{copied&&<p role="status">{copied.startsWith('Không')?copied:`Đã sao chép ${copied.toLocaleLowerCase('vi-VN')}.`}</p>}</details>;
}
