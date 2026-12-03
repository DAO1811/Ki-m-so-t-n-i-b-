from django.urls import path

from . import views

urlpatterns = [
    path("face/", views.scan, name="face_scan"),
    path("face/api/challenge/", views.challenge),
    path("face/api/enroll/", views.enroll),
    path("face/api/verify/", views.verify),
    path("face/api/login/challenge/", views.login_challenge),
    path("face/api/login/", views.login),
]
