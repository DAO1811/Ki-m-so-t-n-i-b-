# Phân hệ Quy trình & tài liệu (SOP / QĐ / HD)

Yêu cầu của chủ phần mềm ngày 18/12/2026: "quản lý và tạo quy trình trên phần mềm này sau đó in ra cho sếp ký", "có phần quản lý tài liệu quy trình, hướng dẫn, quy định theo từng phòng ban", "làm phần này tuyệt đối không ảnh hưởng đến các chức năng khác". Chủ phần mềm chọn: mọi thành viên phân hệ **xem tài liệu đang hiệu lực của tất cả phòng ban**; Quy định (QĐ) và Hướng dẫn (HD) cũng **soạn trên phần mềm** như Quy trình (SOP).

Căn cứ: QĐ-RISKC-001 (Quy định đặt mã tài liệu), HD-RISKC-001 (Hướng dẫn xây dựng và sử dụng biểu mẫu viết quy trình) và biểu mẫu HD-RISKC-001-BM01 do chủ phần mềm gửi.

## Vai trò

Vai trò nằm trong bảng riêng của phân hệ (`workflows_member`), không dùng nhóm/quyền kho. Quyền kho không cho gì ở đây và vai trò ở đây không cho gì ngoài phân hệ.

| Vai trò | Ai giao | Làm được |
|---|---|---|
| Xem tài liệu | Người quản lý tài liệu, Admin | Xem, in tài liệu đang hiệu lực và hết hiệu lực của mọi phòng ban; xem dự thảo của phòng ban mình; được chọn làm người **Kiểm soát** |
| Soạn thảo | Người quản lý tài liệu, Admin | Thêm: soạn dự thảo, gửi trình duyệt, rút về để sửa, soạn lần ban hành mới, tải biểu mẫu/lưu đồ cho tài liệu của phòng ban mình |
| Quản lý tài liệu | Chỉ Admin | Mọi phòng ban; in bản đã phê duyệt để ký, ban hành, trả về sau phê duyệt, hủy, thu hồi, đăng ký tài liệu giấy đã có, quản lý phòng ban và thành viên |
| Được phê duyệt tài liệu | Chỉ Admin (ô đánh dấu ở Thành viên) | Được chọn ở ô **Phê duyệt** (Giám đốc). Không đổi vai trò xem/soạn của người đó |
| Admin | Sẵn có | Toàn quyền phân hệ |

Người chưa được thêm vào phân hệ không thấy menu Quy trình và nhận 403 nếu mở đường dẫn. Người được chọn Kiểm soát/Phê duyệt xem được bản trình duyệt của tài liệu đó dù khác phòng ban.

## Luồng một tài liệu (từ v135-thu2)

Yêu cầu ngày 19/12/2026: "nếu chưa duyệt chưa qua các tài khoản soát xét chấp nhận thì chưa cấp mã và phải cho sửa lại trước khi giám đốc duyệt"; "các trường đã có thông tin phải cho chọn không cho nhập".

1. **Soạn dự thảo**: "Soạn tài liệu mới" → chọn loại (SOP/QĐ/HD), phòng ban, tên → điền theo mẫu, lưu nháp nhiều lần. Chưa có mã: ô Mã ghi "Cấp khi Phê duyệt", bản in ghi "[Mã gốc]".
2. **Chọn người ký từ tài khoản**: Soạn thảo (tối đa 2), Kiểm soát (tối đa 8, SOP cần ít nhất 1), Phê duyệt (1, người được đánh dấu "Được phê duyệt tài liệu" hoặc Admin). Chức vụ lấy theo hồ sơ nhân viên; tài khoản chưa có chức vụ thì ghi vào ô Chức vụ. Một người không giữ hai vai trò trên cùng tài liệu.
3. **Chọn từ danh sách thay vì gõ**: phòng ban (phân phối, đối tượng áp dụng, đơn vị quản lý bản gốc, đơn vị lưu trữ biểu mẫu), trách nhiệm thực hiện và đơn vị tiếp nhận của từng bước (phòng ban hoặc chức vụ có trong phần mềm; "Khác…" khi cần ghi tay), biểu mẫu sử dụng (chỉ biểu mẫu ở mục 7 hoặc N/A), hình thức lưu trữ, tài liệu áp dụng cùng (mã đang hiệu lực). Máy chủ kiểm lại: giá trị không có trong danh sách bị từ chối, trừ giá trị đã lưu từ trước.
4. **Tự kiểm tra** theo HD-RISKC-001: lỗi đỏ (thiếu người ký, thiếu mục đích/phạm vi/đối tượng, chưa có bước, bước chọn biểu mẫu không còn ở mục 7…) phải sửa trước khi gửi; nhắc vàng nên xem lại.
5. **Gửi trình duyệt → Kiểm soát**: nội dung khóa. Từng người Kiểm soát mở bản in, bấm **Đồng ý** hoặc **Yêu cầu sửa** (bắt buộc ghi ý kiến). Một yêu cầu sửa trả bản về người soạn; khi gửi lại, mọi người Kiểm soát cho ý kiến lại từ đầu. Từ v135-thu3 mỗi lần gửi được lưu lại: khi gửi lại sau "Yêu cầu sửa", trang tài liệu có mục **Thay đổi – So với lần gửi trước** (chữ bỏ đi gạch ngang, chữ thêm có nền xanh; bước, biểu mẫu, người ký thêm/bỏ/sửa ghi rõ), người soạn cũng xem được trước khi gửi lại.
6. **Phê duyệt**: khi mọi người Kiểm soát đã đồng ý, người Phê duyệt bấm **Phê duyệt và cấp mã** hoặc **Trả về để sửa** (ghi ý kiến). Mã chỉ cấp ở bước này: `SOP-[PB]-[STT]`, `QĐ-[PB]-[STT]`, `HD-[PB]-[STT]`; STT riêng theo phòng ban và loại, tăng liên tục, không trùng, không dùng lại (kể cả tài liệu đã hủy). Biểu mẫu = mã gốc + `BM01`, `BM02`…
7. **Sửa trước khi Giám đốc duyệt**: trong lúc Kiểm soát hoặc chờ Phê duyệt, người soạn **Rút về để sửa** bất cứ lúc nào. Sau khi đã phê duyệt mà phát hiện sai khi in, người quản lý tài liệu **Trả về dự thảo** (ghi lý do); mã giữ nguyên, bản phải qua Kiểm soát và Phê duyệt lại.
8. **In & lấy chữ ký**: SOP in khổ A4 ngang đúng BM01 (đầu trang lặp lại mỗi trang: logo, tên quy trình, mã/lần ban hành/ngày hiệu lực; chân trang "BM: HD-RISKC-001-BM01  x | y"; bảng ký 2 dòng Soạn thảo, 8 dòng Kiểm soát, Phê duyệt; khoảng cách và cỡ ô theo tệp Word của biểu mẫu). QĐ/HD in A4 dọc như QĐ-RISKC-001 (bảng thông tin kiểm soát, bảng ký, các mục đánh số; chân trang "x/y" và mã). Bản chưa phê duyệt in có chữ chìm "BẢN DỰ THẢO" hoặc "BẢN TRÌNH DUYỆT".
9. **Ban hành**: nhập ngày ban hành, ngày hiệu lực ghi trên bản ký, tải bản scan PDF (có thể tải sau). Ngày ban hành không được sau hôm nay (chỉ ghi khi bản đã ký xong) và không trước ngày ban hành của lần trước; ngày hiệu lực có thể là một ngày sau. Hạn soát xét = 2 năm kể từ ngày hiệu lực; danh sách đánh dấu tài liệu sắp/quá hạn.
10. **Sửa đổi**: "Soạn lần ban hành mới" giữ nguyên mã, tăng lần ban hành (01 → 02…), chép sẵn người ký lần trước, đi lại Kiểm soát → Phê duyệt. Trang tài liệu có mục **Thay đổi – So với lần ban hành trước**. Lần mới ban hành với ngày hiệu lực sau hôm nay thì **lần cũ vẫn đang hiệu lực đến ngày đó** (danh sách ghi "Lần 02 từ dd/mm/yyyy", nút Xem mở lần đang áp dụng); từ ngày hiệu lực mới, lần cũ in kèm chữ chìm "HẾT HIỆU LỰC".
11. **Thu hồi**: có hiệu lực ngay khi bấm (ngày hết hiệu lực không sau hôm nay, không trước ngày hiệu lực của lần đang áp dụng); mã giữ nguyên, không cấp lại.

Thao tác không hoàn tác được (Phê duyệt và cấp mã, Ban hành, Trả về dự thảo, Hủy, Thu hồi, Yêu cầu sửa, Rút về, Soạn lần ban hành mới, gỡ tệp, gỡ thành viên) hỏi xác nhận trước; mỗi nút chỉ gửi một lần dù bấm nhiều lần. Bị từ chối vì quyền (ví dụ quyền phê duyệt vừa bị gỡ) thì trang tài liệu báo rõ lý do thay vì trang lỗi 403. Trang soạn giữ bản sao nội dung chưa lưu trong tab: nếu lưu không thành công (mất mạng, phiên hết hạn), mở lại trang sẽ có nút **Khôi phục nội dung**; nội dung khôi phục chưa được lưu cho tới khi bấm "Lưu nháp".

**Việc chờ bạn** (đầu trang Quy trình): tài liệu chờ bạn Kiểm soát, chờ bạn Phê duyệt, bị trả về cần sửa, bản dự thảo bạn đang soạn (chưa gửi), đã phê duyệt chờ in ký và ban hành, đã ban hành nhưng chưa tải bản đã ký (người quản lý tài liệu). Ô tìm kiếm tìm theo mã hoặc tên, gõ có dấu hay không dấu đều được. **Mở xem**: mỗi dòng danh sách có nút **Xem** (bản đang hiệu lực, bản đã ký hoặc bản in của dự thảo, mở tab mới) và **Chi tiết**; trang tài liệu có nút xem ở đầu trang và ở từng lần ban hành. Lịch sử trình duyệt ghi ai gửi, đồng ý, yêu cầu sửa, rút về, phê duyệt, ban hành, kèm ý kiến.

Tài liệu giấy đã ban hành trước khi dùng phần mềm: "Đăng ký tài liệu đã có" (mã có sẵn, ngày ban hành/hiệu lực, bản ký PDF). Phòng ban có ô "đã dùng đến số" để số tiếp theo không trùng số đã dùng trên giấy.

### Nâng cấp dữ liệu từ v135-thu

Migration `0002` (cấu trúc) và `0003` (dữ liệu) chạy tự động khi khởi động (từ v135-thu3 thêm `0004`: chỉ thêm cột lưu nội dung mỗi lần gửi trình duyệt vào `workflows_editionevent`; lần gửi trước v135-thu3 không có bản lưu nên chưa so được):
- Tên người ký ghi tay trước đây chuyển thành dòng người ký **chưa có tài khoản**; trang soạn hiện "Ghi tay trước đây: …" và tự kiểm tra chặn gửi cho tới khi chọn tài khoản.
- Bản đang "chờ ký" theo luồng cũ trở về dự thảo kèm ghi chú; mã đã cấp theo luồng cũ giữ nguyên.
- Tài liệu đã ban hành giữ người ký ghi tay, đánh dấu đã đồng ý.

## Tệp

Bản ký (chỉ PDF), biểu mẫu (Word/Excel/PDF; Word/Excel có macro bị từ chối), ảnh lưu đồ. Bản chính lưu vào Google Drive đã kết nối, thư mục **QuyTrinhTaiLieu → mã phòng ban → "mã · tên tài liệu"**. Gỡ tệp chỉ ẩn khỏi tài liệu (người quản lý vẫn thấy), tệp gốc còn trong Drive. Tải tệp luôn là tải xuống (không mở trực tiếp trong trang).

Hạn chế đã biết của bản thử (có sẵn từ trước, chung mọi phân hệ): bản thử online không lưu được tệp tải lên vì không nối Drive và tắt chế độ lưu tệp vào database.

## Dữ liệu và điểm tích hợp

- Bảng riêng: `workflows_department`, `workflows_member`, `workflows_document`, `workflows_edition`, `workflows_attachment`, `workflows_signer` (người ký, ý kiến từng người), `workflows_editionevent` (lịch sử trình duyệt). Không tạo quyền Django hay nhóm mới.
- Điểm dùng chung (nhỏ, có kiểm thử hồi quy): menu (`inventory/navigation.py`, `inventory/workspace.py`), kiểm tra quyền theo route (`inventory/permission_middleware.py` chuyển route `workflows.*` cho `workflows/access.py`), nhánh thư mục Drive `process` (`inventory/drive.py`), nhóm "Quy trình & tài liệu" trong nhật ký hoạt động (`activity_log`), câu trả lời của Trợ lý AI về phân hệ.
- Bản thử nạp dữ liệu mẫu (`seed_process_demo`, chỉ khi `APP_ENVIRONMENT=staging`): phòng ban RISKC/KHO/KT, QĐ-RISKC-001, HD-RISKC-001, SOP-KHO-001, một dự thảo phòng KT; từ v135-thu2 bổ sung tài khoản `thu_giamdoc` (được phê duyệt) và "Quy trình xuất kho hàng hóa" chờ Kiểm soát; từ v135-thu3 thêm "Quy trình kiểm kê kho định kỳ" đã bị Kiểm soát yêu cầu sửa một lần, người soạn sửa và gửi lại (xem mục Thay đổi). Bản chính không nạp dữ liệu mẫu; Admin tạo phòng ban và thành viên trong menu Quy trình, đánh dấu "Được phê duyệt tài liệu" cho Giám đốc.

## Ngoài phạm vi lần này

- Ký điện tử trên phần mềm (bản ký vẫn là chữ ký tay, scan PDF).
- Nhắc hạn soát xét qua email/tin nhắn (chỉ hiển thị trên danh sách).
- Thông báo qua email/tin nhắn khi có tài liệu chờ Kiểm soát/Phê duyệt (hiện trong mục "Việc chờ bạn").
