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
- Ảnh mẫu đồ (v130) dùng dịch vụ tệp riêng tư của phần mềm (`inventory.media`,
  `inventory.drive`, bảng `inventory_storedfile`) **chỉ qua `photos.py`**; `inventory/drive.py`
  có thêm nhánh `kind == "rental"` để tạo thư mục "Cho thuê đồ" trên Drive.

Tách ra phần mềm riêng: chép thư mục `rental/`, thêm `rental` vào `INSTALLED_APPS`,
`include("rental.urls")`, một `base.html` có `{% block content %}` và `{% block scripts %}`,
viết lại `photos.py` cho nơi lưu ảnh mới (và khóa ngoại `DesignPhoto.file`), rồi
`python manage.py migrate`.

## Mẫu đồ, size và ảnh (v130; `designs.py`, `photos.py`, `design_views.py`)

- `Design` (mẫu đồ): mã, tên, loại, màu, giá thuê, thế chân, trạng thái. Mỗi size
  S…XXXL là một `Item` (mã `MÃMẪU-SIZE`), là đơn vị được đếm trên thẻ kho, giữ chỗ và
  cho thuê. Tên, loại, màu, giá, trạng thái của mẫu được chép xuống các size khi lưu
  mẫu; đơn đã tạo giữ giá của dòng đơn.
- `designs.save_design` tạo/sửa mẫu và tạo size mới (mỗi size ghi thẻ kho "Bộ ban đầu");
  đổi mã mẫu thì đổi mã các size theo. `designs.add_size` thêm size chưa có.
- `DesignPhoto`: tối đa 8 ảnh mỗi mẫu, ảnh đầu (`position` nhỏ nhất) là ảnh đại diện.
  Bản chính lưu vào Drive đã kết nối: `<thư mục gốc>/Cho thuê đồ/<mã · tên mẫu>`;
  máy phát triển (`DEBUG`) lưu vào database; bản thử online không lưu ảnh. Ảnh nhỏ
  (360 px, 900 px) giữ tạm trong thư mục tạm của máy chủ, không vào database.
- Gỡ ảnh chỉ xóa dòng `DesignPhoto`; tệp trên Drive và `StoredFile` được giữ để đối chiếu.
- Trang đặt cọc của khách chỉ trả ảnh của các mẫu có trong đơn đó (`public_photo`).
- Migration `0003` tạo một mẫu cho mỗi đồ cũ (size viết hoa, chỉ giữ nếu thuộc S…XXXL).

## Kho đồ (xem `availability.py`)

- Mỗi `Item` là một mẫu/size; `quantity` = số bộ đang sở hữu, `damaged` = đang hỏng/sửa.
  Hai số này chỉ đổi qua `StockMove` (thẻ kho: nhập thêm, hỏng, sửa xong, mất, thanh lý).
- Một bộ "bận" khi: đã cọc (ngày lấy → ngày trả + ngày giặt), khách đang thuê (tới
  khi trả, trễ thì tới hôm nay, + ngày giặt), vừa trả (ngày trả thật + ngày giặt).
  Đơn chờ cọc không giữ đồ: ai cọc trước được trước.
- Đơn mới vừa khi **ngày bận nhất** trong khoảng thuê (gồm ngày giặt) còn đủ bộ.

## Luật tiền (xem `money.py`)

| Khoản | Bản chất |
|---|---|
| Cọc giữ đồ | Một phần tiền thuê trả trước; giữ đồ cho khách; hủy thì hoàn hoặc giữ lại theo quyết định của cửa hàng |
| Tiền thuê | Tổng giá thuê thỏa thuận của các bộ; phải trả đủ khi lấy đồ |
| Tiền thế chân | Tiền giữ hộ khách (không phải doanh thu), theo từng bộ × số bộ; hoàn khi trả đồ |
| Phụ thu | Trễ hạn, hư hỏng, mất đồ…; khách trả thêm hoặc trừ vào thế chân |

Mỗi khoản tiền là một dòng trong **sổ quỹ** (ai thu/chi, lúc nào, tiền mặt hay chuyển
khoản). Dòng ghi nhầm không xóa được, chỉ hủy kèm lý do và vẫn hiện trong sổ.
