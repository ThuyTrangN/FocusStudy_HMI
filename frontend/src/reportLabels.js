const reasonLabels = {
  tab_away: 'Rời trang học ít nhất 30 giây khi không dùng camera (do trình duyệt ghi nhận).',
  gaze_away: 'Ghi nhận hướng nhìn lệch khỏi vùng đã hiệu chỉnh.',
  looking_down: 'Ghi nhận hướng nhìn xuống.',
  head_down: 'Ghi nhận đầu cúi xuống.',
  head_turn: 'Ghi nhận đầu quay sang bên.',
  head_turned: 'Ghi nhận đầu quay sang bên.',
  no_face: 'Chưa nhìn thấy khuôn mặt trong khung hình.',
  verified_behavior_event: 'Ghi nhận dấu hiệu đủ điều kiện để gửi lời nhắc.',
  taking_notes: 'Bạn đã chọn “Đang ghi chép”.',
  cooldown: 'Lời nhắc được giãn cách để tránh làm phiền.',
  snooze: 'Bạn đã chọn nhắc lại sau.',
  disabled: 'Lời nhắc đã được tắt.',
  session_not_running: 'Phiên học hiện không chạy.',
  no_behavior_events: 'Chưa có dấu hiệu để gửi lời nhắc.',
};
export function reportReason(quality) {
  const codes = [quality?.reason, ...(Array.isArray(quality?.reasons) ? quality.reasons : [])];
  return [...new Set(codes.map(code => reasonLabels[code]).filter(value => typeof value === 'string'))].join(' ');
}
export const reportSource = source => ({head:'Đầu',gaze:'Hướng nhìn',fusion:'Đầu và hướng nhìn',support:'Lời nhắc',sessions:'Phiên học',vision:'Camera'}[source] || 'Chưa có thông tin');
