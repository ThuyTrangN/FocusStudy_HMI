export const states = {
  ready: "Chờ bắt đầu",
  running: "Đang học",
  paused: "Tạm dừng",
  break: "Đang nghỉ",
  completed: "Đã hoàn tất",
  cancelled: "Đã hủy",
};
export const actions = {
  ready: ["start", "cancel"],
  running: ["pause", "break", "finish", "cancel"],
  paused: ["resume", "break", "finish", "cancel"],
  break: ["resume", "finish", "cancel"],
  completed: [],
  cancelled: [],
};
export const actionNames = {
  start: "Bắt đầu học",
  pause: "Tạm dừng",
  resume: "Tiếp tục học",
  break: "Nghỉ giải lao",
  finish: "Kết thúc phiên",
  cancel: "Hủy phiên",
};
export function elapsed(snapshot, receivedAt, now) {
  return (
    snapshot.active_ms +
    (snapshot.status === "running" && !snapshot.calibration_active ? Math.max(0, now - receivedAt) : 0)
  );
}
export function clock(ms) {
  const s = Math.floor(ms / 1000);
  return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}
export function commandBody(snapshot) {
  return {
    event_id: crypto.randomUUID(),
    expected_state_version: snapshot.state_version,
    client_at: new Date().toISOString(),
  };
}
