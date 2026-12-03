from django.urls import path

from . import drive_views, storage_views

urlpatterns = [
    path("settings/storage/", storage_views.storage_settings, name="storage_settings"),
    path(
        "settings/storage/measure/",
        storage_views.storage_measure,
        name="storage_measure",
    ),
    path(
        "settings/storage/download/",
        storage_views.storage_download,
        name="storage_download",
    ),
    path(
        "settings/storage/drive-usage/",
        storage_views.storage_drive_usage,
        name="storage_drive_usage",
    ),
    path(
        "settings/storage/export/", storage_views.storage_export, name="storage_export"
    ),
    path("settings/drive/", drive_views.drive_settings, name="drive_settings"),
    path("settings/drive/connect/", drive_views.drive_connect, name="drive_connect"),
    path("settings/drive/callback/", drive_views.drive_callback, name="drive_callback"),
    path(
        "settings/drive/picker-token/",
        drive_views.drive_picker_token,
        name="drive_picker_token",
    ),
    path("settings/drive/folder/", drive_views.drive_folder, name="drive_folder"),
    path("settings/drive/check/", drive_views.drive_check, name="drive_check"),
]
