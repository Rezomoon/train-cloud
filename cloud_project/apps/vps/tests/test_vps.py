import pytest
from apps.vps.tests.factories import VPSFactory, PlanFactory, DurationFactory
from django.urls import reverse
from apps.infrastructure.tests.factories import OperatingSystemFactory
#



# @pytest.mark.django_db
# class TestVPS():
#     def test_vps_purchase(self, user, auth_client):
#         plan = PlanFactory()
#         duration = DurationFactory()
#         os = OperatingSystemFactory()
#         response = auth_client.post(
#             reverse(""),
#         )

