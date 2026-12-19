from django import forms
from django.contrib.auth import get_user_model

from .models import DOC_TYPES, Department, Member

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class NewDocumentForm(forms.Form):
    doc_type = forms.ChoiceField(label="Loại tài liệu", choices=DOC_TYPES)
    department = forms.ModelChoiceField(
        label="Phòng ban", queryset=Department.objects.none(), empty_label=None
    )
    title = forms.CharField(
        label="Tên tài liệu",
        max_length=200,
        widget=forms.TextInput(
            attrs={"placeholder": "Ví dụ: Quy trình nhập kho hàng hóa"}
        ),
    )

    def __init__(self, *args, departments, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = departments


class RegisterForm(NewDocumentForm):
    number = forms.IntegerField(
        label="Số thứ tự (STT trong mã)",
        min_value=1,
        max_value=9999,
        help_text="Ví dụ mã QĐ-RISKC-001 thì nhập 1.",
    )
    edition_number = forms.IntegerField(
        label="Lần ban hành", min_value=1, max_value=99, initial=1
    )
    issue_date = forms.DateField(label="Ngày ban hành", widget=DATE)
    effective_date = forms.DateField(label="Ngày hiệu lực", widget=DATE)
    signed = forms.FileField(
        label="Bản đã ký (PDF)",
        required=False,
        help_text="Có thể tải lên sau ở trang tài liệu.",
    )


class IssueForm(forms.Form):
    issue_date = forms.DateField(label="Ngày ban hành", widget=DATE)
    effective_date = forms.DateField(label="Ngày hiệu lực", widget=DATE)
    signed = forms.FileField(label="Bản đã ký (PDF)", required=False)


class RetireForm(forms.Form):
    retired_on = forms.DateField(label="Ngày hết hiệu lực", widget=DATE)
    reason = forms.CharField(
        label="Lý do thu hồi",
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 2}),
    )


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = [
            "code",
            "name",
            "reserved_sop",
            "reserved_qd",
            "reserved_hd",
            "is_active",
        ]
        widgets = {
            "code": forms.TextInput(
                attrs={"placeholder": "RISKC", "autocapitalize": "characters"}
            ),
            "name": forms.TextInput(attrs={"placeholder": "Kiểm soát nội bộ"}),
        }
        help_texts = {
            "reserved_sop": "Số cuối đã dùng trên giấy trước khi dùng phần mềm (0 nếu chưa có).",
        }


class MemberForm(forms.Form):
    user = forms.ModelChoiceField(
        label="Tài khoản", queryset=get_user_model().objects.none()
    )
    role = forms.ChoiceField(label="Vai trò", choices=Member.ROLES)
    departments = forms.ModelMultipleChoiceField(
        label="Thuộc phòng ban",
        queryset=Department.objects.filter(is_active=True),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    can_approve = forms.BooleanField(
        label="Được phê duyệt tài liệu (Giám đốc / người có thẩm quyền)",
        required=False,
        help_text="Chỉ người được đánh dấu (và Admin) mới được chọn ở ô Phê duyệt. Chỉ Admin thay đổi ô này.",
    )

    def __init__(self, *args, users, roles, can_appoint=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].queryset = users
        self.fields["user"].label_from_instance = (
            lambda u: f"{u.get_full_name() or u.get_username()} ({u.get_username()})"
        )
        self.fields["role"].choices = roles
        if not can_appoint:
            del self.fields["can_approve"]
