import re
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q

from .banks import BANKS
from .models import SIZES, Charge, Customer, Design, Item, Payment, Settings, StockMove
from .photos import MAX_PHOTOS

PAY_METHODS = [m for m in Payment.METHODS if m[0] != "offset"]


class MoneyField(forms.Field):
    """Accepts 200000, 200.000, 200,000, 200k or 1,5tr (shop habit)."""

    widget = forms.TextInput

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.widget.attrs.update(
            {"inputmode": "decimal", "autocomplete": "off", "maxlength": "20"}
        )

    def to_python(self, value):
        raw = str(value or "").strip().lower().replace(" ", "")
        if raw == "":
            return None
        if len(raw) > 20:
            raise ValidationError("Số tiền không hợp lệ.")
        factor = 1
        if raw.endswith("k"):
            raw, factor = raw[:-1], 1000
        elif raw.endswith("tr"):
            raw, factor = raw[:-2], 1_000_000
        if factor > 1:
            number = raw.replace(",", ".")
            if not re.fullmatch(r"\d+(\.\d{1,3})?", number):
                raise ValidationError("Số tiền không hợp lệ (ví dụ 200k, 1,5tr).")
            amount = int(Decimal(number) * factor)
        else:
            digits = raw.replace(".", "").replace(",", "")
            if not digits.isdigit():
                raise ValidationError(
                    "Số tiền chỉ gồm chữ số (ví dụ 200000, 200.000 hoặc 200k)."
                )
            amount = int(digits)
        if amount > 1_000_000_000:
            raise ValidationError("Số tiền quá lớn.")
        return amount


class RevisionForm(forms.Form):
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=1)


class BookingForm(forms.Form):
    customer_name = forms.CharField(label="Họ tên khách", max_length=120)
    customer_phone = forms.CharField(label="Số điện thoại", max_length=20)
    customer_id_number = forms.CharField(
        label="CCCD (không bắt buộc)", max_length=20, required=False
    )
    customer_address = forms.CharField(label="Địa chỉ", max_length=200, required=False)
    pickup_date = forms.DateField(
        label="Ngày lấy đồ", widget=forms.DateInput(attrs={"type": "date"})
    )
    return_date = forms.DateField(
        label="Ngày trả đồ", widget=forms.DateInput(attrs={"type": "date"})
    )
    deposit_required = MoneyField(
        label="Tiền cọc giữ đồ (để trống = theo % cài đặt)", required=False
    )
    note = forms.CharField(
        label="Ghi chú",
        max_length=300,
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    revision = forms.IntegerField(widget=forms.HiddenInput, required=False)

    def clean(self):
        data = super().clean()
        if data.get("pickup_date") and data.get("return_date"):
            if data["return_date"] < data["pickup_date"]:
                self.add_error(
                    "return_date", "Ngày trả phải sau hoặc bằng ngày lấy đồ."
                )
        return data


def item_choices(keep=()):
    """Sizes grouped by design for the booking form (one query per page).

    keep: items already on the booking, listed even if no longer rented out,
    so editing never drops a line silently."""
    items = Item.objects.filter(Q(active=True) | Q(pk__in=list(keep)))
    groups = {}
    for item in sorted(
        items.select_related("design"),
        key=lambda i: (i.design.code if i.design else "~", i.size_rank, i.code),
    ):
        design = item.design
        group = f"{design.code} · {design.name}" if design else "Khác"
        label = str(item) if item.active else f"{item} (ngừng cho thuê)"
        groups.setdefault(group, []).append((item.pk, label))
    return [("", "— Chọn mẫu và size —")] + list(groups.items())


class LineForm(forms.Form):
    item = forms.ModelChoiceField(
        label="Đồ cho thuê",
        queryset=Item.objects.filter(active=True),
        required=False,
        empty_label="— Chọn đồ —",
    )

    quantity = forms.IntegerField(
        label="Số bộ", min_value=1, max_value=500, initial=1, required=False
    )
    unit_price = MoneyField(label="Giá thuê / bộ", required=False)
    unit_security = MoneyField(label="Thế chân / bộ", required=False)
    note = forms.CharField(label="Ghi chú", max_length=200, required=False)

    def __init__(self, *args, item_choices=None, keep=(), **kwargs):
        super().__init__(*args, **kwargs)
        if keep:
            self.fields["item"].queryset = Item.objects.filter(
                Q(active=True) | Q(pk__in=list(keep))
            )
        if item_choices is not None:
            self.fields["item"].choices = item_choices

    def line(self):
        data = self.cleaned_data
        item = data.get("item")
        if not item:
            return None
        return {
            "item": item,
            "quantity": data.get("quantity") or 1,
            "unit_price": item.rental_price
            if data.get("unit_price") is None
            else data["unit_price"],
            "unit_security": item.security_deposit
            if data.get("unit_security") is None
            else data["unit_security"],
            "note": data.get("note", ""),
        }


LineFormSet = forms.formset_factory(LineForm, extra=0, max_num=30, validate_max=True)


class DepositForm(RevisionForm):
    amount = MoneyField(label="Số tiền cọc nhận")
    method = forms.ChoiceField(label="Hình thức", choices=PAY_METHODS)
    reference = forms.CharField(
        label="Mã giao dịch ngân hàng (nếu có)", max_length=60, required=False
    )


class PickupForm(RevisionForm):
    """Amounts are not typed: the system collects exactly what is due."""

    rent_method = forms.ChoiceField(label="Tiền thuê thu bằng", choices=PAY_METHODS)
    security_method = forms.ChoiceField(
        label="Tiền thế chân thu bằng", choices=PAY_METHODS
    )
    reference = forms.CharField(
        label="Mã giao dịch (nếu chuyển khoản)", max_length=60, required=False
    )


class SettleForm(RevisionForm):
    method = forms.ChoiceField(label="Thu / hoàn tiền bằng", choices=PAY_METHODS)
    reference = forms.CharField(
        label="Mã giao dịch (nếu chuyển khoản)", max_length=60, required=False
    )


class ReturnForm(SettleForm):
    """Fees only; how many sets came back OK / broken / lost is read per line
    (fields ok_<line>, damaged_<line>, lost_<line>) by the view."""

    late_amount = MoneyField(label="Phí trễ hạn", required=False)
    damage_amount = MoneyField(label="Phí hư hỏng / bẩn", required=False)
    lost_amount = MoneyField(label="Đền bù mất đồ", required=False)
    other_amount = MoneyField(label="Phụ thu khác", required=False)
    charge_note = forms.CharField(
        label="Ghi chú phụ thu", max_length=200, required=False
    )
    owe = forms.BooleanField(
        label="Khách chưa trả phần phụ thu vượt tiền thế chân (ghi nợ)", required=False
    )

    @staticmethod
    def charges_from(data):
        note = data.get("charge_note", "")
        return [
            (reason, data.get(f"{reason}_amount") or 0, note)
            for reason in ("late", "damage", "lost", "other")
        ]


class StockForm(forms.Form):
    kind = forms.ChoiceField(label="Việc", choices=StockMove.KINDS)
    quantity = forms.IntegerField(label="Số bộ", min_value=1, max_value=500, initial=1)
    note = forms.CharField(label="Lý do / ghi chú", max_length=200, required=False)


class CancelForm(RevisionForm):
    refund_amount = MoneyField(label="Hoàn lại cho khách", required=False)
    method = forms.ChoiceField(label="Hình thức hoàn", choices=PAY_METHODS)
    reason = forms.CharField(label="Lý do hủy", max_length=300)


class VoidForm(forms.Form):
    reason = forms.CharField(label="Lý do hủy dòng", max_length=200)


class MultiplePhotoInput(forms.FileInput):
    allow_multiple_selected = True


class PhotosField(forms.FileField):
    """Several photos in one go (phone gallery or camera)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault(
            "widget",
            MultiplePhotoInput(
                attrs={"accept": "image/jpeg,image/png,image/webp", "multiple": True}
            ),
        )
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        files = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        files = [super(PhotosField, self).clean(one, initial) for one in files]
        if len(files) > MAX_PHOTOS:
            raise ValidationError(f"Mỗi lần chọn tối đa {MAX_PHOTOS} ảnh.")
        return [one for one in files if one]


class DesignForm(forms.ModelForm):
    """A design with its prices; a new design also gets its sizes (number of
    sets per size) and photos. Later changes of sets go through the stock
    card of each size."""

    rental_price = MoneyField(label="Giá thuê mặc định (đ/bộ)")
    security_deposit = MoneyField(label="Tiền thế chân mặc định (đ/bộ)")
    photos = PhotosField(
        label=f"Ảnh mẫu (chọn nhiều ảnh, tối đa {MAX_PHOTOS})", required=False
    )

    class Meta:
        model = Design
        fields = [
            "code",
            "name",
            "category",
            "color",
            "rental_price",
            "security_deposit",
            "active",
            "note",
        ]
        widgets = {
            "code": forms.TextInput(
                attrs={"placeholder": "VD: AD-DO", "autocapitalize": "characters"}
            ),
            "name": forms.TextInput(attrs={"placeholder": "VD: Áo dài đỏ thêu sen"}),
            "category": forms.TextInput(
                attrs={"placeholder": "VD: Áo dài, Vest, Váy cưới"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .designs import missing_sizes

        self.size_fields = []
        for code, label in missing_sizes(self.instance):
            name = f"size_{code}"
            self.fields[name] = forms.IntegerField(
                label=label,
                min_value=0,
                max_value=500,
                required=False,
                widget=forms.NumberInput(
                    attrs={"placeholder": "0", "inputmode": "numeric"}
                ),
            )
            self.size_fields.append(self[name])

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()

    def design_fields(self):
        return {name: self.cleaned_data[name] for name in self.Meta.fields}

    def sizes(self):
        return {
            field.name[len("size_") :]: self.cleaned_data.get(field.name) or 0
            for field in self.size_fields
        }


class PhotoForm(forms.Form):
    photos = PhotosField(label="Chọn ảnh (được chọn nhiều ảnh)")


class SizeForm(forms.Form):
    size = forms.ChoiceField(label="Size", choices=SIZES)
    sets = forms.IntegerField(label="Số bộ", min_value=1, max_value=500, initial=1)

    def __init__(self, *args, design=None, **kwargs):
        super().__init__(*args, **kwargs)
        if design is not None:
            from .designs import missing_sizes

            self.fields["size"].choices = missing_sizes(design)


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["name", "phone", "id_number", "address", "note"]


class SettingsForm(forms.ModelForm):
    bank_choice = forms.ChoiceField(
        label="Ngân hàng nhận cọc",
        required=False,
        choices=[("", "— Chọn ngân hàng —")]
        + [(b, f"{n} ({b})") for b, n in BANKS]
        + [("other", "Ngân hàng khác (nhập mã BIN)")],
    )

    class Meta:
        model = Settings
        fields = [
            "shop_name",
            "hotline",
            "address",
            "bank_bin",
            "bank_account",
            "account_name",
            "deposit_percent",
            "prepare_days",
            "late_fee_percent",
            "policy",
        ]
        widgets = {"policy": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["bank_bin"].required = False
        current = self.instance.bank_bin
        known = {b for b, _ in BANKS}
        self.fields["bank_choice"].initial = (
            current if current in known else ("other" if current else "")
        )

    def clean(self):
        data = super().clean()
        choice = data.get("bank_choice")
        if choice and choice != "other":
            data["bank_bin"] = choice
        name = (data.get("account_name") or "").strip()
        from .vietqr import ascii_note

        data["account_name"] = ascii_note(name, 50).upper()
        return data


CHARGE_REASONS = dict(Charge.REASONS)
