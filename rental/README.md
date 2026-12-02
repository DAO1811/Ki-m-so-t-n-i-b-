# Phân hệ Cho thuê đồ (`rental`)

Yêu cầu của chủ phần mềm ngày 02/12/2026: cho thuê quần áo (áo dài…), khách cọc giữ
đồ (có thể chuyển khoản online), đến ngày lấy đồ trả nốt tiền thuê và đặt thêm tiền thế
chân theo số bộ; giá thuê và thế chân không cố định; quản lý tiền rõ ràng, có báo cáo.

Phân hệ này **tách riêng** để sau này có thể chuyển thành phần mềm riêng:

- Mã nguồn, giao diện (`templates/rental`), CSS (`static/rental`) và bảng dữ liệu
  (`rental_*`) đều nằm trong thư mục này.
- Chỉ dựa vào Django (`auth`, `contenttypes`) và `base.html` của phần mềm. Quyền dùng
  là quyền Django chuẩn (`rental.use_rental`, `rental.manage_rental`, nhóm
  "Cho thuê đồ – nhân viên/quản lý").
- Điểm nối với phần mềm hiện tại: `INSTALLED_APPS`, một dòng `include` trong
  `config/urls.py`, mục menu (`navigation.modules`) và nhãn cho nhật ký hoạt động
  (đăng ký mềm trong `apps.py`, bỏ qua nếu không có phân hệ nhật ký).

Tách ra phần mềm riêng: chép thư mục `rental/`, thêm `rental` vào `INSTALLED_APPS`,
`include("rental.urls")`, một `base.html` có `{% block content %}` và `{% block scripts %}`,
rồi `python manage.py migrate`.

## Luật tiền (xem `money.py`)

| Khoản | Bản chất |
|---|---|
| Cọc giữ đồ | Một phần tiền thuê trả trước; giữ đồ cho khách; hủy thì hoàn hoặc giữ lại theo quyết định của cửa hàng |
| Tiền thuê | Tổng giá thuê thỏa thuận của các bộ; phải trả đủ khi lấy đồ |
| Tiền thế chân | Tiền giữ hộ khách (không phải doanh thu), theo từng bộ × số bộ; hoàn khi trả đồ |
| Phụ thu | Trễ hạn, hư hỏng, mất đồ…; khách trả thêm hoặc trừ vào thế chân |

Mỗi khoản tiền là một dòng trong **sổ quỹ** (ai thu/chi, lúc nào, tiền mặt hay chuyển
khoản). Dòng ghi nhầm không xóa được, chỉ hủy kèm lý do và vẫn hiện trong sổ.
