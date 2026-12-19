# Bảng nghiệm thu – Quy trình & tài liệu theo phòng ban (v135-thu)

**Phiên bản thử:** `v135-thu` (gồm v132, v133 và v134; bản chính đang chạy `v131`) · **Commit:** xem `/healthz/` (`release`) · **Bản thử:** https://kiemsoatnoibo-thu.onrender.com · **Tài khoản thử:** `thu_admin` (Admin, toàn quyền phân hệ), `thu_nguoilap` (Soạn thảo – phòng KHO), `thu_nguoiduyet` (Xem tài liệu – phòng KT), `thu_chixem` (chưa thêm vào phân hệ) – mật khẩu bản thử · **Ngày:** 19/12/2026

Yêu cầu của chủ phần mềm ngày 18/12/2026: "quản lý và tạo quy trình trên phần mềm này sau đó in ra cho sếp ký", "có phần quản lý tài liệu quy trình, hướng dẫn, quy định theo từng phòng ban", "làm phần này tuyệt đối không ảnh hưởng đến các chức năng khác". Lựa chọn: xem tất cả phòng ban; QĐ và HD soạn trên phần mềm. Mô tả: [PROCESS_DOCUMENTS.md](../PROCESS_DOCUMENTS.md). Nội dung thay đổi: mục v134 trong `CHANGELOG.md`.

**Bản này gồm cả phần v132–v133 chưa phát hành** (tab cũ gửi được, báo đúng lý do khi thiếu quyền, sắp xếp bên trong; đưa lên bản thử ngày 18/12/2026 với nhãn `v134-thu`). Phần đó thử theo **Phần A của bảng [v134-thu](v134-thu.md)** (A1–A7); dòng nào đã thử đạt trên `v134-thu` thì giữ kết quả đó. Báo "Đạt v135-thu" là đồng ý phát hành cả v132, v133 và v134.

Dữ liệu mẫu trên bản thử (tên người đều là tên thử): phòng ban RISKC, KHO, KT; QĐ-RISKC-001 và HD-RISKC-001 đang hiệu lực; SOP-KHO-001 "Quy trình nhập kho hàng hóa" chờ ký; dự thảo "Quy trình tạm ứng và hoàn ứng" của KT.

## Phần A – Chức năng mới

| STT | Chức năng / thao tác | Cách thử (bấm gì, nhập gì) | Kết quả mong đợi | Kết quả (Đạt / Không đạt) | Ghi chú |
|---|---|---|---|---|---|
| A1 | Menu và quyền vào | `thu_admin` mở menu **Quy trình**; `thu_chixem` xem menu rồi gõ địa chỉ `/processes/` | Admin thấy: Tài liệu theo phòng ban, Soạn tài liệu mới, Hướng dẫn soạn, Đăng ký tài liệu đã có, Phòng ban, Thành viên. `thu_chixem` không thấy menu, mở địa chỉ bị chặn (403) | | |
| A2 | Danh sách theo phòng ban | **Tài liệu theo phòng ban**: xem bảng tổng hợp, các thẻ Đang hiệu lực / Dự thảo & chờ ký / Hết hiệu lực / Đã hủy / Tất cả, lọc theo loại, phòng ban, tìm theo mã | Bảng đếm SOP/QĐ/HD đang hiệu lực và đang soạn của từng phòng ban; lọc, tìm đúng | | |
| A3 | In Quy định (QĐ) | Mở QĐ-RISKC-001 → **Xem / in lần 01** → **In / Lưu PDF** | A4 dọc như QĐ-RISKC-001: logo, tên, bảng "Thông tin kiểm soát tài liệu", bảng ký, mục 1, 2; chân trang "1/2" và mã | | |
| A4 | Soạn quy trình mới | Đăng nhập `thu_nguoilap` → **Soạn tài liệu mới** → Quy trình, KHO, tên → điền mẫu: thêm người soát xét, bước, biểu mẫu (↑ ↓ ✕ đổi thứ tự, xóa) → **Lưu nháp** | Lưu được nhiều lần; đóng trang khi chưa lưu thì trình duyệt hỏi lại | | |
| A5 | Tự kiểm tra trước khi gửi | Để trống Mục đích hoặc không có bước → **Lưu và đóng** | Trang tài liệu báo lỗi đỏ, nút **Gửi trình ký** bị khóa; điền đủ thì mở | | |
| A6 | Bản in nháp | **Lưu và xem bản in** | A4 ngang đúng BM01, chữ chìm "BẢN DỰ THẢO" | | |
| A7 | Gửi trình ký, cấp mã | `thu_nguoilap` **Gửi trình ký** → `thu_admin` mở tài liệu → **Cấp mã** | Báo "Đã cấp mã SOP-KHO-002." (KHO đã có SOP-KHO-001); biểu mẫu thành SOP-KHO-002-BM01… | | |
| A8 | In bản trình ký (SOP) | **In bản trình ký** → In / Lưu PDF | Mỗi trang lặp lại khung đầu (logo, tên quy trình, mã, lần ban hành, ngày hiệu lực); trang 1 bảng ký có 8 dòng Soát xét; chân trang "BM: HD-RISKC-001-BM01  x \| y"; không có chữ chìm | | |
| A9 | Ban hành | Ở SOP-KHO-001 nhập Ngày ban hành, Ngày hiệu lực → **Ban hành lần 01** (bản thử bỏ trống ô PDF, xem dòng cuối Phần A) | Trạng thái Đang hiệu lực; hạn soát xét = ngày hiệu lực + 2 năm; bản in có ngày hiệu lực ở đầu trang và ở Kiểm soát sửa đổi | | |
| A10 | Sửa đổi (lần ban hành mới) | SOP-KHO-001 → **Soạn lần ban hành mới** → ghi Trang sửa đổi, Nội dung sửa đổi → gửi, ban hành lần 02 | Mã giữ nguyên, lần 02; lần 01 "Đã thay thế", in lần 01 có chữ chìm "HẾT HIỆU LỰC" | | |
| A11 | Trả về, hủy, thu hồi | Trả về dự thảo (ghi lý do); Hủy bản dự thảo (ghi lý do); Thu hồi một tài liệu đang hiệu lực | Lý do hiện cho người soạn; tài liệu hủy/thu hồi giữ mã, không cấp lại số đó | | |
| A12 | Soạn QĐ / HD | Soạn tài liệu mới loại Quy định → **Thêm mục**, đổi thứ tự mục → cấp mã, in | Mục đánh số 1, 2, 3… tự động; in A4 dọc | | |
| A13 | Đăng ký tài liệu giấy đã có | **Đăng ký tài liệu đã có**: loại, phòng ban, tên, số thứ tự, lần ban hành, ngày ban hành, ngày hiệu lực (bản thử bỏ trống ô PDF) | Tài liệu vào thẳng Đang hiệu lực với mã đúng; lần cấp mã sau tiếp số kế tiếp | | |
| A14 | Phòng ban | **Phòng ban**: thêm phòng (mã viết hoa, ví dụ HCNS), sửa "đã dùng đến số" | Thêm/sửa được; phòng đã có tài liệu được cấp mã thì không đổi được mã phòng | | |
| A15 | Thành viên | **Thành viên**: thêm `thu_chixem` vai trò "Xem tài liệu", phòng KT | `thu_chixem` thấy menu Quy trình, xem được tài liệu đang hiệu lực của mọi phòng, không thấy dự thảo của phòng khác | | |
| A16 | Người xem không sửa được | `thu_nguoiduyet` mở danh sách, mở dự thảo của KHO qua địa chỉ, mở `/processes/new/` | Xem được tài liệu đang hiệu lực mọi phòng; dự thảo KHO và trang soạn bị chặn (403) | | |
| A17 | Nhật ký hoạt động | Quản trị → **Nhật ký hoạt động** → nhóm "Quy trình & tài liệu" | Có dòng tạo, lưu, gửi trình ký, cấp mã (ghi mã vừa cấp), ban hành | | |
| A18 | Điện thoại | Mở danh sách và một tài liệu trên điện thoại | Xem được, bảng cuộn ngang | | |
| A19 | Tải tệp trên bản thử | Tải một tệp PDF ở mục Tệp đính kèm | Bản thử báo không lưu được tệp (giới hạn có sẵn của bản thử, mọi phân hệ đều vậy). Kiểm trên bản chính sau phát hành: tệp vào Drive, thư mục QuyTrinhTaiLieu → mã phòng ban → "mã · tên" | | |

## Phần B – Hồi quy (gộp Phần B của bảng v134-thu)

Bản thử không nối Drive nên **mọi thao tác tải tệp lên đều báo "Bản online phải dùng Google Drive đã kết nối…"** (ảnh mẫu đồ, tệp nhắn tin, ảnh sai lệch, bản ký PDF). Giới hạn này có từ trước, ở mọi phân hệ; ở các dòng dưới chỉ thử phần không có tệp.

| STT | Chức năng / thao tác | Cách thử | Kết quả mong đợi | Kết quả | Ghi chú |
|---|---|---|---|---|---|
| B1 | Đăng nhập, đăng xuất | Đăng nhập bằng mật khẩu từng tài khoản thử | Như trước | | |
| B2 | Lập phiếu, duyệt phiếu, tồn kho | `thu_nguoilap` lập phiếu nhập ở Kho thử Hà Nội → `thu_nguoiduyet` duyệt → xem tồn kho | Như trước, tồn tăng đúng số đã nhập | | |
| B3 | Nhắn tin | Gửi tin chữ giữa `thu_nguoilap` và `thu_nguoiduyet` | Gửi, nhận như trước | | Gửi tệp: xem ghi chú đầu Phần B |
| B4 | Xử lý sai lệch | `thu_nguoilap` lập một hồ sơ sai lệch (không ảnh), chuyển xử lý; xem danh sách và báo cáo | Như trước | | |
| B5 | Trợ lý AI tra cứu | Hỏi tồn kho mã `THU-001` bằng `thu_nguoilap` và bằng `thu_chixem` | Như trước: mỗi người chỉ thấy số liệu theo quyền của mình | | |
| B6 | Phân quyền kho không đổi | `thu_chixem` gõ địa chỉ `https://kiemsoatnoibo-thu.onrender.com/stock/`; `thu_nguoilap`, `thu_nguoiduyet` mở các trang kho quen dùng | `thu_chixem`: trang "Chưa có quyền truy cập", menu chỉ có mục được cấp; hai tài khoản kia như trước (vai trò Quy trình không cho thêm quyền kho) | | |
| B7 | Cho thuê đồ | `thu_admin` mở Kho đồ, một đơn thuê | Mở được như trước | | |
| B8 | Quản lý nhân sự | `thu_admin` mở menu Quản lý nhân sự; `thu_nguoilap` gõ `/human-resources/` | Admin thấy "Chưa triển khai"; nhân viên bị chặn như trước | | |
| B9 | Quản trị | `thu_admin` mở `/admin/`, Nhân viên & phân quyền, Nhật ký hoạt động | Như trước | | |
| B10 | Khóa sau 5 lần sai | `thu_chixem` nhập sai mật khẩu 5 lần ở trang đăng nhập | Bị khóa, phải nhờ Admin; `thu_admin` mở khóa được | | |
| B11 | Thiết bị đang đăng nhập | Xem danh sách thiết bị, đăng xuất thiết bị khác | Như trước | | |
| B12 | Dải BẢN THỬ, phiên bản | Mở vài trang, mở `/healthz/` | "BẢN THỬ – v135-thu"; `version` = `v135-thu` | | |

## Bằng chứng phía phát triển

- Kiểm thử tự động PostgreSQL toàn bộ trên mã đã ghép với v132–v133: 774/774 đạt (730 kiểm thử của v133 + 44 mới: đánh số mã không trùng/không dùng lại, mã biểu mẫu, tự kiểm tra theo HD-RISKC-001, quyền từng vai trò, chặn route lạ, bản in SOP/QĐ, tệp Word có macro bị từ chối, bản ký PDF, thư mục Drive, nhật ký hoạt động, dữ liệu mẫu chỉ nạp ở bản thử, quyền kho và phân hệ khác không đổi). Phân hệ gọi quyền và lưu tệp qua cửa chung `core/` (kiểm thử `config/test_shared_entry_points.py` của v133 đạt); mọi trang Quy trình từ chối tài khoản không có quyền (`config/test_page_access.py` đạt).
- Chạy trên máy ở chế độ như bản online (DEBUG=0, tên tệp giao diện kèm dấu nội dung của v132): 22 lượt mở trang Quy trình (danh sách, soạn, đăng ký, hướng dẫn, phòng ban, thành viên, từng tài liệu và bản in) cho kết quả đúng thiết kế, kể cả bản in của tài liệu đăng ký từ bản giấy chuyển về trang tài liệu; tài khoản ngoài phân hệ nhận trang "Chưa có quyền truy cập".
- Chạy thử trên máy với database thử riêng (`dhd_preview`), tài khoản thử, Chromium: người soạn tạo và gửi SOP qua giao diện soạn thật; người quản lý (không phải Admin) cấp mã SOP-KHO-002, ban hành SOP-KHO-001 kèm bản ký PDF (lưu trong database thử của máy, không nối Drive); người xem KT bị chặn ở dự thảo KHO. Ảnh màn hình và bản in PDF xuất từ bản đang chạy.
- Lỗi tìm thấy khi chạy thử và đã sửa: lề trong các khung trang tài liệu/trang soạn; bản in QĐ khổ dọc bị thu hẹp; tiêu đề mục "5. Nội dung" bị tách khỏi phần nội dung khi sang trang; khung "Thông tin tài liệu" báo "Chưa tải bản đã ký" dù đã tải.
