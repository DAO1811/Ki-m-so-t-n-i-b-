# Phân hệ Quy trình & tài liệu (SOP / QĐ / HD)

Yêu cầu của chủ phần mềm ngày 18/12/2026: "quản lý và tạo quy trình trên phần mềm này sau đó in ra cho sếp ký", "có phần quản lý tài liệu quy trình, hướng dẫn, quy định theo từng phòng ban", "làm phần này tuyệt đối không ảnh hưởng đến các chức năng khác". Chủ phần mềm chọn: mọi thành viên phân hệ **xem tài liệu đang hiệu lực của tất cả phòng ban**; Quy định (QĐ) và Hướng dẫn (HD) cũng **soạn trên phần mềm** như Quy trình (SOP).

Căn cứ: QĐ-RISKC-001 (Quy định đặt mã tài liệu), HD-RISKC-001 (Hướng dẫn xây dựng và sử dụng biểu mẫu viết quy trình) và biểu mẫu HD-RISKC-001-BM01 do chủ phần mềm gửi.

## Vai trò

Vai trò nằm trong bảng riêng của phân hệ (`workflows_member`), không dùng nhóm/quyền kho. Quyền kho không cho gì ở đây và vai trò ở đây không cho gì ngoài phân hệ.

| Vai trò | Ai giao | Làm được |
|---|---|---|
| Xem tài liệu | Người quản lý tài liệu, Admin | Xem, in tài liệu đang hiệu lực và hết hiệu lực của mọi phòng ban; xem dự thảo của phòng ban mình |
| Soạn thảo | Người quản lý tài liệu, Admin | Thêm: soạn dự thảo, gửi trình ký, soạn lần ban hành mới, tải biểu mẫu/lưu đồ cho tài liệu của phòng ban mình |
| Quản lý tài liệu | Chỉ Admin | Mọi phòng ban; cấp mã, ban hành, trả về, hủy, thu hồi, đăng ký tài liệu giấy đã có, quản lý phòng ban và thành viên |
| Admin | Sẵn có | Toàn quyền phân hệ |

Người chưa được thêm vào phân hệ không thấy menu Quy trình và nhận 403 nếu mở đường dẫn.

## Luồng một tài liệu

1. **Soạn dự thảo**: "Soạn tài liệu mới" → chọn loại (SOP/QĐ/HD), phòng ban, tên → điền theo mẫu, lưu nháp nhiều lần.
2. **Tự kiểm tra** theo HD-RISKC-001: lỗi đỏ (thiếu người soạn/phê duyệt, thiếu mục đích/phạm vi/đối tượng, chưa có bước, bước thiếu tên/người làm/mô tả…) phải sửa trước khi gửi; nhắc vàng nên xem lại.
3. **Gửi trình ký**: nội dung khóa. Cần sửa thì "Trả về dự thảo" kèm lý do.
4. **Cấp mã** (người quản lý tài liệu): `SOP-[PB]-[STT]`, `QĐ-[PB]-[STT]`, `HD-[PB]-[STT]`; STT riêng theo phòng ban và loại, tăng liên tục, không trùng, không dùng lại (kể cả tài liệu đã hủy). Biểu mẫu = mã gốc + `BM01`, `BM02`… cấp tự động, không dùng lại.
5. **In & lấy chữ ký**: SOP in khổ A4 ngang đúng BM01 (đầu trang lặp lại mỗi trang: logo, tên quy trình, mã/lần ban hành/ngày hiệu lực; chân trang "BM: HD-RISKC-001-BM01  x | y"; bảng ký 8 dòng Soát xét). QĐ/HD in A4 dọc như QĐ-RISKC-001 (bảng thông tin kiểm soát, bảng ký, các mục đánh số; chân trang "x/y" và mã). Bản dự thảo in có chữ chìm "BẢN DỰ THẢO".
6. **Ban hành**: nhập ngày ban hành, ngày hiệu lực ghi trên bản ký, tải bản scan PDF (có thể tải sau). Hạn soát xét = 2 năm kể từ ngày hiệu lực; danh sách đánh dấu tài liệu sắp/quá hạn.
7. **Sửa đổi**: "Soạn lần ban hành mới" giữ nguyên mã, tăng lần ban hành (01 → 02…), ghi trang và nội dung sửa đổi. Lần cũ vẫn xem/in được với chữ chìm "HẾT HIỆU LỰC" khi lần mới có hiệu lực.
8. **Thu hồi**: tài liệu hết hiệu lực, mã giữ nguyên, không cấp lại.

Tài liệu giấy đã ban hành trước khi dùng phần mềm: "Đăng ký tài liệu đã có" (mã có sẵn, ngày ban hành/hiệu lực, bản ký PDF). Phòng ban có ô "đã dùng đến số" để số tiếp theo không trùng số đã dùng trên giấy.

## Tệp

Bản ký (chỉ PDF), biểu mẫu (Word/Excel/PDF; Word/Excel có macro bị từ chối), ảnh lưu đồ. Bản chính lưu vào Google Drive đã kết nối, thư mục **QuyTrinhTaiLieu → mã phòng ban → "mã · tên tài liệu"**. Gỡ tệp chỉ ẩn khỏi tài liệu (người quản lý vẫn thấy), tệp gốc còn trong Drive. Tải tệp luôn là tải xuống (không mở trực tiếp trong trang).

Hạn chế đã biết của bản thử (có sẵn từ trước, chung mọi phân hệ): bản thử online không lưu được tệp tải lên vì không nối Drive và tắt chế độ lưu tệp vào database.

## Dữ liệu và điểm tích hợp

- Bảng riêng: `workflows_department`, `workflows_member`, `workflows_document`, `workflows_edition`, `workflows_attachment`. Không tạo quyền Django hay nhóm mới.
- Điểm dùng chung (nhỏ, có kiểm thử hồi quy): menu (`inventory/navigation.py`, `inventory/workspace.py`), kiểm tra quyền theo route (`inventory/permission_middleware.py` chuyển route `workflows.*` cho `workflows/access.py`), nhánh thư mục Drive `process` (`inventory/drive.py`), nhóm "Quy trình & tài liệu" trong nhật ký hoạt động (`activity_log`), câu trả lời của Trợ lý AI về phân hệ.
- Bản thử nạp dữ liệu mẫu một lần (`seed_process_demo`, chỉ khi `APP_ENVIRONMENT=staging`): phòng ban RISKC/KHO/KT, QĐ-RISKC-001, HD-RISKC-001, SOP-KHO-001 chờ ký, một dự thảo phòng KT. Bản chính không nạp dữ liệu mẫu; Admin tạo phòng ban và thành viên trong menu Quy trình.

## Ngoài phạm vi lần này

- Ký điện tử trên phần mềm (bản ký vẫn là chữ ký tay, scan PDF).
- Nhắc hạn soát xét qua email/tin nhắn (chỉ hiển thị trên danh sách).
- Luồng duyệt nhiều cấp trên phần mềm cho từng người soát xét.
