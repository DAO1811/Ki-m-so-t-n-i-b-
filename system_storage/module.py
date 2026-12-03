from foundation.modules import Module, register

# Admin-only screens, linked from the administration menu (core/navigation.py).
register(
    Module(
        key="system_storage",
        label="Lưu trữ hệ thống",
        icon="grid",
        order=95,
        view_prefixes=("system_storage.",),
        guard=lambda request, name, kwargs, codes: False,
        labels={
            "drive_settings": "Google Drive",
            "storage_settings": "Dung lượng & báo cáo",
        },
    )
)
