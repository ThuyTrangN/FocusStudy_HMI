import React, { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { request } from "./api";
import AuthMenu from "./AuthMenu";
import StudyPanel from "./StudyPanel";
import DocumentsPanel from "./DocumentsPanel";
import EvaluationPanel from "./EvaluationPanel";
import ReportsPanel from "./ReportsPanel";
import AdminEvaluationPanel from "./AdminEvaluationPanel";
import "./style.css";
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
    [tab, setTab] = useState("study"),
    [sid, setSid] = useState(""),
    [reportId, setReportId] = useState(""),
    [target, setTarget] = useState(null),
    [revision, setRevision] = useState(0),
    [busy, setBusy] = useState(false);
  const identity = useRef(null),
    heading = useRef(null);
  const clear = useCallback(() => {
    identity.current?.abort();
    setUser(null);
    setSid("");
    setReportId("");
    setTarget(null);
    setTab("study");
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
      if (!c.signal.aborted) setAuth("authenticated");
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
  function openSession(id) {
    setSid(id);
    remember(id);
    setTab("study");
  }
  return (
    <div className="app-shell">
      <header className="app-header">
        <a className="brand" href="#main">
          FocusStudy<span>Học theo nhịp của bạn</span>
        </a>
        {user && (
          <div className="identity">
            <span>
              {user.name} ·{" "}
              {user.role === "admin" ? "Quản trị viên" : "Thành viên"}
            </span>
            <button disabled={busy} onClick={logout}>
              Đăng xuất
            </button>
          </div>
        )}
      </header>
      {auth === "authenticated" && (
        <nav aria-label="Chức năng">
          {[
            ["study", "Không gian học"],
            ["documents", "Thư viện PDF"],
            ["evaluation", "Buổi đánh giá"],
            ["reports", "Báo cáo"],
            ...(user.role === "admin" ? [["admin", "Quản trị buổi thử"]] : []),
          ].map(([key, label]) => (
            <button
              key={key}
              aria-current={tab === key ? "page" : undefined}
              onClick={() => setTab(key)}
            >
              {label}
            </button>
          ))}
        </nav>
      )}
      <main id="main" tabIndex="-1" ref={heading}>
        <p role="status">{message}</p>
        {auth === "checking" ? (
          <p role="status">Đang khôi phục đăng nhập…</p>
        ) : auth === "error" ? (
          <button onClick={loadIdentity}>Thử lại kết nối</button>
        ) : auth === "anonymous" ? (
          <AuthMenu onLogin={loadIdentity} />
        ) : (
          <React.Fragment key={user.id}>
            {tab === "study" && (
              <StudyPanel
                key={sid || "list"}
                sessionId={sid}
                onOpen={openSession}
                onChanged={() => setRevision((n) => n + 1)}
                onReport={(id) => {
                  setReportId(id);
                  setTab("reports");
                }}
                onEvaluation={(t) => {
                  setTarget(t);
                  setTab("evaluation");
                }}
              />
            )}
            {tab === "admin" && user.role === "admin" && <AdminEvaluationPanel onAccessLost={async (status) => {
              setTab("study");
              if (status === 403) {
                await loadIdentity();
                setMessage("Quyền quản trị không còn khả dụng. Dữ liệu quản trị đã được xóa khỏi giao diện.");
              }
            }} />}
            {tab === "documents" && <DocumentsPanel />}
            {tab === "evaluation" && (
              <EvaluationPanel
                key={revision + ":" + (target?.sessionId || "")}
                target={target}
                onOpenSession={openSession}
              />
            )}
            {tab === "reports" && (
              <ReportsPanel
                key={revision + ":" + reportId}
                initialSessionId={reportId}
              />
            )}
          </React.Fragment>
        )}
      </main>
      <footer>
        FocusStudy · Một không gian cho tài liệu và hành trình học của bạn.
      </footer>
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
