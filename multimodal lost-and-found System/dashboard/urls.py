from django.urls import path

from . import admin_views, views

app_name = "dashboard"

urlpatterns = [
    path("dashboard/", views.StudentDashboardView.as_view(), name="home"),
    path("staff/", admin_views.AdminHomeView.as_view(), name="admin_home"),
    path("staff/reports/", admin_views.AdminReportListView.as_view(), name="admin_reports"),
    path("staff/reports/<int:pk>/", admin_views.AdminReportDetailView.as_view(), name="admin_report_detail"),
    path("staff/claims/", admin_views.AdminClaimListView.as_view(), name="admin_claims"),
    path("staff/claims/<int:pk>/", admin_views.AdminClaimDetailView.as_view(), name="admin_claim_detail"),
    path("staff/users/", admin_views.AdminUserListView.as_view(), name="admin_users"),
    path("staff/users/<int:pk>/", admin_views.AdminUserDetailView.as_view(), name="admin_user_detail"),
    path("staff/users/<int:pk>/toggle/", admin_views.AdminUserToggleView.as_view(), name="admin_user_toggle"),
    path("staff/categories/", admin_views.AdminCategoryListView.as_view(), name="admin_categories"),
    path("staff/categories/<int:pk>/", admin_views.AdminCategoryEditView.as_view(), name="admin_category_edit"),
    path("staff/locations/", admin_views.AdminLocationListView.as_view(), name="admin_locations"),
    path("staff/locations/<int:pk>/", admin_views.AdminLocationEditView.as_view(), name="admin_location_edit"),
    path("staff/analytics/", admin_views.AdminAnalyticsView.as_view(), name="admin_analytics"),
    path("staff/analytics/export/", admin_views.AdminAnalyticsExportView.as_view(), name="admin_analytics_export"),
    path("staff/notifications/", admin_views.AdminNotificationListView.as_view(), name="admin_notifications"),
]
