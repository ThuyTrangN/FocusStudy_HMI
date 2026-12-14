import { useEffect, useRef, useState } from "react";
import { newEvent } from "./cameraUi";

export function useCalibration({ api, snapshot, available, onCancelFailure, onTiming }) {
  const context = useRef({ snapshot, available, onCancelFailure, onTiming }); context.current = { snapshot, available, onCancelFailure, onTiming };
  const epoch = useRef(0), active = useRef(null), alive = useRef(true), readEpoch = useRef(0);
  const [results, setResults] = useState({ head: null, gaze: null }), [checking, setChecking] = useState(true), [readError, setReadError] = useState("");
  const [branch, setBranch] = useState(""), [target, setTarget] = useState(null), [error, setError] = useState("");
  function cancel(message = "") {
    epoch.current++; const run = active.current; active.current = null;
    if (alive.current) { setBranch(""); setTarget(null); setError(message); }
    if (run) api(`/sessions/${run.sid}/calibrations/${run.id}/cancel`, "POST", { event_id: newEvent() }, {}, { cleanup: true }).then(()=>context.current.onTiming?.()).catch(() => { if (alive.current && context.current.snapshot.id === run.sid && context.current.available) context.current.onCancelFailure?.(); });
  }
  async function reload() {
    const token = ++readEpoch.current, sid = context.current.snapshot.id; setChecking(true); setReadError("");
    try { const value = await api(`/sessions/${sid}/calibrations/current`); if (alive.current && token === readEpoch.current && context.current.snapshot.id === sid) setResults(old => Object.fromEntries(["head", "gaze"].map(name => [name, old[name]?.status === "failed" && (!value?.[name] || old[name].version >= value[name].version) ? old[name] : value?.[name] || null]))); }
    catch { if (alive.current && token === readEpoch.current) setReadError("Chưa đọc được kết quả hiệu chỉnh từ máy chủ."); }
    finally { if (alive.current && token === readEpoch.current) setChecking(false); }
  }
  useEffect(() => { alive.current = true; setResults({ head: null, gaze: null }); reload(); return () => { alive.current = false; cancel(); readEpoch.current++; }; }, [snapshot.id, api]);
  async function start(next) {
    if (branch || active.current) return;
    if (!context.current.available || context.current.snapshot.status !== "running") { setError("Cần phiên đang học, camera bật và kết nối xử lý trước khi hiệu chỉnh."); return; }
    cancel(); const token = ++epoch.current, sid = context.current.snapshot.id, version = context.current.snapshot.state_version;
    const live = () => alive.current && epoch.current === token && context.current.available && context.current.snapshot.id === sid && context.current.snapshot.status === "running" && context.current.snapshot.state_version === version;
    setBranch(next); setError(""); let run;
    try {
      run = await api(`/sessions/${sid}/calibrations`, "POST", { event_id: newEvent(), expected_state_version: version, client_at: new Date().toISOString(), branch: next, profile: next === "gaze" ? "screen" : "center" });
      if (!live()) { api(`/sessions/${sid}/calibrations/${run.id}/cancel`, "POST", { event_id: newEvent() }, {}, { cleanup: true }).then(()=>context.current.onTiming?.()).catch(() => { if (alive.current && context.current.snapshot.id === sid && context.current.available) context.current.onCancelFailure?.(); }); return; }
      active.current = { sid, id: run.id };
      await context.current.onTiming?.();
      if (!run.steps?.length || run.steps.some(name => !Array.isArray(run.positions?.[name]) || run.positions[name].some(v => !Number.isFinite(v) || v < 0 || v > 1))) throw new Error("invalid-targets");
      for (let index = 0; index < run.steps.length; index++) {
        const name = run.steps[index]; if (!live()) return;
        setTarget({ name, position: run.positions[name], samples: 0, required: null, index, total: run.steps.length });
        // Paint the BE target before asking the server to collect samples there.
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const deadline = Date.now() + 45000;
        while (live()) {
          const progress = await api(`/sessions/${sid}/calibrations/${run.id}/target`, "POST", { event_id: newEvent(), target_id: name });
          if (!live()) return;
          if (!Number.isFinite(progress.required) || progress.required <= 0 || !Number.isFinite(progress.samples)) throw new Error("invalid-progress");
          setTarget({ name, position: run.positions[name], samples: progress.samples, required: progress.required, index, total: run.steps.length });
          if (progress.samples >= progress.required) break;
          if (Date.now() >= deadline) throw new Error("sample-timeout");
          await new Promise(resolve => setTimeout(resolve, 400));
        }
        if (!live()) return;
      }
      const result = await api(`/sessions/${sid}/calibrations/${run.id}/finish`, "POST", { event_id: newEvent() });
      if (!live()) return;
      await context.current.onTiming?.();
      active.current = null; setResults(old => ({ ...old, [next]: result }));
    } catch (e) {
      if (live()) {
        // A finish response can be lost after commit. Read the result instead of inventing success.
        let committed = false;
        if (run) try { const current = await api(`/sessions/${sid}/calibrations/current`); if (!live()) return; const saved = current?.[next]; if (saved?.id === run.id && ["valid", "failed"].includes(saved.status)) { active.current = null; setResults(old => ({ ...old, [next]: saved })); committed = true; } } catch {}
        if (!live()) return;
        if (!committed) cancel(e.status === 409 ? "Phiên hoặc camera đã thay đổi. Cập nhật phiên trước khi thử lại." : e.message === "sample-timeout" ? "Chưa đủ mẫu hợp lệ. Kiểm tra ánh sáng, tư thế và thử lại." : "Hiệu chỉnh chưa hoàn thành. Kiểm tra kết nối và thử lại nhánh này.");
      }
    } finally {
      if (alive.current && epoch.current === token) { if (!live() && active.current) cancel("Phiên học đã thay đổi. Hãy mở lại hiệu chỉnh."); else { setBranch(""); setTarget(null); } }
    }
  }
  return { results, checking, readError, reload, branch, target, error, cancel, start };
}
