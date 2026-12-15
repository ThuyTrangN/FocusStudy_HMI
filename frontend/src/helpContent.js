export const quickStart = {
  title: 'Hướng dẫn sử dụng web',
  steps: [
    { title: 'Tạo phiên học', text: 'Vào Phiên học, đặt mục tiêu, chọn hoạt động và thời lượng. Thêm PDF nếu cần, rồi bắt đầu học.' },
    { title: 'Học và đọc tài liệu', text: 'Theo dõi đồng hồ, đọc PDF ngay trong phiên, hoặc chọn Tạm dừng hay Nghỉ một chút. Bấm Tiếp tục học khi đã sẵn sàng.' },
    { title: 'Bật nhắc nhở nếu cần', text: 'Trong phiên đang chạy, bật thông báo. Để nhận nhắc dựa trên tín hiệu đầu và mắt, bật camera, cấp quyền và làm theo hướng dẫn hiệu chỉnh.' },
    { title: 'Kết thúc và xem lại', text: 'Bấm Kết thúc, rồi vào Lịch sử để mở Báo cáo. Bạn có thể xem thời gian học, thời gian nghỉ và dữ liệu hỗ trợ của phiên.' },
  ],
};

export const helpTopics = [
  {
    id: 'pdf', title: 'Đọc và quản lý PDF', icon: 'pdf', route: 'documents', action: 'Mở Thư viện PDF',
    sections: [
      { text: 'Vào Thư viện PDF và chọn Tải PDF lên. Khi tạo phiên hoặc chuẩn bị lượt đánh giá, chọn file cần đọc để gắn vào phiên.' },
      { title: 'Tiếp tục đọc', text: 'Khi đọc trong phiên, ứng dụng lưu trang đang xem và mức thu phóng. Kiểm tra trạng thái lưu trước khi rời phiên. Đọc ở tab riêng sẽ dùng trình xem của trình duyệt.' },
    ],
  },
  {
    id: 'camera', title: 'Camera và nhắc nhở', icon: 'user', route: 'sessions', action: 'Mở Phiên học',
    sections: [
      { text: 'Camera là tùy chọn. Bạn vẫn có thể dùng đồng hồ, đọc PDF và xem báo cáo khi camera tắt.' },
      { title: 'Hiệu chỉnh đầu và mắt', text: 'Trong phiên đang chạy, chọn Bật camera và cấp quyền. Mở Hiệu chỉnh camera, giữ đầu yên ở điểm giữa cho phần hướng đầu, rồi nhìn lần lượt các điểm được yêu cầu cho phần hướng mắt. Chọn Tiếp tục học nếu phiên đang chờ sau hiệu chỉnh.' },
      {
        title: 'Khi nào có lời nhắc từ camera?',
        text: 'Phiên cần đang chạy, camera đang bật và thông báo được bật. Lời nhắc theo hướng đầu hoặc mắt cần hiệu chỉnh và tín hiệu hợp lệ. Hệ thống có thể nhắc sau khi nhận thấy liên tục một trong các dấu hiệu sau.',
        bullets: [
          'Không thấy khuôn mặt trong khung hình trong ít nhất 10 giây.',
          'Quay đầu sang bên trong ít nhất 8 giây.',
          'Cúi đầu trong ít nhất 15 giây, hoặc 25 giây khi làm bài tập.',
          'Nhìn ra ngoài vùng đã hiệu chỉnh trong ít nhất 8 giây.',
        ],
      },
      {
        title: 'Lời nhắc hiện như thế nào?',
        text: 'Một thẻ “Nhắc nhẹ cho phiên học” hiện ngay trong màn hình phiên học, kèm câu hỏi và lý do. Ví dụ, khi cúi đầu, web hỏi “Bạn đang ghi chép hay muốn quay lại mục tiêu?”. Có thể nghe một tiếng ting ngắn nếu âm thanh đang bật và trình duyệt cho phép.',
        bullets: [
          'Quay lại mục tiêu hoặc Đang ghi chép để cho web biết bạn đang làm gì. Trong lượt B, Đang ghi chép hoãn nhóm nhắc nhìn xuống trong 3 phút.',
          'Nhắc sau hoãn lời nhắc 3 phút. Đang học ngoài web tắt camera và hoãn lời nhắc 5 phút.',
          'Nghỉ một chút chuyển phiên sang trạng thái nghỉ. Bạn có thể đóng thẻ hoặc chọn Hữu ích / Không hữu ích để đánh giá lời nhắc.',
        ],
      },
      { text: 'Lời nhắc cho phép phản hồi trong khoảng 15 giây kể từ lúc được tạo. Sau khi xác nhận đã hiển thị, ứng dụng đợi ít nhất 1 phút trước khi nhắc tiếp. Các dấu hiệu từ camera chỉ dùng để gợi ý bạn kiểm tra lại tình huống học.' },
      {
        title: 'Khi học không bật camera',
        text: 'Nếu phiên vẫn đang chạy, thông báo đang bật và bạn rời tab học ít nhất 30 giây, FocusStudy có thể nhắc bạn quay lại, tối đa một lần mỗi 3 phút. Nếu đã bấm Cho phép nhắc khi rời tab, bạn có thể thấy thông báo của trình duyệt. Khi quay lại trang, bạn có thể đóng thẻ hoặc chọn Tiếp tục học.',
      },
      { title: 'Quyền riêng tư', text: 'Khung hình được gửi tới máy chủ để xử lý. Ứng dụng lưu dữ liệu cần cho báo cáo, như thời gian và sự kiện, còn ảnh và video chỉ được xử lý trong bộ nhớ.' },
    ],
  },
  {
    id: 'ab', title: 'Đánh giá A/B', icon: 'evaluation', route: 'evaluation', action: 'Mở Buổi đánh giá',
    sections: [
      { text: 'Buổi đánh giá gồm hai lượt học của cùng một người để so sánh trải nghiệm với hai cách nhắc nhở. Cả hai lượt có lời nhắc cơ bản khi hỗ trợ được bật và đủ điều kiện.' },
      { title: 'A · Nhắc nhở cơ bản', text: 'Phản hồi “Đang ghi chép” được ghi nhận và lịch nhắc thông thường vẫn được áp dụng.' },
      { title: 'B · Nhắc nhở có tính đến việc ghi chép', text: 'Khi phản hồi “Đang ghi chép” được lưu, hệ thống hoãn nhóm lời nhắc cúi đầu hoặc nhìn xuống trong 3 phút. Những lời nhắc khác vẫn theo quy tắc thông thường.' },
      { title: 'Các bước tham gia', items: [
        'Vào Buổi đánh giá, tạo hoặc mở buổi của bạn. Khi tạo, nhập mã người tham gia, thứ tự A trước hay B trước và mã tài liệu cho từng lượt theo hướng dẫn của nhóm, rồi xác nhận đồng ý tham gia.',
        'Bắt đầu lượt đang mở và chọn PDF cần đọc nếu có. Mã tài liệu dùng để ghi nhận lượt đánh giá. File PDF được chọn ở bước riêng.',
        'Kết thúc lượt và gửi khảo sát sau phiên để mở lượt còn lại. Khảo sát hỏi về trải nghiệm của lượt vừa học, chẳng hạn bạn có thấy lời nhắc và lời nhắc có hữu ích không.',
        'Hoàn tất cả hai lượt và hai khảo sát sau phiên để mở khảo sát SUS.',
      ] },
    ],
  },
  {
    id: 'sus', title: 'Khảo sát SUS', icon: 'evaluation', route: 'evaluation', action: 'Mở Buổi đánh giá',
    sections: [
      { text: 'SUS (System Usability Scale) là bảng hỏi về mức độ dễ sử dụng của FocusStudy sau khi bạn trải nghiệm cả hai lượt. Bạn điền SUS một lần ở cuối buổi. Khảo sát sau phiên được điền riêng sau từng lượt A hoặc B.' },
      { title: 'Cách điền', text: 'Chọn Điền khảo sát SUS trong Buổi đánh giá. Trả lời đủ 10 nhận định theo trải nghiệm của bạn, từ 1 (hoàn toàn không đồng ý) đến 5 (hoàn toàn đồng ý), rồi gửi. Đọc kỹ từng câu vì có cả nhận định tích cực và tiêu cực.' },
      { title: 'Cách hiểu điểm SUS', text: 'Điểm nằm trên thang 0–100 và phản ánh cảm nhận chung về tính dễ sử dụng. Câu chữ tích cực và tiêu cực được quy đổi theo hai chiều trước khi cộng điểm. Bạn chỉ cần chọn mức đồng ý phù hợp với trải nghiệm của mình.' },
    ],
  },
];

export const faqs = [
  { title: 'Camera bị chặn thì làm gì?', text: 'Kiểm tra quyền camera ở thanh địa chỉ và thiết bị đang chọn, rồi bấm Bật camera trong phiên. Bạn vẫn có thể tiếp tục học khi chưa cấp quyền.' },
  { title: 'Vì sao chưa thấy lời nhắc?', text: 'Kiểm tra phiên đang chạy và thông báo đã bật. Với lời nhắc dựa trên hướng đầu hoặc mắt, mở Tín hiệu & hiệu chỉnh để xem trạng thái từng nhánh. Thiết bị đã bật vẫn có thể cần hiệu chỉnh hoặc thu lại tín hiệu. Hệ thống chỉ nhắc khi đủ điều kiện và có thời gian chờ giữa các lần nhắc.' },
  { title: 'PDF không mở hoặc chưa xuất hiện trong phiên?', text: 'Nếu trình xem báo lỗi, chọn Thử tải lại PDF hoặc Mở PDF ở tab riêng. Nếu đã tải file lên thư viện, mở phiên hiện có và gắn tài liệu từ thư viện.' },
  { title: 'Gỡ PDF khỏi phiên và xóa khỏi thư viện khác nhau thế nào?', text: 'Gỡ PDF chỉ bỏ liên kết với phiên đang mở. Xóa PDF khỏi thư viện sẽ xóa file và gỡ các liên kết liên quan theo thông báo xác nhận.' },
  { title: 'Làm sao biết thao tác đã được lưu?', text: 'Xem trạng thái lưu hoặc thông báo xác nhận sau khi gửi. Nếu thấy lỗi hoặc chưa rõ kết quả, kiểm tra lại phiên, tài liệu hoặc khảo sát đang mở trước khi thử lại.' },
];
