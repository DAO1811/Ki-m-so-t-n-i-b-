from . import services


def face_context(request):
    if not services.enabled():
        return {"face_login_enabled": False}
    user = getattr(request, "user", None)
    return {
        "face_login_enabled": True,
        "face_required": bool(user is not None and services.required(user)),
    }
