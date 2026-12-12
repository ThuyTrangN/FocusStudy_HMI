export const openStatuses = ["ready", "running", "paused", "break"];
export const closedStatuses = ["completed", "cancelled"];
export const stateLabels = { ready: "Chờ bắt đầu", running: "Đang học", paused: "Tạm dừng", break: "Đang nghỉ", completed: "Hoàn tất", cancelled: "Đã hủy" };
export const isOpen = s => openStatuses.includes(s.status);
export function studyTime(ms = 0) {
  const seconds = Math.floor(ms / 1000), minutes = Math.floor(seconds / 60), hours = Math.floor(minutes / 60);
  return hours ? `${hours} giờ ${minutes % 60} phút` : minutes ? `${minutes} phút` : `${seconds} giây`;
}
export function sessionDate(value, timezone = "Asia/Ho_Chi_Minh") {
  return value ? new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: timezone }).format(new Date(value)) : "Chưa ghi nhận";
}
