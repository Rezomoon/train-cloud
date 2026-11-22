from django.urls import path
from apps.vps.api.views import (
    VPSPlansView,
    VPSPlanDetailView,
    VPSPlanUpdateView,
    DurationListView,
    PurchaseVPSView,
    VPSListView,
    VPSDetailView,
    TerminateVPSAPIView,
    CreateVPSPlanView,
)
urlpatterns = [
    path("", VPSListView.as_view(), name="vps-list"),
    path("plans/", VPSPlansView.as_view(), name="vps-plans"),
    path("create-plan/",CreateVPSPlanView.as_view(), name = "create-plan"),
    path("plans/<uuid:plan_id>/", VPSPlanDetailView.as_view(), name="vps-plan-detail"),
    path("plans/<uuid:plan_id>/update/", VPSPlanUpdateView.as_view(), name="vps-plan-update"),
    path("durations/", DurationListView.as_view(), name="vps-durations"),
    path("purchase/", PurchaseVPSView.as_view(), name="vps-purchase"),
    path("<uuid:vps_id>/", VPSDetailView.as_view(), name="vps-detail"),
    path("<uuid:vps_id>/terminate/", TerminateVPSAPIView.as_view(), name="vps-terminate"),
]
