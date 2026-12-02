"""Record what signed-in users do: every data-changing request and download.

Placed right after AuthenticationMiddleware. process_view only runs for a
request that passed the CSRF check and every lock (app lock, face scan,
revoked device), so blocked requests never look like actions. Permission
refusals (403) from FunctionAccessMiddleware are recorded as "Bị chặn".
"""

import logging

from . import recorder

logger = logging.getLogger(__name__)


class ActivityLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        state = getattr(request, "_activity_log", None)
        if state is not None:
            try:
                recorder.after_response(request, response, state)
            except Exception:  # noqa: BLE001 - never break the response
                logger.exception("Không ghi được nhật ký hoạt động")
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        try:
            state = recorder.before_view(request, view_kwargs)
        except Exception:  # noqa: BLE001
            logger.exception("Không chuẩn bị được nhật ký hoạt động")
            state = None
        if state is not None:
            request._activity_log = state
        return None
