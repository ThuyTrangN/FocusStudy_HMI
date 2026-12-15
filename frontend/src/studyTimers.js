export function studyRemaining(snapshot, received, now) {
  const delta = snapshot.status === "running" && !snapshot.calibration_active ? Math.max(0, now - received) : 0;
  return Math.max(0, snapshot.planned_duration_ms - snapshot.active_ms - delta);
}
export function breakRemaining(snapshot, received, now) {
  if (snapshot.status !== "break" || snapshot.break_remaining_ms == null) return null;
  return Math.max(0, snapshot.break_remaining_ms - Math.max(0, now - received));
}
export function timerText(ms) {
  const seconds = Math.max(0, Math.ceil(ms / 1000)), minutes = Math.floor(seconds / 60);
  return `${String(minutes).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}
