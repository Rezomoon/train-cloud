import pytest
from django.urls import reverse
from apps.infrastructure.tests.factories import DataCenterSystemFactory
from apps.users.tests.factories import UserFactory
from apps.vps.tests.factories import VPSFactory

#

@pytest.mark.django_db
class TestPlans():

    def test_non_admin_cant_manage(self,user,auth_client):
        dc = DataCenterSystemFactory()
        response = auth_client.post(
            reverse("create-plan"),
            data = {
            "name" : "PlanName",
            "price" : 100,
            "description" : " Plan Dsecription ",
            "cpu" : 16,
            "ram": 16,
            "storage": 16,
            "is_active": "True",
            "data_center" : dc.uuid
            },
            format="json"
        )
        assert response.status_code == 403

    def test_user_instances(self, user, auth_client):
        vps_instance = VPSFactory(
            user = user,
        )
        response = auth_client.get(
            reverse("vps-list"),
        )
        assert response.status_code == 200
        assert response.data[0]["uuid"] == str(vps_instance.uuid)
