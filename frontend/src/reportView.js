export function duration(ms) {
  if (ms == null) return "Chưa có dữ liệu";
  if (ms > 0 && ms < 1000) return "dưới 1 giây";
  const seconds = Math.floor(ms / 1000);
  if (seconds < 60) return `${seconds} giây`;
  return `${Math.floor(seconds / 60)} phút${seconds % 60 ? ` ${seconds % 60} giây` : ""}`;
}
export const statuses = {
  ready: "Chưa bắt đầu",
  running: "Đang học",
  paused: "Tạm dừng",
  break: "Đang nghỉ",
  completed: "Đã kết thúc",
  cancelled: "Đã hủy",
};
export const eventNames = {
  support_prompt_sent: "Đã gửi nhắc học",
  support_prompt_shown: "Đã hiển thị nhắc học",
  support_feedback_return_to_study: "Người học chọn quay lại học",
  support_feedback_taking_notes: "Người học cho biết đang ghi chú",
  support_feedback_studying_elsewhere: "Người học cho biết đang học ở nơi khác",
  support_feedback_snooze: "Người học tạm hoãn nhắc nhở",
  support_feedback_take_break: "Người học bắt đầu nghỉ giải lao",
  session_active: "Bắt đầu hoặc tiếp tục học",
  session_paused: "Tạm dừng",
  session_break: "Bắt đầu nghỉ",
  session_completed: "Kết thúc phiên",
  session_cancelled: "Hủy phiên",
  head_down: "Ghi nhận đầu cúi xuống",
  head_turned: "Ghi nhận đầu quay sang bên",
  looking_down: "Ghi nhận hướng nhìn xuống",
  gaze_away: "Ghi nhận hướng nhìn lệch",
  no_face: "Không nhận diện thấy khuôn mặt trong khung hình",
};
export const feedbackNames = {
  return_to_study: "Quay lại học",
  taking_notes: "Đang ghi chép",
  studying_elsewhere: "Học ngoài trang web",
  snooze: "Nhắc sau",
  take_break: "Nghỉ một chút",
};
export function reportMessages(r) {
  const messages = [
    {
      kind: "summary",
      text:
        r.status === "ready"
          ? "Phiên học chưa bắt đầu nên chưa có thời gian hoạt động."
          : `Bạn đã dành ${duration(r.summary.active_ms)} cho thời gian học trong phiên này.`,
    },
  ];
  if (!r.is_final)
    messages.push({
      kind: "notice",
      text: "Báo cáo tạm tính đến thời điểm cập nhật.",
    });
  if (r.availability.coverage !== "available")
    messages.push({
      kind: "notice",
      text: "Chưa thống kê thời lượng camera và độ phủ tín hiệu đầu/mắt; các dấu hiệu đủ ngưỡng được ghi ở mục bên dưới.",
    });
  else
    messages.push({
      kind: "observation",
      text: `Trong thời gian học, có ${duration(r.summary.observed_ms)} được quan sát bởi ít nhất một nhánh và ${duration(r.summary.unknown_ms)} chưa có dữ liệu hợp lệ.`,
    });
  if (r.availability.support !== "available")
    messages.push({
      kind: "notice",
      text: "Dữ liệu lời nhắc và phản hồi chưa khả dụng cho báo cáo này.",
    });
  else {
    messages.push({
      kind: "support",
      text: `Hệ thống đã hiển thị ${r.prompt_stats.shown} lời nhắc. Bạn đã phản hồi ${r.prompt_stats.answered} lời nhắc.`,
    });
    messages.push({
      kind: "rating",
      text: r.rating_stats.rated
        ? `Trong ${r.rating_stats.rated} lời nhắc được đánh giá, bạn thấy ${r.rating_stats.helpful} lời nhắc hữu ích.`
        : "Bạn chưa đánh giá mức hữu ích của lời nhắc.",
    });
  }
  if (r.warnings.includes("interval_gaps"))
    messages.push({
      kind: "warning",
      text: `Có ${duration(r.summary.unaccounted_ms)} chưa được ghi nhận trạng thái học hoặc nghỉ.`,
    });
  return messages;
}
