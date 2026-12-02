"""Cho thuê đồ: the money rules, with the owner's own example (02/12/2026)."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rental import money, reports, services
from rental.access import MANAGER_GROUP, STAFF_GROUP
from rental.forms import MoneyField
from rental.models import Booking, Customer, Item, Payment, Settings
from rental.vietqr import ascii_note, crc16, payload

K = 1000


class RentalTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.owner = User.objects.create_superuser("chu_thue", "o@example.test", "1")
        cls.staff = User.objects.create_user("nv_thue", password="1")
        cls.manager = User.objects.create_user("ql_thue", password="1")
        cls.outsider = User.objects.create_user("nv_kho", password="1")
        cls.staff.groups.add(Group.objects.get(name=STAFF_GROUP))
        cls.manager.groups.add(Group.objects.get(name=MANAGER_GROUP))
        cls.ao_dai = Item.objects.create(
            code="AD-01",
            name="Áo dài đỏ",
            size="M",
            rental_price=200 * K,
            security_deposit=500 * K,
            quantity=1,
        )
        cls.vest = Item.objects.create(
            code="VE-01",
            name="Vest đen",
            rental_price=300 * K,
            security_deposit=500 * K,
            quantity=5,
        )
        cls.today = timezone.localdate()

    def book(self, lines=None, pickup=None, days=2, deposit=None, user=None):
        customer = services.find_or_create_customer(
            user or self.staff, name="Chị A", phone="0901 234 567"
        )
        pickup = pickup or self.today
        return services.save_booking(
            user or self.staff,
            customer=customer,
            pickup_date=pickup,
            return_date=pickup + timedelta(days),
            lines=lines
            or [
                {
                    "item": self.ao_dai,
                    "quantity": 1,
                    "unit_price": 200 * K,
                    "unit_security": 500 * K,
                }
            ],
            deposit_required=deposit,
        )

    def pos(self, booking):
        return money.position(Booking.objects.get(pk=booking.pk))

    def rev(self, booking):
        return Booking.objects.get(pk=booking.pk).revision


class MoneyFlowTests(RentalTestCase):
    def test_owners_example_deposit_pickup_return(self):
        """Áo dài 200k: cọc 100k; lấy đồ trả 100k + thế chân 500k; trả đồ hoàn 500k."""
        booking = self.book()
        self.assertEqual(booking.status, "pending")
        self.assertEqual(booking.deposit_required, 100 * K)  # 50 % by default
        services.record_deposit(
            booking.pk, self.staff, amount=100 * K, method="transfer", reference="FT123"
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "reserved")
        p = self.pos(booking)
        self.assertEqual(
            (p.rent_paid, p.rent_due, p.security_due), (100 * K, 100 * K, 500 * K)
        )
        services.pickup(
            booking.pk,
            self.staff,
            rent_amount=100 * K,
            rent_method="cash",
            security_amount=500 * K,
            security_method="cash",
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "out")
        p = self.pos(booking)
        self.assertEqual((p.rent_due, p.security_held), (0, 500 * K))
        services.return_items(booking.pk, self.staff, charges=[], refund_amount=500 * K)
        booking.refresh_from_db()
        self.assertEqual(booking.status, "closed")
        self.assertTrue(self.pos(booking).settled)
        cash = reports.cash_summary(Payment.objects.all())
        self.assertEqual(
            (cash["in"], cash["out"], cash["net"]), (700 * K, 500 * K, 200 * K)
        )
        report = reports.period(self.today, self.today)
        self.assertEqual(report["revenue"]["total"], 200 * K)
        self.assertEqual(reports.holdings()["security"], 0)

    def test_security_deposit_multiplies_by_sets_and_prices_are_negotiated(self):
        booking = self.book(
            lines=[
                {
                    "item": self.vest,
                    "quantity": 3,
                    "unit_price": 250 * K,
                    "unit_security": 400 * K,
                }
            ]
        )
        self.assertEqual(booking.rental_total, 750 * K)
        self.assertEqual(booking.security_total, 1200 * K)
        self.assertEqual(booking.deposit_required, 375 * K)

    def test_fees_come_out_of_the_security_deposit(self):
        booking = self.book()
        services.record_deposit(booking.pk, self.staff, amount=100 * K, method="cash")
        services.pickup(
            booking.pk,
            self.staff,
            rent_amount=100 * K,
            rent_method="cash",
            security_amount=500 * K,
            security_method="cash",
        )
        services.return_items(
            booking.pk,
            self.staff,
            charges=[("late", 100 * K, "trễ 1 ngày"), ("damage", 50 * K, "")],
            use_security=True,
            refund_amount=350 * K,
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "closed")
        cash = reports.cash_summary(Payment.objects.all())
        self.assertEqual(cash["net"], 350 * K)  # 200k rent + 150k fees
        self.assertEqual(
            reports.period(self.today, self.today)["revenue"]["total"], 350 * K
        )

    def test_fees_larger_than_the_deposit_leave_the_booking_to_settle(self):
        booking = self.book()
        services.record_deposit(booking.pk, self.staff, amount=100 * K, method="cash")
        services.pickup(
            booking.pk,
            self.staff,
            rent_amount=100 * K,
            rent_method="cash",
            security_amount=500 * K,
            security_method="cash",
        )
        services.return_items(
            booking.pk, self.staff, charges=[("lost", 800 * K, "mất áo")]
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "returned")
        p = self.pos(booking)
        self.assertEqual((p.security_held, p.charges_due), (0, 300 * K))
        self.assertEqual(reports.holdings()["receivable"], 300 * K)
        with self.assertRaises(ValidationError):
            services.settle(booking.pk, self.staff, collect_amount=400 * K)
        services.settle(
            booking.pk, self.staff, collect_amount=300 * K, collect_method="transfer"
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "closed")

    def test_cancel_keeps_or_refunds_the_deposit(self):
        kept = self.book()
        services.record_deposit(kept.pk, self.staff, amount=100 * K, method="cash")
        services.cancel(
            kept.pk, self.manager, refund_amount=0, method="cash", reason="Khách đổi ý"
        )
        refunded = self.book(
            lines=[
                {
                    "item": self.vest,
                    "quantity": 1,
                    "unit_price": 300 * K,
                    "unit_security": 0,
                }
            ]
        )
        services.record_deposit(refunded.pk, self.staff, amount=150 * K, method="cash")
        with self.assertRaises(ValidationError):
            services.cancel(
                refunded.pk,
                self.manager,
                refund_amount=200 * K,
                method="cash",
                reason="x",
            )
        services.cancel(
            refunded.pk,
            self.manager,
            refund_amount=150 * K,
            method="transfer",
            reason="Cửa hàng hết đồ",
        )
        report = reports.period(self.today, self.today)
        self.assertEqual(report["revenue"]["kept"], 100 * K)
        self.assertEqual(report["counts"]["cancelled"], 2)
        self.assertEqual(Booking.objects.get(pk=kept.pk).status, "cancelled")
        with self.assertRaises(ValidationError):
            services.cancel(
                kept.pk, self.manager, refund_amount=0, method="cash", reason="lần 2"
            )

    def test_pickup_needs_the_full_rent_and_security(self):
        booking = self.book()
        services.record_deposit(booking.pk, self.staff, amount=100 * K, method="cash")
        with self.assertRaises(ValidationError):
            services.pickup(
                booking.pk,
                self.staff,
                rent_amount=50 * K,
                rent_method="cash",
                security_amount=500 * K,
                security_method="cash",
            )
        with self.assertRaises(ValidationError):
            services.pickup(
                booking.pk,
                self.staff,
                rent_amount=100 * K,
                rent_method="cash",
                security_amount=0,
                security_method="cash",
            )
        self.assertEqual(Payment.objects.filter(booking=booking).count(), 1)

    def test_deposit_cannot_exceed_the_rent_and_double_submit_is_refused(self):
        booking = self.book()
        with self.assertRaises(ValidationError):
            services.record_deposit(
                booking.pk, self.staff, amount=250 * K, method="cash"
            )
        old = self.rev(booking)
        services.record_deposit(
            booking.pk, self.staff, amount=50 * K, method="cash", revision=old
        )
        with self.assertRaises(ValidationError):
            services.record_deposit(
                booking.pk, self.staff, amount=50 * K, method="cash", revision=old
            )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "pending")  # 50k < 100k deposit
        self.assertEqual(self.pos(booking).rent_paid, 50 * K)

    def test_void_reverts_status_and_never_goes_negative(self):
        booking = self.book()
        services.record_deposit(booking.pk, self.staff, amount=100 * K, method="cash")
        deposit = Payment.objects.get(booking=booking, kind="deposit")
        with self.assertRaises(ValidationError):
            services.void_payment(deposit.pk, self.manager, reason="")
        services.void_payment(deposit.pk, self.manager, reason="Ghi nhầm đơn")
        booking.refresh_from_db()
        self.assertEqual(booking.status, "pending")
        self.assertEqual(self.pos(booking).rent_paid, 0)
        with self.assertRaises(ValidationError):
            services.void_payment(deposit.pk, self.manager, reason="lần 2")
        services.record_deposit(booking.pk, self.staff, amount=100 * K, method="cash")
        services.cancel(
            booking.pk, self.manager, refund_amount=100 * K, method="cash", reason="hủy"
        )
        deposit = Payment.objects.get(booking=booking, kind="deposit", voided_at=None)
        with self.assertRaises(ValidationError):
            services.void_payment(deposit.pk, self.manager, reason="sẽ âm")
        self.assertIsNone(Payment.objects.get(pk=deposit.pk).voided_at)


class AvailabilityTests(RentalTestCase):
    def test_one_set_cannot_be_held_twice(self):
        Settings.objects.update_or_create(pk=1, defaults={"prepare_days": 1})
        start = self.today + timedelta(10)
        first = self.book(pickup=start, days=2)  # day 10 → 12, ready again day 14
        services.record_deposit(first.pk, self.staff, amount=100 * K, method="cash")
        clash = self.book(pickup=start + timedelta(3), days=1)  # day 13: still washing
        with self.assertRaises(ValidationError):
            services.record_deposit(clash.pk, self.staff, amount=100 * K, method="cash")
        self.assertFalse(Payment.objects.filter(booking=clash).exists())
        later = self.book(pickup=start + timedelta(4), days=1)  # day 14: free
        services.record_deposit(later.pk, self.staff, amount=100 * K, method="cash")
        self.assertEqual(Booking.objects.get(pk=later.pk).status, "reserved")
        many = self.book(
            lines=[
                {
                    "item": self.vest,
                    "quantity": 5,
                    "unit_price": 300 * K,
                    "unit_security": 0,
                }
            ],
            pickup=start,
        )
        services.record_deposit(many.pk, self.staff, amount=750 * K, method="cash")
        one_more = self.book(
            lines=[
                {
                    "item": self.vest,
                    "quantity": 1,
                    "unit_price": 300 * K,
                    "unit_security": 0,
                }
            ],
            pickup=start,
        )
        with self.assertRaises(ValidationError):
            services.record_deposit(
                one_more.pk, self.staff, amount=150 * K, method="cash"
            )


class ScreensTests(RentalTestCase):
    def test_access_by_group(self):
        dashboard = reverse("rental_dashboard")
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(dashboard).status_code, 403)
        self.assertNotContains(self.client.get(reverse("dashboard")), dashboard)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(dashboard).status_code, 200)
        self.assertContains(self.client.get(reverse("dashboard")), dashboard)
        for name in (
            "rental_cashbook",
            "rental_reports",
            "rental_settings",
            "rental_item_new",
        ):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        booking = self.book()
        cancel = self.client.post(
            reverse("rental_cancel", args=[booking.pk]),
            {
                "revision": booking.revision,
                "refund_amount": "0",
                "method": "cash",
                "reason": "x",
            },
        )
        self.assertEqual(cancel.status_code, 403)
        self.client.force_login(self.manager)
        for name in (
            "rental_cashbook",
            "rental_reports",
            "rental_settings",
            "rental_item_new",
        ):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_whole_flow_through_the_screens(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("rental_booking_new"),
            {
                "customer_name": "Nguyễn Thị Lan",
                "customer_phone": "+84 901 111 222",
                "pickup_date": self.today.isoformat(),
                "return_date": (self.today + timedelta(1)).isoformat(),
                "deposit_required": "",
                "lines-TOTAL_FORMS": "2",
                "lines-INITIAL_FORMS": "0",
                "lines-MIN_NUM_FORMS": "0",
                "lines-MAX_NUM_FORMS": "30",
                "lines-0-item": self.ao_dai.pk,
                "lines-0-quantity": "1",
                "lines-0-unit_price": "",
                "lines-0-unit_security": "",
                "lines-1-item": "",
            },
        )
        booking = Booking.objects.get()
        self.assertRedirects(
            response, reverse("rental_booking_detail", args=[booking.pk])
        )
        self.assertEqual(booking.customer.phone, "0901111222")
        self.assertEqual(
            (booking.rental_total, booking.security_total), (200 * K, 500 * K)
        )
        detail = self.client.get(reverse("rental_booking_detail", args=[booking.pk]))
        self.assertContains(detail, "Nhận tiền cọc giữ đồ")
        self.client.post(
            reverse("rental_deposit", args=[booking.pk]),
            {"revision": booking.revision, "amount": "100k", "method": "transfer"},
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "reserved")
        self.client.post(
            reverse("rental_pickup", args=[booking.pk]),
            {
                "revision": booking.revision,
                "rent_amount": "100.000",
                "rent_method": "cash",
                "security_amount": "500000",
                "security_method": "cash",
            },
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "out")
        self.client.post(
            reverse("rental_return", args=[booking.pk]),
            {
                "revision": booking.revision,
                "use_security": "on",
                "late_amount": "50k",
                "collect_method": "cash",
                "refund_amount": "450k",
                "refund_method": "cash",
            },
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "closed")
        self.assertEqual(
            self.client.get(
                reverse("rental_booking_print", args=[booking.pk])
            ).status_code,
            200,
        )
        self.client.force_login(self.manager)
        cashbook = self.client.get(reverse("rental_cashbook"))
        self.assertEqual(cashbook.context["summary"]["net"], 250 * K)
        self.assertContains(self.client.get(reverse("rental_reports")), "250.000 đ")
        export = self.client.get(reverse("rental_cashbook"), {"export": "1"})
        self.assertIn("attachment", export["Content-Disposition"])

    def test_activity_log_names_rental_actions(self):
        from activity_log.models import Activity

        booking = self.book()
        self.client.force_login(self.staff)
        self.client.post(
            reverse("rental_deposit", args=[booking.pk]),
            {"revision": booking.revision, "amount": "100000", "method": "cash"},
        )
        row = Activity.objects.filter(action="rental_deposit").get()
        self.assertEqual(
            (row.label, row.category), ("Ghi nhận tiền cọc giữ đồ", "rental")
        )
        self.assertEqual(row.target, f"{booking.code} · Chị A")


class PublicPageTests(RentalTestCase):
    def test_customer_sees_amounts_and_qr_without_login_or_personal_data(self):
        Settings.objects.update_or_create(
            pk=1,
            defaults={
                "bank_bin": "970436",
                "bank_account": "0123456789",
                "account_name": "CUA HANG A",
            },
        )
        booking = self.book()
        url = reverse("rental_public_pay", args=[booking.public_token])
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "<svg")
        self.assertContains(page, booking.transfer_note)
        self.assertContains(page, "100.000 đ")
        self.assertNotContains(page, "0901234567")
        self.assertContains(page, "A · ***567")  # given name + last digits only
        self.assertEqual(money.position(booking).rent_after_deposit, 100 * K)
        self.assertIn("noindex", page["X-Robots-Tag"])
        self.client.post(reverse("rental_public_paid", args=[booking.public_token]))
        booking.refresh_from_db()
        self.assertIsNotNone(booking.customer_reported_paid_at)
        self.assertEqual(
            self.client.get(reverse("rental_public_pay", args=["sai-ma"])).status_code,
            404,
        )
        services.record_deposit(
            booking.pk, self.staff, amount=100 * K, method="transfer"
        )
        booking.refresh_from_db()
        self.assertIsNone(booking.customer_reported_paid_at)
        self.assertContains(self.client.get(url), "Đã nhận cọc")


class HelpersTests(TestCase):
    def test_vietqr_payload(self):
        self.assertEqual(crc16(b"123456789"), 0x29B1)  # CRC-16/CCITT-FALSE check value
        data = payload("970436", "0123456789", 100000, "TH000012 COC")
        self.assertTrue(data.startswith("000201010212"))
        self.assertIn("0010A000000727", data)
        self.assertIn("0006970436", data)
        self.assertIn("54061000005802VN", data)
        self.assertEqual(data[-8:-4], "6304")
        self.assertEqual(data[-4:], f"{crc16(data[:-4].encode()):04X}")
        self.assertEqual(
            ascii_note("Đặt cọc áo dài – chị Lan!"), "Dat coc ao dai chi Lan"
        )
        with self.assertRaises(ValueError):
            payload("12", "0123456789", 1000)

    def test_money_typing(self):
        field = MoneyField(required=False)
        for text, value in (
            ("200k", 200000),
            ("200.000", 200000),
            ("1,5tr", 1500000),
            ("", None),
            ("0", 0),
        ):
            self.assertEqual(field.clean(text), value, text)
        for text in ("abc", "1.2.3k", "-5"):
            with self.assertRaises(ValidationError):
                field.clean(text)

    def test_customer_found_by_phone(self):
        user = get_user_model().objects.create_user("x", password="1")
        first = services.find_or_create_customer(user, name="Lan", phone="0901 111 222")
        again = services.find_or_create_customer(
            user, name="Lan Nguyễn", phone="+84901111222"
        )
        self.assertEqual(first.pk, again.pk)
        self.assertEqual(Customer.objects.get().name, "Lan Nguyễn")
