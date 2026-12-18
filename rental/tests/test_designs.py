"""Cho thuê v3 (owner request 03/12/2026): designs rented in sizes S..XXXL,
photos stored in the connected Google Drive folder."""

import importlib
import json
from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from inventory.models import DriveConnection, StoredFile
from rental import availability, designs, photos, reports, services
from rental.access import MANAGER_GROUP, STAFF_GROUP
from rental.models import Design, DesignPhoto, Item, StockMove

K = 1000


def picture(color="red", size=(2000, 1200), name="anh.png"):
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format="PNG")
    return SimpleUploadedFile(name, output.getvalue(), content_type="image/png")


def said(response):
    return " | ".join(str(m) for m in get_messages(response.wsgi_request))


@override_settings(DEBUG=True, PRIVATE_MEDIA_PROVIDER="database")
class DesignTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.staff = User.objects.create_user("nv_mau", password="1")
        cls.manager = User.objects.create_user("ql_mau", password="1")
        cls.outsider = User.objects.create_user("nv_ngoai", password="1")
        cls.staff.groups.add(Group.objects.get(name=STAFF_GROUP))
        cls.manager.groups.add(Group.objects.get(name=MANAGER_GROUP))
        cls.today = timezone.localdate()

    def create(self, code="AD-DO", name="Áo dài đỏ", **sizes):
        return designs.save_design(
            self.manager,
            fields={
                "code": code,
                "name": name,
                "category": "Áo dài",
                "color": "Đỏ",
                "rental_price": 200 * K,
                "security_deposit": 500 * K,
                "active": True,
                "note": "",
            },
            sizes=sizes or {"S": 1, "M": 2},
        )

    def size(self, design, size):
        return design.sizes.get(size=size)

    def form_data(self, **extra):
        return {
            "code": "ad-do",
            "name": "Áo dài đỏ",
            "category": "Áo dài",
            "color": "Đỏ",
            "rental_price": "200k",
            "security_deposit": "500k",
            "active": "on",
            **extra,
        }

    def book(self, item, quantity=1, days=1):
        customer = services.find_or_create_customer(
            self.staff, name="Chị B", phone="0909 000 111"
        )
        return services.save_booking(
            self.staff,
            customer=customer,
            pickup_date=self.today,
            return_date=self.today + timedelta(days),
            lines=[
                {
                    "item": item,
                    "quantity": quantity,
                    "unit_price": item.rental_price,
                    "unit_security": item.security_deposit,
                }
            ],
        )


class SizeTests(DesignTestCase):
    def test_new_design_gets_one_stock_row_per_size_in_order(self):
        self.client.force_login(self.manager)
        response = self.client.post(
            reverse("rental_design_new"),
            self.form_data(size_XXXL="1", size_S="2", size_M="0"),
        )
        design = Design.objects.get()
        self.assertRedirects(
            response, reverse("rental_design_detail", args=[design.pk])
        )
        self.assertEqual(design.code, "AD-DO")  # typed in lower case
        sizes = designs.sizes_of(design)
        self.assertEqual(
            [(i.code, i.size, i.quantity, i.rental_price) for i in sizes],
            [("AD-DO-S", "S", 2, 200 * K), ("AD-DO-XXXL", "XXXL", 1, 200 * K)],
        )
        self.assertEqual(
            list(StockMove.objects.values_list("kind", "quantity", "note")),
            [("add", 1, "Bộ ban đầu"), ("add", 2, "Bộ ban đầu")],
        )
        self.assertEqual(str(sizes[0]), "Áo dài đỏ · size S")
        page = self.client.get(reverse("rental_items"))
        self.assertContains(page, "Áo dài đỏ")
        self.assertContains(page, "Thẻ kho size XXXL")
        self.assertEqual(page.context["totals"]["total"], 3)

    def test_a_design_needs_a_size_from_s_to_xxxl(self):
        self.client.force_login(self.manager)
        page = self.client.post(reverse("rental_design_new"), self.form_data())
        self.assertContains(page, "ít nhất một size")
        self.assertFalse(Design.objects.exists())
        with self.assertRaises(ValidationError):
            self.create(XS=1)
        design = self.create(S=1)
        with self.assertRaises(ValidationError):
            designs.add_size(design.pk, self.manager, size="S", sets=1)
        with self.assertRaises(ValidationError):
            designs.add_size(design.pk, self.manager, size="M", sets=0)
        form = self.client.get(reverse("rental_design_edit", args=[design.pk]))
        self.assertNotIn("size_S", form.context["form"].fields)
        self.assertIn("size_XXXL", form.context["form"].fields)

    def test_add_size_from_the_design_page_manager_only(self):
        design = self.create(S=1)
        url = reverse("rental_size_add", args=[design.pk])
        self.client.force_login(self.staff)
        self.assertEqual(
            self.client.post(url, {"size": "XL", "sets": "2"}).status_code, 403
        )
        self.client.force_login(self.manager)
        self.client.post(url, {"size": "XL", "sets": "2"})
        item = self.size(design, "XL")
        self.assertEqual((item.code, item.quantity), ("AD-DO-XL", 2))
        self.assertEqual(item.moves.get().kind, "add")

    def test_editing_a_design_changes_its_sizes_not_old_bookings(self):
        design = self.create(S=1, M=1)
        booking = self.book(self.size(design, "M"))
        self.client.force_login(self.manager)
        self.client.post(
            reverse("rental_design_edit", args=[design.pk]),
            self.form_data(
                code="AD-DO2", name="Áo dài đỏ sen", rental_price="250k", size_L="1"
            ),
        )
        self.assertEqual(
            sorted(design.sizes.values_list("code", "name", "rental_price")),
            [
                ("AD-DO2-L", "Áo dài đỏ sen", 250 * K),
                ("AD-DO2-M", "Áo dài đỏ sen", 250 * K),
                ("AD-DO2-S", "Áo dài đỏ sen", 250 * K),
            ],
        )
        self.assertEqual(booking.lines.get().unit_price, 200 * K)
        self.client.post(
            reverse("rental_design_edit", args=[design.pk]),
            self.form_data(code="AD-DO2", active=""),
        )
        self.assertFalse(design.sizes.filter(active=True).exists())

    def test_each_size_has_its_own_free_sets(self):
        design = self.create(S=1, M=1)
        small, medium = self.size(design, "S"), self.size(design, "M")
        booking = self.book(medium)
        services.record_deposit(
            booking.pk, self.staff, amount=booking.deposit_required, method="cash"
        )
        free = availability.free_map(self.today, self.today + timedelta(1))
        self.assertEqual(free[medium.pk], (0, 1))
        self.assertEqual(free[small.pk], (1, 1))
        with self.assertRaisesMessage(ValidationError, "Áo dài đỏ · size M: cần 1 bộ"):
            services.record_deposit(
                self.book(medium).pk, self.staff, amount=100 * K, method="cash"
            )

    def test_booking_form_lists_sizes_under_each_design(self):
        design = self.create(S=1, M=1)
        photos.add(design, self.manager, picture())
        other = self.create(code="VE-01", name="Vest đen", XL=1)
        self.client.force_login(self.staff)
        page = self.client.get(reverse("rental_booking_new"))
        html = page.content.decode()
        self.assertIn('<optgroup label="AD-DO · Áo dài đỏ">', html)
        self.assertIn("Áo dài đỏ · size M", html)
        self.assertLess(
            html.index("Áo dài đỏ · size S"), html.index("Áo dài đỏ · size M")
        )
        defaults = json.loads(page.context["item_defaults"])
        cover = design.cover
        self.assertEqual(
            defaults[str(self.size(design, "S").pk)]["photo"],
            reverse("rental_photo", args=[cover.pk, "thumb"]),
        )
        self.assertEqual(defaults[str(self.size(other, "XL").pk)]["photo"], "")

    def test_report_counts_a_design_across_its_sizes(self):
        design = self.create(S=2, M=2)
        customer = services.find_or_create_customer(
            self.staff, name="Chị C", phone="0909 222 333"
        )
        booking = services.save_booking(
            self.staff,
            customer=customer,
            pickup_date=self.today,
            return_date=self.today + timedelta(1),
            lines=[
                {
                    "item": item,
                    "quantity": 1,
                    "unit_price": 200 * K,
                    "unit_security": 500 * K,
                }
                for item in (self.size(design, "M"), self.size(design, "S"))
            ],
        )
        services.record_deposit(booking.pk, self.staff, amount=200 * K, method="cash")
        services.pickup(
            booking.pk, self.staff, rent_method="cash", security_method="cash"
        )
        (row,) = reports.period(self.today, self.today)["items"]
        self.assertEqual(
            (row["name"], row["sets"], row["sizes"], row["bookings"]),
            ("AD-DO · Áo dài đỏ", 2, "S 1 · M 1", 1),
        )

    def test_old_rows_get_a_design_when_upgrading(self):
        migration = importlib.import_module(
            "rental.migrations.0003_designs_sizes_photos"
        )
        old = Item.objects.create(
            code="CU-01", name="Áo cũ", size="m", rental_price=1, security_deposit=1
        )
        odd = Item.objects.create(
            code="CU-02", name="Nón", size="Free", rental_price=1, security_deposit=1
        )
        migration.designs_for_old_items(apps, None)
        old.refresh_from_db()
        odd.refresh_from_db()
        self.assertEqual(
            (old.design.code, old.design.name, old.size), ("CU-01", "Áo cũ", "M")
        )
        self.assertEqual((odd.design.code, odd.size), ("CU-02", ""))


class PhotoTests(DesignTestCase):
    def test_photos_are_resized_kept_and_shown_by_permission(self):
        design = self.create()
        self.client.force_login(self.manager)
        response = self.client.post(
            reverse("rental_design_photos", args=[design.pk]),
            {"photos": [picture("red"), picture("blue", name="xanh.png")]},
        )
        self.assertIn("Đã lưu 2 ảnh", said(response))
        first, second = design.photos.all()
        stored = first.file
        self.assertEqual(
            (stored.context_key, stored.content_type, stored.provider),
            (f"rental:{design.pk}", "image/jpeg", "database"),
        )
        with Image.open(BytesIO(bytes(stored.data))) as image:
            self.assertEqual(max(image.size), 1600)
        thumb = reverse("rental_photo", args=[first.pk, "thumb"])
        self.client.force_login(self.staff)
        answer = self.client.get(thumb)
        self.assertEqual(
            (answer.status_code, answer["Content-Type"]), (200, "image/jpeg")
        )
        with Image.open(BytesIO(answer.content)) as image:
            self.assertEqual(max(image.size), 360)
        self.assertIn("private", answer["Cache-Control"])
        self.assertEqual(
            self.client.get(reverse("rental_photo", args=[first.pk, "x"])).status_code,
            404,
        )
        page = self.client.get(reverse("rental_items"))
        self.assertContains(page, thumb)
        self.assertNotContains(
            self.client.get(reverse("rental_design_detail", args=[design.pk])),
            reverse("rental_design_photos", args=[design.pk]),
        )  # staff see the photos, only managers change them
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(thumb).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(thumb).status_code, 302)

    def test_same_photo_twice_is_kept_once_and_at_most_eight(self):
        design = self.create()
        photos.add(design, self.manager, picture("red"))
        photos.add(design, self.manager, picture("red"))
        self.assertEqual(design.photos.count(), 1)
        for n in range(7):
            photos.add(design, self.manager, picture((n * 30, 10, 10)))
        self.assertEqual(design.photos.count(), photos.MAX_PHOTOS)
        with self.assertRaisesMessage(ValidationError, "tối đa 8 ảnh"):
            photos.add(design, self.manager, picture("green"))

    def test_a_bad_file_never_loses_the_design_or_the_good_photos(self):
        self.client.force_login(self.manager)
        response = self.client.post(
            reverse("rental_design_new"),
            self.form_data(
                size_M="1",
                photos=[
                    SimpleUploadedFile(
                        "loi.png", b"not an image", content_type="image/png"
                    ),
                    picture(),
                ],
            ),
        )
        design = Design.objects.get()
        self.assertEqual(design.photos.count(), 1)
        text = said(response)
        self.assertIn("loi.png", text)
        self.assertIn("Đã lưu 1 ảnh", text)

    def test_remove_and_cover(self):
        design = self.create()
        first = photos.add(design, self.manager, picture("red"))
        second = photos.add(design, self.manager, picture("blue"))
        self.client.force_login(self.manager)
        self.client.post(reverse("rental_photo_cover", args=[design.pk, second.pk]))
        self.assertEqual(design.cover, second)
        self.client.post(reverse("rental_photo_delete", args=[design.pk, second.pk]))
        self.assertEqual(list(design.photos.all()), [first])
        self.assertTrue(StoredFile.objects.filter(pk=second.file_id).exists())
        other = self.create(code="VE-01", name="Vest", S=1)
        response = self.client.post(
            reverse("rental_photo_delete", args=[other.pk, first.pk])
        )
        self.assertIn("không còn trong mẫu", said(response))
        self.assertTrue(design.photos.filter(pk=first.pk).exists())

    def test_customer_page_shows_only_this_bookings_photos(self):
        design = self.create()
        mine = photos.add(design, self.manager, picture("red"))
        other = self.create(code="VE-01", name="Vest", S=1)
        theirs = photos.add(other, self.manager, picture("blue"))
        booking = self.book(self.size(design, "M"))
        page = self.client.get(
            reverse("rental_public_pay", args=[booking.public_token])
        )
        url = reverse("rental_public_photo", args=[booking.public_token, mine.pk])
        self.assertContains(page, url)
        self.assertContains(page, "size M")
        answer = self.client.get(url)
        self.assertEqual(
            (answer.status_code, answer["Content-Type"]), (200, "image/jpeg")
        )
        self.assertEqual(
            self.client.get(
                reverse("rental_public_photo", args=[booking.public_token, theirs.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("rental_public_photo", args=["sai-ma", mine.pk])
            ).status_code,
            404,
        )

    def test_activity_log_names_design_and_photo_actions(self):
        from activity_log.models import Activity

        self.client.force_login(self.manager)
        self.client.post(reverse("rental_design_new"), self.form_data(size_S="1"))
        design = Design.objects.get()
        self.client.post(
            reverse("rental_design_photos", args=[design.pk]), {"photos": [picture()]}
        )
        row = Activity.objects.get(action="rental_design_photos")
        self.assertEqual(
            (row.label, row.category, row.target),
            ("Thêm ảnh mẫu đồ (lưu vào Google Drive)", "rental", "AD-DO · Áo dài đỏ"),
        )
        self.assertTrue(Activity.objects.filter(action="rental_design_new").exists())


class DriveTests(DesignTestCase):
    @override_settings(PRIVATE_MEDIA_PROVIDER="drive")
    def test_photos_go_to_the_connected_drive_folder_and_come_back_from_it(self):
        design = self.create()
        upload = picture()
        with patch("inventory.drive.upload", return_value="drive-file-1") as sent:
            self.client.force_login(self.manager)
            response = self.client.post(
                reverse("rental_design_photos", args=[design.pk]), {"photos": [upload]}
            )
        self.assertIn("Google Drive đã kết nối", said(response))
        photo = design.photos.get()
        self.assertEqual(
            (photo.file.provider, photo.file.drive_id, photo.file.data),
            ("drive", "drive-file-1", None),
        )
        content, kind, _sha, context, filename = sent.call_args.args
        self.assertEqual(kind, "image/jpeg")
        self.assertEqual(
            context,
            {"kind": "rental", "key": str(design.pk), "name": "AD-DO · Áo dài đỏ"},
        )
        self.assertTrue(filename.startswith("cho-thue-AD-DO-"))
        with patch("inventory.drive.download", return_value=content) as fetched:
            for _ in range(2):
                answer = self.client.get(
                    reverse("rental_photo", args=[photo.pk, "thumb"])
                )
                self.assertEqual(answer.status_code, 200)
        self.assertEqual(fetched.call_count, 1)  # the small copy is cached

    @override_settings(PRIVATE_MEDIA_PROVIDER="drive")
    def test_drive_down_is_said_plainly_and_nothing_is_attached(self):
        design = self.create()
        with patch(
            "inventory.drive.upload",
            side_effect=ValidationError("Google Drive chưa phản hồi"),
        ):
            with self.assertRaisesMessage(
                ValidationError, "Google Drive chưa phản hồi"
            ):
                photos.add(design, self.manager, picture())
        self.assertFalse(DesignPhoto.objects.exists())
        self.assertFalse(StoredFile.objects.exists())

    def test_drive_folder_is_cho_thue_do_then_the_design(self):
        from inventory import drive

        DriveConnection.objects.create(
            connected_by=self.manager,
            folder_id="goc",
            folder_name="Thư mục thử",
            account_email="thu@example.test",
            encrypted_refresh_token="thu",
        )
        made = []

        def folder(token, parent, title, key):
            made.append((parent, title, key))
            return f"thu-muc-{len(made)}"

        with (
            patch("inventory.drive.access_token", return_value="thu"),
            patch("inventory.drive.folder", side_effect=folder),
            patch(
                "inventory.drive.google_request",
                side_effect=[{"files": []}, {"id": "tep-1", "size": "3"}],
            ),
            transaction.atomic(),
        ):
            stored = drive.upload(
                b"abc",
                "image/jpeg",
                "sha",
                {"kind": "rental", "key": "7", "name": "AD-DO · Áo dài đỏ"},
                "cho-thue-AD-DO.jpg",
            )
        self.assertEqual(stored, "tep-1")
        self.assertEqual(
            made,
            [
                ("goc", "Cho thuê đồ", "rental"),
                ("thu-muc-1", "AD-DO · Áo dài đỏ", "rental-design-7"),
            ],
        )

    @override_settings(DEBUG=False, PRIVATE_MEDIA_PROVIDER="database")
    def test_online_copy_without_drive_keeps_the_design_and_refuses_the_photo(self):
        self.client.force_login(self.manager)
        response = self.client.post(
            reverse("rental_design_new"),
            self.form_data(size_S="1", photos=[picture()]),
        )
        self.assertTrue(Design.objects.filter(code="AD-DO").exists())
        self.assertIn("phải dùng Google Drive", said(response))
        self.assertFalse(StoredFile.objects.exists())
        # The pages say it before anyone picks a photo.
        design = Design.objects.get(code="AD-DO")
        for url in (
            reverse("rental_design_new"),
            reverse("rental_design_detail", args=[design.pk]),
        ):
            page = self.client.get(url).content.decode()
            self.assertIn(
                "Bản thử online không nối Google Drive nên không lưu ảnh", page
            )
            self.assertNotIn("lưu vào database", page)
