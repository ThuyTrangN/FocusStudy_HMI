export const newEvent = () => crypto.randomUUID();
export const branchNames = { head: "Đầu", gaze: "Hướng nhìn" };
export const targetNames = { center: "giữa", left: "trái", right: "phải", up: "trên", down: "dưới", verify: "kiểm tra" };
const reasons = {
  insufficient_samples: "Thiếu mẫu hợp lệ", insufficient_samples_per_target: "Chưa đủ mẫu ở từng điểm",
  insufficient_center_samples: "Thiếu mẫu tại điểm giữa", insufficient_targets: "Chưa đủ điểm nhìn",
  head_unstable: "Đầu di chuyển quá nhiều", gaze_unstable: "Ánh nhìn chưa ổn định",
  screen_edges_not_separated: "Chưa phân biệt rõ các biên màn hình", verification_target_missed: "Điểm kiểm tra chưa khớp",
  cancelled_by_user: "Lượt hiệu chỉnh đã hủy",
};
export const resultLabel = result => ({ valid: "Đã đạt", failed: "Chưa đạt", collecting: "Đang thu mẫu", invalidated: "Cần hiệu chỉnh lại", cancelled: "Đã hủy", error: "Chưa kiểm tra được" }[result?.status] || "Chưa thực hiện");
export function resultReasons(result) {
  const text = (result?.reasons || []).map(r => reasons[r] || "Mẫu chưa đáp ứng kiểm tra của máy chủ").join("; ");
  const edges = result?.quality?.failed_edges;
  if (result?.reasons?.includes("screen_edges_not_separated") && Array.isArray(edges)) {
    const names = edges.filter(e => ["left", "right", "up", "down"].includes(e)).map(e => targetNames[e]);
    if (names.length) return `${text}: ${names.join(", ")}. Giữ đầu ổn định, nhìn đúng chấm đến khi tự chuyển điểm; để mắt đủ sáng và không bị che.`;
  }
  if (result?.reasons?.includes("verification_target_missed")) return `${text}. Nhìn vào chấm kiểm tra đến khi thu đủ mẫu, giữ đầu ở vị trí ban đầu.`;
  return text;
}
export function modelLabel(model, error = false) { return error ? "Chưa kiểm tra được" : !model ? "Đang kiểm tra" : model.ready ? "Sẵn sàng" : "Chưa sẵn sàng"; }
export function modelDetail(model) {
  if (!model || model.ready) return "";
  return model.reason?.startsWith("asset_missing") ? "Chưa có tệp mô hình." : model.reason?.startsWith("dependency") ? "Thiếu thành phần xử lý." : "Máy chủ chưa sẵn sàng xử lý nhánh này.";
}
export function signalLabel(branch, { camera, connected, signal }) {
  if (!camera) return "Camera đang tắt";
  if (!connected) return "Chưa kết nối xử lý";
  const value = signal?.[branch];
  if (!value) return "Chưa có dữ liệu";
  const r = value.reasons || [];
  if (r.includes("stale")) return "Dữ liệu cũ — chờ tín hiệu mới";
  if (r.includes("model_error")) return "Lỗi xử lý tín hiệu";
  if (r.includes("no_face")) return "Chưa thấy khuôn mặt";
  if (r.includes("multiple_faces")) return "Có nhiều khuôn mặt";
  if (r.includes("eyes_unavailable")) return "Chưa thấy rõ mắt";
  if (r.includes("outside_verified_posture")) return "Tư thế ngoài vùng đã kiểm chứng";
  if (value.valid && value.calibrated) return "Đang dùng được";
  if (value.valid) return "Cần kiểm tra mốc hiệu chỉnh";
  return "Tín hiệu chưa dùng được";
}
export function cameraError(error) {
  if (error.name === "NotAllowedError" || /permission denied/i.test(error.message || "")) return "Trình duyệt đang chặn camera. Mở quyền camera tại thanh địa chỉ rồi thử lại.";
  if (error.name === "NotFoundError" || error.name === "DevicesNotFoundError") return "Không tìm thấy camera. Kiểm tra thiết bị rồi thử lại.";
  if (error.name === "NotReadableError" || error.name === "TrackStartError") return "Camera đang bận hoặc chưa truy cập được. Đóng ứng dụng đang dùng camera rồi thử lại.";
  if (error.name === "SecurityError" || !navigator.mediaDevices?.getUserMedia) return "Trình duyệt chưa cho phép camera. Hãy mở ứng dụng qua localhost hoặc HTTPS.";
  return "Chưa mở được camera. Kiểm tra thiết bị và quyền truy cập rồi thử lại.";
}
