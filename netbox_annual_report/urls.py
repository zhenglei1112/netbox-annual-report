from django.urls import path

from . import views

urlpatterns = [
    path("manage/", views.manage, name="manage"),
    path("entry/", views.entry, name="entry"),
    path("<int:year>/", views.report, name="report"),
    path("<int:year>/state/", views.state, name="state"),
]
