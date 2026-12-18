# Bảng nghiệm thu – Tab cũ, báo đúng lý do và sắp xếp bên trong (v134-thu)

**Phiên bản thử:** `v134-thu` (gồm v132 và v133; bản chính đang chạy `v131`) · **Commit:** xem `/healthz/` (`release`) · **Bản thử:** https://kiemsoatnoibo-thu.onrender.com · **Tài khoản thử:** `thu_admin`, `thu_nguoilap`, `thu_nguoiduyet`, `thu_chixem` (mật khẩu bản thử) · **Ngày:** 18/12/2026

Yêu cầu của chủ phần mềm: sửa trang để mở trước khi đăng nhập lại, "đồng ý 2 việc trên" (tên tệp giao diện đổi theo phiên bản, thông báo lỗi báo đúng lý do) ngày 05/12/2026; "đồng ý làm 4 cái", "kiểm tra dư thừa loại bỏ luôn nhưng không được thay đổi chức năng và lỗi phần mềm" ngày 06/12/2026; "đưa lên cập nhật bản thử đi chứ" ngày 18/12/2026. Nội dung thay đổi: mục v132 và v133 trong `CHANGELOG.md`.

**Cách tạo "tab cũ" (dùng cho A1–A5):** trên máy tính, đăng nhập `thu_nguoilap`, mở trang cần thử ở tab 1. Mở tab 2 trong cùng trình duyệt, bấm nút **Đăng xuất** rồi đăng nhập lại ngay `thu_nguoilap`. Quay lại tab 1, **không tải lại trang**, rồi thử theo từng dòng. Ở bản chính `v131`, tab 1 bị từ chối ở các dòng này.

## Phần A – Chức năng sửa

| STT | Chức năng / thao tác | Cách thử (bấm gì, nhập gì) | Kết quả mong đợi | Kết quả (Đạt / Không đạt) | Ghi chú |
|---|---|---|---|---|---|
| A1 | Tab cũ – Nhắn tin | Tab 1 mở một hội thoại Nhắn tin → tạo tab cũ → ở tab 1 gõ tin rồi gửi | Tin gửi được và hiện trong hội thoại, không báo lỗi | | |
| A2 | Tab cũ – Trợ lý AI | Tab 1 mở khung Trợ lý AI → tạo tab cũ → ở tab 1 hỏi "Hướng dẫn thao tác tại mục này" | Trợ lý trả lời bình thường | | |
| A3 | Tab cũ – Trò chuyện AI (Groq) | Chỉ thử khi bản thử đã có khóa Groq (việc 1 trong `docs/VIEC_CHO_CHU_PHAN_MEM.md`). Tab 1 mở Trợ lý AI ở chế độ trò chuyện → tạo tab cũ → hỏi một câu | Có câu trả lời, không báo lỗi quyền | | Chưa có khóa Groq thì ghi "Bỏ qua" |
| A4 | Tab cũ – Kiểm kê QR (tùy chọn) | `thu_nguoilap`: Kiểm kê kho → **Kho thử Hồ Chí Minh** → Chốt tồn & khóa kho → Chọn quét QR (đây là tab 1) → tạo tab cũ → ở tab 1 nhập `THU-001` vào ô "Mã QR / mã hàng" rồi Enter | Lượt đếm được ghi, Giấy in A4 tăng 1; không báo "Trang đã cũ" | | Xong bấm **Hủy phiên chưa chốt** để mở khóa kho |
| A5 | Tab cũ – Mở khóa màn hình | Tạo tab cũ → chuyển sang ứng dụng khác hơn 1 phút rồi quay lại tab 1 (hoặc để yên 5 phút) → màn hình khóa hiện → nhập mật khẩu `thu_nguoilap` | Mở khóa được ngay ở tab 1, về đúng trang đang dùng | | |
| A6 | Báo đúng lý do khi thiếu quyền (trường hợp bị chặn) | `thu_nguoilap` mở khung Trợ lý AI. Ở trình duyệt khác hoặc cửa sổ ẩn danh, `thu_admin` vào **Nhân viên & phân quyền** → sửa "Người lập (thử)" → nhóm **Trợ lý AI trong phần mềm** bỏ chọn "Hỏi hướng dẫn và tra cứu…" → Lưu. `thu_nguoilap` hỏi tiếp một câu | Trợ lý báo "Bạn chưa được admin cấp quyền cho mục hoặc thao tác này." | | Xong cấp lại quyền đó cho "Người lập (thử)" |
| A7 | Giao diện sau khi cập nhật | Mở bản thử trên máy hoặc điện thoại đã từng mở bản thử trước đây, không xóa dữ liệu trình duyệt | Giao diện hiện đúng; Nhắn tin, Trợ lý AI, khóa màn hình chạy bình thường | | |

## Phần B – Hồi quy (v133 chỉ sắp xếp bên trong, mọi thứ phải như trước)

| STT | Chức năng / thao tác | Cách thử | Kết quả mong đợi | Kết quả | Ghi chú |
|---|---|---|---|---|---|
| B1 | Đăng nhập, đăng xuất | Đăng nhập bằng mật khẩu từng tài khoản thử | Như trước | | |
| B2 | Lập phiếu, duyệt phiếu, tồn kho | `thu_nguoilap` lập phiếu nhập ở Kho thử Hà Nội → `thu_nguoiduyet` duyệt → xem tồn kho | Như trước, tồn tăng đúng số đã nhập | | |
| B3 | Nhắn tin có tệp | Gửi tin, một ảnh và một tệp PDF giữa `thu_nguoilap` và `thu_nguoiduyet` | Gửi, nhận và mở xem được như trước | | |
| B4 | Sai lệch | `thu_nguoilap` lập một hồ sơ sai lệch có ảnh đính kèm, chuyển xử lý; xem danh sách và báo cáo | Như trước | | |
| B5 | Trợ lý AI tra cứu | Hỏi tồn kho mã `THU-001` bằng `thu_nguoilap` và bằng `thu_chixem` | Như trước: mỗi người chỉ thấy số liệu theo quyền của mình | | |
| B6 | Phân quyền | `thu_chixem` gõ địa chỉ `https://kiemsoatnoibo-thu.onrender.com/stock/` | Trang "Chưa có quyền truy cập"; menu chỉ có các mục được cấp | | |
| B7 | Cho thuê đồ | `thu_admin` mở các trang Cho thuê đồ | Mở được như trước | | Bản thử không nối Drive nên không thử ảnh mẫu đồ |
| B8 | Quản trị | `thu_admin` mở `/admin/`, Nhân viên & phân quyền, Nhật ký hoạt động | Như trước | | |
| B9 | Khóa sau 5 lần sai | `thu_chixem` nhập sai mật khẩu 5 lần ở trang đăng nhập | Bị khóa, phải nhờ Admin; `thu_admin` mở khóa được | | |
| B10 | Thiết bị đang đăng nhập | Xem danh sách thiết bị, đăng xuất thiết bị khác | Như trước | | |
| B11 | Dải BẢN THỬ, phiên bản | Mở vài trang, mở `/healthz/` | "BẢN THỬ – v134-thu"; `version` = `v134-thu` | | |

## Bằng chứng phía phát triển

- Kiểm thử tự động PostgreSQL toàn bộ: 730/730 đạt trên mã `8a273aa`. Commit đưa lên bản thử chỉ thêm tài liệu, mã chương trình giống hệt `8a273aa`.
- Chạy thử trên máy với database thử riêng (`dhd_preview`, tài khoản `thu_nguoilap`, `thu_admin`): bản `v131` bị từ chối ở cả 6 tình huống tab cũ (nhắn tin, Trợ lý AI, Trò chuyện AI, quét kiểm kê, giữ phiên, mở khóa bằng mật khẩu); `v132-thu-local-f2c7c95` và `v133-thu-local-8a273aa` đều được nhận. 16 trang chính mở bằng `thu_admin` và `thu_nguoilap` cho kết quả giống hệt nhau giữa v132 và v133 (32 lượt).
- Giới hạn: chọn thư mục Drive chỉ kiểm bằng kiểm thử tự động vì bản thử không nối Drive. Trò chuyện AI khi chạy thử trên máy dùng câu trả lời giả lập, không gọi Groq.
