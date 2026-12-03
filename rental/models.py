"""Cho thuê đồ: tables of the rental module (all prefixed rental_)."""

import secrets

from django.conf import settings
from django.core.validators import MaxValueValidator, RegexValidator
from django.db import models

VND = "đ"
DEFAULT_POLICY = (
    "Tiền cọc giữ đồ được trừ vào tiền thuê. Hủy đơn: cửa hàng quyết định hoàn hay "
    "giữ lại tiền cọc theo thỏa thuận. Khi lấy đồ, khách trả đủ tiền thuê và đặt tiền "
    "thế chân theo số bộ; tiền thế chân được hoàn lại khi trả đủ đồ, trừ phụ thu "
    "(trễ hạn, hư hỏng, mất đồ) nếu có."
)


def new_token():
    return secrets.token_urlsafe(18)


class Settings(models.Model):
    """One row (pk=1): shop details, bank account for online deposits, defaults."""

    shop_name = models.CharField(
        "Tên cửa hàng", max_length=120, default="Cửa hàng cho thuê đồ"
    )
    hotline = models.CharField("Số điện thoại cửa hàng", max_length=20, blank=True)
    address = models.CharField("Địa chỉ cửa hàng", max_length=200, blank=True)
    bank_bin = models.CharField(
        "Ngân hàng nhận cọc (mã BIN)",
        max_length=6,
        blank=True,
        validators=[RegexValidator(r"^\d{6}$", "Mã ngân hàng gồm 6 chữ số.")],
    )
    bank_account = models.CharField(
        "Số tài khoản",
        max_length=19,
        blank=True,
        validators=[
            RegexValidator(r"^[0-9A-Za-z]{4,19}$", "Số tài khoản không hợp lệ.")
        ],
    )
    account_name = models.CharField("Tên chủ tài khoản", max_length=50, blank=True)
    deposit_percent = models.PositiveSmallIntegerField(
        "Cọc giữ đồ mặc định (% tiền thuê)",
        default=50,
        validators=[MaxValueValidator(100)],
    )
    prepare_days = models.PositiveSmallIntegerField(
        "Số ngày giặt/ủi sau ngày trả (0 = hôm sau cho thuê lại được)",
        default=1,
        validators=[MaxValueValidator(30)],
    )
    late_fee_percent = models.PositiveSmallIntegerField(
        "Phí trễ hạn gợi ý mỗi ngày (% tiền thuê của đơn, 0 = không gợi ý)",
        default=50,
        validators=[MaxValueValidator(500)],
    )
    policy = models.TextField(
        "Điều khoản hiện cho khách", default=DEFAULT_POLICY, blank=True
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Cài đặt cho thuê"
        verbose_name_plural = "Cài đặt cho thuê"
        permissions = [
            (
                "use_rental",
                "Dùng phân hệ cho thuê đồ (đơn thuê, thu tiền, giao/nhận đồ)",
            ),
            (
                "manage_rental",
                "Quản lý cho thuê: danh mục đồ, hủy/hoàn tiền, sổ quỹ, báo cáo, cài đặt",
            ),
        ]

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]

    @property
    def online_ready(self):
        return bool(self.bank_bin and self.bank_account and self.account_name)


class Customer(models.Model):
    name = models.CharField("Họ tên khách", max_length=120)
    phone = models.CharField("Số điện thoại", max_length=20, db_index=True)
    id_number = models.CharField("CCCD (không bắt buộc)", max_length=20, blank=True)
    address = models.CharField("Địa chỉ", max_length=200, blank=True)
    note = models.CharField("Ghi chú", max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        verbose_name = "Khách thuê"
        verbose_name_plural = "Khách thuê"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} · {self.phone}"


SIZES = [
    ("S", "S"),
    ("M", "M"),
    ("L", "L"),
    ("XL", "XL"),
    ("XXL", "XXL"),
    ("XXXL", "XXXL"),
]
SIZE_ORDER = {code: i for i, (code, _label) in enumerate(SIZES)}


class Design(models.Model):
    """A design (mẫu đồ): name, prices and photos, rented in sizes S..XXXL."""

    code = models.CharField(
        "Mã mẫu",
        max_length=24,
        unique=True,
        validators=[
            RegexValidator(
                r"^[A-Za-z0-9][A-Za-z0-9_.-]*$",
                "Mã mẫu chỉ gồm chữ không dấu, số, dấu gạch (ví dụ AD-DO).",
            )
        ],
    )
    name = models.CharField("Tên mẫu", max_length=150)
    category = models.CharField("Loại", max_length=60, blank=True)
    color = models.CharField("Màu", max_length=40, blank=True)
    rental_price = models.PositiveIntegerField("Giá thuê mặc định (đ/bộ)")
    security_deposit = models.PositiveIntegerField("Tiền thế chân mặc định (đ/bộ)")
    active = models.BooleanField("Đang cho thuê", default=True)
    note = models.CharField("Ghi chú", max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Mẫu đồ cho thuê"
        verbose_name_plural = "Mẫu đồ cho thuê"
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} · {self.name}"

    @property
    def cover(self):
        photos = list(self.photos.all())
        return photos[0] if photos else None


class DesignPhoto(models.Model):
    """A photo of a design. The picture itself is stored by the software's
    private file service: in the connected Google Drive folder
    ("Cho thuê đồ/<mã mẫu>"); the database only keeps the link."""

    design = models.ForeignKey(Design, on_delete=models.CASCADE, related_name="photos")
    file = models.ForeignKey(
        "inventory.StoredFile", on_delete=models.PROTECT, related_name="+"
    )
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["design", "file"], name="rental_photo_once_per_design"
            )
        ]


class Item(models.Model):
    """One size of a design: the unit that is counted, reserved and rented.

    Name, category, colour and prices are copied from the design (kept in
    step by services.save_design) so bookings keep the price they were made at.
    """

    design = models.ForeignKey(
        Design,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="sizes",
        verbose_name="Mẫu",
    )
    code = models.CharField("Mã đồ", max_length=30, unique=True)
    name = models.CharField("Tên đồ", max_length=150)
    category = models.CharField("Loại", max_length=60, blank=True)
    size = models.CharField("Size", max_length=20, blank=True, choices=SIZES)
    color = models.CharField("Màu", max_length=40, blank=True)
    rental_price = models.PositiveIntegerField("Giá thuê mặc định (đ/bộ)")
    security_deposit = models.PositiveIntegerField("Tiền thế chân mặc định (đ/bộ)")
    # Changed only through StockMove (nhập thêm, mất, hỏng, sửa xong, thanh lý).
    quantity = models.PositiveSmallIntegerField("Tổng số bộ đang sở hữu", default=1)
    damaged = models.PositiveSmallIntegerField("Đang hỏng / đem sửa", default=0)
    active = models.BooleanField("Đang cho thuê", default=True)
    note = models.CharField("Ghi chú", max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Đồ cho thuê (theo size)"
        verbose_name_plural = "Đồ cho thuê (theo size)"
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["design", "size"], name="rental_one_row_per_design_size"
            )
        ]

    def __str__(self):
        return (
            f"{self.name} · size {self.size}"
            if self.size
            else f"{self.code} · {self.name}"
        )

    @property
    def size_rank(self):
        return SIZE_ORDER.get(self.size, 99)

    @property
    def usable(self):
        """Sets that can be rented at all (not broken)."""
        return max(self.quantity - self.damaged, 0)


class Booking(models.Model):
    STATUSES = [
        ("pending", "Chờ cọc"),
        ("reserved", "Đã cọc · đang giữ đồ"),
        ("out", "Khách đang thuê"),
        ("returned", "Đã trả đồ · chờ tất toán"),
        ("closed", "Hoàn tất"),
        ("cancelled", "Đã hủy"),
    ]
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="bookings",
        verbose_name="Khách",
    )
    pickup_date = models.DateField("Ngày lấy đồ")
    return_date = models.DateField("Ngày trả đồ")
    status = models.CharField(
        "Trạng thái", max_length=10, choices=STATUSES, default="pending", db_index=True
    )
    # Totals of the lines, kept in step by services.save_lines().
    rental_total = models.PositiveIntegerField("Tổng tiền thuê", default=0)
    security_total = models.PositiveIntegerField("Tổng tiền thế chân", default=0)
    deposit_required = models.PositiveIntegerField("Tiền cọc giữ đồ", default=0)
    # True: the deposit follows the % in Settings whenever the lines change.
    deposit_auto = models.BooleanField(default=True)
    note = models.CharField("Ghi chú", max_length=300, blank=True)
    public_token = models.CharField(max_length=32, unique=True, default=new_token)
    customer_reported_paid_at = models.DateTimeField(null=True, blank=True)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    reserved_at = models.DateTimeField(null=True, blank=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField("Lý do hủy", max_length=300, blank=True)

    class Meta:
        verbose_name = "Đơn thuê"
        verbose_name_plural = "Đơn thuê"
        ordering = ["-id"]
        indexes = [models.Index(fields=["pickup_date", "return_date"])]

    @property
    def code(self):
        return f"TH-{self.pk:06d}" if self.pk else "TH-mới"

    @property
    def transfer_note(self):
        """Bank transfer content: ASCII only, short, unique per booking."""
        return f"TH{self.pk:06d} COC"

    def __str__(self):
        return self.code


class BookingLine(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="+")
    quantity = models.PositiveSmallIntegerField("Số bộ", default=1)
    unit_price = models.PositiveIntegerField("Giá thuê (đ/bộ)")
    unit_security = models.PositiveIntegerField("Thế chân (đ/bộ)")
    note = models.CharField("Ghi chú", max_length=200, blank=True)
    # Filled when the items come back (null until then).
    returned_ok = models.PositiveSmallIntegerField("Trả tốt", null=True, blank=True)
    returned_damaged = models.PositiveSmallIntegerField(
        "Trả hỏng", null=True, blank=True
    )
    lost = models.PositiveSmallIntegerField("Mất", null=True, blank=True)

    class Meta:
        ordering = ["id"]

    @property
    def rental_amount(self):
        return self.quantity * self.unit_price

    @property
    def security_amount(self):
        return self.quantity * self.unit_security


class Charge(models.Model):
    """Extra fee decided when the items come back (late, damage, lost...)."""

    REASONS = [
        ("late", "Trễ hạn"),
        ("damage", "Hư hỏng / bẩn"),
        ("lost", "Mất đồ"),
        ("other", "Khác"),
    ]
    booking = models.ForeignKey(
        Booking, on_delete=models.PROTECT, related_name="charges"
    )
    reason = models.CharField("Lý do", max_length=10, choices=REASONS)
    amount = models.PositiveIntegerField("Số tiền")
    note = models.CharField("Ghi chú", max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["id"]


class Payment(models.Model):
    """One line of the cash book. Never edited or deleted; a mistake is voided."""

    KINDS = [
        ("deposit", "Thu cọc giữ đồ"),
        ("rent", "Thu tiền thuê"),
        ("security", "Thu tiền thế chân"),
        ("charge_paid", "Thu phụ thu"),
        ("deduct", "Trừ phụ thu vào tiền thế chân"),
        ("security_refund", "Hoàn tiền thế chân"),
        ("refund", "Hoàn tiền cọc / tiền thuê"),
    ]
    METHODS = [
        ("cash", "Tiền mặt"),
        ("transfer", "Chuyển khoản"),
        ("offset", "Cấn trừ (không có tiền đi/đến)"),
    ]
    booking = models.ForeignKey(
        Booking, on_delete=models.PROTECT, related_name="payments"
    )
    kind = models.CharField("Loại", max_length=16, choices=KINDS)
    method = models.CharField("Hình thức", max_length=10, choices=METHODS)
    amount = models.PositiveIntegerField("Số tiền")
    reference = models.CharField("Mã giao dịch", max_length=60, blank=True)
    note = models.CharField("Ghi chú", max_length=200, blank=True)
    created_at = models.DateTimeField("Thời điểm", auto_now_add=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    void_reason = models.CharField("Lý do hủy dòng", max_length=200, blank=True)

    class Meta:
        verbose_name = "Dòng sổ quỹ cho thuê"
        verbose_name_plural = "Sổ quỹ cho thuê"
        ordering = ["created_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="rental_payment_positive"
            )
        ]


class StockMove(models.Model):
    """Why the number of sets changed: the stock card of an item."""

    KINDS = [
        ("add", "Nhập thêm bộ mới"),
        ("damage", "Hỏng – đem sửa"),
        ("repaired", "Sửa xong – cho thuê lại"),
        ("lost", "Mất"),
        ("scrap", "Thanh lý bộ hỏng"),
    ]
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="moves")
    kind = models.CharField("Loại", max_length=10, choices=KINDS)
    quantity = models.PositiveSmallIntegerField("Số bộ")
    booking = models.ForeignKey(
        Booking, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    note = models.CharField("Ghi chú", max_length=200, blank=True)
    created_at = models.DateTimeField("Thời điểm", auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    total_after = models.PositiveSmallIntegerField("Tổng bộ sau")
    damaged_after = models.PositiveSmallIntegerField("Hỏng sau")

    class Meta:
        verbose_name = "Thẻ kho đồ cho thuê"
        verbose_name_plural = "Thẻ kho đồ cho thuê"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="rental_stockmove_positive"
            )
        ]
