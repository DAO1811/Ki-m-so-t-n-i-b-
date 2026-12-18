# Đăng nhập bằng khuôn mặt (phân hệ `face_login`, từ v125)

Yêu cầu của chủ phần mềm (30/11/2026): phần mềm tự nhận diện khuôn mặt bằng camera, đăng ký như thiết lập Face ID của Apple, sau đó đăng nhập bằng khuôn mặt, rời phần mềm quá 5 giây phải quét lại, tuyệt đối không nhận nhầm. Hướng dẫn cho người dùng ở [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md).

## Luồng
| Tình huống | Bước |
|---|---|
| Tài khoản chưa có khuôn mặt | Mật khẩu → `/face/` (đăng ký: đồng ý → nhìn thẳng ~2 giây, 8 khung) → mọi trang mở |
| Máy đã đăng ký | Trang đăng nhập tự quét → `/face/api/login/` → vào thẳng, không mật khẩu |
| Máy mới | Mật khẩu → `/face/` (xác minh) → máy được ghi nhận |
| Phiên bị khóa (rời 5 giây, để yên 5 phút, mất kết nối 2 phút) | Màn hình khóa trong trang quét lại; `/unlock/` chuyển tới `/face/`; mở bằng mật khẩu/Face ID của Apple bị chặn (403) |
| Đang đăng nhập mà mở `/login/` (từ v131: biểu tượng app lưu ở trang đăng nhập, tab cũ, nút Quay lại) | Không hiện trang đăng nhập: chuyển tới `next` an toàn hoặc `/` (không bao giờ về `/login`, `/logout`, `/face`, `/unlock` hay trang ngoài); khóa và quét mặt vẫn áp dụng trên đường đi (`login_guard/views.py`) |

`FaceGateMiddleware` chặn mọi trang (423 cho lời gọi dữ liệu) tới khi phiên có `face_ok_at`. `AppLockMiddleware` (passkeys) xử lý khóa theo thời gian như v124; `/face/` được mở khi đang khóa.

## Các lớp an toàn (máy chủ quyết định – `face_login/services.py`)
1. **Khóa thiết bị**: mỗi trình duyệt tạo khóa ECDSA P-256 không xuất được (WebCrypto, IndexedDB); mỗi lần quét ký toàn bộ dữ liệu gửi lên. Đăng nhập không mật khẩu chỉ với máy đã đăng ký; máy mới phải có phiên mật khẩu.
2. **Thử thách một lần**: mã thử thách gắn phiên, hết hạn 2 phút, dùng một lần (chống phát lại).
3. **Một lần quét nhìn thẳng** (chủ phần mềm chốt 01/12/2026, thay bước quay đầu và nháy màu): ≥ 4 khung nhìn thẳng (đăng nhập 5 khung, đăng ký 8 khung); khung hình phải dịch chuyển tự nhiên (ảnh tĩnh đưa vào như camera bị chặn). Bước quay đầu (thị sai 3D) và nháy màu vẫn còn trong mã, chỉ chạy nếu thử thách yêu cầu; dữ liệu thật ngày 01/12 cho thấy nháy màu từ chối oan chủ phần mềm nên đã tắt.
4. **So khớp** (cosine của đặc trưng SFace 128 số): trung vị các khung ≥ 0,55, thấp nhất ≥ 0,48; giống tài khoản khác nhất < 0,40 và kém chính chủ ≥ 0,15. Lần quét thật của chủ phần mềm đạt 0,74.
5. **Đăng ký**: các khung nhìn thẳng giống nhau ≥ 0,55, không giống tài khoản khác ≥ 0,45 (một khuôn mặt một tài khoản); phải đồng ý lưu dữ liệu.
6. **Khóa**: 5 lần quét sai trong 15 phút → nhân viên chờ Admin mở; Admin tự mở sau 15 phút. Giới hạn tần suất theo IP và tài khoản.
7. **Lưu trữ**: chỉ lưu đặc trưng (≤ 12 mẫu/tài khoản) mã hóa AES-GCM, gắn với mã tài khoản; khóa lấy từ `FACE_TEMPLATE_KEY` (base64 32 byte) hoặc suy ra từ `SECRET_KEY` (đổi `SECRET_KEY` thì mọi người đăng ký lại). Không lưu ảnh/video.
8. **Nhật ký** `FaceAttempt`: tài khoản, mục đích, kết quả, lý do, độ giống, giống người khác nhất, số đo người thật, thiết bị, IP.

Ngưỡng đổi được qua `FACE_THRESHOLDS` trong settings. Trên 40 ảnh mẫu công khai (8 người), hai người khác nhau giống nhau tối đa 0,29–0,31.

## Bộ nhận diện trong trình duyệt (`static/face/`)
- `engine.js`: YuNet (2023mar, MIT) tìm mặt + 5 điểm; căn mặt 112×112 giống OpenCV `alignCrop`; SFace (2021dec, int8 theo khối, Apache-2.0) → 128 số. Chạy bằng onnxruntime-web 1.31.1 (WebAssembly). Đã đối chiếu với OpenCV: điểm mốc trùng khớp, độ giống đặc trưng ≥ 0,999.
- `scan.js`: camera, hướng dẫn trực tiếp, vòng tròn kiểu Apple sáng dần theo số khung đã quét, ký và gửi. `login-page.js`: trang đăng nhập.
- Trang để lâu (từ v131, `scan.js`): mã CSRF lấy từ cookie trước (đăng nhập ở tab khác đổi mã, bản ghi trong trang thành cũ); 409 kèm `redirect` ("Bạn đã đăng nhập.") → mở trang đó; 401 (phiên đã hết) → `/login/?next=<trang hiện tại>`; 403 không phải JSON (Django từ chối mã bảo mật) → mở lại địa chỉ trang bằng GET tối đa một lần mỗi phút, không `reload()` để không gửi lại biểu mẫu mật khẩu.
- Tệp mô hình/runtime **không nằm trong git**: `scripts/fetch_face_assets.py` tải (kiểm sha256) và chỉnh đồ thị khi build Docker (giai đoạn `face-assets`, thiếu tệp thì build thất bại). Chạy tay khi phát triển: `pip install onnx==1.23.2 && python scripts/fetch_face_assets.py`.
- Lần đầu tải khoảng 12 MB (đã nén gzip), sau đó trình duyệt giữ lại.

## Vận hành
| Biến môi trường | Ý nghĩa |
|---|---|
| `FACE_LOGIN_ENABLED` | `1` bắt buộc quét mặt; `0` tắt ngay (công tắc khẩn cấp) |
| `APP_LOCK_AWAY_SECONDS` | Rời phần mềm bao lâu thì quét lại (tối thiểu 5) |
| `FACE_TEMPLATE_KEY` | Khóa mã hóa mẫu (tùy chọn) |

Admin (`/admin/`): **Khuôn mặt đã đăng ký** (mở khóa, đặt lại, tạm cho dùng mật khẩu 24 giờ), **Miễn quét khuôn mặt tạm thời** (cho cả người chưa đăng ký / máy không có camera), **Thiết bị quét khuôn mặt** (thu hồi), **Nhật ký quét khuôn mặt**.

## Giới hạn (nói rõ với chủ phần mềm)
Camera thường không đo chiều sâu hồng ngoại như Face ID của iPhone; mặt nạ 3D tinh xảo, giả mạo trực tiếp bằng công cụ chuyên nghiệp, hoặc người sinh đôi giống hệt có thể chưa phân biệt được. Máy bị chiếm quyền (sửa mã trong trình duyệt) có thể gửi số liệu giả; vì vậy máy mới luôn cần mật khẩu và mọi lần quét đều được ghi nhật ký.

Kiểm thử: `face_login/tests/` (đăng ký, đăng nhập, máy mới, ảnh phẳng, sai thứ tự quay, video phát lại, người khác, giống tài khoản khác, chữ ký giả, phát lại thử thách, khóa sau 5 lần, khóa phiên chỉ mở bằng mặt, miễn trừ của Admin, công tắc tắt).
