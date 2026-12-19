from django.urls import path

from . import views

urlpatterns = [
    path("", views.overview, name="processes"),
    path("new/", views.new, name="process_new"),
    path("register/", views.register, name="process_register"),
    path("guide/", views.guide, name="process_guide"),
    path("departments/", views.departments, name="process_departments"),
    path(
        "departments/<int:pk>/",
        views.department_edit,
        name="process_department_edit",
    ),
    path("members/", views.members, name="process_members"),
    path("members/<int:pk>/", views.member_edit, name="process_member_edit"),
    path("<int:pk>/", views.detail, name="process_detail"),
    path("<int:pk>/edit/", views.edit, name="process_edit"),
    path("<int:pk>/submit/", views.submit, name="process_submit"),
    path("<int:pk>/review/", views.review, name="process_review"),
    path("<int:pk>/approve/", views.approve, name="process_approve"),
    path("<int:pk>/withdraw/", views.withdraw, name="process_withdraw"),
    path("<int:pk>/reopen/", views.reopen, name="process_reopen"),
    path("<int:pk>/cancel/", views.cancel, name="process_cancel"),
    path("<int:pk>/revise/", views.revise, name="process_revise"),
    path("<int:pk>/issue/", views.issue, name="process_issue"),
    path("<int:pk>/retire/", views.retire, name="process_retire"),
    path("<int:pk>/files/", views.file_add, name="process_file_add"),
    path(
        "<int:pk>/print/<int:number>/",
        views.print_view,
        name="process_print",
    ),
    path("files/<int:pk>/", views.file_view, name="process_file"),
    path("files/<int:pk>/remove/", views.file_remove, name="process_file_remove"),
]
