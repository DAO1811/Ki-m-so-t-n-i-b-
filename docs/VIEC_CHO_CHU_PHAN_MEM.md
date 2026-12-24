# Việc đang chờ chủ phần mềm xử lý

Lưu ngày 23/11/2026 theo yêu cầu của chủ phần mềm: tạm dừng, chủ phần mềm xử lý sau. Không ai tự làm thay các bước cần tài khoản của chủ phần mềm.

## Tình trạng hiện tại

| Nơi | Phiên bản | Nội dung |
|---|---|---|
| Bản chính https://kiemsoatnoibolemon.onrender.com | `v135` (24/12/2026, commit `239b955`) | v134: phân hệ **Quy trình & tài liệu theo phòng ban** (soạn SOP/QĐ/HD theo biểu mẫu, Kiểm soát → Phê duyệt rồi mới cấp mã, in trình ký, ban hành, mục Thay đổi cho người duyệt); v133: kiểm thử mọi trang theo quyền, sắp xếp bên trong; v132: tab cũ không còn báo lỗi, báo đúng lý do khi thiếu quyền, máy người dùng tự tải giao diện mới sau mỗi lần phát hành; v131: sửa đăng nhập bằng khuôn mặt bị kẹt; v130: Cho thuê đồ có ảnh mẫu đồ và size S–XXXL; v129, v128: kho đồ cho thuê, nhật ký hoạt động; cùng các phần trước đó (đăng nhập kiểu ACB, Trợ lý AI v2…). Hướng dẫn: [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) |
| Bản thử https://kiemsoatnoibo-thu.onrender.com | `v135-thu3` (cùng mã với bản chính `v135`) | Bản chủ phần mềm đã thử và cho phát hành ngày 24/12/2026 ("Phát hành đi"). Lần thay đổi sau dùng nhãn `v136-thu`. Bản thử không nối Drive nên không lưu được tệp tải lên (ảnh mẫu đồ, tệp nhắn tin, bản ký PDF) |

Nhánh khôi phục database đã tạo trên Neon: `khoi-phuc-truoc-v121-20261115`, `khoi-phuc-truoc-v122-20261115`, `khoi-phuc-truoc-v123-20261123`, `khoi-phuc-truoc-v124-20261124`, `khoi-phuc-truoc-v125-20261201`, `khoi-phuc-truoc-v128-20261202`, `khoi-phuc-truoc-v135-20261224` (tạo lúc 22:31 24/12/2026, ngay trước khi phát hành v135) (xóa khi bản chính chạy ổn lâu dài). Dự án đang có **7/10 nhánh**; đủ 10 thì Neon không cho tạo nhánh khôi phục mới, nên trước đợt nâng cấp có thay đổi database tiếp theo nên xóa bớt `v121`, `v122` (đang ngủ). v126, v127 không đổi database nên không tạo nhánh.

**Dung lượng Neon ngày 01/12/2026 (gói Free: 1 GB mỗi dự án, 20 GB tổng mọi dự án):** Phần mềm KSNB 42,8 MB (4,2 %); ksnb-thu (bản thử) 35,7 MB; catte-royal-online 31,2 MB; hai dự án trống chưa dùng `hidden-sunset-55164938`, `lively-frog-05444091` (tạo 16/10/2026, máy chủ Mỹ, đang ngủ) mỗi dự án 30,2 MB; tổng 170,2 MB (0,8 % của 20 GB). Hai dự án trống có thể xóa trên Neon Console nếu không cần (chủ phần mềm quyết định).

**Công tắc khẩn cấp quét mặt:** Render → `kiemsoatnoibolemon` → Environment → `FACE_LOGIN_ENABLED=0` (đăng nhập bằng mật khẩu như v124). Máy nhân viên không có camera hoặc chưa đăng ký: Admin vào `/admin/` → **Miễn quét khuôn mặt tạm thời** → Thêm (mặc định 24 giờ).

**Chỉnh thời gian khóa không cần sửa mã:** Render → `kiemsoatnoibolemon` → Environment: `APP_LOCK_AWAY_SECONDS` (mặc định 60 giây rời phần mềm), `APP_LOCK_IDLE_SECONDS` (mặc định 300 giây để yên); tắt khẩn cấp: `APP_LOCK_ENABLED=0`. Lưu xong Render tự chạy lại trong vài phút.

## Việc cần chủ phần mềm làm

Không dán khóa hay mật khẩu vào khung chat. Chỉ dán vào đúng ô trên Render.

### 1. Khóa Groq cho bản thử (để thử Trợ lý AI v2)
1. https://console.groq.com → đăng nhập.
2. Settings → Billing: giữ gói **Free**, không nhập thẻ.
3. Settings → Data Controls: bật **Zero Data Retention** (nếu có).
4. API Keys → Create API Key, tên `ksnb-ban-thu` → Copy chuỗi `gsk_...` (chỉ hiện một lần).
5. https://dashboard.render.com → dịch vụ **`kiemsoatnoibo-thu`** (không phải `kiemsoatnoibolemon`) → Environment → thêm:
   - `GROQ_API_KEY` = chuỗi `gsk_...`
   - `GROQ_FREE_ZDR_CONFIRMED` = `1`
   - `STAGING_ALLOW_GROQ` = `1`
6. Save Changes, chờ khoảng 3 phút, báo "đã dán khóa Groq bản thử".

### 2. Khóa Groq cho bản chính
Chỉ **kiểm tra**: Render → `kiemsoatnoibolemon` → Environment, có dòng `GROQ_API_KEY` chưa. Khi phát hành `v123`, nếu chưa có thì tạo khóa thứ hai `ksnb-ban-chinh` và thêm `GROQ_API_KEY`, `GROQ_FREE_ZDR_CONFIRMED=1`. **Không** thêm `STAGING_ALLOW_GROQ` vào bản chính.

### 3. Gmail thử cho Google Drive (mục 4.4)
Tạo Gmail mới chỉ để thử (ví dụ `ksnb.thu.drive@gmail.com`), tạo thư mục Drive `KSNB thu`. Bước tạo ứng dụng Google Cloud sẽ hướng dẫn sau.

### 4. Gmail gửi thư thông báo (mục 4.8, chỉ khi muốn dùng email)
1. Dùng Gmail riêng (ví dụ `thongbao.ksnb@gmail.com`).
2. https://myaccount.google.com/security → bật Xác minh 2 bước.
3. https://myaccount.google.com/apppasswords → App name `KSNB` → Create → giữ mật khẩu 16 ký tự.
4. Nhân viên cần có email trong hồ sơ tài khoản để nhận thư.

### 5. Tag phiên bản trên GitHub
https://github.com/DAO1811/Ki-m-so-t-n-i-b-/releases → Draft a new release → Choose a tag (gõ tên, chọn "Create new tag") → Target → Recent commits → chọn commit → Publish release.

| Tag | Commit | Ghi chú |
|---|---|---|
| `v120` | `7eb1e8d` | bỏ chọn "Set as the latest release" |
| `v121` | `2de2acb` | bỏ chọn "Set as the latest release" |
| `v122` | `ddf4b76` | bỏ chọn "Set as the latest release" |
| `v123` | `37d9b0a` | bỏ chọn "Set as the latest release" |
| `v124` | `7fc9a44` | bỏ chọn "Set as the latest release" |
| `v125` | `eb447e3` | bỏ chọn "Set as the latest release" |
| `v126` | `60e68bf` | bỏ chọn "Set as the latest release" |
| `v127` | `4c1e2dd` | bỏ chọn "Set as the latest release" |
| `v128` | `0f106c4` | bỏ chọn "Set as the latest release" |
| `v129` | `44382f2` | bỏ chọn "Set as the latest release" |
| `v130` | `b23db97` | bỏ chọn "Set as the latest release" |
| `v131` | `2dbd0f3` | bỏ chọn "Set as the latest release" |
| `v135` | `239b955` | để chọn "Set as the latest release" (gồm v132, v133, v134) |

### 11. Bắt đầu dùng Quy trình & tài liệu (bản chính `v135`)
Phân hệ trên bản chính đang trống. Admin làm lần lượt: **Quy trình → Phòng ban** (thêm mã và tên từng phòng ban; danh sách phòng ban chủ phần mềm định gửi chưa nhận được) → **Quy trình → Thành viên** (thêm người soạn thảo theo phòng ban, người xem/Kiểm soát; tích **"Được phê duyệt tài liệu"** cho tài khoản Giám đốc) → đăng ký các tài liệu giấy đã ban hành (**Đăng ký tài liệu đã có**, tải bản ký PDF) hoặc soạn mới. Hướng dẫn: mục 6c của [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md).

### 6. Mô tả nghiệp vụ Nhân sự (4.1) và Quy trình (4.2)
**Quy trình đã làm xong ở v134/v135** (theo biểu mẫu HD-RISKC-001-BM01, QĐ-RISKC-001); phần dưới chỉ còn cần cho Nhân sự.

**Nhân sự:** thông tin cần lưu; có danh sách phòng ban/chức vụ không; nghỉ phép; chấm công; ai được xem/sửa; thông tin nào chỉ Admin xem (lương, CCCD…).

**Quy trình** (mỗi quy trình): tên; ai lập; các bước duyệt theo thứ tự; các ô thông tin và tệp đính kèm; duyệt xong thì lưu hay báo cho ai. Có mẫu giấy Word/Excel thì chụp gửi.

### 9. Bắt đầu dùng Cho thuê đồ
1. Phần mềm → **Cho thuê đồ → Cài đặt**: nhập ngân hàng, số tài khoản, tên chủ tài khoản nhận cọc → Lưu → **quét thử mã QR** trên trang bằng app ngân hàng, kiểm tra đúng tên chủ tài khoản (không cần chuyển tiền).
2. **Kho đồ** → **Thêm mẫu đồ** (giá thuê, tiền thế chân / bộ, số bộ của từng size S đến XXXL, ảnh mẫu). Ảnh đầu tiên tải lên là lần kiểm chứng thật đầu tiên việc lưu ảnh vào Drive: mở Google Drive → **Database phần mềm KSNB → Cho thuê đồ** xem có thư mục "mã · tên mẫu" chứa ảnh không.
3. Cho nhân viên dùng: `/admin/` → Người dùng → chọn nhân viên → Nhóm **Cho thuê đồ – nhân viên** (hoặc **– quản lý** cho người được hủy/hoàn tiền, xem sổ quỹ, báo cáo) → Lưu.

### 8. (Tùy chọn) Cho trang Dung lượng tự hiện mọi dự án Neon
Không làm thì trang vẫn có thanh pin của dự án phần mềm (phần mềm tự đo); tổng mọi dự án xem trên Neon Console → Projects.
1. https://console.neon.tech → Organization settings → **API keys** → Create.
   - Khóa **cấp tổ chức**: trang hiện được mọi dự án (gồm catte-royal-online) nhưng khóa này quản trị được mọi dự án (kể cả xóa), nên chỉ tạo khi chấp nhận rủi ro đó.
   - Khóa **theo dự án** (chọn dự án "Phần mềm KSNB"): chỉ thấy dự án này (số nhánh, nhánh khôi phục), an toàn hơn.
2. Render → `kiemsoatnoibolemon` → Environment → thêm `NEON_API_KEY` = khóa vừa tạo (`NEON_PROJECT_ID` đã có sẵn) → Save. Chỉ dán khóa vào Render, không dán vào chat.
3. Phần mềm → Dung lượng & báo cáo → **Kiểm tra dung lượng**. Thu hồi khóa trên Neon bất cứ lúc nào nếu không dùng nữa.

### 7. Thử và duyệt `v123-thu`
Thử theo [nghiem-thu/v123-thu.md](nghiem-thu/v123-thu.md) (phần AI cần làm việc 1 trước). Mọi dòng đạt thì báo "Đạt v123-thu, phát hành".

### 10. (Tùy chọn) Xóa hẳn dịch vụ cũ trên Render
Ngày 18/12/2026, theo đồng ý của chủ phần mềm, đã **tạm dừng** dịch vụ cũ `dhd-ksnb-test` (nhánh `preview/dhd-live-test`, lần triển khai duy nhất ngày 16/10/2026 bị lỗi) và **tắt tự đồng bộ** Blueprint cũ "admin" (chỉ quản lý dịch vụ này). Dịch vụ "Phần mềm KSNB" (vùng Oregon, nhánh `main`) đã tạm dừng từ tháng 10/2026 (lần cập nhật cuối 19/10/2026). Bản chính `kiemsoatnoibolemon` và bản thử `kiemsoatnoibo-thu` không đổi.

Muốn xóa hẳn (không khôi phục được) thì chủ phần mềm tự làm trên https://dashboard.render.com, kiểm tra đúng tên trước khi xác nhận:
1. Dịch vụ **dhd-ksnb-test** → Settings → nút xóa ở cuối trang.
2. Blueprints → **admin** → Settings → xóa Blueprint.
3. (Nếu không cần) dịch vụ **Phần mềm KSNB** → Settings → nút xóa ở cuối trang.

Tuyệt đối không xóa `kiemsoatnoibolemon` (bản chính) và `kiemsoatnoibo-thu` (bản thử). Muốn bật lại thay vì xóa: mở dịch vụ → **Resume Service**.

## Việc phía phát triển còn lại (chưa bắt đầu, chờ chủ phần mềm cho làm tiếp)

| Mục | Nội dung |
|---|---|
| 4.5 | Sao lưu tự động mỗi đêm (mã hóa) và thử phục hồi định kỳ, không dùng dịch vụ trả phí |
| 4.7 | Gọi điện khác mạng (máy chủ trung chuyển TURN miễn phí); cần chủ phần mềm tạo tài khoản dịch vụ |
| 4.8 | Email thông báo phiếu chờ duyệt / bị trả về sửa (tắt mặc định, cần việc 4) |
| 4.4 | Cho bản thử nối Google Drive thử (cần việc 3) |
| Đợt 2 | Sắp xếp mã nguồn, định dạng, tổ chức tài liệu, mẫu GitHub |
| Đợt 3 | Giao diện: tìm nhanh toàn hệ thống, bảng thành thẻ trên điện thoại, khu "Việc của tôi" |
| 4.1, 4.2 | Nhân sự, Quy trình (cần việc 6) |
| Bảo vệ nhánh `main` | Chủ repository tự bật trên GitHub (Settings → Rules) |
