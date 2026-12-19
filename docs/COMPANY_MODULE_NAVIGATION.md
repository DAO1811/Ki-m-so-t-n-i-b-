# Điều hướng phần mềm công ty

Menu gồm bốn phần ngang cấp:

- Quản lý kho: các danh mục, nghiệp vụ, kiểm kê, phiếu, tồn kho, báo cáo, QR và trường bổ sung của kho.
- Quy trình: tài liệu SOP/QĐ/HD theo phòng ban (từ v134), chỉ thành viên phân hệ và Admin thấy; xem [PROCESS_DOCUMENTS.md](PROCESS_DOCUMENTS.md).
- Quản lý nhân sự: trang thông báo chưa triển khai.
- Quản trị hệ thống: tài khoản/phân quyền, Google Drive và đổi mật khẩu.

Các phần chứa chức năng được mở/thu gọn; chỉ một phần mở tại một thời điểm. Danh sách kho có vùng cuộn riêng để bốn phần luôn dễ tìm. Trang đang dùng tự mở đúng phần, đánh dấu liên kết và đưa mục đang chọn vào vùng nhìn thấy. Điện thoại dùng menu trượt hiện có.

Liên kết và quyền nghiệp vụ hiện có được giữ nguyên. Trang chuẩn bị Quản lý nhân sự chỉ cho đọc thông báo; không cấp quyền nghiệp vụ nhân sự và không ghi dữ liệu. Quy trình dùng vai trò riêng của phân hệ, không cấp quyền kho. Khi xây dựng nghiệp vụ mới phải bổ sung quyền riêng và kiểm soát tại máy chủ.

Không thay đổi mô hình dữ liệu, quy trình duyệt, tồn kho hoặc dữ liệu công ty. Cấu hình trường bổ sung thuộc Quản lý kho vì hiện áp dụng cho dữ liệu kho. Không thêm các chức năng nhật ký/cấu hình chung chưa có sẵn.

Kiểm tra: bộ kiểm thử PostgreSQL, kiểm tra quyền và tách nhóm menu, trình duyệt ở 320/390/768/1024/1440px, mở/thu gọn và hai trang chuẩn bị. Báo cáo kiểm tra trình duyệt lưu ngoài repository tại `/workspace/scratch/company-modules/browser-report.json`.
