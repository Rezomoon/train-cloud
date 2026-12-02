import uuid
from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.infrastructure.tests.factories import DataCenterSystemFactory
from apps.orders.models import OrderStatusChoices
from apps.orders.services import create_purchase_order
from apps.users.tests.factories import UserFactory
from apps.vps.models import StatusChoices, VPS
from apps.vps.services import create_provisioning_vps_from_order
from apps.vps.tasks import provision_vps_task, terminate_vps_task
from apps.vps.tests.factories import DurationFactory, PlanFactory


def _order_with_vps(
    user,
    vps_status=StatusChoices.PROVISIONING,
    order_status=OrderStatusChoices.PROVISIONING,
):
    data_center = DataCenterSystemFactory()
    plan = PlanFactory(data_center=data_center)
    duration = DurationFactory(data_center=data_center)

    order = create_purchase_order(
        user,
        plan.uuid,
        duration.uuid,
        vps_name=f"task-vps-{uuid.uuid4().hex[:8]}",
    )
    vps = create_provisioning_vps_from_order(order)

    vps.status = vps_status
    vps.save(update_fields=["status"])

    order.status = order_status
    order.save(update_fields=["status"])
    order.refresh_from_db()

    return order, vps


@pytest.mark.django_db
class TestVPSProvisioningAndTermination:
    def test_provisioning_success_updates_order(self):
        user = UserFactory()
        order, vps = _order_with_vps(user)

        provision_vps_task.apply(args=[str(order.uuid)])

        vps.refresh_from_db()
        order.refresh_from_db()

        assert vps.status == StatusChoices.ACTIVE
        assert vps.ip_address is not None
        assert vps.provider_instance_id is not None
        assert order.status == OrderStatusChoices.ACTIVE

    def test_provisioning_failure_updates_order(self):
        user = UserFactory()
        order, vps = _order_with_vps(user)

        with patch(
            "apps.infrastructure.providers.mock.create_instance",
            side_effect=RuntimeError("provider unavailable"),
        ):
            provision_vps_task.apply(args=[str(order.uuid)])

        vps.refresh_from_db()
        order.refresh_from_db()

        assert vps.status == StatusChoices.ERROR
        assert order.status == OrderStatusChoices.FAILED

    def test_duplicate_provisioning_does_not_create_duplicate_servers(self):
        user = UserFactory()
        order, _ = _order_with_vps(user)

        result = {
            "instance_id": "mock-inst-once",
            "ip_address": "10.0.0.5",
            "status": "ACTIVE",
        }

        with patch(
            "apps.infrastructure.providers.mock.create_instance",
            return_value=result,
        ) as create_instance:
            provision_vps_task.apply(args=[str(order.uuid)])
            provision_vps_task.apply(args=[str(order.uuid)])

        assert create_instance.call_count == 1
        assert VPS.objects.filter(user=user).count() == 1

    def test_termination_is_handled_correctly(self):
        user = UserFactory()
        order, vps = _order_with_vps(
            user,
            vps_status=StatusChoices.ACTIVE,
            order_status=OrderStatusChoices.ACTIVE,
        )
        vps.ip_address = "10.0.0.9"
        vps.provider_instance_id = "mock-inst-terminate"
        vps.save(update_fields=["ip_address", "provider_instance_id"])

        client = APIClient()
        client.force_authenticate(user=user)

        with patch("apps.vps.tasks.terminate_vps_task.delay"):
            response = client.post(
                reverse("vps-terminate", kwargs={"vps_id": vps.uuid})
            )

        assert response.status_code == 202

        vps.refresh_from_db()
        assert vps.status == StatusChoices.TERMINATING

        with patch(
            "apps.infrastructure.providers.mock.delete_instance",
            return_value=True,
        ) as delete_instance:
            terminate_vps_task.apply(args=[str(vps.uuid)])

        vps.refresh_from_db()
        order.refresh_from_db()

        delete_instance.assert_called_once_with("mock-inst-terminate")
        assert vps.status == StatusChoices.TERMINATED
        assert vps.ip_address is None
        assert order.status == OrderStatusChoices.CANCELLED

    def test_repeated_provisioning_task_execution_is_idempotent(self):
        user = UserFactory()
        order, vps = _order_with_vps(user)

        provision_vps_task.apply(args=[str(order.uuid)])

        vps.refresh_from_db()
        first_provider_id = vps.provider_instance_id
        assert first_provider_id is not None

        provision_vps_task.apply(args=[str(order.uuid)])

        vps.refresh_from_db()
        assert vps.provider_instance_id == first_provider_id
        assert VPS.objects.filter(user=user).count() == 1

    def test_repeated_termination_requests_are_handled_safely(self):
        user = UserFactory()
        order, vps = _order_with_vps(
            user,
            vps_status=StatusChoices.ACTIVE,
            order_status=OrderStatusChoices.ACTIVE,
        )
        vps.provider_instance_id = "mock-inst-repeat"
        vps.save(update_fields=["provider_instance_id"])

        client = APIClient()
        client.force_authenticate(user=user)
        terminate_url = reverse(
            "vps-terminate",
            kwargs={"vps_id": vps.uuid},
        )

        with patch("apps.vps.tasks.terminate_vps_task.delay"):
            first_response = client.post(terminate_url)
            second_response = client.post(terminate_url)

        assert first_response.status_code == 202
        assert second_response.status_code == 400

        with patch(
            "apps.infrastructure.providers.mock.delete_instance",
            return_value=True,
        ) as delete_instance:
            terminate_vps_task.apply(args=[str(vps.uuid)])
            terminate_vps_task.apply(args=[str(vps.uuid)])

        assert delete_instance.call_count == 1

        vps.refresh_from_db()
        assert vps.status == StatusChoices.TERMINATED
