import React, { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { request } from "./api";
import AuthMenu from "./AuthMenu";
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
    [target, setTarget] = useState(null),
    [revision, setRevision] = useState(0),
    [busy, setBusy] = useState(false), [cameraSession, setCameraSession] = useState("");
  const identity = useRef(null),
    heading = useRef(null), reportOrigin = useRef("dashboard"), evaluationSelection = useRef("");
  const clear = useCallback(() => {
    identity.current?.abort();
    setUser(null);
    setCameraSession(""); clearSetupRecovery(); clearEvaluationDrafts(); evaluationSelection.current = "";
    setSid("");
    setReportId("");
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
  }, [tab, sid, auth]);
  async function logout() {
    if (busy) return;
    setBusy(true);
    try {
      await request("/auth/logout", { method: "POST" });
      clear();
      setMessage("Đã đăng xuất.");
    } catch (e) {
      setMessage(e.message);
    } finally {
      setBusy(false);
    }
  }
  function openSession(id, options = {}) {
    setCameraSession(options.cameraRequested ? id : "");
    setSid(id);
    remember(id);
    setTab("study");
  }
  function openReport(id) { reportOrigin.current = tab; setReportId(id); setTab("reports"); }
  function navigate(key) { if (key === "reports") setReportId(""); if (key === "evaluation") setTarget({evaluationId:evaluationSelection.current||undefined}); setTab(key); }
  const content = <main id="main" tabIndex="-1" ref={heading} className={auth === "authenticated" ? "fs-main" : "auth-main"}>
    <p role="status" className="app-notice">{message}</p>
    {auth === "checking" ? <div className="auth-loading" role="status">Đang khôi phục đăng nhập…</div> : auth === "error" ? <div className="auth-loading"><button onClick={loadIdentity}>Thử lại kết nối</button></div> : auth === "anonymous" ? <AuthMenu onLogin={loadIdentity}/> : <React.Fragment key={user.id}>
      {tab === "dashboard" && <DashboardPanel onOpen={openSession} onReport={openReport} onSessions={() => setTab("sessions")} onDocuments={() => setTab("documents")}/>}
      {tab === "sessions" && <SessionsPanel onOpen={openSession} onReport={openReport} onCreate={() => { setSid(""); setTab("study"); }}/>}
      {tab === "study" && <StudyPanel key={sid || "list"} userId={user.id} cameraRequested={cameraSession === sid && Boolean(sid)} onSessions={() => setTab("sessions")} sessionId={sid} onOpen={openSession} onChanged={() => setRevision(n => n + 1)} onReport={openReport} onEvaluation={t => { setTarget(t); setTab("evaluation"); }}/>}
      {tab === "documents" && <DocumentsPanel/>}
      {tab === "evaluation" && <EvaluationPanel key={revision + ":" + (target?.sessionId || "")} userId={user.id} target={target||{evaluationId:evaluationSelection.current||undefined}} onSelection={id => { evaluationSelection.current=id; }} onOpenSession={(id,options={}) => { if(options.evaluationId){evaluationSelection.current=options.evaluationId;setTarget({evaluationId:options.evaluationId});}openSession(id,options); }} onReport={(id,eid) => { evaluationSelection.current=eid;setTarget({evaluationId:eid});openReport(id); }}/>}
      {tab === "reports" && <ReportsPanel key={revision + ":" + reportId} initialSessionId={reportId} onBack={() => setTab(reportOrigin.current === "reports" ? "sessions" : reportOrigin.current)} onDeleted={id => { if (sid === id) { setSid(""); remember(""); setCameraSession(""); } }}/>}
      {tab === "admin" && user.role === "admin" && <AdminEvaluationPanel onAccessLost={async status => { setTab("dashboard"); if (status === 403) { await loadIdentity(); setMessage("Quyền quản trị không còn khả dụng. Dữ liệu quản trị đã được xóa khỏi giao diện."); } }}/>}
    </React.Fragment>}
  </main>;
  return auth === "authenticated" ? <AppShell user={user} tab={tab} setup={tab === "study" && !sid} onNavigate={navigate} onLogout={logout} busy={busy}>{content}</AppShell> : content;
}
createRoot(document.getElementById("root")).render(location.pathname === "/__brand" ? <BrandPreview/> : <App/>);
