"""Cho thuê đồ: money rules (owner's example 02/12/2026) and the clothes stock."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rental import availability, money, reports, services
from rental.access import MANAGER_GROUP, STAFF_GROUP
from rental.forms import MoneyField
from rental.models import Booking, Customer, Item, Payment, Settings, StockMove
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
            quantity=2,
        )
        cls.today = timezone.localdate()

    def line(self, item=None, quantity=1, price=None, security=None):
        item = item or self.ao_dai
        return {
            "item": item,
            "quantity": quantity,
            "unit_price": item.rental_price if price is None else price,
            "unit_security": item.security_deposit if security is None else security,
        }

    def book(self, lines=None, pickup=None, days=2, deposit=None):
        customer = services.find_or_create_customer(
            self.staff, name="Chị A", phone="0901 234 567"
        )
        pickup = pickup or self.today
        return services.save_booking(
            self.staff,
            customer=customer,
            pickup_date=pickup,
            return_date=pickup + timedelta(days),
            lines=lines or [self.line()],
            deposit_required=deposit,
        )

    def reserve(self, booking, amount=None):
        amount = amount or Booking.objects.get(pk=booking.pk).deposit_required
        return services.record_deposit(
            booking.pk, self.staff, amount=amount, method="cash"
        )

    def hand_over(self, booking):
        return services.pickup(
            booking.pk, self.staff, rent_method="cash", security_method="cash"
        )

    def pos(self, booking):
        return money.position(Booking.objects.get(pk=booking.pk))

    def outcome(self, booking, ok=None, damaged=0, lost=0):
        line = Booking.objects.get(pk=booking.pk).lines.get()
        ok = line.quantity - damaged - lost if ok is None else ok
        return {line.pk: (ok, damaged, lost)}


class MoneyFlowTests(RentalTestCase):
    def test_owners_example_amounts_are_computed_not_typed(self):
        """Áo dài 200k: cọc 100k; lấy đồ thu 100k + thế chân 500k; trả đủ hoàn 500k."""
        booking = self.book()
        self.assertEqual(
            (booking.status, booking.deposit_required), ("pending", 100 * K)
        )
        services.record_deposit(
            booking.pk, self.staff, amount=100 * K, method="transfer", reference="FT1"
        )
        self.assertEqual(Booking.objects.get(pk=booking.pk).status, "reserved")
        self.hand_over(booking)
        p = self.pos(booking)
        self.assertEqual((p.rent_due, p.security_held), (0, 500 * K))
        services.return_items(
            booking.pk, self.staff, outcomes=self.outcome(booking), charges=[]
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "closed")
        cash = reports.cash_summary(Payment.objects.all())
        self.assertEqual(
            (cash["in"], cash["out"], cash["net"]), (700 * K, 500 * K, 200 * K)
        )
        self.assertEqual(
            reports.period(self.today, self.today)["revenue"]["total"], 200 * K
        )

    def test_security_deposit_multiplies_by_sets_and_prices_are_negotiated(self):
        booking = self.book(lines=[self.line(self.vest, 2, 250 * K, 400 * K)])
        self.assertEqual(
            (booking.rental_total, booking.security_total), (500 * K, 800 * K)
        )
        self.assertEqual(booking.deposit_required, 250 * K)

    def test_fees_come_out_of_the_deposit_and_broken_sets_go_to_repair(self):
        booking = self.book()
        self.reserve(booking)
        self.hand_over(booking)
        services.return_items(
            booking.pk,
            self.staff,
            outcomes=self.outcome(booking, damaged=1),
            charges=[("late", 100 * K, "trễ 1 ngày"), ("damage", 50 * K, "rách tay")],
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "closed")
        refund = Payment.objects.get(booking=booking, kind="security_refund")
        self.assertEqual(refund.amount, 350 * K)
        self.ao_dai.refresh_from_db()
        self.assertEqual((self.ao_dai.quantity, self.ao_dai.damaged), (1, 1))
        move = StockMove.objects.get(item=self.ao_dai, kind="damage")
        self.assertEqual((move.booking_id, move.damaged_after), (booking.pk, 1))
        self.assertEqual(reports.cash_summary(Payment.objects.all())["net"], 350 * K)

    def test_lost_set_leaves_the_stock_and_the_deposit_covers_it(self):
        booking = self.book()
        self.reserve(booking)
        self.hand_over(booking)
        services.return_items(
            booking.pk,
            self.staff,
            outcomes=self.outcome(booking, lost=1),
            charges=[("lost", 500 * K, "")],
        )
        self.ao_dai.refresh_from_db()
        self.assertEqual(self.ao_dai.quantity, 0)
        self.assertEqual(Booking.objects.get(pk=booking.pk).status, "closed")
        self.assertFalse(
            Payment.objects.filter(booking=booking, kind="security_refund").exists()
        )

    def test_customer_may_owe_fees_beyond_the_deposit(self):
        booking = self.book()
        self.reserve(booking)
        self.hand_over(booking)
        services.return_items(
            booking.pk,
            self.staff,
            outcomes=self.outcome(booking, lost=1),
            charges=[("lost", 800 * K, "")],
            owe=True,
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "returned")
        self.assertEqual(reports.holdings()["receivable"], 300 * K)
        services.settle(booking.pk, self.staff, method="transfer")
        booking.refresh_from_db()
        self.assertEqual(booking.status, "closed")
        self.assertEqual(
            Payment.objects.get(booking=booking, kind="charge_paid").amount, 300 * K
        )

    def test_return_counts_must_add_up(self):
        booking = self.book()
        self.reserve(booking)
        self.hand_over(booking)
        with self.assertRaises(ValidationError):
            services.return_items(
                booking.pk, self.staff, outcomes=self.outcome(booking, ok=0), charges=[]
            )
        self.assertEqual(Booking.objects.get(pk=booking.pk).status, "out")

    def test_cancel_keeps_or_refunds_the_deposit(self):
        kept = self.book()
        self.reserve(kept)
        services.cancel(
            kept.pk, self.manager, refund_amount=0, method="cash", reason="Khách đổi ý"
        )
        refunded = self.book(lines=[self.line(self.vest)])
        self.reserve(refunded)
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
            method="cash",
            reason="Hết đồ",
        )
        report = reports.period(self.today, self.today)
        self.assertEqual(
            (report["revenue"]["kept"], report["counts"]["cancelled"]), (100 * K, 2)
        )

    def test_deposit_limits_double_submit_and_past_dates(self):
        booking = self.book()
        with self.assertRaises(ValidationError):
            services.record_deposit(
                booking.pk, self.staff, amount=250 * K, method="cash"
            )
        old = Booking.objects.get(pk=booking.pk).revision
        services.record_deposit(
            booking.pk, self.staff, amount=50 * K, method="cash", revision=old
        )
        with self.assertRaises(ValidationError):
            services.record_deposit(
                booking.pk, self.staff, amount=50 * K, method="cash", revision=old
            )
        self.assertEqual(Booking.objects.get(pk=booking.pk).status, "pending")
        with self.assertRaises(ValidationError):
            self.book(pickup=self.today - timedelta(1))

    def test_automatic_deposit_follows_the_lines_custom_deposit_is_kept(self):
        auto = self.book()
        auto = services.save_booking(
            self.staff,
            booking=auto,
            customer=auto.customer,
            pickup_date=auto.pickup_date,
            return_date=auto.return_date,
            lines=[self.line(price=300 * K)],
        )
        self.assertEqual(auto.deposit_required, 150 * K)
        custom = self.book(deposit=80 * K)
        self.assertFalse(custom.deposit_auto)
        self.assertEqual(custom.deposit_required, 80 * K)

    def test_editing_lines_rechecks_whether_the_paid_deposit_still_holds_the_set(self):
        booking = self.book()
        self.reserve(booking)  # 100k of the automatic 100k

        def edit(price):
            current = Booking.objects.get(pk=booking.pk)
            return services.save_booking(
                self.staff,
                booking=current,
                customer=current.customer,
                pickup_date=current.pickup_date,
                return_date=current.return_date,
                lines=[self.line(price=price)],
                revision=current.revision,
            )

        bigger = edit(400 * K)  # deposit becomes 200k, only 100k paid
        self.assertEqual((bigger.status, bigger.deposit_required), ("pending", 200 * K))
        back = edit(200 * K)  # 100k paid covers the 100k deposit again
        self.assertEqual(back.status, "reserved")
        self.assertIsNotNone(back.reserved_at)

    def test_void_reverts_status_and_never_goes_negative(self):
        booking = self.book()
        self.reserve(booking)
        deposit = Payment.objects.get(booking=booking, kind="deposit")
        services.void_payment(deposit.pk, self.manager, reason="Ghi nhầm")
        self.assertEqual(Booking.objects.get(pk=booking.pk).status, "pending")
        self.reserve(booking)
        services.cancel(
            booking.pk, self.manager, refund_amount=100 * K, method="cash", reason="hủy"
        )
        deposit = Payment.objects.get(booking=booking, kind="deposit", voided_at=None)
        with self.assertRaises(ValidationError):
            services.void_payment(deposit.pk, self.manager, reason="sẽ âm")


class StockTests(RentalTestCase):
    def test_busiest_day_decides_not_the_sum_of_bookings(self):
        """2 vests: A uses one on days 10–11, B one on days 14–15; C needs one
        for days 10–15. On no day are more than 2 sets needed, so C fits."""
        Settings.objects.update_or_create(pk=1, defaults={"prepare_days": 1})
        day = self.today + timedelta(10)
        for start in (day, day + timedelta(4)):
            self.reserve(self.book(lines=[self.line(self.vest)], pickup=start, days=1))
        long = self.book(lines=[self.line(self.vest)], pickup=day, days=5)
        self.reserve(long)
        self.assertEqual(Booking.objects.get(pk=long.pk).status, "reserved")
        both = self.book(lines=[self.line(self.vest, 2)], pickup=day, days=5)
        with self.assertRaises(ValidationError):
            self.reserve(both)

    def test_washing_days_count_from_the_real_return(self):
        Settings.objects.update_or_create(pk=1, defaults={"prepare_days": 1})
        booking = self.book()
        self.reserve(booking)
        self.hand_over(booking)
        services.return_items(
            booking.pk, self.staff, outcomes=self.outcome(booking), charges=[]
        )
        (row,) = availability.stock([self.ao_dai])
        self.assertEqual((row["washing"], row["ready"], row["free_today"]), (1, 0, 0))
        tomorrow = self.book(pickup=self.today + timedelta(1), days=1)
        with self.assertRaises(ValidationError):
            self.reserve(tomorrow)
        later = self.book(pickup=self.today + timedelta(2), days=1)
        self.reserve(later)

    def test_broken_sets_are_not_rented_until_repaired(self):
        services.adjust_stock(
            self.vest.pk, self.manager, kind="damage", quantity=2, note="ố"
        )
        booking = self.book(lines=[self.line(self.vest)])
        with self.assertRaises(ValidationError):
            self.reserve(booking)
        services.adjust_stock(self.vest.pk, self.manager, kind="repaired", quantity=1)
        self.reserve(booking)
        with self.assertRaises(ValidationError):
            services.adjust_stock(
                self.vest.pk, self.manager, kind="repaired", quantity=5
            )
        with self.assertRaises(ValidationError):
            services.adjust_stock(
                self.vest.pk, self.manager, kind="lost", quantity=1, note=""
            )
        services.adjust_stock(
            self.vest.pk, self.manager, kind="scrap", quantity=1, note="hỏng nặng"
        )
        self.vest.refresh_from_db()
        self.assertEqual((self.vest.quantity, self.vest.damaged), (1, 0))
        self.assertEqual(
            list(
                StockMove.objects.filter(item=self.vest).values_list("kind", flat=True)
            ),
            ["scrap", "repaired", "damage"],
        )

    def test_loss_after_reservation_shows_a_shortage_and_blocks_pickup(self):
        booking = self.book(pickup=self.today)
        self.reserve(booking)
        services.adjust_stock(
            self.ao_dai.pk, self.manager, kind="lost", quantity=1, note="mất khi giặt"
        )
        (row,) = availability.stock([Item.objects.get(pk=self.ao_dai.pk)])
        self.assertEqual(row["shortage"], (self.today, 1))
        with self.assertRaises(ValidationError):
            self.hand_over(booking)

    def test_where_every_set_is(self):
        out = self.book(lines=[self.line(self.vest)])
        self.reserve(out)
        self.hand_over(out)
        later = self.book(
            lines=[self.line(self.vest)], pickup=self.today + timedelta(5)
        )
        self.reserve(later)
        (row,) = availability.stock([self.vest])
        self.assertEqual(
            (
                row["total"],
                row["out"],
                row["ready"],
                row["promised"],
                row["free_today"],
            ),
            (2, 1, 1, 1, 1),
        )


class ScreensTests(RentalTestCase):
    def test_access_by_group(self):
        dashboard = reverse("rental_dashboard")
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(dashboard).status_code, 403)
        self.assertNotContains(self.client.get(reverse("dashboard")), dashboard)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(dashboard).status_code, 200)
        self.assertEqual(self.client.get(reverse("rental_items")).status_code, 200)
        for name in (
            "rental_cashbook",
            "rental_reports",
            "rental_settings",
            "rental_item_new",
            "rental_design_new",
        ):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        adjust = self.client.post(
            reverse("rental_stock_adjust", args=[self.vest.pk]),
            {"kind": "add", "quantity": "1"},
        )
        self.assertEqual(adjust.status_code, 403)
        self.client.force_login(self.manager)
        for name in (
            "rental_cashbook",
            "rental_reports",
            "rental_settings",
            "rental_design_new",
        ):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        # The old "Thêm đồ" link now opens the design form (sizes + photos).
        self.assertRedirects(
            self.client.get(reverse("rental_item_new")), reverse("rental_design_new")
        )

    def test_booking_screen_warns_instead_of_renaming_the_customer(self):
        Customer.objects.create(name="Lan", phone="0901111222", created_by=self.staff)
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("rental_booking_new"),
            {
                "customer_name": "Hùng",
                "customer_phone": "0901 111 222",
                "pickup_date": self.today.isoformat(),
                "return_date": (self.today + timedelta(1)).isoformat(),
                "deposit_required": "",
                "lines-TOTAL_FORMS": "1",
                "lines-INITIAL_FORMS": "0",
                "lines-MIN_NUM_FORMS": "0",
                "lines-MAX_NUM_FORMS": "30",
                "lines-0-item": self.ao_dai.pk,
                "lines-0-quantity": "1",
            },
            follow=True,
        )
        self.assertEqual(Customer.objects.get().name, "Lan")
        self.assertContains(response, "đã có khách Lan")

    def test_whole_flow_through_the_screens(self):
        self.client.force_login(self.staff)
        free = self.client.get(
            reverse("rental_free"),
            {
                "from": self.today.isoformat(),
                "to": (self.today + timedelta(1)).isoformat(),
            },
        ).json()["items"]
        self.assertEqual(free[str(self.ao_dai.pk)], {"free": 1, "usable": 1})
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
                "lines-1-item": "",
            },
        )
        booking = Booking.objects.get()
        self.assertRedirects(
            response, reverse("rental_booking_detail", args=[booking.pk])
        )
        detail = self.client.get(reverse("rental_booking_detail", args=[booking.pk]))
        self.assertContains(detail, "Việc tiếp theo")
        self.assertContains(detail, "Nhận tiền cọc giữ đồ: 100.000 đ")
        self.client.post(
            reverse("rental_deposit", args=[booking.pk]),
            {"revision": booking.revision, "amount": "100k", "method": "transfer"},
        )
        booking.refresh_from_db()
        self.assertContains(
            self.client.get(reverse("rental_booking_detail", args=[booking.pk])),
            "600.000 đ",  # collected at pickup: 100k rent + 500k security
        )
        self.client.post(
            reverse("rental_pickup", args=[booking.pk]),
            {
                "revision": booking.revision,
                "rent_method": "cash",
                "security_method": "cash",
            },
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "out")
        line = booking.lines.get()
        self.client.post(
            reverse("rental_return", args=[booking.pk]),
            {
                "revision": booking.revision,
                f"ok_{line.pk}": "1",
                f"damaged_{line.pk}": "0",
                f"lost_{line.pk}": "0",
                "late_amount": "50k",
                "method": "cash",
            },
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "closed")
        self.assertEqual(
            Payment.objects.get(booking=booking, kind="security_refund").amount, 450 * K
        )
        page = self.client.get(
            reverse("rental_items"), {"from": self.today.isoformat()}
        )
        self.assertContains(page, "Chờ giặt")
        self.assertContains(
            self.client.get(reverse("rental_item_detail", args=[self.ao_dai.pk])),
            "Thẻ kho",
        )
        self.client.force_login(self.manager)
        self.assertEqual(
            self.client.get(reverse("rental_cashbook")).context["summary"]["net"],
            250 * K,
        )
        self.assertContains(self.client.get(reverse("rental_reports")), "250.000 đ")

    def test_new_item_stock_is_written_on_the_stock_card(self):
        self.client.force_login(self.manager)
        self.client.post(
            reverse("rental_design_new"),
            {
                "code": "AD-02",
                "name": "Áo dài xanh",
                "rental_price": "150k",
                "security_deposit": "400k",
                "size_M": "3",
                "active": "on",
            },
        )
        item = Item.objects.get(code="AD-02-M")
        self.assertEqual((item.quantity, item.size, item.name), (3, "M", "Áo dài xanh"))
        self.assertEqual(StockMove.objects.get(item=item).kind, "add")
        self.client.post(
            reverse("rental_stock_adjust", args=[item.pk]),
            {"kind": "damage", "quantity": "1", "note": "rách"},
        )
        item.refresh_from_db()
        self.assertEqual(item.damaged, 1)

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
        self.assertContains(page, "<svg")
        self.assertContains(page, booking.transfer_note)
        self.assertNotContains(page, "0901234567")
        self.assertContains(page, "A · ***567")
        self.assertIn("noindex", page["X-Robots-Tag"])
        self.client.post(reverse("rental_public_paid", args=[booking.public_token]))
        booking.refresh_from_db()
        self.assertIsNotNone(booking.customer_reported_paid_at)
        self.assertEqual(
            self.client.get(reverse("rental_public_pay", args=["sai"])).status_code, 404
        )
        self.reserve(booking)
        self.assertContains(self.client.get(url), "Đã nhận cọc")


class HelpersTests(TestCase):
    def test_vietqr_payload(self):
        self.assertEqual(crc16(b"123456789"), 0x29B1)
        data = payload("970436", "0123456789", 100000, "TH000012 COC")
        self.assertTrue(data.startswith("000201010212"))
        self.assertIn("0010A000000727", data)
        self.assertIn("54061000005802VN", data)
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

    def test_new_booking_with_a_known_phone_keeps_the_customers_details(self):
        user = get_user_model().objects.create_user("y", password="1")
        services.find_or_create_customer(
            user, name="Lan", phone="0901 111 222", id_number="001", address=""
        )
        other = services.find_or_create_customer(
            user,
            name="Hùng",
            phone="0901111222",
            id_number="002",
            address="Q1",
            overwrite=False,
        )
        saved = Customer.objects.get()
        self.assertEqual((saved.name, saved.id_number), ("Lan", "001"))
        self.assertEqual(saved.address, "Q1")  # blank details are still filled
        self.assertEqual(other.kept_details, ["name", "id_number"])
