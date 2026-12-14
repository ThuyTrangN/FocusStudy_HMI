export const helpTopics=[
 {id:'start',title:'Bắt đầu phiên học',icon:'play',route:'sessions',action:'Mở Phiên học',text:'Đặt mục tiêu, chọn thời lượng và hoạt động. Chọn PDF nếu cần rồi Tạo và bắt đầu. Nếu một bước chưa thành công, kiểm tra phiên vừa tạo trước khi tạo lại.'},
 {id:'pdf',title:'Tài liệu PDF',icon:'pdf',route:'documents',action:'Mở thư viện PDF',text:'Thư viện hiển thị tối đa 10 PDF mỗi trang. Chọn Tải PDF lên để tải hoặc kéo thả trong hộp thoại. Thêm tài liệu vào phiên từ thư viện; file đã có không được tính vào số thêm mới.'},
 {id:'camera',title:'Camera và quyền riêng tư',icon:'user',route:'settings',action:'Mở Cài đặt',text:'Camera là tùy chọn. Bấm Bật camera trong phiên đang chạy, đọc thông báo và cấp quyền trình duyệt. Hiệu chỉnh Đầu và Hướng nhìn độc lập. Thời gian thu mẫu hiệu chỉnh được tách riêng, không tính vào thời gian học.'},
 {id:'ab',title:'Đánh giá A/B',icon:'evaluation',route:'evaluation',action:'Mở Buổi đánh giá',text:'Đọc thông báo và xác nhận tham gia. Thực hiện lượt theo thứ tự của buổi, hoàn thành khảo sát sau mỗi lượt rồi khảo sát SUS khi được mở. Mã tài liệu đánh giá khác file PDF được chọn.'}
];
export const faqs=[
 ['Có học được khi không bật camera không?','Có. Bạn vẫn sử dụng timer, PDF và báo cáo. Camera không bắt buộc; camera chỉ mở sau thao tác bật và cấp quyền của bạn.'],
 ['Bật camera khác gì model sẵn sàng và đã hiệu chỉnh?','Camera bật chỉ xác nhận thiết bị đang mở. Model đầu/hướng nhìn cần sẵn sàng trên máy chủ; mỗi nhánh cần kết quả hiệu chỉnh đạt và tín hiệu hợp lệ mới dùng được.'],
 ['Camera bị chặn thì làm gì?','Mở quyền camera tại thanh địa chỉ, kiểm tra thiết bị rồi chủ động bấm Bật camera. Bạn có thể tiếp tục học không camera. Camera không tự bật lại khi tiếp tục phiên.'],
 ['PDF tải lỗi hoặc chưa gắn vào phiên thì làm gì?','Dùng Thử tải lại PDF hoặc Mở PDF ở tab riêng. Tab riêng không đồng bộ vị trí. Nếu PDF đã tải lên nhưng chưa gắn vào phiên, thử lại bước gắn trên phiên vừa tạo; không tải lại cùng file.'],
 ['Vị trí đọc được lưu ra sao?','Trong phiên học, trang đang xem và zoom được gửi lên máy chủ sau khi dừng cuộn. Kiểm tra trạng thái đã lưu; lỗi lưu có nút thử lại. Xem từ thư viện hoặc tab riêng không ghi vị trí vào phiên.'],
 ['Gỡ PDF khỏi phiên khác gì xóa khỏi thư viện?','Gỡ chỉ bỏ liên kết ở phiên đó, giữ file trong thư viện. Xóa khỏi thư viện xóa file và gỡ các liên kết liên quan theo thông báo xác nhận.'],
 ['Dữ liệu nào được lưu và khi nào chưa lưu?','Tài khoản, PDF, phiên học và khảo sát được lưu khi API xác nhận. Bản nháp khảo sát chỉ trong bộ nhớ trang; nếu thao tác ghi chưa xác nhận, xem cảnh báo và đối chiếu trước khi thử lại.'],
 ['Buổi A/B và SUS mở theo tiến độ nào?','Lượt đầu theo thứ tự A→B hoặc B→A của buổi. Hoàn tất lượt và khảo sát tương ứng mới mở lượt sau. SUS mở khi đủ tiến độ từ máy chủ, không mở sớm theo lựa chọn trên giao diện.'],
 ['Đổi mật khẩu có đăng xuất thiết bị khác không?','Có. Đổi mật khẩu thành công giữ phiên hiện tại và đăng xuất các phiên khác. Mật khẩu mới phải khác mật khẩu hiện tại, dài 4–32 ký tự.'],
 ['Khung hình camera được xử lý ở đâu?','Trong luồng hiện tại, khung hình được gửi tới máy chủ để xử lý tín hiệu. Luồng này không lưu ảnh/video; kết quả không phải điểm tập trung hay kết luận chắc chắn về mức độ tập trung.']
];
export const normalizeSearch=s=>s.normalize('NFD').replace(/\p{M}/gu,'').replace(/đ/g,'d').replace(/Đ/g,'D').toLocaleLowerCase('vi').trim();
