from django.urls import reverse

from foundation.modules import Module, register


def chat_menu(request, route, access):
    if not access.get("chat_use"):
        return None
    return [
        {
            "label": "",
            "items": [
                {
                    "label": "Hội thoại của tôi",
                    "icon": "message",
                    "url": reverse("chat_home"),
                    "active": route.startswith("chat_"),
                }
            ],
        }
    ]


register(
    Module(
        key="chat",
        label="Nhắn tin",
        icon="message",
        order=30,
        menu=chat_menu,
        view_prefixes=("chat.",),
        guard=lambda request, name, kwargs, codes: "chat_use" in codes,
        labels={"chat_home": "Nhắn tin", "chat_room": "Cuộc trò chuyện"},
    )
)
