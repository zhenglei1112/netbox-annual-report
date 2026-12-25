from django.http import HttpResponse
from django.urls import include, path

from netbox_annual_report.urls import urlpatterns as annual

urlpatterns = [
    path("", lambda r: HttpResponse("home"), name="home"),
    path(
        "plugins/",
        include(([path("annual-report/", include((annual, "netbox_annual_report")))], "plugins")),
    ),
]
