import React, { useEffect, useRef, useState } from "react";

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
const choices = {
  return_to_study: "Quay lại học", taking_notes: "Tôi đang ghi chú",
  studying_elsewhere: "Tôi đang học chỗ khác", snooze: "Nhắc lại sau",
  take_break: "Nghỉ giải lao",
};

export default function WebcamSupport({ api, snapshot, onSnapshot }) {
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
    } catch (e) { setError("Thông báo đã hiện nhưng chưa ghi nhận được: " + e.message); }
  }

  async function startCamera() {
    setError(""); setBusy(true);
    try {
      if (!audio.current && globalThis.AudioContext) audio.current = new AudioContext();
      audio.current?.resume().catch(() => {});
      if (!navigator.mediaDevices?.getUserMedia) throw new Error("Trình duyệt không cho phép mở webcam. Hãy dùng localhost hoặc HTTPS.");
      const media = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" }, audio: false,
      });
      stream.current = media;
      media.getVideoTracks().forEach(track => { track.onended = () => stopCamera(); });
      if (video.current) { video.current.srcObject = media; await video.current.play(); }
      const scheme = location.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(`${scheme}//${location.host}/api/v1/sessions/${snapshot.id}/stream`);
      socket.current = ws;
      ws.onopen = () => {
        setSocketState("connected");
        ws.send(JSON.stringify({ type: "camera_status", status: "on", reason: null }));
        timer.current = setInterval(() => {
          const v = video.current, c = canvas.current, current = snapshotRef.current;
          if (!v || !c || !current || current.status !== "running" || document.hidden || ws.readyState !== WebSocket.OPEN || v.videoWidth === 0) return;
          if (frameInFlight.current && Date.now() - frameSentAt.current < 5000) return;
          frameInFlight.current = false;
          c.width = 320; c.height = Math.max(180, Math.round(320 * v.videoHeight / v.videoWidth));
          c.getContext("2d", { alpha: false }).drawImage(v, 0, 0, c.width, c.height);
          const data = c.toDataURL("image/jpeg", 0.72).split(",")[1];
          ws.send(JSON.stringify({ type: "frame", frame_id: frameId.current++, captured_at_ms: Date.now(),
            state_version: current.state_version, image_base64: data }));
          frameInFlight.current = true; frameSentAt.current = Date.now();
        }, 1000);
      };
      ws.onmessage = event => {
        try {
          const data = JSON.parse(event.data);
          if (data.type === "signal") { frameInFlight.current = false; setSignal(data.payload); }
          if (data.type === "prompt") receivePrompt(data.payload);
          if (data.type === "error") setError(data.error?.message || "Luồng webcam bị từ chối.");
        } catch { setError("Không đọc được phản hồi từ máy chủ."); }
      };
      ws.onerror = () => { setSocketState("error"); setError("Không kết nối được luồng webcam với máy chủ."); };
      ws.onclose = () => {
        setSocketState("off");
        if (socket.current === ws) { setError("Luồng webcam đã ngắt. Tắt rồi bật lại webcam để kết nối lại."); stopCamera(); }
      };
      setCamera(true);
    } catch (e) {
      stream.current?.getTracks().forEach(track => track.stop()); stream.current = null;
      setError(e.message || "Không mở được webcam.");
    } finally { setBusy(false); }
  }

  async function answer(choice) {
    if (!prompt || busy) return;
    setBusy(true); setError("");
    try {
      const result = await api(`/sessions/${snapshot.id}/prompts/${prompt.id}/feedback`, "POST", { event_id: id(), choice });
      onSnapshot(result.snapshot); setFeedbackSaved(true);
      if (result.effects?.close_camera || choice === "take_break") stopCamera();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function rate(helpful) {
    if (!prompt) return;
    try { await api(`/sessions/${snapshot.id}/prompts/${prompt.id}/rating`, "PUT", { helpful }); }
    catch (e) { setError("Chưa lưu được đánh giá: " + e.message); }
  }

  async function toggleSupport() {
    try {
      const result = await api(`/sessions/${snapshot.id}/support`, "PUT", {
        enabled: !snapshot.support.enabled, event_id: id(),
        expected_state_version: snapshot.state_version,
        client_at: new Date().toISOString(),
      });
      onSnapshot(result);
    } catch (e) { setError(e.message); }
  }

  async function calibrate(branch) {
    if (!camera || socket.current?.readyState !== WebSocket.OPEN) {
      setCalibrationMessage("Bật webcam trước khi hiệu chỉnh."); return;
    }
    setCalibrating(branch); setCalibrationMessage("Nhìn thẳng vào giữa màn hình và giữ yên khoảng 7 giây.");
    try {
      const run = await api(`/sessions/${snapshot.id}/calibrations`, "POST", {
        event_id: id(), expected_state_version: snapshot.state_version,
        client_at: new Date().toISOString(), branch,
      });
      await api(`/sessions/${snapshot.id}/calibrations/${run.id}/target`, "POST", {
        event_id: id(), target_id: "center",
      });
      await new Promise(resolve => setTimeout(resolve, 7000));
      const result = await api(`/sessions/${snapshot.id}/calibrations/${run.id}/finish`, "POST", { event_id: id() });
      setCalibrationMessage(result.status === "valid"
        ? `Đã hiệu chỉnh ${branch === "gaze" ? "hướng mắt" : "hướng đầu"} từ ${result.quality?.valid_samples || 0} khung hình hợp lệ.`
        : "Chưa đủ khung hình hợp lệ. Hãy nhìn rõ mặt vào webcam rồi thử lại.");
    } catch (e) { setCalibrationMessage("Hiệu chỉnh chưa xong: " + e.message); }
    finally { setCalibrating(""); }
  }

  useEffect(() => { api("/models/status").then(setModels).catch(() => setModels(null)); }, [api]);
  useEffect(() => {
    if (snapshot.status !== "running") stopCamera();
  }, [snapshot.status]);
  useEffect(() => {
    const visibility = () => {
      const ws = socket.current;
      if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "visibility_change", hidden: document.hidden }));
      if (document.hidden && stream.current) stopCamera();
    };
    document.addEventListener("visibilitychange", visibility);
    return () => document.removeEventListener("visibilitychange", visibility);
  }, []);
  useEffect(() => () => {
    clearInterval(timer.current); clearTimeout(expireTimer.current); socket.current?.close();
    stream.current?.getTracks().forEach(track => track.stop()); audio.current?.close();
  }, []);

  const faceStatus = signal ? (signal.face_count === 0 ? "Chưa nhận diện được mặt" : signal.face_count > 1 ? "Có nhiều khuôn mặt trong khung hình" :
    signal.gaze.reasons?.includes("eyes_unavailable") ? "Chưa thấy rõ mắt; cảnh báo hướng mắt đang tạm ngưng" :
    signal.head.valid && signal.gaze.valid ? "Đang nhận tín hiệu đầu và mắt" : "Đang nhận khung hình, một nhánh tín hiệu chưa đủ tin cậy") : "Chưa có tín hiệu";
  return <section className="card webcam-support" aria-labelledby="webcam-title">
    <h3 id="webcam-title">Webcam và nhắc học</h3>
    <p>Webcam chỉ bật khi bạn chọn. Hình được xử lý để lấy hướng đầu và mắt, không lưu ảnh/video. Dấu hiệu thiếu mặt hoặc tín hiệu lỗi sẽ không bị tính là mất tập trung.</p>
    <div className="webcam-controls">
      {!camera ? <button className="primary" disabled={busy || snapshot.status !== "running"} onClick={startCamera}>Bật webcam</button>
        : <button disabled={busy} onClick={stopCamera}>Tắt webcam</button>}
      <button disabled={!camera || busy || Boolean(calibrating) || !models?.gaze?.ready} onClick={() => calibrate("gaze")}>{calibrating === "gaze" ? "Đang hiệu chỉnh mắt…" : "Hiệu chỉnh hướng mắt"}</button>
      <button disabled={!camera || busy || Boolean(calibrating) || !models?.head?.ready} onClick={() => calibrate("head")}>{calibrating === "head" ? "Đang hiệu chỉnh đầu…" : "Hiệu chỉnh hướng đầu"}</button>
      <button disabled={busy} onClick={toggleSupport}>{snapshot.support.enabled ? "Tắt thông báo" : "Bật thông báo"}</button>
      <button onClick={() => { setSound(x => !x); if (!audio.current && globalThis.AudioContext) audio.current = new AudioContext(); audio.current?.resume().catch(() => {}); }} aria-pressed={sound}>{sound ? "Tắt tiếng ting" : "Bật tiếng ting"}</button>
    </div>
    {snapshot.status !== "running" && <p className="muted">Bắt đầu phiên học để bật webcam.</p>}
    {models && (!models.head.ready || !models.gaze.ready) && <p role="alert">Model chưa sẵn sàng: đầu — {models.head.reason}; mắt — {models.gaze.reason}.</p>}
    {error && <p role="alert">{error}</p>}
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
