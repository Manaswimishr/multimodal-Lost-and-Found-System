from django.urls import path

from . import views

app_name = "claims"

urlpatterns = [
    path("my-claims/", views.MyClaimsView.as_view(), name="my_claims"),
    path("claims/<int:pk>/", views.ClaimDetailView.as_view(), name="detail"),
    path("items/<int:pk>/claim/", views.ClaimCreateView.as_view(), name="create"),
]
