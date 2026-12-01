from django.urls import path

from . import views

app_name = "items"

urlpatterns = [
    path("browse/", views.BrowseItemsView.as_view(), name="browse"),
    path("items/<int:pk>/", views.ItemDetailView.as_view(), name="detail"),
    path("report/<str:kind>/", views.ReportCreateView.as_view(), name="report_create"),
    path("reports/<int:pk>/edit/", views.ReportEditView.as_view(), name="edit"),
    path("reports/<int:pk>/withdraw/", views.ReportWithdrawView.as_view(), name="withdraw"),
    path("my-reports/", views.MyReportsView.as_view(), name="my_reports"),
]
