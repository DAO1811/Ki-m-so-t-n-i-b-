from foundation.modules import Module, register

# No menu: the assistant opens inside the page the user is already on.
register(
    Module(
        key="assistant",
        label="Trợ lý AI",
        icon="message",
        order=100,
        view_prefixes=("ai_assistant.",),
        guard=lambda request, name, kwargs, codes: "assistant_use" in codes,
    )
)
