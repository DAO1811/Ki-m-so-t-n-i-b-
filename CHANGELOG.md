# Nhật ký phiên bản

Mỗi lần phát hành ghi: phiên bản, ngày, nội dung thay đổi bằng tiếng Việt dễ hiểu và nhãn bản thử đã được chủ phần mềm duyệt. Quy trình ở [docs/RELEASE_PROCESS.md](docs/RELEASE_PROCESS.md).

## v135 – 24/12/2026 (phát hành gộp v132, v133, v134)

Đã phát hành lên bản chính lúc 22:33 ngày 24/12/2026 (giờ Việt Nam), commit `239b955`, đúng bản thử `v135-thu3` chủ phần mềm đã thử. Chủ phần mềm trả lời **"Phát hành đi"** ngày 24/12/2026 cho câu hỏi đồng ý phát hành `v135-thu3`. Nội dung: các mục v134 (phân hệ Quy trình & tài liệu), v133, v132 dưới đây. Database: thêm 8 bảng `workflows_*` (trống, không nạp dữ liệu mẫu trên bản chính) và đổi danh sách nhóm của nhật ký hoạt động (`activity_log.0002`, không đổi dữ liệu); không xóa hay đổi dữ liệu đang dùng. Nhánh khôi phục Neon tạo ngay trước khi phát hành: `khoi-phuc-truoc-v135-20261224`. Kiểm tra sau phát hành: Render chạy đủ migration, không lỗi, trang đăng nhập trả 200; database bản chính có đủ bảng mới, 4 tài khoản giữ nguyên.

## v134 – 19/12/2026

Theo yêu cầu của chủ phần mềm ngày 18/12/2026: "quản lý và tạo quy trình trên phần mềm này sau đó in ra cho sếp ký", "có phần quản lý tài liệu quy trình, hướng dẫn, quy định theo từng phòng ban", "làm phần này tuyệt đối không ảnh hưởng đến các chức năng khác"; chọn "Xem tất cả phòng ban" và "Soạn trên phần mềm" (cả Quy định, Hướng dẫn). Phân hệ mới có bảng dữ liệu và vai trò riêng; không đổi dữ liệu, quyền hay luồng nghiệp vụ của phân hệ khác. Xây trên v132, v133 (chưa phát hành). Bản thử mang nhãn `v135-thu`; chủ phần mềm báo chưa đạt ngày 19/12/2026 ("nếu chưa duyệt chưa qua các tài khoản soát xét chấp nhận thì chưa cấp mã và phải cho sửa lại trước khi giám đốc duyệt", "các trường đã có thông tin phải cho chọn không cho nhập", ô biểu mẫu chưa đúng, "các quy trình đã có không thấy chỗ mở xem"); đã sửa ở `v135-thu2`. Ngày 22/12/2026 chủ phần mềm yêu cầu rà soát lại toàn bộ `v135-thu` ("còn lỗi hay logic chưa đúng hoặc cần thiết kế lại", "chức năng phần mềm hoạt động tuyệt đối không được sai"); các điểm sửa ở `v135-thu3` (mục dưới).

### Quy trình & tài liệu theo phòng ban (menu **Quy trình**)
- Soạn **Quy trình (SOP)** đúng biểu mẫu HD-RISKC-001-BM01 (thông tin kiểm soát, mục đích, phạm vi, thuật ngữ, các bước với người thực hiện/thời gian/biểu mẫu, biểu mẫu kèm theo, kiểm soát sửa đổi); soạn **Quy định (QĐ)** và **Hướng dẫn (HD)** theo mẫu QĐ-RISKC-001 (thông tin kiểm soát và các mục tự đánh số).
- Trước khi gửi trình duyệt, phần mềm tự kiểm tra các mục bắt buộc theo HD-RISKC-001 và chỉ rõ mục còn thiếu.
- **Kiểm soát → Phê duyệt trên phần mềm**: người soạn chọn người ký từ tài khoản (Soạn thảo, tối đa 8 người Kiểm soát, Giám đốc Phê duyệt; chức vụ lấy theo hồ sơ nhân viên). Từng người Kiểm soát bấm Đồng ý hoặc Yêu cầu sửa (ghi ý kiến); khi tất cả đồng ý, Giám đốc phê duyệt. Trước khi Giám đốc phê duyệt, bản luôn trả về hoặc rút về để sửa được; gửi lại thì mọi người Kiểm soát cho ý kiến lại. Lịch sử trình duyệt ghi đủ ai làm gì, lúc nào, ý kiến gì.
- **Chỉ cấp mã khi Giám đốc phê duyệt**, theo QĐ-RISKC-001 (`SOP/QĐ/HD-<mã phòng ban>-<số>`, biểu mẫu `-BM01`…): số tự tăng theo phòng ban, không trùng, không dùng lại số đã hủy hoặc thu hồi.
- **Chọn trong danh sách thay vì gõ**: phòng ban, người thực hiện/đơn vị tiếp nhận của từng bước, biểu mẫu sử dụng, hình thức lưu trữ, tài liệu áp dụng cùng; máy chủ từ chối giá trị không có trong danh sách.
- **Chỗ mở xem**: mỗi tài liệu trong danh sách có nút Xem (bản in hoặc bản đã ký, mở tab mới) và Chi tiết; đầu trang Quy trình có mục "Việc chờ bạn" (chờ Kiểm soát, chờ Phê duyệt, cần sửa, chờ in ký và ban hành).
- In A4 để ký: quy trình in ngang đúng cỡ ô, khoảng cách của tệp Word BM01; quy định/hướng dẫn in dọc như QĐ-RISKC-001 (bảng có nền tiêu đề, dòng xen màu); mỗi trang lặp khung đầu (logo, tên, mã, lần ban hành, ngày hiệu lực), có bảng ký Soạn thảo/Kiểm soát/Phê duyệt và số trang. Bản chưa duyệt in kèm chữ chìm "BẢN DỰ THẢO" hoặc "BẢN TRÌNH DUYỆT", lần ban hành đã bị thay thế in kèm "HẾT HIỆU LỰC".
- Ban hành kèm bản ký PDF (bản chính lưu vào Google Drive đã kết nối, thư mục QuyTrinhTaiLieu → phòng ban → tài liệu), soạn lần ban hành mới khi sửa đổi, thu hồi, hạn soát xét 2 năm; đăng ký tài liệu giấy đã ban hành trước đây.
- Vai trò riêng của phân hệ: **Xem tài liệu** (tài liệu đang/hết hiệu lực của mọi phòng ban; được chọn làm người Kiểm soát), **Soạn thảo** (phòng ban được giao), **Quản lý tài liệu** (in ký, ban hành, phòng ban, thành viên; chỉ Admin giao vai trò này), đánh dấu **Được phê duyệt tài liệu** cho Giám đốc (chỉ Admin); Admin toàn quyền. Vai trò Quy trình không cho thêm quyền kho hay phân hệ khác.

### Rà soát lại toàn phân hệ (`v135-thu3`)
- **Thay đổi cho người duyệt**: trang tài liệu có mục **Thay đổi**: người Kiểm soát/Phê duyệt thấy đúng những chỗ người soạn đã sửa **so với lần gửi trước** (chữ bỏ gạch ngang, chữ thêm nền xanh; bước, biểu mẫu, người ký thêm/bỏ/sửa từng ô) và **so với lần ban hành trước** khi soạn lần ban hành mới. Mỗi lần gửi trình duyệt phần mềm lưu lại nội dung đã gửi (migration `workflows.0004`, chỉ thêm một cột).
- **Ngày hiệu lực sau ngày ban hành**: lần ban hành mới có ngày hiệu lực sau hôm nay thì đến ngày đó lần cũ vẫn **Đang hiệu lực** (danh sách, nút Xem, bản in); lần mới ghi "Hiệu lực từ dd/mm/yyyy". Trước đây lần cũ bị coi là hết hiệu lực ngay khi bấm Ban hành.
- **Kiểm tra ngày**: Ngày ban hành không được sau hôm nay (chỉ ban hành khi đã ký xong) và không trước ngày ban hành lần trước; Thu hồi có hiệu lực ngay, ngày hết hiệu lực không sau hôm nay và không trước ngày hiệu lực. Ô ngày chặn sẵn trên trình duyệt.
- **Không mất nội dung đang soạn**: hai người cùng sửa một bản thì người lưu sau được báo, nội dung đã gõ vẫn còn trên trang (không ghi đè của người kia); lỡ tải lại trang, lưu không được (mất mạng, hết phiên) hoặc rời trang rồi quay lại trong cùng tab, trang soạn đề nghị khôi phục nội dung chưa lưu (bản sao chỉ nằm trong tab đó, đóng tab là mất).
- **Thao tác không làm lại được phải xác nhận** (phê duyệt, yêu cầu sửa, trả về, rút về, ban hành, hủy, thu hồi, mở lần ban hành mới, xóa tệp, bỏ thành viên); mỗi nút chỉ gửi một lần khi bấm nhanh hai lần; ý kiến "Yêu cầu sửa"/"Trả về" bắt buộc ngay trên trang.
- **Báo rõ khi không còn quyền**: bấm nút trên trang cũ khi quyền đã đổi thì quay về trang tài liệu với thông báo, không còn trang lỗi 403; nút Hủy chỉ hiện với người được hủy.
- **Việc chờ bạn** thêm "Bản dự thảo bạn đang soạn (chưa gửi)" (cả bản do bạn tạo có người ký ghi tay từ `v135-thu`) và, với người quản lý tài liệu, "Đã ban hành – chưa tải bản đã ký".
- Tìm tài liệu **không cần gõ dấu** ("kiem ke", "qd-riskc"); cột tên tài liệu rộng hơn trên màn hình lớn; hạn soát xét ghi rõ tính theo lần ban hành nào.
- Bản thử thêm dữ liệu mẫu "Quy trình kiểm kê kho định kỳ" (Kiểm soát đã yêu cầu sửa, người soạn sửa và gửi lại) để xem mục Thay đổi.

### Điểm nối với phần dùng chung (nhỏ, có kiểm thử bảo vệ)
- Menu Quy trình hiện cho thành viên phân hệ và Admin (trước đây là trang chuẩn bị chỉ Admin thấy); Quản lý nhân sự vẫn là trang chuẩn bị chỉ Admin thấy.
- Nhật ký hoạt động thêm nhóm "Quy trình & tài liệu"; Drive thêm nhánh thư mục QuyTrinhTaiLieu; bản thử tự nạp dữ liệu mẫu phân hệ một lần (`start.sh`, chỉ bản thử).
- Quyền và lưu tệp đi qua cửa chung `core/permissions.py`, `core/files.py` như các phân hệ khác (v133).

### Kiểm chứng
- Kiểm thử của phân hệ (`workflows/tests/`, 92 kiểm thử ở `v135-thu3`) và `inventory/test_module_navigation.py`: đánh số mã chỉ khi phê duyệt, Kiểm soát/Phê duyệt (đồng ý, yêu cầu sửa, rút về, trả về sau phê duyệt, người không đủ quyền), chọn trong danh sách, tự kiểm tra theo HD-RISKC-001, quyền từng vai trò, chặn địa chỉ lạ, bản in, tệp Word có macro bị từ chối, thư mục Drive, nhật ký, dữ liệu mẫu chỉ ở bản thử, nâng cấp dữ liệu từ `v135-thu`, mã trạng thái các trang phân hệ khác không đổi trước/sau khi cấp vai trò Quy trình; `v135-thu3` thêm: hiệu lực theo ngày, kiểm tra ngày, lưu đè, khôi phục, xác nhận, quyền, so sánh thay đổi. Toàn bộ kiểm thử đạt (`v135-thu2`: 798/798; `v135-thu3`: 823/823, [docs/nghiem-thu/v135-thu3.md](docs/nghiem-thu/v135-thu3.md)).
- Chạy thử trên máy (database thử riêng dựng từ dữ liệu `v135-thu` rồi nâng cấp, tài khoản thử): Kiểm soát yêu cầu sửa, người soạn sửa và gửi lại, Kiểm soát đồng ý, Giám đốc phê duyệt và cấp mã, in, người ngoài phân hệ bị chặn. Chi tiết: [docs/nghiem-thu/v135-thu2.md](docs/nghiem-thu/v135-thu2.md) (bảng `v135-thu` cũ: [docs/nghiem-thu/v135-thu.md](docs/nghiem-thu/v135-thu.md)).

## v133 – 06/12/2026

Theo yêu cầu của chủ phần mềm ngày 06/12/2026: "đồng ý làm 4 cái", "kiểm tra dư thừa loại bỏ luôn nhưng không được thay đổi chức năng và lỗi phần mềm"; giữ nguyên khóa đăng nhập theo mạng 20 lần/15 phút. Chỉ sắp xếp lại bên trong và thêm kiểm thử: không đổi database, giao diện, quyền hay luồng nghiệp vụ. Xây trên v132 (chưa phát hành). Bản thử từ nay mang nhãn `v134-thu`.

### Kiểm thử mọi trang theo quyền
- Kiểm thử mới mở **tất cả các trang** của phần mềm (xem và gửi) bằng tài khoản không được cấp quyền nào: chỉ các trang cá nhân (đổi mật khẩu, passkey, thiết bị đăng nhập, màn hình khóa), trang chủ và phần xem hồ sơ sai lệch (mọi nhân viên được xem theo quy tắc cũ) được mở. Trang mới thêm mà quên chặn quyền sẽ làm kiểm thử báo lỗi (`config/test_page_access.py`).
- Kết quả rà hiện tại: không trang nghiệp vụ nào bị hở.

### Tách phần nền khỏi phân hệ Kho, bước 1: cửa chung
- Phân quyền, cấp duyệt và lưu tệp (database/Google Drive) vẫn nằm trong phân hệ Kho, nhưng Nhắn tin, Sai lệch, Trợ lý AI, Cho thuê đồ, trang tài khoản và trang quản trị giờ gọi qua cửa chung `core/permissions.py`, `core/files.py` thay vì gọi thẳng vào Kho. Cửa chung chuyển nguyên lời gọi sang mã cũ nên kết quả không đổi.
- Các bước sau sẽ dời phần nền ra khỏi Kho mà chỉ phải sửa hai tệp cửa chung. Kiểm thử mới chặn việc gọi thẳng vào Kho cho các phần này và so kết quả cửa chung với mã cũ (`config/test_shared_entry_points.py`).

### Loại bỏ phần dư thừa
- Rà toàn bộ mã Python, trang giao diện và tệp tĩnh: không có hàm, trang hay tệp nào không dùng (các mục công cụ báo đều được dùng trong giao diện hoặc do Django tự gọi).
- Gỡ `render.yaml` và `build.sh`: cách triển khai cũ không dùng Docker; bản chính và bản thử chạy bằng `Dockerfile`, Blueprint cũ "admin" chỉ đọc nhánh `preview/dhd-live-test`. Sửa README và tài liệu triển khai cho khớp.

### Kiểm chứng
- 6 kiểm thử mới; toàn bộ 730 kiểm thử đạt.
- Chạy thử trên máy (database thử, tài khoản thử): nhắn tin, Trợ lý AI, kiểm kê QR, giữ phiên, mở khóa vẫn chạy như v132; 16 trang chính mở bằng `thu_admin` và `thu_nguoilap` cho kết quả (mở được / bị chặn / chuyển trang) giống hệt v132 ở cả 32 lượt.

## v132 – 05/12/2026

Theo yêu cầu của chủ phần mềm ngày 05/12/2026: sửa trang để mở trước khi đăng nhập lại, rồi "đồng ý 2 việc trên" (tên tệp giao diện đổi theo phiên bản; thông báo lỗi báo đúng lý do). Không đổi database, quyền, địa chỉ hay luồng nghiệp vụ. Bản thử từ nay mang nhãn `v133-thu`.

### Trang để mở trước khi đăng nhập lại
- Nguyên nhân: mỗi lần đăng nhập, phần mềm cấp mã bảo mật mới cho mọi tab. Trang mở từ trước vẫn gửi mã cũ ghi sẵn trong trang nên bị từ chối (ví dụ để mở trang Nhắn tin, đăng nhập lại ở tab khác, quay lại tab cũ bấm gửi). Người dùng thấy thông báo sai lý do: "Máy chủ chưa phản hồi", "Quyền dùng trợ lý đã thay đổi", "Quyền trò chuyện AI đã thay đổi", "Không nhận được phản hồi hợp lệ"; mở khóa màn hình bằng mật khẩu không được.
- Sửa: Nhắn tin, Trợ lý AI, Trò chuyện AI, quét kiểm kê, khóa màn hình (giữ phiên, mở khóa bằng mật khẩu/passkey) và chọn thư mục Drive luôn dùng mã bảo mật mới nhất trình duyệt đang giữ, như khung quét khuôn mặt từ v131 (`static/chat.js`, `assistant.js`, `assistant-cloud.js`, `app-lock.js`, `passkeys.js`, `stocktake.js`, `drive-picker.js`). Tab cũ gửi được bình thường, không cần tải lại.

### Tên tệp giao diện đổi theo phiên bản
- Trước đây tên tệp giao diện (JS, CSS, phông chữ) không đổi giữa các phiên bản, nên sau khi cập nhật, trình duyệt có thể vẫn dùng bản cũ đã lưu và chạy lẫn mã cũ với máy chủ mới.
- Từ v132 tên tệp kèm dấu nội dung (ví dụ `chat.3f9a1c2b7d10.js`): tệp nào thay đổi thì có tên mới nên máy người dùng tải ngay bản mới; tệp không đổi vẫn dùng bản đã lưu. Các tệp gọi lẫn nhau (Trợ lý AI, khung quét khuôn mặt) cũng trỏ tới đúng bản mới. Tên cũ vẫn giữ để các đường dẫn ghi sẵn trong mã (biểu tượng cảm xúc, bộ nhận diện khuôn mặt) chạy như trước (`config/static_storage.py`).

### Thông báo lỗi báo đúng lý do
- Trước đây khi thiếu quyền, máy chủ trả trang "Chưa có quyền truy cập" giống hệt khi trang đã cũ, nên các chức năng trên trang phải đoán lý do.
- Từ v132, khi chức năng trên trang (nhắn tin, Trợ lý AI, kiểm kê…) bị từ chối vì thiếu quyền, máy chủ trả kèm đúng lý do (ví dụ "Bạn chưa được admin cấp quyền cho mục hoặc thao tác này.", "Chỉ quản trị viên được xem nhật ký hoạt động.") và trang hiện đúng câu đó. Mở trang bình thường khi thiếu quyền vẫn thấy trang "Chưa có quyền truy cập" như cũ (`config/errors.py`).
- Trang đã cũ thì báo "Trang đã cũ…" kèm việc cần làm: Nhắn tin nhắc sao chép nội dung đang soạn rồi tải lại trang (và không còn dừng cuộc gọi với lý do "quyền hoặc thành viên đã thay đổi"); Trợ lý AI và Trò chuyện AI "tải lại trang rồi hỏi lại"; kiểm kê báo lượt đếm chưa được ghi; chọn thư mục Drive "tải lại trang rồi chọn lại thư mục".

### Kiểm chứng
- 20 kiểm thử mới: `config/test_old_tab_token.py` (8: tab cũ gửi mã cũ bị từ chối, gửi mã mới nhất được nhận ở từng chức năng; mọi tệp có dùng mã bảo mật đều đọc mã mới nhất trước), `config/test_static_storage.py` (7: đóng gói thật bằng cách của bản chính rồi kiểm tra mọi tệp mà trang dùng đều có tên mới, trang và các tệp gọi nhau trỏ đúng tên mới, ngoài đường dẫn không thay đổi nội dung nào), `config/test_refusal_reasons.py` (5: lý do thiếu quyền tới đúng chức năng trên trang, trang mở bình thường giữ trang báo cũ, trang đã cũ vẫn nhận ra được). Toàn bộ kiểm thử cũ đạt.
- Chạy thử trên máy (database thử, tài khoản thử `thu_nguoilap`): bản v131 bị từ chối ở cả 6 tình huống nhắn tin, Trợ lý AI, Trò chuyện AI, quét kiểm kê, giữ phiên, mở khóa bằng mật khẩu; bản `v132-thu-local-f2c7c95` cả 6 đều được nhận (tin đã gửi, trợ lý trả lời, kiểm kê cộng 1, màn hình khóa mở) và trang tải các tệp giao diện tên mới. Trò chuyện AI chỉ dùng câu trả lời giả lập trên máy, không gọi Groq. Chọn thư mục Drive chỉ kiểm bằng kiểm thử tự động vì cần kết nối Google thật.

## v131 – 17/12/2026

Sửa gấp theo yêu cầu của chủ phần mềm ngày 03/12/2026: "kiểm tra gấp lại chức năng đăng nhập bằng faceid đang bị lỗi", "làm thật kỹ rồi đóng gói lại". Không đổi database, không đổi cách nhận diện, ngưỡng so khớp hay chống giả mạo khuôn mặt; chỉ sửa trang đăng nhập (`login_guard/views.py`, chỉ khi mở trang) và cách khung quét xử lý câu trả lời của máy chủ (`static/face/scan.js`). Bản thử từ nay mang nhãn `v132-thu`.

### Nguyên nhân (đối chiếu nhật ký bản chính)
- 03/12 13:58–14:02 (và 01/12 15:53): phần mềm được mở ở **trang đăng nhập trong khi phiên đăng nhập vẫn còn** (biểu tượng app hoặc dấu trang lưu ở trang đăng nhập, tab cũ, nút Quay lại). Khung quét tự chạy và máy chủ trả "Bạn đã đăng nhập." 19 lần liên tiếp; bấm "Quét lại" bao nhiêu lần cũng vậy. Lỗi có từ v125, không do v130.
- Tab đăng nhập để mở, rồi đăng nhập ở tab khác: mã bảo mật của tab cũ hết hiệu lực, khung quét chỉ báo "Chưa xác minh được. Vui lòng thử lại." mãi.
- Màn hình quét khuôn mặt để mở khi phiên đã hết (đăng xuất ở tab khác, hết hạn): báo "Phiên đăng nhập đã hết. Hãy đăng nhập lại." và nút "Quét lại" không có tác dụng (01/12 12:02).

### Sửa
- Đang đăng nhập mà mở trang đăng nhập: **vào thẳng phần mềm** (hoặc trang đang cần mở). Khóa ứng dụng và bước quét khuôn mặt vẫn áp dụng như cũ; không chuyển về trang đăng nhập/khóa/quét mặt hay sang trang web khác.
- Khung quét luôn dùng mã bảo mật mới nhất, nên tab cũ vẫn gửi được; máy chủ báo "Bạn đã đăng nhập" thì tự mở phần mềm thay vì báo lỗi.
- Phiên đã hết khi đang ở màn hình quét: tự mở trang đăng nhập; đăng nhập xong quay lại đúng bước đang dở.
- Trang quá cũ (mất mã bảo mật): tự mở lại trang một lần rồi quét tiếp; nếu trong 1 phút vẫn lỗi thì báo "Trang đã cũ. Vui lòng tải lại trang rồi quét lại." (không lặp vô hạn, không gửi lại mật khẩu đã nhập).
- Gửi mật khẩu từ trang đăng nhập vẫn như trước (kể cả đăng nhập tài khoản khác, khóa sau 5 lần sai).

### Kiểm chứng
- 10 kiểm thử mới: 7 cho trang đăng nhập khi đang đăng nhập (5 kiểm thử hỏng trên mã v130 đúng lỗi, đạt trên mã mới; 2 kiểm thử xác nhận phần không đổi), 3 cho câu trả lời của máy chủ mà khung quét dựa vào (409 kèm trang chuyển tới, 401 khi phiên hết, mã bảo mật cũ/mới). Toàn bộ kiểm thử cũ đạt.
- Chạy thử trên máy (database thử, tài khoản thử, camera giả của Chromium, giao diện điện thoại): bản v130 tái hiện đủ 4 tình huống kẹt; bản v131-thu cả 4 tình huống đều vào phần mềm hoặc về trang đăng nhập rồi quay lại đúng chỗ. Quét bình thường không đổi (máy chủ nhận đủ yêu cầu quét; ảnh tĩnh vẫn bị từ chối).

## v130 – 03/12/2026

Theo yêu cầu của chủ phần mềm ngày 03/12/2026: "phần sản phẩm thêm phần hình ảnh cho sản phẩm và size sản phẩm cho chọn từ S đến XXXL" và "phần ảnh này lưu lên folder Drive đã kết nối". Chỉ thay đổi phân hệ Cho thuê đồ (bảng mới `rental_design`, `rental_designphoto`; bảng `rental_item` thêm cột mẫu) và thêm một nhánh nhỏ trong `inventory/drive.py` để tạo thư mục "Cho thuê đồ" trên Drive; cách lưu tệp của kho, sai lệch, nhắn tin giữ nguyên. Bản chính chưa có dữ liệu cho thuê nên không phải chuyển dữ liệu (đồ cũ nếu có tự thành mẫu một size). Bản thử từ nay mang nhãn `v131-thu`.

### Mẫu đồ nhiều size (S đến XXXL)
- **Kho đồ → Thêm mẫu đồ**: nhập mã, tên, loại, màu, giá thuê/bộ, tiền thế chân/bộ một lần cho cả mẫu, rồi số bộ của từng size **S, M, L, XL, XXL, XXXL** (để trống = không có size đó).
- Mỗi size có số bộ, lịch thuê và thẻ kho riêng (mã tự đặt, ví dụ `AD-DO-M`); khách đặt size nào thì giữ bộ của size đó.
- Trang mẫu: ảnh, bảng các size (tổng, sẵn sàng, đang thuê, chờ giặt, hỏng, đã giữ), thêm size mới. Sửa mẫu (tên, giá, trạng thái) áp dụng cho mọi size và cho đơn tạo sau; đơn đã tạo giữ giá đã thỏa thuận.
- Kho đồ gom theo mẫu: ảnh đại diện, tổng của mẫu và từng dòng size bên dưới. Form tạo đơn chọn "Tên mẫu · size" (nhóm theo mẫu) kèm ảnh nhỏ; báo cáo "đồ cho thuê nhiều nhất" cộng theo mẫu.

### Ảnh mẫu, lưu vào Google Drive đã kết nối
- Mỗi mẫu tối đa 8 ảnh (JPG, PNG, WebP; tối đa 8 MB mỗi ảnh); chọn nhiều ảnh một lần, chụp thẳng bằng điện thoại được, xem trước trước khi lưu.
- Ảnh được thu nhỏ (cạnh dài 1600 px), xoay đúng chiều, xóa thông tin vị trí rồi lưu vào thư mục Drive đã kết nối: **Database phần mềm KSNB → Cho thuê đồ → "mã · tên mẫu"**. Database chỉ giữ mã tham chiếu, không chứa ảnh; ảnh nhỏ để hiển thị được giữ tạm trên máy chủ cho nhanh.
- Ảnh đầu tiên là ảnh đại diện (đổi được), hiện ở Kho đồ, form tạo đơn, trang đơn thuê và trang đặt cọc của khách (khách chỉ xem được ảnh các mẫu trong đơn của mình).
- Gỡ ảnh chỉ gỡ khỏi mẫu; tệp gốc vẫn giữ trong Drive để đối chiếu. Một ảnh tải hai lần chỉ lưu một lần. Ảnh lỗi hoặc Drive tạm lỗi không làm mất mẫu, chỉ ảnh đó cần chọn lại.
- Quyền: nhân viên cho thuê xem ảnh; quản lý thêm mẫu, thêm size, thêm/gỡ ảnh. Nhật ký hoạt động ghi các thao tác này.
- Bản thử online không nối Drive (quy tắc không dùng Drive thật để thử) nên không lưu ảnh; trang ghi rõ điều này. Ảnh minh họa gửi chủ phần mềm chụp từ bản chạy thử trên máy với ảnh thử.

### Sửa thêm
- Trên điện thoại, trang mẫu, thẻ kho size và trang đơn thuê không còn bị tràn ngang (lỗi trang đơn thuê và thẻ kho có từ v129).
- Bảng Kho đồ khi chọn khoảng ngày vừa màn hình laptop 1280 px (cột "Trống" không bị che).

## v129 – 03/12/2026

Theo yêu cầu của chủ phần mềm: "kiểm tra tính logic và tồn kho quần áo đâu? nhiều chức năng phần này chưa hợp lý và nhìn vô rối". Chỉ thay đổi phân hệ Cho thuê đồ (bảng `rental_*` thêm cột và bảng thẻ kho; chưa có dữ liệu thật). Bản thử từ nay mang nhãn `v130-thu`.

### Sửa logic
- **Tính bộ trống theo ngày bận nhất**: trước đây cộng dồn mọi đơn trong khoảng ngày nên có lúc báo hết đồ dù vẫn còn bộ (ví dụ 2 bộ, đơn A dùng ngày 10–11, đơn B ngày 14–15: đơn C thuê 10–15 trước bị từ chối, nay nhận được).
- **Ngày giặt tính từ ngày trả thật**: trước đây trả xong là bộ đồ "trống" ngay; nay bộ trả về nằm ở "chờ giặt" đủ số ngày cài đặt mới cho thuê tiếp. Bộ trả trễ vẫn bị tính đang cho thuê tới khi trả.
- **Bộ hỏng, bộ mất trừ khỏi kho**: khi nhận lại đồ ghi từng dòng số bộ trả tốt / hỏng / mất; bộ hỏng chuyển "đang sửa" (không cho thuê), bộ mất bị trừ khỏi tổng số bộ, đều ghi thẻ kho. Bộ mất sau khi đã có khách cọc thì cảnh báo "thiếu bộ" và không cho giao đồ thiếu.
- **Tiền do phần mềm tính**: giao đồ chỉ chọn hình thức thu (tiền thuê còn lại + tiền thế chân tự tính); nhận lại đồ tự trừ phụ thu vào thế chân, tự hoàn phần còn lại hoặc báo khách trả thêm (có thể ghi nợ rồi tất toán sau).
- **Phí trễ hạn gợi ý**: số ngày trễ × % tiền thuê mỗi ngày (Cài đặt, mặc định 50 %); đền bù mất đồ tự điền bằng tiền thế chân của bộ mất; đều sửa được.
- Không tạo đơn với ngày lấy đồ trước hôm nay; tiền cọc để trống thì tự tính lại theo % khi sửa đơn đổi đồ/giá.

### Tồn kho quần áo (menu Kho đồ)
- Mỗi mẫu đồ: tổng bộ, sẵn sàng trong cửa hàng, khách đang thuê, chờ giặt, đang hỏng/sửa, đã giữ cho đơn tới; xem số bộ trống cho khoảng ngày bất kỳ; cảnh báo thiếu bộ.
- Thẻ kho từng mẫu: lịch sử nhập thêm, hỏng, sửa xong, mất, thanh lý (ai làm, lúc nào, sau đó còn bao nhiêu); lịch thuê từ hôm nay. Số bộ chỉ đổi qua thẻ kho (quản lý), không sửa tay.
- Form tạo đơn hiện "Còn trống x/y bộ" cho đúng ngày thuê (đỏ khi không đủ).

### Giao diện gọn hơn
- Trang đơn thuê theo 5 bước (chờ cọc → đã cọc → đang thuê → đã trả → hoàn tất); mỗi lúc chỉ một khung "Việc tiếp theo"; tiền của đơn và khách ở cột bên; sửa/hủy/gửi link gom vào "Thao tác khác".
- Menu: Hôm nay, Đơn thuê, Kho đồ, Khách thuê (+ Sổ quỹ, Báo cáo, Cài đặt cho quản lý). Trang Hôm nay có thêm tình trạng kho.

## v128 – 02/12/2026

Theo yêu cầu của chủ phần mềm ngày 02/12/2026: (1) "làm 1 cái nhật ký để ghi lại người dùng đã làm gì trong phần mềm"; (2) chức năng cho thuê quần áo: khách cọc giữ đồ (có thể online), ngày lấy đồ trả đủ tiền thuê và đặt tiền thế chân theo số bộ, giá thuê/thế chân không cố định, quản lý tiền rõ ràng, có báo cáo, mã nguồn làm riêng để sau này tách thành phần mềm riêng. Có thay đổi database: thêm bảng mới (`activity_log_*`, `rental_*`), không sửa bảng cũ. Nhánh khôi phục Neon: `khoi-phuc-truoc-v128-20261202`. Bản thử từ nay mang nhãn `v129-thu`.

### Nhật ký hoạt động (Quản trị hệ thống → Nhật ký hoạt động, chỉ Admin)
- Tự ghi: đăng nhập (mật khẩu / khuôn mặt / Face ID), đăng xuất, đăng nhập sai, mọi thao tác thêm/sửa/duyệt/hủy/xóa, tải tệp và xuất dữ liệu; kèm người làm, thời gian, đối tượng (mã phiếu, mã hàng, hồ sơ sai lệch, đơn thuê… bấm mở được), kết quả (thành công / chưa lưu / không thành công / bị chặn vì không có quyền), thiết bị và địa chỉ IP, thông báo phần mềm đã hiện cho người dùng.
- Không ghi mật khẩu (kể cả gõ nhầm mật khẩu vào ô tên đăng nhập), nội dung tin nhắn, câu hỏi AI, nội dung tệp; không ghi việc chỉ mở trang xem.
- Nhật ký chỉ được ghi thêm: phần mềm và cả database (trigger) chặn sửa/xóa. Xóa tài khoản nhân viên vẫn giữ lịch sử.
- Lọc theo người, nhóm thao tác, kết quả, khoảng ngày, tìm chữ; xuất CSV (tối đa 20.000 dòng). Ghi nhật ký lỗi cũng không làm hỏng thao tác của người dùng.

### Cho thuê đồ (phân hệ mới, thư mục riêng `rental/`)
- Danh mục đồ cho thuê (giá thuê và tiền thế chân gợi ý theo từng bộ, số bộ hiện có); khách thuê tự tạo theo số điện thoại.
- Đơn thuê: chọn nhiều bộ, sửa giá/thế chân theo thỏa thuận; cọc giữ đồ mặc định 50 % tiền thuê (đổi được); tiền thế chân = thế chân/bộ × số bộ.
- Cọc online miễn phí: trang riêng cho khách (link gửi qua Zalo/SMS) có mã VietQR tự điền số tiền và nội dung chuyển khoản; khách bấm "Tôi đã chuyển khoản", nhân viên kiểm tra ngân hàng rồi xác nhận. Không dùng cổng thanh toán trả phí.
- Quy trình: Chờ cọc → Đã cọc (giữ đồ, chống trùng lịch kể cả ngày giặt/chuẩn bị) → Giao đồ (thu đủ tiền thuê còn lại + tiền thế chân) → Nhận lại đồ (phụ thu trễ hạn/hư hỏng/mất đồ trừ vào thế chân, hoàn phần còn lại) → Hoàn tất; hủy đơn trước khi giao (cửa hàng quyết định hoàn bao nhiêu cọc).
- Sổ quỹ: mọi khoản tiền vào/ra ghi người thu/chi, thời điểm, tiền mặt hay chuyển khoản; không sửa/xóa, ghi nhầm thì quản lý "hủy dòng" kèm lý do (vẫn hiện, gạch ngang); chống bấm 2 lần.
- Báo cáo tách 3 con số: doanh thu (tiền thuê khi giao đồ + phụ thu + cọc giữ lại khi hủy), tiền thực thu/chi theo hình thức và theo ngày, tiền đang giữ hộ khách (cọc chưa lấy đồ, thế chân phải hoàn, khách còn nợ); đồ cho thuê nhiều nhất; xuất CSV; in phiếu thuê có chữ ký.
- Quyền: Admin dùng được ngay; nhân viên cần nhóm "Cho thuê đồ – nhân viên" (đơn, thu tiền, giao/nhận đồ) hoặc "Cho thuê đồ – quản lý" (thêm: danh mục đồ, hủy/hoàn tiền, sổ quỹ, báo cáo, cài đặt).

## v127 – 01/12/2026

Theo yêu cầu của chủ phần mềm chiều 01/12/2026: kiểm tra lại báo cáo dung lượng, thêm thanh kiểu pin thể hiện dung lượng đang dùng, báo cáo tổng dung lượng toàn Neon và tổng Neon cho dùng, tính cả dự án catte. Không có thay đổi database; chỉ trang **Quản trị hệ thống → Dung lượng & báo cáo** (chỉ Admin) thay đổi. Bản thử từ nay mang nhãn `v128-thu`.

### Trang Dung lượng & báo cáo lưu trữ
- **Thanh pin**: phần trăm đã dùng trên hạn mức 1 GB của dự án Neon, kèm "còn trống"; xanh dưới 70 %, vàng từ 70 %, đỏ từ 90 % (có cảnh báo).
- **Sửa số sai**: "Bản chụp nâng cấp" trước chỉ tính bản chụp của phân hệ kho (1,0 MB); nay tính đủ bản chụp của mọi phân hệ (6 bản, khoảng 3,9 MB trên bản chính).
- Tính cả các database hệ thống của Neon (postgres, template0, template1, khoảng 23 MB) vì Neon cũng tính phần này: số phần mềm tự đo nay lệch số của Neon khoảng 1 % (44,29 MB so với 44,90 MB ngày 01/12/2026).
- Hạn mức tính đúng 1.024 MB như Neon đặt cho dự án (giá trị cũ 1.000.000.000 byte sẽ làm phần "còn trống" của thanh pin thấp hơn thực tế khoảng 70 MB). Bản thử cũng hiện thanh pin (dự án `ksnb-thu`, 1 GB).
- Mục mới **Tổng dung lượng Neon (mọi dự án)**: khi nối khóa Neon (tùy chọn, `NEON_API_KEY` + `NEON_PROJECT_ID`), hiện từng dự án trong tài khoản Neon – kể cả phần mềm khác như catte-royal-online – tổng so với 20 GB, số nhánh/10. Phần mềm chỉ đọc (GET), giữ số 10 phút, không hiện khóa; bản thử luôn bỏ qua khóa Neon (như đã chặn Drive và email thật). Chưa nối khóa thì hiện cách nối. Tệp "Tải báo cáo dung lượng" kèm số của Neon khi có.

## v126 – 01/12/2026

Theo yêu cầu của chủ phần mềm chiều 01/12/2026: "quét 1 lần, không quét bên trái bên phải, chỉ quét trực diện nhưng phải chính xác".
- Đăng ký và đăng nhập chỉ cần **nhìn thẳng vào camera 1–2 giây** (đăng ký 8 khung, đăng nhập 5 khung). Bỏ bước xoay đầu/quay trái phải và bước nháy màu (dữ liệu thật: nháy màu từ chối oan chủ phần mềm lúc 12:02).
- So khớp chặt hơn: trung vị ≥ 0,55, thấp nhất ≥ 0,48, phải hơn mọi tài khoản khác ≥ 0,15 (lần quét thật của chủ phần mềm đạt 0,74; người khác trên ảnh thử ≤ 0,31).
- Chặn ảnh tĩnh đưa vào thay camera. Khóa thiết bị, mật khẩu cho máy mới, khóa sau 5 lần sai, nhật ký giữ nguyên.
- Khuôn mặt đã đăng ký trước đó dùng tiếp, không phải đăng ký lại.

## v125 – 01/12/2026

Theo yêu cầu của chủ phần mềm đêm 30/11/2026: phần mềm tự nhận diện khuôn mặt bằng camera (đăng ký như Apple, đăng nhập bằng khuôn mặt, rời quá 5 giây phải quét lại, không nhận nhầm), làm mới giao diện đẹp và hiện đại hơn mà không đổi cấu trúc, cập nhật thẳng lên bản chính với toàn quyền, không hỏi lại. Phát hành sáng 01/12/2026 (commit `eb447e3`) sau khi bản thử build và chạy không lỗi; bật quét mặt bằng `FACE_LOGIN_ENABLED=1`, `APP_LOCK_AWAY_SECONDS=5`. Nhánh khôi phục Neon: `khoi-phuc-truoc-v125-20261201`. Bản thử từ nay mang nhãn `v126-thu`.

### Đăng nhập bằng khuôn mặt (phân hệ mới `face_login`, bảng dữ liệu riêng)
- Lần đầu: mật khẩu rồi **đăng ký khuôn mặt như thiết lập Face ID** (nhìn thẳng, xoay đầu thành vòng tròn), có ô đồng ý lưu đặc trưng khuôn mặt.
- Từ lần sau trên máy đã đăng ký: chỉ cần nhìn vào camera. Máy mới: mật khẩu + khuôn mặt.
- Rời phần mềm quá 5 giây hoặc để yên 5 phút: quét khuôn mặt lại (mật khẩu không mở được khi đang bật quét mặt).
- Chống nhận nhầm/giả mạo: khóa riêng của từng máy (ký mỗi lần quét), ngưỡng so khớp chặt trên nhiều khung hình, phải giống chính chủ hơn mọi tài khoản khác, mỗi khuôn mặt một tài khoản, quay đầu theo hướng ngẫu nhiên + kiểm tra độ sâu 3D (chặn ảnh), nháy màu ngẫu nhiên (chặn video phát lại), sai 5 lần khóa chờ Admin, nhật ký mọi lần quét.
- Ảnh/video không rời khỏi máy; máy chủ chỉ nhận dãy số đặc trưng (lưu mã hóa AES-GCM) và tự quyết định.
- Bộ nhận diện miễn phí: YuNet + SFace (OpenCV, giấy phép MIT/Apache-2.0) chạy bằng onnxruntime-web; đối chiếu với OpenCV trên ảnh mẫu: độ giống ≥ 99,9 %.
- Admin: mở khóa quét mặt, đặt lại khuôn mặt, tạm cho dùng mật khẩu 24 giờ, thu hồi máy, xem nhật ký. Công tắc khẩn cấp `FACE_LOGIN_ENABLED=0`.

### Giao diện mới
- Phông chữ Be Vietnam Pro (thiết kế cho tiếng Việt, tự lưu trên máy chủ), chữ trong bảng to và rõ hơn.
- Thẻ bo tròn, bóng đổ nhẹ, thanh trên cùng trong mờ, menu bên có mục đang chọn phát sáng, nút có hiệu ứng nhấn, ô nhập có vòng sáng, dòng bảng sáng khi rê chuột, trang hiện ra mượt. Không đổi màn hình, menu hay các bước nghiệp vụ.

### Khác
- Tệp tĩnh được nén gzip (bộ nhận diện tải nhanh gấp ~3 lần).
- Báo cáo chức năng và hướng dẫn sử dụng tổng thể: [docs/HUONG_DAN_SU_DUNG.md](docs/HUONG_DAN_SU_DUNG.md).

## v124 – 24/11/2026

Theo yêu cầu của chủ phần mềm ngày 24/11/2026: "thoát ra khỏi phần mềm thì bắt đăng nhập lại, không cho lưu mật khẩu như các ngân hàng", "làm giống ACB". Áp dụng chỉ đạo ngày 23/11/2026 (hoàn thiện đăng nhập Face ID và cập nhật bản chính, toàn quyền, không cần hỏi lại). Mã lên bản chính lúc 16:23 giờ Việt Nam 24/11/2026 (commit `7fc9a44`, sau khi bản thử khởi động không lỗi); nhãn `v124` hiện trên bản chính từ 09:33 ngày 25/11/2026 (trong khoảng giữa, bản chính vẫn ghi `v123` dù đã chạy mã mới). Không có thay đổi database. Nhánh khôi phục Neon: `khoi-phuc-truoc-v124-20261124`. Bản thử từ nay mang nhãn `v125-thu`.

### Đăng nhập và phiên làm việc kiểu app ngân hàng (giống ACB)
- Màn hình đăng nhập mới: thiết bị đã dùng hiện "Xin chào, <họ tên>", chỉ hỏi mật khẩu; nút Face ID nằm cạnh nút Đăng nhập và tự hiện Face ID nếu thiết bị đã bật; có "Đăng nhập tài khoản khác" và "Quên mật khẩu? Liên hệ quản trị viên." Thiết bị chỉ nhớ tên tài khoản, không nhớ mật khẩu.
- Áp dụng cho **mọi tài khoản** (trước đây chỉ phiên Face ID): đóng trình duyệt/app là hết phiên; rời phần mềm quá 1 phút hoặc không thao tác 5 phút thì phải đăng nhập lại bằng Face ID hoặc mật khẩu; nội dung đang nhập dở vẫn giữ. Đang gọi nội bộ thì không khóa.
- Ô mật khẩu không mời trình duyệt lưu hay tự điền (`autocomplete="off"`).
- Sai mật khẩu khi đăng nhập lại tính chung luật 5 lần: nhân viên bị khóa tới khi Admin mở.
- Bật Face ID một chạm ngay trong lời mời sau khi đăng nhập bằng mật khẩu; hướng dẫn iPhone viết lại ("Lưu mã khóa?" → Tiếp tục, không cần vào Cài đặt).
- Thời gian khóa chỉnh được bằng biến môi trường `APP_LOCK_AWAY_SECONDS`, `APP_LOCK_IDLE_SECONDS`; tắt khẩn cấp bằng `APP_LOCK_ENABLED=0`.

### Sửa lỗi
- Màn hình khóa trong trang (có từ v123): nhập sai mật khẩu một lần thì nút gửi bị vô hiệu hóa luôn; nay nhập lại được.
- Mở khóa bằng Face ID không còn bị tính vào hạn mức 5 lần xác nhận mật khẩu mỗi phút; nhiều tab không cùng lúc hỏi Face ID.

## v123 – 23/11/2026

Phát hành theo chỉ đạo của chủ phần mềm ngày 23/11/2026: hoàn thiện phần đang dở và cập nhật bản chính, toàn quyền, không cần hỏi lại; ưu tiên đăng nhập Face ID. Đã lên bản chính (commit `37d9b0a`, 18:59 giờ Việt Nam 23/11/2026) sau khi chạy trên bản thử không lỗi. Nhánh khôi phục Neon: `khoi-phuc-truoc-v123-20261123`. Bản thử từ nay mang nhãn `v124-thu`.

### Đăng nhập bằng Face ID kiểu app ngân hàng
- Trang đăng nhập có "Đăng nhập bằng Face ID"; Face ID không được thì nhập mật khẩu; "Quên mật khẩu? Liên hệ quản trị viên."
- Sau khi đăng nhập bằng mật khẩu, iPhone được mời "Bật Face ID" — bật ngay, không phải nhập lại mật khẩu (trong 10 phút).
- Thiết bị đã bật Face ID: mở phần mềm là Face ID tự hiện ("Xin chào, …"), nhận diện xong vào thẳng; iPhone còn gợi ý tài khoản trên bàn phím.
- Phiên đăng nhập bằng Face ID tự khóa khi rời phần mềm hoặc không dùng quá 5 phút; mở lại bằng Face ID hoặc mật khẩu, nội dung đang nhập dở vẫn giữ. Phiên đăng nhập bằng mật khẩu không bị ảnh hưởng.
- Thêm được phần mềm vào Màn hình chính iPhone như một app (biểu tượng KSNB).


### Trợ lý AI v2
- Trò chuyện AI qua Groq Free tự tra cứu dữ liệu trong phần mềm theo đúng quyền của người hỏi: hàng hóa, tồn kho, thẻ kho, phiếu, việc chờ duyệt, kiểm kê, hàng cho mượn, sai lệch, hướng dẫn. Chỉ đọc; không tạo, sửa hay duyệt.
- Câu trả lời có số liệu kèm đường dẫn tới màn hình nguồn; khi đang tra cứu hiện "Đang tra cứu: …".
- Ghi nhật ký mỗi lần AI tra cứu (người hỏi, thời điểm, công cụ, số dòng); Admin xem trong Quản trị.
- Gỡ phần AI chạy trong trình duyệt (Qwen, khoảng 800 MB tải về), kho mã nhẹ đi khoảng 22 MB.
- Mỗi câu hỏi giữ dưới hạn mức 8.000 token/phút của Groq Free (ngừng tra cứu thêm khi đã dùng nhiều token). Cần Admin dán khóa `GROQ_API_KEY` trên Render thì trò chuyện AI mới chạy.

### Thiết bị đang đăng nhập (mục 4.3)
- Mỗi người xem các thiết bị đang đăng nhập tài khoản mình, đăng xuất từ xa từng thiết bị hoặc tất cả thiết bị khác.
- Admin đăng xuất một nhân viên khỏi mọi thiết bị ngay trong trang sửa nhân viên (khi nghỉ việc, mất máy).

### Quy trình và Nhân sự
- Hai mục chưa có nghiệp vụ chỉ hiện với Admin; nhân viên không còn thấy (câu 12).

## v122 – 15/11/2026

Đã phát hành lên bản chính (commit `ddf4b76`). Chủ phần mềm báo **"Đạt v122-thu, phát hành"** ngày 15/11/2026. Nhánh khôi phục Neon: `khoi-phuc-truoc-v122-20261115`.

- Bản chính hiện số phiên bản đang dùng ở 3 chỗ: dưới tên tài khoản ở menu trái, chân trang mọi màn hình, và trong khung đăng nhập (kể cả trên điện thoại).
- Bản thử hiện số của bản chính cộng 1 kèm "-thu" (quy tắc chủ phần mềm chốt ngày 15/11/2026).

## v121 – 15/11/2026

Đã phát hành lên bản chính (commit `2de2acb`). Chủ phần mềm báo **"Đạt v121-thu2"** ngày 14/11/2026 sau khi thử trên bản thử. Trước khi phát hành đã tạo nhánh khôi phục Neon `khoi-phuc-truoc-v121-20261115`. Bản trước đó (commit `7eb1e8d`) được gọi là `v120`.

### Bản thử và đánh số phiên bản (Đợt 0)

- Thêm biến `APP_ENVIRONMENT` và `APP_VERSION`. Bản thử hiện dải "BẢN THỬ" trên mọi trang, thêm "[THỬ]" vào tiêu đề tab.
- Bản thử chặn cứng Google Drive, email và Groq, kể cả khi lỡ khai báo khóa.
- `/healthz/` trả thêm môi trường và phiên bản; chân trang Admin hiện số phiên bản.
- Lệnh `seed_staging` nạp dữ liệu và tài khoản thử, chỉ chạy được trên bản thử.

### Sửa lỗi và rủi ro an toàn (Đợt 1)

- Đăng nhập bằng mật khẩu: nhân viên sai 5 lần trong 15 phút thì bị khóa đến khi Admin mở khóa (tài khoản Admin tự mở sau 15 phút); sai 20 lần từ cùng một địa chỉ IP thì tạm khóa IP đó 15 phút. Thông báo giống nhau dù tài khoản có tồn tại hay không. Đăng nhập đúng xóa bộ đếm. Admin thấy biểu tượng ổ khóa kèm số tài khoản chờ mở và mở khóa ngay trong trang Quản trị. Passkey và phiên đang đăng nhập không bị ảnh hưởng. Lệnh dọn: `cleanup_login_throttle`.
- Không khai báo `DEBUG` thì mặc định tắt chế độ gỡ lỗi (trước đây ngoài Render sẽ tự bật). Dockerfile đặt `DEBUG=0` và khởi động bằng `start.sh` như Render.
- Gunicorn trên Render chờ tối đa 120 giây mỗi yêu cầu (trước là 30 giây), để nhập Excel lớn và xuất báo cáo không bị cắt.
- Mật khẩu Admin đầu tiên tạo bằng `bootstrap_admin` cần ít nhất 12 ký tự và không trùng tên tài khoản. Chính sách mật khẩu của nhân viên giữ nguyên.
- `/healthz/` trả `unknown` khi thiếu mã commit thay cho nhãn cũ.
- Khung trò chuyện Groq có dòng nhắc không dán dữ liệu khách hàng, giá vốn hay mật khẩu.
- Sửa bài kiểm thử chập chờn của Trợ lý AI; 2 bài chỉ chạy được trên PostgreSQL được đánh dấu rõ khi chạy SQLite.

## Các phiên bản trước

`v120` là commit `7eb1e8d` (đăng nhập passkey), bản chính trước ngày 15/11/2026. Lịch sử chi tiết các bản trước sẽ được viết lại ở Đợt 2.
