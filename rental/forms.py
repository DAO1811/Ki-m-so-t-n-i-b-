import re
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError

from .banks import BANKS
from .models import Charge, Customer, Item, Payment, Settings, StockMove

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


class ItemForm(forms.ModelForm):
    """The number of sets is set once here; later changes go through the
    stock card (nhập thêm, hỏng, sửa xong, mất, thanh lý)."""

    rental_price = MoneyField(label="Giá thuê mặc định (đ/bộ)")
    security_deposit = MoneyField(label="Tiền thế chân mặc định (đ/bộ)")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields.pop("quantity")
        else:
            self.fields["quantity"].label = "Số bộ ban đầu"

    class Meta:
        model = Item
        fields = [
            "code",
            "name",
            "category",
            "size",
            "color",
            "rental_price",
            "security_deposit",
            "quantity",
            "active",
            "note",
        ]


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
