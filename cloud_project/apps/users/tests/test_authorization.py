import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.infrastructure.tests.factories import DataCenterSystemFactory
from apps.orders.services import create_purchase_order
from apps.users.tests.factories import AdminUserFactory, UserFactory
from apps.vps.tests.factories import DurationFactory, PlanFactory, VPSFactory


def _client(user=None):
    client = APIClient()
    if user is not None:
        client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestAuthenticationAndAuthorization:
    def test_unauthenticated_user_cannot_create_order(self):
        response = _client().post(
            reverse("order-purchase"),
            {},
            format="json",
        )

        assert response.status_code == 401

    def test_user_cannot_retrieve_other_users_order(self):
        owner = UserFactory()
        other_user = UserFactory()

        data_center = DataCenterSystemFactory()
        plan = PlanFactory(data_center=data_center)
        duration = DurationFactory(data_center=data_center)

        order = create_purchase_order(
            owner,
            plan.uuid,
            duration.uuid,
            vps_name="Owner VPS",
        )

        response = _client(other_user).get(
            reverse("order-detail", kwargs={"uuid": order.uuid})
        )

        assert response.status_code == 404

    def test_user_cannot_access_other_users_instance(self):
        owner = UserFactory()
        other_user = UserFactory()
        vps = VPSFactory(user=owner)

        client = _client(other_user)

        detail_response = client.get(
            reverse("vps-detail", kwargs={"vps_id": vps.uuid})
        )
        terminate_response = client.post(
            reverse("vps-terminate", kwargs={"vps_id": vps.uuid})
        )

        assert detail_response.status_code == 404
        assert terminate_response.status_code == 404

    def test_non_admin_user_cannot_manage_plans(self):
        regular_user = UserFactory()
        admin_user = AdminUserFactory()
        data_center = DataCenterSystemFactory()

        create_payload = {
            "name": "Managed Plan",
            "price": "100.00",
            "description": "Plan created through the API",
            "cpu": 2,
            "ram": 4,
            "storage": 40,
            "is_active": True,
            "data_center": str(data_center.uuid),
        }

        regular_create = _client(regular_user).post(
            reverse("create-plan"),
            create_payload,
            format="json",
        )
        admin_create = _client(admin_user).post(
            reverse("create-plan"),
            create_payload,
            format="json",
        )

        assert regular_create.status_code == 403
        assert admin_create.status_code == 201

        plan = PlanFactory()
        update_url = reverse(
            "vps-plan-update",
            kwargs={"plan_id": plan.uuid},
        )

        regular_update = _client(regular_user).patch(
            update_url,
            {"is_active": False},
            format="json",
        )
        admin_update = _client(admin_user).patch(
            update_url,
            {"is_active": False},
            format="json",
        )

        assert regular_update.status_code == 403
        assert admin_update.status_code == 200

        plan.refresh_from_db()
        assert plan.is_active is False
