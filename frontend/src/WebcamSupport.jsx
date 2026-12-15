import React, { useEffect, useRef, useState } from "react";
import { Camera, VideoOff, SlidersHorizontal, Volume2, VolumeX, Bell, BellOff } from "lucide-react";
import CalibrationWizard, { CameraPermission, SignalCards } from "./CalibrationWizard";
import { useCalibration } from "./useCalibration";
import SupportPrompts from "./SupportPrompts";
import AwayReminder from "./AwayReminder";
import { cameraError, newEvent } from "./cameraUi";

export default function WebcamSupport({ api, snapshot, onSnapshot, userId }) {
  const [camera, setCamera] = useState(false), [opening, setOpening] = useState(false), [permission, setPermission] = useState(false), [wizard, setWizard] = useState(false), [collapsed, setCollapsed] = useState(false);
  const [socketState, setSocketState] = useState("off"), [signal, setSignal] = useState(null), [prompt, setPrompt] = useState(null), [error, setError] = useState(""), [sound, setSound] = useState(true);
  const [models, setModels] = useState(null), [modelError, setModelError] = useState(false), [modelRevision, setModelRevision] = useState(0), [supportBusy, setSupportBusy] = useState(false), [supportAttempt, setSupportAttempt] = useState(null);
  const video = useRef(null), canvas = useRef(null), stream = useRef(null), socket = useRef(null), audio = useRef(null), frameTimer = useRef(null), frameInFlight = useRef(false), sentAt = useRef(0), frameId = useRef(0);
  const mounted = useRef(true), generation = useRef(0), openingLock = useRef(false), supportLock = useRef(false), seenPrompts = useRef(new Set()), latest = useRef(snapshot), soundRef = useRef(sound);
  latest.current = snapshot; soundRef.current = sound;
  const calibration = useCalibration({ api, snapshot, onTiming: async()=>{const value=await api("/sessions/"+snapshot.id);if(mounted.current && latest.current.id===value?.id)onSnapshot(value);}, available: camera && socketState === "connected", onCancelFailure: () => { stopCamera(); setError("Camera đã tắt vì chưa xác nhận hủy hiệu chỉnh trên máy chủ. Kiểm tra kết nối trước khi thử lại."); } });
  const [wizardBusy, setWizardBusy] = useState(false);
  const wizardLock = useRef(false);
  const cameraPauseVersion = useRef(null);
  const sid = snapshot.id;
  const current = epoch => mounted.current && generation.current === epoch && latest.current.id === sid;
  function releaseMedia() {
    clearInterval(frameTimer.current); frameTimer.current = null; frameInFlight.current = false;
    const ws = socket.current; socket.current = null;
    if (ws) { try { if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "camera_status", status: "off", reason: "user_or_session" })); } catch {} ws.close(); }
    stream.current?.getTracks().forEach(track => track.stop()); stream.current = null;
    if (video.current) video.current.srcObject = null;
  }
  function stopCamera() {
    cameraPauseVersion.current = null;
    generation.current++; openingLock.current = false; calibration.cancel(); releaseMedia();
    if (mounted.current) { setOpening(false); setCamera(false); setSocketState("off"); setSignal(null); setPrompt(null); setPermission(false); setWizard(false); }
  }
  function playTing() {
    if (!soundRef.current || !audio.current) return;
    const ctx = audio.current; ctx.resume().catch(() => {});
    const tone = ctx.createOscillator(), gain = ctx.createGain(); tone.frequency.value = 880;
    gain.gain.setValueAtTime(.0001, ctx.currentTime); gain.gain.exponentialRampToValueAtTime(.12, ctx.currentTime + .015); gain.gain.exponentialRampToValueAtTime(.0001, ctx.currentTime + .23);
    tone.connect(gain); gain.connect(ctx.destination); tone.start(); tone.stop(ctx.currentTime + .24);
  }
  function receivePrompt(value) {
    if (!value?.id || !Number.isFinite(Date.parse(value.expires_at)) || Date.parse(value.expires_at) <= Date.now() || latest.current.status !== "running" || !latest.current.support?.enabled || seenPrompts.current.has(value.id)) return;
    seenPrompts.current.add(value.id); setPrompt(value); playTing();
  }
  async function startCamera() {
    if (openingLock.current || stream.current || latest.current.status !== "running") return;
    openingLock.current = true; setPermission(false); const epoch = ++generation.current; setOpening(true); setError("");
    try {
      if (!audio.current && globalThis.AudioContext) audio.current = new AudioContext();
      audio.current?.resume().catch(() => {});
      if (!navigator.mediaDevices?.getUserMedia) throw new DOMException("Unavailable", "SecurityError");
      const media = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" }, audio: false });
      if (!current(epoch) || latest.current.status !== "running") { media.getTracks().forEach(track => track.stop()); return; }
      stream.current = media;
      media.getVideoTracks().forEach(track => { track.onended = () => { stopCamera(); setError("Thiết bị camera đã ngắt. Kiểm tra thiết bị rồi bật lại khi cần."); }; });
      if (video.current) { video.current.srcObject = media; await video.current.play(); }
      if (!current(epoch)) { media.getTracks().forEach(track => track.stop()); return; }
      const ws = new WebSocket(`${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/api/v1/sessions/${sid}/stream`);
      socket.current = ws; setCamera(true); setSocketState("connecting");
      ws.onopen = () => {
        if (!current(epoch) || socket.current !== ws) { ws.close(); return; }
        setSocketState("connected"); ws.send(JSON.stringify({ type: "camera_status", status: "on", reason: null }));
        frameTimer.current = setInterval(() => {
          const v = video.current, c = canvas.current, s = latest.current;
          if (!current(epoch) || socket.current !== ws || document.hidden || ws.readyState !== WebSocket.OPEN) return;
          if (s.status === "paused" && cameraPauseVersion.current === s.state_version) {
            ws.send(JSON.stringify({ type: "heartbeat", sequence: frameId.current }));
            return;
          }
          if (s.status !== "running" || !v?.videoWidth || !c) return;
          if (frameInFlight.current) { if (Date.now() - sentAt.current > 10000) { stopCamera(); setError("Xử lý camera quá lâu. Camera đã tắt; bạn có thể thử lại."); } return; }
          try {
            c.width = Math.min(640, v.videoWidth); c.height = Math.max(1, Math.round(c.width * v.videoHeight / v.videoWidth));
            c.getContext("2d", { alpha: false }).drawImage(v, 0, 0, c.width, c.height);
            ws.send(JSON.stringify({ type: "frame", frame_id: frameId.current++, captured_at_ms: Date.now(), state_version: s.state_version, image_base64: c.toDataURL("image/jpeg", .85).split(",")[1] }));
            frameInFlight.current = true; sentAt.current = Date.now();
          } catch { stopCamera(); setError("Chưa gửi được khung hình. Kiểm tra kết nối rồi thử lại."); }
        }, 1000);
      };
      ws.onmessage = event => {
        if (!current(epoch) || socket.current !== ws) return;
        try {
          const data = JSON.parse(event.data);
          if (data.type === "frame_dropped") frameInFlight.current = false;
          if (data.type === "signal") { frameInFlight.current = false; if (data.payload?.session_id === sid && data.payload.state_version === latest.current.state_version) setSignal(data.payload); }
          if (data.type === "prompt") receivePrompt(data.payload);
          if (data.type === "error") setError("Máy chủ chưa xử lý được khung hình. Kiểm tra kết nối rồi thử lại.");
        } catch { setError("Chưa đọc được phản hồi camera từ máy chủ."); }
      };
      const disconnected = () => { if (!current(epoch) || socket.current !== ws) return; stopCamera(); setSocketState("error"); setError("Kết nối xử lý camera đã ngắt. Camera đã tắt; bạn có thể bật lại để thử."); };
      ws.onerror = disconnected; ws.onclose = disconnected;
    } catch (e) { if (current(epoch)) { releaseMedia(); setCamera(false); setSocketState("off"); setError(cameraError(e)); } }
    finally { if (current(epoch)) { openingLock.current = false; setOpening(false); } }
  }
  async function openWizard() {
    if (wizardLock.current) return;
    wizardLock.current = true; setWizardBusy(true); setError("");
    const owner = generation.current, s = latest.current;
    try {
      const value = await api(`/sessions/${s.id}/calibration-workspace`, "POST", {
        event_id: newEvent(), expected_state_version: s.state_version,
        client_at: new Date().toISOString(), branch: "head", profile: "center"
      });
      if (!current(owner)) return;
      onSnapshot(value);
      if (value.status !== "running") return;
      calibration.reload(); setWizard(true);
    } catch {
      try {
        const value = await api("/sessions/" + s.id);
        if (current(owner)) {
          onSnapshot(value);
          if (value.status === "running" && value.calibration_active) { calibration.reload(); setWizard(true); }
          else setError("Chưa xác nhận dừng giờ học. Thử mở hiệu chỉnh lại; chưa bắt đầu thu mẫu.");
        }
      } catch { if (current(owner)) setError("Chưa xác nhận trạng thái giờ học. Kiểm tra kết nối rồi thử lại."); }
    }
    finally { wizardLock.current = false; if (mounted.current) setWizardBusy(false); }
  }
  async function closeWizard(keepCamera = true) {
    if (wizardLock.current) return;
    wizardLock.current = true; setWizardBusy(true);
    try {
      const s = await api("/sessions/" + sid);
      if (s.status === "running") {
        const value = await api(`/sessions/${sid}/pause`, "POST", {
          event_id: newEvent(), expected_state_version: s.state_version, client_at: new Date().toISOString()
        });
        if (mounted.current && latest.current.id === sid) {
          cameraPauseVersion.current = keepCamera && value.status === "paused" ? value.state_version : null;
          onSnapshot(value);
        }
      } else if (mounted.current && latest.current.id === sid) {
        cameraPauseVersion.current = keepCamera && s.status === "paused" ? s.state_version : null;
        onSnapshot(s);
      }
      calibration.cancel(); setWizard(false); setPrompt(null); setSignal(null);
      if (!keepCamera) stopCamera();
    } catch { if (mounted.current) setError("Giờ học vẫn được giữ. Chưa xác nhận đóng hiệu chỉnh; thử lại khi có kết nối."); }
    finally { wizardLock.current = false; if (mounted.current) setWizardBusy(false); }
  }
  async function toggleSupport(attempt = null) {
    if (supportLock.current) return;
    supportLock.current = true; setSupportBusy(true);
    const s = latest.current, body = attempt || { enabled: !s.support.enabled, event_id: newEvent(), expected_state_version: s.state_version, client_at: new Date().toISOString() };
    setError("");
    try { const result = await api(`/sessions/${sid}/support`, "PUT", body); if (mounted.current && latest.current.id === sid) { if (result.state_version >= latest.current.state_version) onSnapshot(result); setSupportAttempt(null); } }
    catch { if (mounted.current && latest.current.id === sid) { setError("Chưa đồng bộ tùy chọn thông báo với máy chủ."); setSupportAttempt(body); } }
    finally { supportLock.current = false; if (mounted.current) setSupportBusy(false); }
  }
  useEffect(() => {
    const c = new AbortController(); setModels(null); setModelError(false);
    api("/models/status", "GET", undefined, {}, { signal: c.signal }).then(value => { if (!c.signal.aborted) setModels(value); }).catch(() => { if (!c.signal.aborted) setModelError(true); });
    return () => c.abort();
  }, [api, camera, modelRevision]);
  useEffect(() => {
    if (snapshot.status === "running") cameraPauseVersion.current = null;
    else if (snapshot.status !== "paused" || cameraPauseVersion.current !== snapshot.state_version) stopCamera();
  }, [snapshot.status, snapshot.state_version, sid]);
  useEffect(() => { if (calibration.branch) { calibration.cancel("Trạng thái phiên đã đổi. Hãy mở lại hiệu chỉnh."); setWizard(false); } frameInFlight.current = false; setSignal(null); }, [snapshot.state_version]);
  useEffect(() => { const stop = e => { if (e.detail?.sessionId === sid) stopCamera(); }; window.addEventListener("focusstudy:stop-camera", stop); return () => window.removeEventListener("focusstudy:stop-camera", stop); }, [sid]);
  useEffect(() => { const visibility = () => { if (document.hidden) stopCamera(); }; document.addEventListener("visibilitychange", visibility); return () => document.removeEventListener("visibilitychange", visibility); }, []);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; generation.current++; releaseMedia(); audio.current?.close(); }; }, []);
  const connected = socketState === "connected";
  const faceStatus = !signal ? "Chưa có tín hiệu nhận diện" : signal.face_count === 0 ? "Chưa nhận diện được mặt" : signal.face_count > 1 ? "Có nhiều khuôn mặt" : "Đã quan sát được một khuôn mặt";
  return <section className={`card webcam-support camera-v4 ${collapsed ? "camera-collapsed" : ""}`} aria-labelledby="webcam-title">
    <div className="camera-card-heading"><h3 id="webcam-title">Camera của bạn</h3><span className="camera-power" data-on={camera}>{camera ? "Đang bật" : opening ? "Đang xin quyền" : "Đang tắt"}</span>{camera && <button type="button" aria-expanded={!collapsed} onClick={() => setCollapsed(v => !v)}>{collapsed ? "Mở rộng" : "Thu gọn"}</button>}</div>
    <div className="webcam-view camera-on" hidden={!camera || collapsed}><video ref={video} muted playsInline aria-label="Hình xem trước webcam"/><span className="camera-preview-caption">Bạn</span></div>
    {!camera && <div className="camera-off-card"><VideoOff size={30}/><strong>{opening ? "Đang chờ quyền camera" : "Bạn đang học không dùng camera"}</strong><p>Timer và tài liệu vẫn hoạt động bình thường.</p></div>}
    {camera && <p className="camera-connection" role="status"><span data-connected={connected}/>{connected ? "Đã kết nối xử lý" : "Đang kết nối máy chủ"} · {faceStatus}</p>}
    <div className="camera-primary-actions">{!camera && !opening ? <button type="button" className="primary" disabled={supportBusy || snapshot.status !== "running"} onClick={() => setPermission(true)}><Camera size={17}/>Bật camera</button> : <button type="button" onClick={stopCamera}><VideoOff size={17}/>{opening ? "Hủy mở camera" : "Tắt camera"}</button>}{camera && <button type="button" disabled={wizardBusy || !connected || snapshot.status !== "running"} onClick={openWizard}><SlidersHorizontal size={17}/>Hiệu chỉnh camera</button>}</div>
    <p className="camera-private-note">Camera tùy chọn · Khung hình xử lý tại máy chủ · Không lưu ảnh/video trong luồng hiện tại.</p>
    <details className="camera-signal-details"><summary><SlidersHorizontal size={17}/><span>Tín hiệu & hiệu chỉnh<small>Trạng thái đầu và hướng nhìn độc lập</small></span></summary><SignalCards models={models} modelError={modelError} results={calibration.results} calibration={calibration.branch} signal={signal} camera={camera} connected={connected} compact/>{modelError && <p role="alert">Chưa kiểm tra được model. <button type="button" onClick={() => setModelRevision(v => v + 1)}>Kiểm tra lại model</button></p>}{calibration.readError && <p role="alert">{calibration.readError} <button type="button" onClick={calibration.reload}>Thử đọc lại kết quả</button></p>}</details>
    <div className="camera-preferences"><button type="button" disabled={supportBusy || ["completed", "cancelled"].includes(snapshot.status)} onClick={() => toggleSupport()}>{snapshot.support.enabled ? <BellOff size={16}/> : <Bell size={16}/>} {snapshot.support.enabled ? "Tắt thông báo" : "Bật thông báo"}</button><button type="button" onClick={() => { setSound(v => !v); if (!audio.current && globalThis.AudioContext) audio.current = new AudioContext(); audio.current?.resume().catch(() => {}); }} aria-pressed={sound}>{sound ? <VolumeX size={16}/> : <Volume2 size={16}/>} {sound ? "Tắt tiếng" : "Bật tiếng"}</button></div>
    {snapshot.status !== "running" && <p className="muted">Bắt đầu hoặc tiếp tục phiên học để bật camera và hiệu chỉnh.</p>}{error && <p className="camera-error" role="alert">{error}</p>}{supportAttempt && <button type="button" disabled={supportBusy || ["completed", "cancelled"].includes(snapshot.status)} onClick={() => toggleSupport(supportAttempt)}>Thử đồng bộ lại</button>}{error && !camera && <button type="button" className="text-button" onClick={() => { stopCamera(); setError(""); }}>Tiếp tục không camera</button>}
    <AwayReminder api={api} sessionId={sid} active={!camera && !opening && snapshot.status === "running" && !snapshot.calibration_active && snapshot.support.enabled} sound={sound}/>
    <canvas ref={canvas} hidden/>
    {permission && <CameraPermission opening={opening} onAllow={startCamera} onClose={stopCamera}/>}
    {wizard && camera && <CalibrationWizard calibration={calibration} media={stream.current} camera={camera} connected={connected} models={models} modelError={modelError} reloadModels={() => setModelRevision(v => v + 1)} signal={signal} running={snapshot.status === "running"} onClose={() => closeWizard()} onWithoutCamera={() => closeWizard(false)}/>}
    <SupportPrompts key={sid} prompt={prompt} api={api} snapshot={snapshot} onSnapshot={onSnapshot} stopCamera={stopCamera}/>
  </section>;
}
