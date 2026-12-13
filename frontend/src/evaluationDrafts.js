const drafts=new Map();
const key=(user,path)=>JSON.stringify([user,path]);
export const readEvaluationDraft=(user,path)=>drafts.get(key(user,path));
export const keepEvaluationDraft=(user,path,body)=>drafts.set(key(user,path),structuredClone(body));
export const dropEvaluationDraft=(user,path)=>drafts.delete(key(user,path));
export const clearEvaluationDrafts=()=>{drafts.clear();try{for(const k of Object.keys(sessionStorage))if(k.startsWith("focusstudy:evaluation:"))sessionStorage.removeItem(k);}catch{}};
export const readEvaluationSelection=user=>{try{return sessionStorage.getItem("focusstudy:evaluation:"+user)||"";}catch{return "";}};
export const rememberEvaluationSelection=(user,id)=>{try{if(id)sessionStorage.setItem("focusstudy:evaluation:"+user,id);else sessionStorage.removeItem("focusstudy:evaluation:"+user);}catch{}};
if(typeof window!=="undefined"){
 const unload=event=>{if(drafts.size){event.preventDefault();event.returnValue="";}};
 window.addEventListener("beforeunload",unload);
 window.addEventListener("focusstudy:unauthorized",clearEvaluationDrafts);
 if(import.meta.hot)import.meta.hot.dispose(()=>{drafts.clear();window.removeEventListener("beforeunload",unload);window.removeEventListener("focusstudy:unauthorized",clearEvaluationDrafts);});
}