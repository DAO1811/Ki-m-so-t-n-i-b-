from urllib.parse import urlsplit

from django.contrib.auth.views import LoginView
from django.shortcuts import redirect

from .forms import GuardedAuthenticationForm

# Where a signed-in user must not be sent back to from the sign-in page: these
# would bring them straight back here, or cannot be opened (sign-out is POST
# only). The app's front page runs the lock and face checks instead.
NOT_AFTER_SIGN_IN = ("/login", "/logout", "/face", "/unlock")


def _signed_in_target(value):
    from passkeys.services import safe_next

    target = safe_next(value)
    path = urlsplit(target).path
    if any(path == p or path.startswith(p + "/") for p in NOT_AFTER_SIGN_IN):
        return "/"
    return target


class GuardedLoginView(LoginView):
    template_name = "login.html"
    authentication_form = GuardedAuthenticationForm

    def get(self, request, *args, **kwargs):
        # v131: the session is still signed in (app icon or bookmark saved on
        # this page, an old tab, the Back button). The page would start the
        # face scan and could only answer "Bạn đã đăng nhập." again and again,
        # so go on into the app; the app lock and the face check still apply.
        if request.user.is_authenticated:
            return redirect(
                _signed_in_target(request.GET.get(self.redirect_field_name))
            )
        return super().get(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        # A fresh password sign-in lets this browser turn on Face ID right away
        # without typing the password again (owner request 23/11/2026).
        from passkeys.services import mark_password_login

        mark_password_login(self.request)
        return response
