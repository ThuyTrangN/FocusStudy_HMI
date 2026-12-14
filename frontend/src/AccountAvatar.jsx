import React,{useEffect,useState} from 'react';
export default function AccountAvatar({user,size='small'}){
 const [failed,setFailed]=useState(false);
 const url=user?.avatar_url?user.avatar_url+'?v='+encodeURIComponent(user.avatarRevision||user.id):'';
 useEffect(()=>setFailed(false),[url]);
 return <span className={'account-avatar account-avatar-'+size}>{url&&!failed?<img src={url} alt={'Ảnh đại diện của '+user.name} onError={()=>setFailed(true)}/>:<span aria-hidden="true">{Array.from(user?.name?.trim()||'U')[0].toLocaleUpperCase('vi')}</span>}</span>;
}
