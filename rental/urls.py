from django.urls import path

from . import design_views, stock_views, views

urlpatterns = [
    path("rental/", views.dashboard, name="rental_dashboard"),
    path("rental/bookings/", views.bookings, name="rental_bookings"),
    path("rental/bookings/new/", views.booking_new, name="rental_booking_new"),
    path(
        "rental/bookings/<int:pk>/", views.booking_detail, name="rental_booking_detail"
    ),
    path(
        "rental/bookings/<int:pk>/edit/", views.booking_edit, name="rental_booking_edit"
    ),
    path(
        "rental/bookings/<int:pk>/deposit/",
        views.booking_deposit,
        name="rental_deposit",
    ),
    path(
        "rental/bookings/<int:pk>/pickup/", views.booking_pickup, name="rental_pickup"
    ),
    path(
        "rental/bookings/<int:pk>/return/", views.booking_return, name="rental_return"
    ),
    path(
        "rental/bookings/<int:pk>/settle/", views.booking_settle, name="rental_settle"
    ),
    path(
        "rental/bookings/<int:pk>/cancel/", views.booking_cancel, name="rental_cancel"
    ),
    path(
        "rental/bookings/<int:pk>/print/",
        views.booking_print,
        name="rental_booking_print",
    ),
    path(
        "rental/payments/<int:pk>/void/", views.payment_void, name="rental_void_payment"
    ),
    path("rental/customers/", views.customers, name="rental_customers"),
    path(
        "rental/customers/<int:pk>/edit/",
        views.customer_edit,
        name="rental_customer_edit",
    ),
    path("rental/items/", stock_views.inventory, name="rental_items"),
    path("rental/items/<int:pk>/", stock_views.item_detail, name="rental_item_detail"),
    path(
        "rental/items/<int:pk>/stock/",
        stock_views.stock_adjust,
        name="rental_stock_adjust",
    ),
    path("rental/api/free/", stock_views.free_api, name="rental_free"),
    path("rental/items/new/", stock_views.item_new, name="rental_item_new"),
    path("rental/items/<int:pk>/edit/", stock_views.item_edit, name="rental_item_edit"),
    # Mẫu đồ: sizes S..XXXL and photos (kept in the connected Google Drive).
    path("rental/designs/new/", design_views.design_form, name="rental_design_new"),
    path(
        "rental/designs/<int:pk>/",
        design_views.design_detail,
        name="rental_design_detail",
    ),
    path(
        "rental/designs/<int:pk>/edit/",
        design_views.design_form,
        name="rental_design_edit",
    ),
    path(
        "rental/designs/<int:pk>/photos/",
        design_views.design_photos,
        name="rental_design_photos",
    ),
    path(
        "rental/designs/<int:pk>/photos/<int:photo_pk>/delete/",
        design_views.photo_delete,
        name="rental_photo_delete",
    ),
    path(
        "rental/designs/<int:pk>/photos/<int:photo_pk>/cover/",
        design_views.photo_cover,
        name="rental_photo_cover",
    ),
    path(
        "rental/designs/<int:pk>/sizes/",
        design_views.size_add,
        name="rental_size_add",
    ),
    path(
        "rental/photos/<int:pk>/<str:name>/",
        design_views.photo_file,
        name="rental_photo",
    ),
    path("rental/cashbook/", views.cashbook, name="rental_cashbook"),
    path("rental/reports/", views.report, name="rental_reports"),
    path("rental/settings/", views.settings_page, name="rental_settings"),
    # Public: the customer's deposit page (unguessable link, no login).
    path("rental/pay/<str:token>/", views.public_pay, name="rental_public_pay"),
    path("rental/pay/<str:token>/paid/", views.public_paid, name="rental_public_paid"),
    path(
        "rental/pay/<str:token>/photos/<int:pk>/",
        design_views.public_photo,
        name="rental_public_photo",
    ),
]
