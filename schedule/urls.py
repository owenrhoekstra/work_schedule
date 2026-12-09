from django.urls import path

from . import views

urlpatterns = [
    path("", views.schedule_spa, name="schedule_spa"),
    path(
        "employees/<uuid:pk>/defaults/",
        views.employee_defaults,
        name="employee_defaults",
    ),
    path(
        "employees/<uuid:pk>/details/",
        views.employee_details,
        name="employee_details",
    ),
    path(
        "employees/<uuid:pk>/schedule/change/",
        views.schedule_change,
        name="schedule_change",
    ),
    path(
        "employees/<uuid:pk>/schedule/add/",
        views.schedule_add,
        name="schedule_add",
    ),
    path(
        "employees/<uuid:pk>/schedule/preview/",
        views.pattern_form_preview,
        name="pattern_form_preview",
    ),
    path(
        "employees/<uuid:employee_pk>/patterns/<uuid:pk>/",
        views.pattern_edit,
        name="pattern_edit",
    ),
    path(
        "patterns/<uuid:pk>/delete/",
        views.delete_pattern,
        name="delete_pattern",
    ),
    path(
        "settings/employees/<uuid:pk>/deactivate/",
        views.settings_deactivate_employee,
        name="settings_deactivate_employee",
    ),
    path(
        "settings/employees/<uuid:pk>/cancel-deactivation/",
        views.settings_cancel_deactivation,
        name="settings_cancel_deactivation",
    ),
    path(
        "settings/employees/<uuid:pk>/send-welcome/",
        views.send_welcome,
        name="send_welcome",
    ),
    path("print/", views.print_schedule, name="print_schedule"),
    path("qr/", views.qr_code, name="qr_code"),
]
