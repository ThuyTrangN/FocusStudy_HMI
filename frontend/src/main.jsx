import React, { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { request } from "./api";
import AuthMenu from "./AuthMenu";
import SettingsPanel from "./SettingsPanel";
import HelpPanel from "./HelpPanel";
import ConnectionNotice from "./ConnectionNotice";
import "./settings-v8.css";
import StudyPanel from "./StudyPanel";
import DocumentsPanel from "./DocumentsPanel";
import EvaluationPanel from "./EvaluationPanel";
import ReportsPanel from "./ReportsPanel";
import AdminEvaluationPanel from "./AdminEvaluationPanel";
import AppShell from "./AppShell";
import DashboardPanel from "./DashboardPanel";
import SessionsPanel from "./SessionsPanel";
import BrandPreview from "./BrandPreview";
import "./style.css";
import "./v4.css";
import "./study-v4.css";
import "./documents-v4.css";
import "./camera-v4.css";
import "./reports-v5.css";
import "./evaluation-v6.css";
import "./admin-v7.css";
import { clearEvaluationDrafts } from "./evaluationDrafts";
import { clearSetupRecovery } from "./setupRecovery";
function remembered() {
  try {
    return sessionStorage.getItem("focusstudy:session") || "";
  } catch {
    return "";
  }
}
function remember(id) {
  try {
    if (id) sessionStorage.setItem("focusstudy:session", id);
    else sessionStorage.removeItem("focusstudy:session");
  } catch {}
}
function App() {
  const [user, setUser] = useState(null),
    [auth, setAuth] = useState("checking"),
    [message, setMessage] = useState(""),
    [tab, setTab] = useState("dashboard"),
    [sid, setSid] = useState(""),
    [reportId, setReportId] = useState(""),
    [surveyReturn,setSurveyReturn] = useState(""),
    [target, setTarget] = useState(null),
    [revision, setRevision] = useState(0),
    [busy, setBusy] = useState(false), [cameraSession, setCameraSession] = useState("");
  const [adminPage,setAdminPage]=useState("overview");
  const studyLeave=useRef(null), exitLock=useRef(false), exitEpoch=useRef(0);
  const registerLeave=useCallback(fn=>{studyLeave.current=fn;},[]);
  const userRef = useRef(user); userRef.current = user;
  function updateUser(value) { if(userRef.current?.id===value.id) setUser(old=>old?.id===value.id?{...old,...value}:old); }
  const identity = useRef(null),
    heading = useRef(null), reportOrigin = useRef("dashboard"), evaluationSelection = useRef("");
  const clear = useCallback(() => {
    identity.current?.abort();
    exitEpoch.current++;studyLeave.current=null;userRef.current=null;
    setUser(null);
    setCameraSession(""); clearSetupRecovery(); clearEvaluationDrafts(); evaluationSelection.current = "";
    setSid("");
    setReportId("");setSurveyReturn("");setAdminPage("overview");
    setTarget(null);
    setTab("dashboard");
    remember("");
    setAuth("anonymous");
  }, []);
  const loadIdentity = useCallback(async () => {
    identity.current?.abort();
    const c = new AbortController();
    identity.current = c;
    setAuth("checking");
    setMessage("");
    try {
      const u = await request("/auth/me", {
        signal: c.signal,
        notifyAuth: false,
      });
      if (c.signal.aborted) return;
      setUser(u);
      const hint = remembered();
      if (hint) {
        try {
          const s = await request("/sessions/" + hint, {
            signal: c.signal,
            notifyAuth: false,
          });
          if (!c.signal.aborted) setSid(s.id);
        } catch (e) {
          if (e.status === 401) throw e;
          if (e.name === "AbortError") return;
          remember("");
          setSid("");
          setMessage(
            "Phiên đã lưu không còn khả dụng. Hãy chọn lại phiên học.",
          );
        }
      }
      if (!c.signal.aborted) { setTab("dashboard"); setAuth("authenticated"); }
    } catch (e) {
      if (c.signal.aborted) return;
      if (e.status === 401) clear();
      else {
        setAuth("error");
        setMessage(e.message);
      }
    }
  }, [clear]);
  useEffect(() => {
    loadIdentity();
    const expired = () => {
      clear();
      setMessage("Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.");
    };
    window.addEventListener("focusstudy:unauthorized", expired);
    return () => {
      identity.current?.abort();
      window.removeEventListener("focusstudy:unauthorized", expired);
    };
  }, [loadIdentity, clear]);
  useEffect(() => {
    if (auth === "authenticated") heading.current?.focus();
  }, [tab, sid, auth, adminPage]);
  async function leaveStudy(action,{completed=false}={}) {
    if(exitLock.current)return;
    exitLock.current=true;setBusy(true);setMessage("");
    const epoch=exitEpoch.current, owner=userRef.current?.id;
    try{
      if(tab==="study"&&sid&&!completed){
        if(!studyLeave.current)throw new Error("Đang tải trạng thái phiên. Chờ một chút rồi thử lại.");
        await studyLeave.current();
      }
      if(epoch===exitEpoch.current && userRef.current?.id===owner)await action();
    }catch(error){if(epoch===exitEpoch.current&&userRef.current?.id===owner)setMessage(error.message);}
    finally{exitLock.current=false;setBusy(false);}
  }
  function logout(){leaveStudy(async()=>{await request("/auth/logout",{method:"POST"});clear();setMessage("Đã đăng xuất.");});}
  function openSession(id,options={}){
    const open=()=>{setSurveyReturn("");setCameraSession(options.cameraRequested?id:"");setSid(id);remember(id);setTab("study");};
    if(tab==="study"&&id!==sid)leaveStudy(open);else open();
  }
  function openReport(id,options={}){leaveStudy(()=>{setSurveyReturn("");reportOrigin.current=tab;setReportId(id);setTab("reports");},options);}
  function navigate(key){
    if(key===tab){if(key==="reports"){setReportId("");setSurveyReturn("");setRevision(v=>v+1);}return;}
    leaveStudy(()=>{setSurveyReturn("");if(key==="admin")setAdminPage("overview");if(key==="reports")setReportId("");if(key==="evaluation")setTarget({evaluationId:evaluationSelection.current||undefined});setTab(key);});
  }
  const content = <main id="main" tabIndex="-1" ref={heading} className={auth === "authenticated" ? "fs-main" : "auth-main"}>
    <p role="status" className="app-notice">{message}</p>{auth === "authenticated" && <ConnectionNotice/>}
    {auth === "checking" ? <div className="auth-loading" role="status">Đang khôi phục đăng nhập…</div> : auth === "error" ? <div className="auth-loading"><button onClick={loadIdentity}>Thử lại kết nối</button></div> : auth === "anonymous" ? <AuthMenu onLogin={loadIdentity}/> : <React.Fragment key={user.id}>
      {tab === "dashboard" && <DashboardPanel onOpen={openSession} onReport={openReport} onSessions={() => setTab("sessions")} onDocuments={() => setTab("documents")}/>}
      {tab === "sessions" && <SessionsPanel onHistory={() => navigate("reports")} onOpen={openSession} onReport={openReport} onCreate={() => { setSid(""); setTab("study"); }}/>}
      {tab === "study" && <StudyPanel key={sid || "list"} userId={user.id} cameraRequested={cameraSession === sid && Boolean(sid)} onSessions={() => navigate("sessions")} registerLeave={registerLeave} sessionId={sid} onOpen={openSession} onChanged={() => setRevision(n => n + 1)} onReport={openReport} onEvaluation={t => { leaveStudy(()=>{setTarget(t);setTab("evaluation");}); }}/>}
      {tab === "documents" && <DocumentsPanel/>}
      {tab === "settings" && <SettingsPanel user={user} onUser={updateUser} onLogout={logout} logoutBusy={busy}/>}
      {tab === "help" && <HelpPanel onNavigate={navigate}/>}
      {tab === "evaluation" && <>{surveyReturn&&<button type="button" className="report-survey-return" onClick={()=>{setTarget({evaluationId:evaluationSelection.current||undefined});setTab("reports");setSurveyReturn("");}}>Quay lại báo cáo phiên học</button>}<EvaluationPanel key={revision + ":" + (target?.sessionId || "")} userId={user.id} target={target||{evaluationId:evaluationSelection.current||undefined}} onSelection={id => { evaluationSelection.current=id; }} onOpenSession={(id,options={}) => { if(options.evaluationId){evaluationSelection.current=options.evaluationId;setTarget({evaluationId:options.evaluationId});}openSession(id,options); }} onReport={(id,eid) => { evaluationSelection.current=eid;setTarget({evaluationId:eid});openReport(id); }}/></>}
      {tab === "reports" && <ReportsPanel key={revision + ":" + reportId} initialSessionId={reportId} onSurvey={(id,t)=>{if(!reportId)reportOrigin.current="history";evaluationSelection.current=t.evaluationId;setReportId(id);setTarget(t);setSurveyReturn(id);setTab("evaluation");}} onBack={() => {if(reportOrigin.current==="history")setReportId("");else setTab(reportOrigin.current === "reports" ? "sessions" : reportOrigin.current);}} onDeleted={id => { if (sid === id) { setSid(""); remember(""); setCameraSession(""); } }}/>}
      {tab === "admin" && user.role === "admin" && <AdminEvaluationPanel page={adminPage} onPage={setAdminPage} onAccessLost={async status => { setTab("dashboard"); if (status === 403) { await loadIdentity(); setMessage("Quyền quản trị không còn khả dụng. Dữ liệu quản trị đã được xóa khỏi giao diện."); } }}/>}
    </React.Fragment>}
  </main>;
  return auth === "authenticated" ? <AppShell user={user} tab={tab} adminPage={adminPage} onAdminNavigate={setAdminPage} setup={tab === "study" && !sid} onNavigate={navigate} onLogout={logout} busy={busy}>{content}</AppShell> : content;
}
createRoot(document.getElementById("root")).render(location.pathname === "/__brand" ? <BrandPreview/> : <App/>);
