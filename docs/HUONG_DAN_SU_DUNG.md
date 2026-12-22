# Phần mềm DHD Kiểm soát nội bộ – Báo cáo chức năng và hướng dẫn sử dụng

Phiên bản `v129` (03/12/2026). Địa chỉ: https://kiemsoatnoibolemon.onrender.com · Bản thử: https://kiemsoatnoibo-thu.onrender.com (dải đỏ "BẢN THỬ", không nhập dữ liệu thật).

## 1. Tổng quan phần mềm có gì

| Phân hệ | Chức năng chính |
|---|---|
| Đăng nhập & bảo mật | Đăng nhập bằng **khuôn mặt** (camera, như thiết lập Face ID); mật khẩu cho lần đầu trên mỗi máy; khóa sau 5 lần sai; rời phần mềm quá 5 giây phải quét mặt lại; đóng app là hết phiên; không lưu mật khẩu; xem và đăng xuất thiết bị đang đăng nhập |
| Quản lý kho | Tổng quan, danh mục hàng hóa, kho hàng, nhập kho, xuất kho, chuyển kho, mượn & trả, kiểm kê, điều chỉnh tồn, duyệt phiếu, quản lý phiếu, tồn kho khả dụng, báo cáo, thẻ kho, in tem QR, thông tin tự thêm, nơi lưu tệp |
| Xử lý sai lệch | Ghi nhận sai lệch, phân tích nguyên nhân, phân công xử lý, đánh giá kết quả |
| Nhắn tin | Trò chuyện 1-1 và nhóm, gửi tệp, gọi thoại và gọi video nội bộ, thông báo tin mới |
| Trợ lý AI | Tra cứu nội bộ (không cần mạng ngoài) và Trò chuyện AI (Groq Free) tra số liệu theo đúng quyền người hỏi; chỉ đọc |
| Cho thuê đồ | Danh mục đồ cho thuê, đơn thuê, cọc giữ đồ (có mã QR chuyển khoản online), giao/nhận đồ, tiền thế chân, phụ thu, sổ quỹ, báo cáo, in phiếu thuê |
| Quản trị | Tài khoản & phân quyền theo chức năng và theo kho, mở khóa đăng nhập, đặt lại khuôn mặt, **nhật ký hoạt động** (ai làm gì, lúc nào), nhật ký quét khuôn mặt, nhật ký tra cứu AI |
| Quy trình & tài liệu | Quy trình (SOP), quy định (QĐ), hướng dẫn (HD) theo phòng ban: soạn theo biểu mẫu HD-RISKC-001-BM01, Kiểm soát → Phê duyệt rồi mới cấp mã theo QĐ-RISKC-001, in ký, ban hành, sửa đổi, thu hồi, hạn soát xét 2 năm |
| Nhân sự | Đang chờ mô tả nghiệp vụ; chỉ Admin thấy |

Nguyên tắc chung: mọi số liệu kho chỉ thay đổi khi phiếu được **người có quyền duyệt**; không cho phép âm tồn; mỗi người chỉ thấy kho và chức năng được cấp.

## 2. Đăng nhập bằng khuôn mặt

### Lần đầu (mỗi tài khoản, giống thiết lập Face ID)
1. Mở phần mềm, nhập **tên đăng nhập và mật khẩu** do Admin cấp.
2. Màn hình **Đăng ký khuôn mặt** hiện ra: đọc và tích ô đồng ý (phần mềm chỉ lưu dãy số đặc trưng đã mã hóa, **không lưu ảnh hay video**), bấm **Bắt đầu đăng ký**.
3. Cho phép dùng camera khi máy hỏi.
4. Đưa khuôn mặt vào giữa vòng tròn.
5. **Nhìn thẳng và giữ yên khoảng 2 giây** cho tới khi các vạch quanh vòng sáng đủ. Không cần quay đầu.
6. Xong: vòng chuyển xanh và vào phần mềm.

Mỗi khuôn mặt chỉ đăng ký được **một tài khoản**.

### Những lần sau
- **Máy đã đăng ký:** mở phần mềm là màn hình "Xin chào, <tên>" tự mở camera. **Chỉ cần nhìn thẳng vào camera khoảng 1–2 giây** là vào phần mềm. Không quay đầu, không cần mật khẩu.
- **Máy mới** (điện thoại/máy tính khác): nhập mật khẩu, sau đó quét khuôn mặt; máy đó được ghi nhận cho lần sau.
- **Rời phần mềm quá 5 giây** (chuyển app khác, tắt màn hình) hoặc **để yên 5 phút**: phải quét khuôn mặt lại. Nội dung đang nhập dở vẫn giữ nguyên.
- **Đóng app/trình duyệt**: hết phiên, mở lại phải quét khuôn mặt.

### Mẹo để quét nhanh
- Đứng nơi đủ sáng, ánh sáng chiếu vào mặt (không quay lưng vào cửa sổ).
- Cầm điện thoại ngang mặt, cách 25–40 cm; bỏ khẩu trang, kính râm.
- Trên iPhone nên **Thêm vào Màn hình chính** (Safari → nút Chia sẻ → Thêm vào MH chính) để mở như app.
- iPhone hỏi quyền camera mỗi lần: Safari → **aA** cạnh địa chỉ → **Cài đặt trang web** → **Camera: Cho phép**.

### Khi không quét được
- Thông báo "Khuôn mặt không khớp": quét lại nơi sáng hơn, nhìn thẳng.
- Mở trang đăng nhập khi vẫn đang đăng nhập (biểu tượng app lưu ở trang đăng nhập, tab cũ, nút Quay lại): phần mềm tự vào thẳng, cần quét thì hỏi quét như bình thường (từ v131; trước đây báo "Bạn đã đăng nhập." mãi).
- Phiên đã hết khi đang ở màn hình quét: phần mềm tự mở trang đăng nhập; đăng nhập xong quay lại đúng chỗ.
- Sai **5 lần** liên tiếp: tài khoản bị khóa quét mặt → liên hệ Admin (Admin tự mở sau 15 phút với tài khoản Admin).
- Máy không có camera, camera hỏng hoặc chưa kịp đăng ký: Admin cho **miễn quét khuôn mặt tạm thời** (mặc định 24 giờ) – người đó đăng nhập bằng mật khẩu trong thời gian này.
- Quên mật khẩu: liên hệ quản trị viên.

## 3. Quản lý kho

| Màn hình | Cách dùng |
|---|---|
| Tổng quan | Chọn khoảng ngày → **Áp dụng**. Xem số mã hàng, giá trị nhập/xuất trong kỳ, tồn khả dụng, việc cần xử lý (dưới định mức, chờ duyệt, đang chuyển, phiếu chờ xử lý). Nút nhanh **Nhập kho / Xuất kho / Chuyển kho**. |
| Danh mục hàng hóa | Thêm/sửa mã hàng, đơn vị, định mức, thông tin tự thêm; nhập danh mục từ Excel; in tem QR. |
| Kho hàng | Danh sách kho; Admin thêm/sửa kho và cấp quyền kho cho nhân viên. |
| Nhập kho / Xuất kho / Chuyển kho | Bấm mục tương ứng → chọn kho → thêm dòng hàng, số lượng, đơn giá → **Lưu & chờ duyệt**. Có thể lập phiếu nhập/xuất từ tệp Excel. Phiếu chưa duyệt không đổi tồn. |
| Mượn & trả | Lập lệnh mượn, theo dõi hàng đang mượn, trả hàng theo lệnh mượn. |
| Kiểm kê kho | Tạo đợt kiểm kê → in phiếu đếm hoặc đếm trên máy → so chênh lệch → điều chỉnh theo quy trình duyệt. |
| Điều chỉnh tồn | Lập phiếu điều chỉnh có lý do, chờ duyệt. |
| Duyệt & xử lý phiếu | Danh sách phiếu đang chờ bạn duyệt/nhận; mở phiếu → kiểm tra → **Duyệt** hoặc **Trả về sửa**. |
| Quản lý phiếu | Tra cứu mọi phiếu theo loại, trạng thái, kho, ngày; xem chi tiết, chứng từ, ảnh đính kèm. |
| Tồn kho | Tồn khả dụng theo mã hàng và kho; lọc dưới định mức; **Xuất Excel/CSV**; mở **Thẻ kho** từng mã. |
| Báo cáo, Thẻ kho & lịch sử | Báo cáo nhập–xuất–tồn theo kỳ; lịch sử từng lần tăng/giảm của mã hàng. |
| In tem QR | Chọn mã hàng → in tem; quét QR bằng điện thoại để mở thông tin hàng. |
| Thông tin tự thêm, Nơi lưu tệp | Admin thêm trường thông tin riêng; cấu hình lưu tệp đính kèm. |

Chọn kho đang làm việc ở ô **"Toàn bộ kho được cấp quyền"** trên thanh trên cùng.

## 4. Xử lý sai lệch
1. **Ghi nhận**: Xử lý sai lệch → Tạo mới → mô tả, kho, mã hàng, số lượng chênh, ảnh/tệp.
2. **Phân tích**: người được giao ghi nguyên nhân.
3. **Phân công**: giao người/bộ phận xử lý, hạn xử lý.
4. **Đánh giá**: người có quyền đánh giá kết quả và đóng hồ sơ.

## 5. Nhắn tin và gọi
- Biểu tượng tin nhắn trên thanh trên cùng hoặc mục **Nhắn tin**: chọn người hoặc tạo nhóm; gửi chữ, ảnh, tệp.
- Trong hội thoại bấm biểu tượng **điện thoại / camera** để gọi thoại / video. Đang gọi thì phần mềm không tự khóa.
- Chuông báo có tin mới và cuộc gọi đến.

## 6. Trợ lý AI
- Nút **Trợ lý AI** (góc trên phải) mở ngay trong trang đang dùng.
- **Tra cứu nội bộ**: hỏi tồn, phiếu, cách làm – trả lời từ dữ liệu phần mềm, không gửi ra ngoài.
- **Trò chuyện AI**: hỏi tự nhiên (ví dụ "THU-001 còn bao nhiêu?"); AI tự tra số liệu **theo đúng quyền của bạn**, chỉ đọc, không tạo/duyệt phiếu. Không dán mật khẩu, dữ liệu khách hàng vào ô chat.

## 6b. Cho thuê đồ (menu **Cho thuê đồ**)

**Chuẩn bị (quản lý, làm một lần):**
1. **Cài đặt**: tên cửa hàng, số điện thoại; ngân hàng, số tài khoản, tên chủ tài khoản (không dấu) để nhận cọc online → Lưu → **quét thử mã QR** trên trang bằng app ngân hàng (không cần chuyển). Chỉnh % cọc mặc định (50 %), số ngày giặt/ủi sau ngày trả (1), phí trễ hạn gợi ý (% tiền thuê mỗi ngày, 50 %).
2. **Kho đồ → Thêm mẫu đồ** (từ v130): mã mẫu, tên, loại, màu, giá thuê/bộ, tiền thế chân/bộ (một lần cho cả mẫu); ô **Size và số bộ**: gõ số bộ đang có của từng size **S, M, L, XL, XXL, XXXL** (để trống = cửa hàng không có size đó); **Chọn ảnh mẫu** (chụp bằng điện thoại hoặc chọn nhiều ảnh trong thư viện, tối đa 8 ảnh) → **Lưu mẫu**.

**Ảnh mẫu** được thu nhỏ, xóa thông tin vị trí rồi lưu vào Google Drive đã kết nối, thư mục **Database phần mềm KSNB → Cho thuê đồ → "mã · tên mẫu"**. Ảnh đầu tiên là ảnh đại diện (bấm **Làm ảnh đại diện** ở ảnh khác để đổi); **Gỡ** chỉ gỡ ảnh khỏi mẫu, tệp gốc vẫn còn trong Drive. Bản thử không lưu ảnh vì không nối Drive.

**Kho đồ** gom theo mẫu: mỗi mẫu có ảnh, tổng bộ, **sẵn sàng**, **khách đang thuê**, **chờ giặt**, **đang hỏng**, **đã giữ cho đơn tới**, và từng dòng size bên dưới; chọn khoảng ngày để xem còn bao nhiêu bộ trống. Bấm tên mẫu để xem ảnh, các size, **Thêm size** (size chưa có) và **Sửa mẫu** (tên, giá, trạng thái cho mọi size; đơn đã tạo giữ giá cũ). Bấm một size để xem lịch thuê và **thẻ kho** của size đó. Mua thêm bộ, phát hiện hỏng, sửa xong, mất tại cửa hàng, thanh lý: quản lý ghi ở **Điều chỉnh kho** của size đó (số bộ không sửa tay).

**Mỗi đơn đi qua 5 bước** (trang đơn chỉ hiện việc cần làm tiếp theo):
| Bước | Làm gì | Tiền |
|---|---|---|
| 1. Tạo đơn | Đơn thuê → Tạo đơn: khách (tên, số điện thoại), ngày lấy, ngày trả, chọn "mẫu · size" (có ảnh nhỏ; cột "Còn trống" cho biết size đó đủ bộ không), số bộ; giá/thế chân điền sẵn, sửa được | Tự tính tiền thuê, cọc giữ đồ (50 %), tiền thế chân = thế chân/bộ × số bộ |
| 2. Nhận cọc | Gửi link/QR cho khách (mục "Cho khách chuyển khoản online"); khách bấm "Tôi đã chuyển khoản" → kiểm tra ngân hàng → **Xác nhận đã nhận cọc** (tiền mặt cũng ghi ở đây) | Đơn được giữ đồ, không ai đặt trùng được |
| 3. Giao đồ | Chọn thu tiền mặt hay chuyển khoản → **Đã thu đủ tiền · giao đồ** | Phần mềm tự thu: tiền thuê còn lại + tiền thế chân (ví dụ áo 200k, đã cọc 100k: 100k + 500k) |
| 4. Nhận lại đồ | Ghi mỗi dòng: số bộ trả tốt / hỏng / mất; phí trễ hạn được gợi ý sẵn, đền bù mất đồ tự điền = thế chân của bộ mất; xem ngay "Hoàn lại cho khách" hoặc "Khách trả thêm" → **Xác nhận** | Phụ thu trừ vào thế chân, hoàn phần còn lại; bộ hỏng chuyển "đang sửa", bộ mất trừ khỏi kho |
| 5. Hoàn tất | Tự hoàn tất khi hết tiền phải thu/trả. Khách nợ phần vượt thế chân thì đơn ở "Đã trả đồ" → thu xong bấm **Tất toán** | |
| Hủy | Thao tác khác → Hủy đơn (quản lý): ghi lý do, số tiền hoàn (0 = giữ cọc) | Phần không hoàn tính vào doanh thu |

- **In phiếu thuê** để khách ký. **Sổ quỹ**, **Báo cáo**: như trước (doanh thu, thu/chi, tiền giữ hộ khách).
- **Cấp quyền**: `/admin/` → Người dùng → chọn người → nhóm **Cho thuê đồ – nhân viên** hoặc **Cho thuê đồ – quản lý**.

## 6c. Quy trình & tài liệu (menu **Quy trình**)

**Chuẩn bị (Admin, làm một lần):** **Phòng ban** → thêm mã và tên từng phòng ban (mã viết hoa, ví dụ RISKC); nếu trên giấy đã dùng đến số nào thì ghi ở "đã dùng đến số" để mã mới không trùng. **Thành viên** → thêm người với vai trò **Xem tài liệu**, **Soạn thảo** (chọn phòng ban) hoặc **Quản lý tài liệu**; đánh dấu **Được phê duyệt tài liệu** cho Giám đốc (người ký ô Phê duyệt). Người chưa được thêm không thấy menu.

**Mỗi tài liệu:**
1. Người soạn: **Soạn tài liệu mới** → loại (Quy trình/Quy định/Hướng dẫn), phòng ban, tên → điền theo mẫu → **Lưu nháp**. Người ký (Soạn thảo, Kiểm soát, Phê duyệt), phòng ban, người thực hiện, biểu mẫu… **chọn trong danh sách**; mục không áp dụng chọn hoặc ghi N/A. Chưa có mã cho tới khi Phê duyệt.
2. Trang tài liệu liệt kê mục còn thiếu theo HD-RISKC-001; sửa hết lỗi đỏ rồi **Gửi trình duyệt**.
3. Người **Kiểm soát** (thấy ở mục "Việc chờ bạn"): mở bản in → **Đồng ý** hoặc **Yêu cầu sửa** (ghi ý kiến). Yêu cầu sửa trả bản về người soạn; sửa xong gửi lại, mọi người Kiểm soát cho ý kiến lại. Bản gửi lại có mục **Thay đổi** chỉ rõ chỗ đã sửa so với lần gửi trước (chữ bỏ gạch ngang, chữ thêm nền xanh).
4. Khi mọi người Kiểm soát đồng ý, **Giám đốc** bấm **Phê duyệt và cấp mã** (hoặc **Trả về để sửa**). Trước lúc này người soạn có thể **Rút về để sửa** bất cứ lúc nào.
5. Người quản lý tài liệu: **In bản đã duyệt để ký** → In / Lưu PDF → lấy chữ ký. Phát hiện sai khi in: **Trả về dự thảo** (giữ mã, duyệt lại).
6. **Ban hành**: nhập ngày ban hành (không sau hôm nay), ngày hiệu lực ghi trên bản ký (có thể là ngày sau), tải bản scan PDF. Hạn soát xét tự tính 2 năm.
7. Sửa nội dung: **Soạn lần ban hành mới** (giữ mã, tăng lần ban hành, duyệt lại); lần cũ vẫn hiệu lực đến ngày hiệu lực của lần mới. Không dùng nữa: **Thu hồi** (có hiệu lực ngay).

Các thao tác không hoàn tác được đều hỏi lại trước khi làm. Trang soạn tự giữ nội dung chưa lưu trong tab: lỡ lưu không được (mất mạng, hết phiên), mở lại trang bấm **Khôi phục nội dung** rồi **Lưu nháp**.

Xem tài liệu đã có: danh sách **Tài liệu theo phòng ban** (tìm theo mã hoặc tên, có dấu hay không dấu đều được) → nút **Xem** (mở bản đang áp dụng: bản in hoặc bản đã ký) hoặc **Chi tiết** (thông tin, các lần ban hành, thay đổi, lịch sử trình duyệt, tệp).

Khi in: chọn khổ A4 (quy trình in ngang, quy định/hướng dẫn in dọc) và bỏ chọn "Đầu trang và chân trang" của trình duyệt. Tài liệu giấy đã ban hành trước đây: **Đăng ký tài liệu đã có**. Chi tiết: [PROCESS_DOCUMENTS.md](PROCESS_DOCUMENTS.md).

## 7. Tài khoản và quản trị (Admin)
| Việc | Cách làm |
|---|---|
| Thêm nhân viên, phân quyền | Quản trị hệ thống → **Tài khoản & phân quyền** → Thêm nhân viên; tích chức năng và kho được dùng. |
| Nhân viên nghỉ / mất máy | Sửa nhân viên → **Đăng xuất khỏi mọi thiết bị**; bỏ kích hoạt tài khoản nếu nghỉ. |
| Mở khóa đăng nhập sai mật khẩu | Biểu tượng ổ khóa đỏ cạnh tên Admin, hoặc Quản trị → Khóa đăng nhập → **Mở khóa các dòng đã chọn**. |
| Mở khóa quét mặt / đặt lại khuôn mặt / tạm cho dùng mật khẩu 24 giờ | Quản trị (`/admin/`) → **Khuôn mặt đã đăng ký** → chọn người → chọn thao tác. |
| Cho người chưa đăng ký hoặc máy không có camera dùng mật khẩu tạm | Quản trị (`/admin/`) → **Miễn quét khuôn mặt tạm thời** → Thêm → chọn tài khoản, hạn (mặc định 24 giờ), lý do. |
| Thu hồi một máy đã đăng ký khuôn mặt | Quản trị → **Thiết bị quét khuôn mặt** → Thu hồi. |
| Xem nhật ký quét khuôn mặt | Quản trị → **Nhật ký quét khuôn mặt** (ai, lúc nào, máy nào, độ giống, lý do từ chối). |
| Thiết bị của chính mình | Quản trị hệ thống → **Thiết bị đang đăng nhập** → đăng xuất từ xa. |
| Xem ai đã làm gì trong phần mềm | Quản trị hệ thống → **Nhật ký hoạt động**: lọc theo người, nhóm thao tác, kết quả, ngày; bấm vào mã phiếu/đơn để mở; **Xuất CSV**. Ghi đăng nhập, đăng nhập sai, mọi thao tác thêm/sửa/duyệt/hủy, tải/xuất dữ liệu; không ghi mật khẩu, nội dung tin nhắn. Không ai sửa hay xóa được nhật ký. |
| Xem dung lượng database / Neon | Quản trị hệ thống → **Dung lượng & báo cáo** → **Kiểm tra dung lượng**. Thanh pin cho biết dự án đã dùng bao nhiêu trong 1 GB (xanh < 70 %, vàng ≥ 70 %, đỏ ≥ 90 %). Mục **Tổng dung lượng Neon** liệt kê mọi dự án trong tài khoản so với 20 GB (cần nối khóa Neon, xem tài liệu việc chờ chủ phần mềm). Không xóa dữ liệu nào. |

### Công tắc khẩn cấp (chỉ người có quyền Render)
Render → dịch vụ `kiemsoatnoibolemon` → Environment:
- `FACE_LOGIN_ENABLED=0`: tắt bắt buộc quét mặt ngay (đăng nhập bằng mật khẩu như trước).
- `APP_LOCK_AWAY_SECONDS` (mặc định 5 giây), `APP_LOCK_IDLE_SECONDS` (300 giây): đổi thời gian khóa.
- `APP_LOCK_ENABLED=0`: tắt hẳn việc khóa phiên.
Lưu → Render tự chạy lại sau vài phút.

## 8. Bảo mật đã có
- Khuôn mặt: thiết bị có khóa riêng không chép ra được; so khớp chặt trên nhiều khung hình; phải giống chính chủ hơn mọi tài khoản khác; chặn ảnh tĩnh đưa vào thay camera; máy mới phải có mật khẩu; mẫu khuôn mặt mã hóa; nhật ký mọi lần quét.
- Mật khẩu: không cho trình duyệt tự điền; sai 5 lần khóa chờ Admin.
- Phiên: đóng app là hết; rời 5 giây phải quét lại; tối đa 12 giờ.
- Quyền: theo chức năng và theo kho; AI chỉ đọc trong phạm vi quyền.
- Giới hạn: quét một lần nhìn thẳng (theo yêu cầu 01/12/2026) nhanh hơn nhưng không còn bước quay đầu chống ảnh in; người cầm được máy đã đăng ký của bạn và có ảnh chân dung rõ của bạn có thể thử lừa. Camera thường không đo chiều sâu như Face ID của iPhone; người sinh đôi giống hệt có thể chưa phân biệt được.
