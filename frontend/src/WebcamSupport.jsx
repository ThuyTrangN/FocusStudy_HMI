import React, { useEffect, useRef, useState } from "react";
import { Bell, BellOff, Video, VideoOff, Volume2, VolumeX, X } from "lucide-react";

const id = () => globalThis.crypto?.randomUUID?.() ||
  "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, c => {
    const r = Math.random() * 16 | 0;
    return (c === "x" ? r : (r & 3 | 8)).toString(16);
  });

const messages = {
  camera_no_face: "Chưa thấy khuôn mặt. Hãy kiểm tra vị trí trước webcam.",
  head_turned: "Bạn đang quay đầu khỏi vùng học một lúc. Muốn quay lại bài học không?",
  looking_down: "Đầu đang cúi khá lâu. Hãy điều chỉnh tư thế nếu bạn vẫn đang học.",
  gaze_away: "Ánh nhìn đang ở ngoài vùng đã hiệu chỉnh. Bạn muốn tiếp tục học không?",
};
const qualityMessages = {
  insufficient_samples: "Thiếu mẫu hợp lệ", insufficient_samples_per_target: "Chưa đủ mẫu ở từng điểm",
  insufficient_center_samples: "Thiếu mẫu tại điểm giữa", insufficient_targets: "Chưa đủ điểm nhìn",
  head_unstable: "Đầu di chuyển quá nhiều", gaze_unstable: "Ánh nhìn chưa ổn định",
  screen_edges_not_separated: "Chưa phân biệt rõ các biên màn hình",
  verification_target_missed: "Điểm kiểm tra chưa khớp; hãy nhìn đúng chấm và thử lại",
};
const targetNames = {center: "giữa", left: "trái", right: "phải", up: "trên", down: "dưới", verify: "kiểm tra"};
const choices = {
  return_to_study: "Quay lại học", taking_notes: "Tôi đang ghi chú",
  studying_elsewhere: "Tôi đang học chỗ khác", snooze: "Nhắc lại sau",
  take_break: "Nghỉ giải lao",
};

export default function WebcamSupport({ api, snapshot, onSnapshot }) {
  const generation = useRef(0), calibrationEpoch = useRef(0), activeRun = useRef(null), mounted = useRef(true);
  const [opening, setOpening] = useState(false), [targetView, setTargetView] = useState(null);
  const [retryAction, setRetryAction] = useState(null);
  const sid = snapshot.id;
  const current = (epoch) => mounted.current && generation.current === epoch && snapshotRef.current.id === sid;
  function cancelCalibration() {
    calibrationEpoch.current++;
    const run = activeRun.current;
    activeRun.current = null;
    setCalibrating(""); setTargetView(null);
    if (run) api(`/sessions/${run.sid}/calibrations/${run.id}/cancel`, "POST", { event_id: id() }).catch(() => {});
  }
  const video = useRef(null), canvas = useRef(null), stream = useRef(null),
    socket = useRef(null), frameId = useRef(0), timer = useRef(null),
    snapshotRef = useRef(snapshot), audio = useRef(null), acked = useRef(new Set()),
    soundRef = useRef(true), expireTimer = useRef(null), frameInFlight = useRef(false),
    frameSentAt = useRef(0);
  const [camera, setCamera] = useState(false), [busy, setBusy] = useState(false),
    [error, setError] = useState(""), [socketState, setSocketState] = useState("off"),
    [signal, setSignal] = useState(null), [prompt, setPrompt] = useState(null),
    [feedbackSaved, setFeedbackSaved] = useState(false), [sound, setSound] = useState(true),
    [models, setModels] = useState(null), [calibrating, setCalibrating] = useState(""),
    [calibrationMessage, setCalibrationMessage] = useState("");
  snapshotRef.current = snapshot;
  soundRef.current = sound;

  function stopCamera() {
    generation.current++;
    cancelCalibration();
    setOpening(false); setBusy(false); setSignal(null); setPrompt(null);
    clearTimeout(expireTimer.current);
    frameInFlight.current = false;
    clearInterval(timer.current);
    timer.current = null;
    if (socket.current) {
      try { socket.current.send(JSON.stringify({ type: "camera_status", status: "off", reason: "user_or_session" })); } catch {}
      socket.current.close(); socket.current = null;
    }
    stream.current?.getTracks().forEach(track => track.stop());
    stream.current = null;
    if (video.current) video.current.srcObject = null;
    setCamera(false); setSocketState("off");
  }

  function playTing() {
    if (!soundRef.current || !audio.current) return;
    const ctx = audio.current;
    if (ctx.state === "suspended") ctx.resume().catch(() => {});
    const oscillator = ctx.createOscillator(), gain = ctx.createGain();
    oscillator.type = "sine"; oscillator.frequency.value = 880;
    gain.gain.setValueAtTime(0.0001, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.16, ctx.currentTime + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.23);
    oscillator.connect(gain); gain.connect(ctx.destination);
    oscillator.start(); oscillator.stop(ctx.currentTime + 0.24);
  }

  async function receivePrompt(next) {
    const epoch = generation.current;
    setPrompt(next); setFeedbackSaved(false); playTing();
    clearTimeout(expireTimer.current);
    expireTimer.current = setTimeout(() => setPrompt(current => current?.id === next.id ? null : current),
      Math.max(0, new Date(next.expires_at).getTime() - Date.now()));
    if (acked.current.has(next.id)) return;
    acked.current.add(next.id);
    try {
      await api(`/sessions/${snapshotRef.current.id}/prompts/${next.id}/shown`, "POST", {
        event_id: id(), client_at: new Date().toISOString(),
      });
    } catch (e) { if (current(epoch)) setError("Thông báo đã hiện nhưng chưa ghi nhận được: " + e.message); }
  }

  async function startCamera() {
    const epoch = ++generation.current;
    setError(""); setOpening(true);
    try {
      if (!audio.current && globalThis.AudioContext) audio.current = new AudioContext();
      audio.current?.resume().catch(() => {});
      if (!navigator.mediaDevices?.getUserMedia) throw new Error("Trình duyệt không cho phép mở webcam. Hãy dùng localhost hoặc HTTPS.");
      const media = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" }, audio: false,
      });
      if (!current(epoch) || snapshotRef.current.status !== "running") {
        media.getTracks().forEach(track => track.stop()); return;
      }
      stream.current = media;
      media.getVideoTracks().forEach(track => { track.onended = () => stopCamera(); });
      if (video.current) { video.current.srcObject = media; await video.current.play(); }
      if (!current(epoch)) { media.getTracks().forEach(track => track.stop()); return; }
      setCalibrationMessage("Đang kiểm tra lại mốc đầu/mắt. Nhìn giữa màn hình; nếu chưa có mốc hãy hiệu chỉnh.");
      const scheme = location.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(`${scheme}//${location.host}/api/v1/sessions/${snapshot.id}/stream`);
      socket.current = ws;
      ws.onopen = () => {
        if (!current(epoch) || socket.current !== ws) { ws.close(); return; }
        setSocketState("connected");
        ws.send(JSON.stringify({ type: "camera_status", status: "on", reason: null }));
        timer.current = setInterval(() => {
          const v = video.current, c = canvas.current, current = snapshotRef.current;
          if (generation.current !== epoch || socket.current !== ws || !v || !c || !current || current.status !== "running" || document.hidden || ws.readyState !== WebSocket.OPEN || v.videoWidth === 0) return;
          if (frameInFlight.current) {
            if (Date.now() - frameSentAt.current > 10000) {
              stopCamera(); setError("Xử lý webcam quá lâu. Camera đã tắt; hãy bật lại để thử.");
            }
            return;
          }
          c.width = 320; c.height = Math.max(180, Math.round(320 * v.videoHeight / v.videoWidth));
          c.getContext("2d", { alpha: false }).drawImage(v, 0, 0, c.width, c.height);
          const data = c.toDataURL("image/jpeg", 0.72).split(",")[1];
          ws.send(JSON.stringify({ type: "frame", frame_id: frameId.current++, captured_at_ms: Date.now(),
            state_version: current.state_version, image_base64: data }));
          frameInFlight.current = true; frameSentAt.current = Date.now();
        }, 1000);
      };
      ws.onmessage = event => {
        if (!current(epoch) || socket.current !== ws) return;
        try {
          const data = JSON.parse(event.data);
          if (data.type === "frame_dropped") frameInFlight.current = false;
          if (data.type === "signal") {
            frameInFlight.current = false;
            if (data.payload.session_id !== sid || data.payload.state_version !== snapshotRef.current.state_version) return;
            setSignal(data.payload);
          }
          if (data.type === "prompt") receivePrompt(data.payload);
          if (data.type === "error") setError(data.error?.message || "Luồng webcam bị từ chối.");
        } catch { setError("Không đọc được phản hồi từ máy chủ."); }
      };
      ws.onerror = () => { if (!current(epoch)) return; setSocketState("error"); setError("Không kết nối được luồng webcam với máy chủ."); };
      ws.onclose = () => {
        if (!current(epoch) || socket.current !== ws) return;
        setSocketState("off");
        if (socket.current === ws) { setError("Luồng webcam đã ngắt. Tắt rồi bật lại webcam để kết nối lại."); stopCamera(); }
      };
      setCamera(true);
    } catch (e) {
      if (!current(epoch)) return;
      stream.current?.getTracks().forEach(track => track.stop()); stream.current = null;
      setError(e.message || "Không mở được webcam.");
    } finally { if (current(epoch)) setOpening(false); }
  }

  async function answer(choice, attempt = null) {
    if ((!prompt && !attempt) || busy) return;
    const request = attempt || { pid: prompt.id, body: { event_id: id(), choice } };
    if (["take_break", "studying_elsewhere"].includes(choice)) stopCamera();
    const epoch = generation.current;
    setBusy(true); setError("");
    try {
      const result = await api(`/sessions/${sid}/prompts/${request.pid}/feedback`, "POST", request.body);
      if (!current(epoch)) return;
      onSnapshot(result.snapshot); setFeedbackSaved(true); setRetryAction(null);
    } catch (e) {
      if (current(epoch)) { setError("Chưa đồng bộ phản hồi: " + e.message); setRetryAction(() => () => answer(choice, request)); }
    } finally { if (current(epoch)) setBusy(false); }
  }

  async function rate(helpful) {
    if (!prompt) return;
    const epoch = generation.current;
    try { await api(`/sessions/${snapshot.id}/prompts/${prompt.id}/rating`, "PUT", { helpful }); }
    catch (e) { if (current(epoch)) setError("Chưa lưu được đánh giá: " + e.message); }
  }

  async function toggleSupport(attempt = null) {
    const enabled = attempt ? attempt.enabled : !snapshot.support.enabled;
    const body = attempt || { enabled, event_id: id(), expected_state_version: snapshot.state_version, client_at: new Date().toISOString() };
    if (!enabled) stopCamera();
    const epoch = generation.current;
    try {
      const result = await api(`/sessions/${sid}/support`, "PUT", body);
      if (!current(epoch)) return;
      onSnapshot(result); setError(""); setRetryAction(null);
    } catch (e) {
      if (current(epoch)) { setError("Chưa đồng bộ hỗ trợ: " + e.message); setRetryAction(() => () => toggleSupport(body)); }
    }
  }

  async function calibrate(branch) {
    if (!camera || socket.current?.readyState !== WebSocket.OPEN) {
      setCalibrationMessage("Bật webcam trước khi hiệu chỉnh."); return;
    }
    cancelCalibration();
    const token = ++calibrationEpoch.current, epoch = generation.current;
    const live = () => current(epoch) && calibrationEpoch.current === token;
    setCalibrating(branch);
    try {
      const run = await api(`/sessions/${sid}/calibrations`, "POST", {
        event_id: id(), expected_state_version: snapshotRef.current.state_version,
        client_at: new Date().toISOString(), branch, profile: branch === "gaze" ? "screen" : "center",
      });
      if (!live()) {
        api(`/sessions/${sid}/calibrations/${run.id}/cancel`, "POST", { event_id: id() }).catch(() => {}); return;
      }
      activeRun.current = { sid, id: run.id };
      for (const target of run.steps) {
        if (!live()) return;
        setTargetView({ name: target, position: run.positions[target], samples: 0, required: 5 });
        setCalibrationMessage("Giữ đầu ổn định và nhìn vào chấm. Đang thu mẫu hợp lệ.");
        const deadline = Date.now() + 45000;
        while (live()) {
          const progress = await api(`/sessions/${sid}/calibrations/${run.id}/target`, "POST", { event_id: id(), target_id: target });
          if (!live()) return;
          setTargetView({ name: target, position: run.positions[target], samples: progress.samples, required: progress.required });
          if (progress.samples >= progress.required) break;
          if (Date.now() >= deadline) throw new Error("Chưa đủ mẫu hợp lệ. Kiểm tra khuôn mặt, ánh sáng và thử lại.");
          await new Promise(resolve => setTimeout(resolve, 400));
        }
      }
      if (!live()) return;
      const result = await api(`/sessions/${sid}/calibrations/${run.id}/finish`, "POST", { event_id: id() });
      if (!live()) return;
      activeRun.current = null;
      setCalibrationMessage(result.status === "valid"
        ? `Đã hiệu chỉnh ${branch === "gaze" ? "mắt" : "đầu"}, phiên bản ${result.version}, ${result.quality?.valid_samples || 0} mẫu hợp lệ.`
        : "Hiệu chỉnh chưa đạt: " + result.reasons.map(reason => qualityMessages[reason] || reason).join("; ") + ". Hãy thử lại.");
    } catch (e) {
      if (live()) { cancelCalibration(); setCalibrationMessage("Hiệu chỉnh chưa xong: " + e.message); }
    } finally { if (live()) { setCalibrating(""); setTargetView(null); } }
  }

  useEffect(() => {
    let alive = true;
    api("/models/status").then(value => { if (alive) setModels(value); }).catch(() => { if (alive) setModels(null); });
    return () => { alive = false; };
  }, [api]);
  useEffect(() => {
    if (snapshot.status !== "running") stopCamera();
  }, [snapshot.status, snapshot.id]);
  useEffect(() => {
    const stop = event => { if (event.detail?.sessionId === sid) stopCamera(); };
    window.addEventListener("focusstudy:stop-camera", stop);
    return () => window.removeEventListener("focusstudy:stop-camera", stop);
  }, [sid]);
  useEffect(() => {
    const visibility = () => {
      const ws = socket.current;
      if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "visibility_change", hidden: document.hidden }));
      if (document.hidden) stopCamera();
    };
    document.addEventListener("visibilitychange", visibility);
    return () => document.removeEventListener("visibilitychange", visibility);
  }, []);
  useEffect(() => {
    if (!calibrating) return;
    const resized = () => { cancelCalibration(); setCalibrationMessage("Kích thước màn hình đã đổi. Hãy hiệu chỉnh lại."); };
    window.addEventListener("resize", resized);
    return () => window.removeEventListener("resize", resized);
  }, [calibrating]);
  useEffect(() => { mounted.current = true; return () => {
    mounted.current = false; generation.current++; calibrationEpoch.current++;
    const run = activeRun.current;
    if (run) api(`/sessions/${run.sid}/calibrations/${run.id}/cancel`, "POST", { event_id: id() }).catch(() => {});
    clearInterval(timer.current); clearTimeout(expireTimer.current); socket.current?.close();
    stream.current?.getTracks().forEach(track => track.stop()); audio.current?.close();
  }; }, []);

  const faceStatus = signal ? (signal.face_count === 0 ? "Chưa nhận diện được mặt" : signal.face_count > 1 ? "Có nhiều khuôn mặt trong khung hình" :
    signal.gaze.reasons?.includes("eyes_unavailable") ? "Chưa thấy rõ mắt; cảnh báo hướng mắt đang tạm ngưng" :
    signal.head.valid && signal.gaze.valid ? "Đang nhận tín hiệu đầu và mắt" : "Đang nhận khung hình, một nhánh tín hiệu chưa đủ tin cậy") : "Chưa có tín hiệu";
  return <section className="card webcam-support" aria-labelledby="webcam-title">
    <h3 id="webcam-title">Webcam và nhắc học</h3>
    <p>Webcam chỉ bật khi bạn chọn. Hình được xử lý để lấy hướng đầu và mắt, không lưu ảnh/video. Dấu hiệu thiếu mặt hoặc tín hiệu lỗi sẽ không bị tính là mất tập trung.</p>
    <div className="webcam-controls">
      {!camera && !opening ? <button className="btn-soft-green" disabled={busy || snapshot.status !== "running"} onClick={startCamera}><Video size={16} strokeWidth={1.9} aria-hidden="true" />Bật webcam</button>
        : <button className="btn-soft-red" onClick={stopCamera}><VideoOff size={16} strokeWidth={1.9} aria-hidden="true" />{opening ? "Hủy mở webcam" : "Tắt webcam"}</button>}
      <button disabled={!camera || busy || Boolean(calibrating) || !models?.gaze?.ready} onClick={() => calibrate("gaze")}>{calibrating === "gaze" ? "Đang hiệu chỉnh mắt…" : "Hiệu chỉnh hướng mắt"}</button>
      <button disabled={!camera || busy || Boolean(calibrating) || !models?.head?.ready} onClick={() => calibrate("head")}>{calibrating === "head" ? "Đang hiệu chỉnh đầu…" : "Hiệu chỉnh hướng đầu"}</button>
      <button onClick={() => toggleSupport()}>{snapshot.support.enabled ? <BellOff size={16} strokeWidth={1.9} aria-hidden="true" /> : <Bell size={16} strokeWidth={1.9} aria-hidden="true" />}{snapshot.support.enabled ? "Tắt thông báo" : "Bật thông báo"}</button>
      <button onClick={() => { setSound(x => !x); if (!audio.current && globalThis.AudioContext) audio.current = new AudioContext(); audio.current?.resume().catch(() => {}); }} aria-pressed={sound}>{sound ? <VolumeX size={16} strokeWidth={1.9} aria-hidden="true" /> : <Volume2 size={16} strokeWidth={1.9} aria-hidden="true" />}{sound ? "Tắt tiếng ting" : "Bật tiếng ting"}</button>
    </div>
    {snapshot.status !== "running" && <p className="muted">Bắt đầu phiên học để bật webcam.</p>}
    {models && (!models.head.ready || !models.gaze.ready) && <p role="alert">Model chưa sẵn sàng: đầu — {models.head.reason}; mắt — {models.gaze.reason}.</p>}
    {error && <p role="alert">{error}</p>}
    {retryAction && <button disabled={busy} onClick={retryAction}>Thử đồng bộ lại</button>}
    {targetView && <div className="calibration-overlay" role="region" aria-label="Hiệu chỉnh theo điểm">
      <div className="calibration-instructions">
        <p>Giữ đầu ổn định, chỉ di chuyển mắt theo chấm: {targetNames[targetView.name] || targetView.name}.</p>
        <p role="status">{targetView.samples}/{targetView.required} mẫu hợp lệ</p>
        <p>Giữ mắt ở chấm đến khi chuyển điểm. Nếu mẫu giảm, hệ thống đang bỏ mẫu chuyển động và chờ ánh nhìn ổn định.</p>
        <button className="btn-soft-red" onClick={() => { cancelCalibration(); setCalibrationMessage("Đã hủy. Bạn có thể hiệu chỉnh lại."); }}><X size={16} strokeWidth={2} aria-hidden="true" />Hủy hiệu chỉnh</button>
      </div>
      <span className="calibration-dot" style={{ left: `${targetView.position[0] * 100}%`, top: `${targetView.position[1] * 100}%` }} />
    </div>}
    {camera && signal && <p role="status">Đầu: {signal.head.calibrated ? "Mốc hợp lệ" : "Cần nhìn giữa để kiểm tra mốc hoặc hiệu chỉnh lại"}. Mắt: {signal.gaze.calibrated ? "Mốc hợp lệ" : signal.gaze.reasons?.includes("outside_verified_posture") ? "Tư thế ngoài vùng đã kiểm chứng" : "Cần kiểm tra mốc hoặc hiệu chỉnh lại"}.</p>}
    {calibrationMessage && <p role="status">{calibrationMessage}</p>}
    <div className="webcam-view">
      <video ref={video} muted playsInline aria-label="Hình xem trước webcam" />
      <div><strong>{camera ? (socketState === "connected" ? "Đã kết nối" : "Đang kết nối") : "Webcam đang tắt"}</strong><span>{camera ? faceStatus : "Chưa gửi hình ảnh lên máy chủ."}</span></div>
    </div>
    <canvas ref={canvas} hidden />
    {prompt && <aside className="support-prompt" role="status" aria-live="polite">
      <strong>{messages[prompt.message_key] || "Bạn muốn tiếp tục phiên học thế nào?"}</strong>
      {!feedbackSaved ? <div className="actions">{(prompt.choices || Object.keys(choices)).map(choice => <button key={choice} disabled={busy} onClick={() => answer(choice)}>{choices[choice] || choice}</button>)}</div>
        : <div><span>Đã lưu phản hồi. Thông báo tiếp theo sẽ theo thời gian chờ.</span><div className="actions"><button onClick={() => rate(true)}>Hữu ích</button><button onClick={() => rate(false)}>Chưa hữu ích</button></div></div>}
    </aside>}
  </section>;
}
