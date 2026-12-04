import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from django.db import connection
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.infrastructure.tests.factories import (
    DataCenterSystemFactory,
    OperatingSystemFactory,
)
from apps.orders.models import (
    Order,
    OrderStatusChoices,
    PaymentStatusChoices,
)
from apps.orders.services import create_purchase_order
from apps.users.tests.factories import UserFactory
from apps.vps.models import StatusChoices, VPS
from apps.vps.tests.factories import DurationFactory, PlanFactory, VPSFactory


def _client(user=None):
    client = APIClient()
    if user is not None:
        client.force_authenticate(user=user)
    return client


def _plan_bundle(active=True, os_active=True):
    data_center = DataCenterSystemFactory()
    plan = PlanFactory(data_center=data_center, is_active=active)
    duration = DurationFactory(data_center=data_center)
    operating_system = OperatingSystemFactory(is_active=os_active)
    return plan, duration, operating_system


def _purchase_payload(plan, duration, operating_system, name="Test VPS", **extra):
    payload = {
        "plan_uuid": str(plan.uuid),
        "duration_uuid": str(duration.uuid),
        "operating_system_uuid": str(operating_system.uuid),
        "vps_name": name,
        "payment_method": "bank",
    }
    payload.update(extra)
    return payload


def _pay_url(order):
    return reverse("order-pay", kwargs={"uuid": order.uuid})


@pytest.mark.django_db
class TestOrdersBusinessRulesAndPayment:
    def test_active_plan_can_be_purchased(self):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle(active=True)

        response = _client(user).post(
            reverse("order-purchase"),
            _purchase_payload(plan, duration, operating_system),
            format="json",
        )

        assert response.status_code == 201
        assert Order.objects.filter(user=user).count() == 1

    def test_inactive_plan_cannot_be_purchased(self):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle(active=False)

        response = _client(user).post(
            reverse("order-purchase"),
            _purchase_payload(plan, duration, operating_system),
            format="json",
        )

        assert response.status_code == 400
        assert Order.objects.count() == 0

    @override_settings(MAX_ACTIVE_VPS=2)
    def test_exceeding_vps_limit_is_rejected(self):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle()

        first_vps = VPSFactory(user=user, status=StatusChoices.ACTIVE)
        VPSFactory(user=user, status=StatusChoices.ACTIVE)

        client = _client(user)
        payload = _purchase_payload(
            plan,
            duration,
            operating_system,
            name="Over Limit VPS",
        )

        rejected = client.post(
            reverse("order-purchase"),
            payload,
            format="json",
        )
        assert rejected.status_code == 400

        first_vps.status = StatusChoices.TERMINATED
        first_vps.save(update_fields=["status"])

        accepted = client.post(
            reverse("order-purchase"),
            payload,
            format="json",
        )
        assert accepted.status_code == 201

    def test_unsupported_image_is_rejected(self):
        user = UserFactory()
        plan, duration, _ = _plan_bundle()
        inactive_operating_system = OperatingSystemFactory(is_active=False)

        client = _client(user)

        inactive_response = client.post(
            reverse("order-purchase"),
            _purchase_payload(plan, duration, inactive_operating_system),
            format="json",
        )
        missing_payload = _purchase_payload(
            plan,
            duration,
            inactive_operating_system,
        )
        missing_payload["operating_system_uuid"] = str(uuid.uuid4())
        missing_response = client.post(
            reverse("order-purchase"),
            missing_payload,
            format="json",
        )

        assert inactive_response.status_code == 400
        assert missing_response.status_code == 400

    def test_invalid_configuration_is_rejected(self):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle()
        other_data_center = DataCenterSystemFactory()
        other_duration = DurationFactory(data_center=other_data_center)

        client = _client(user)

        mismatched_response = client.post(
            reverse("order-purchase"),
            _purchase_payload(plan, other_duration, operating_system),
            format="json",
        )
        assert mismatched_response.status_code == 400

        first_response = client.post(
            reverse("order-purchase"),
            _purchase_payload(
                plan,
                duration,
                operating_system,
                name="Duplicate Name",
            ),
            format="json",
        )
        assert first_response.status_code == 201

        duplicate_response = client.post(
            reverse("order-purchase"),
            _purchase_payload(
                plan,
                duration,
                operating_system,
                name="Duplicate Name",
            ),
            format="json",
        )
        assert duplicate_response.status_code == 400

    def test_successful_simulated_payment_approves_order(self):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle()
        order = create_purchase_order(
            user,
            plan.uuid,
            duration.uuid,
            operating_system.uuid,
            vps_name="Paid VPS",
        )

        response = _client(user).post(
            _pay_url(order),
            {"simulate_failure": False},
            format="json",
        )

        assert response.status_code == 200

        order.refresh_from_db()
        assert order.payment_status == PaymentStatusChoices.SUCCESS
        assert order.status in (
            OrderStatusChoices.APPROVED,
            OrderStatusChoices.PROVISIONING,
            OrderStatusChoices.ACTIVE,
        )
        assert VPS.objects.filter(user=user).count() == 1

    def test_failed_payment_prevents_provisioning(self):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle()
        order = create_purchase_order(
            user,
            plan.uuid,
            duration.uuid,
            operating_system.uuid,
            vps_name="Declined VPS",
        )

        response = _client(user).post(
            _pay_url(order),
            {"simulate_failure": True},
            format="json",
        )

        assert response.status_code == 400

        order.refresh_from_db()
        assert order.payment_status == PaymentStatusChoices.FAILED
        assert order.status == OrderStatusChoices.PAYMENT_FAILED
        assert VPS.objects.filter(user=user).count() == 0

    def test_client_submitted_price_cannot_override_server_pricing(self):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle()

        payload = _purchase_payload(
            plan,
            duration,
            operating_system,
            name="Priced VPS",
        )
        payload["unit_price"] = "1.00"
        payload["total_amount"] = "1.00"

        response = _client(user).post(
            reverse("order-purchase"),
            payload,
            format="json",
        )

        assert response.status_code == 201

        order = Order.objects.get(user=user)
        assert order.unit_price == plan.price
        assert order.total_amount == plan.price * duration.duration_in_month

    def test_repeated_payment_requests_do_not_trigger_duplicate_provisioning(
        self,
        django_capture_on_commit_callbacks,
    ):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle()
        order = create_purchase_order(
            user,
            plan.uuid,
            duration.uuid,
            operating_system.uuid,
            vps_name="Double Pay VPS",
        )

        client = _client(user)

        with patch("apps.vps.tasks.provision_vps_task.delay") as delay:
            with django_capture_on_commit_callbacks(execute=True):
                first_response = client.post(_pay_url(order), {}, format="json")
            second_response = client.post(_pay_url(order), {}, format="json")

        assert first_response.status_code == 200
        assert second_response.status_code == 400
        assert VPS.objects.filter(user=user).count() == 1
        assert delay.call_count == 1

    def test_invalid_order_is_rejected(self):
        user = UserFactory()

        response = _client(user).post(
            reverse("order-purchase"),
            {},
            format="json",
        )

        assert response.status_code == 400
        assert Order.objects.count() == 0

    def test_valid_order_enters_payment_process(self):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle()

        response = _client(user).post(
            reverse("order-purchase"),
            _purchase_payload(plan, duration, operating_system),
            format="json",
        )

        assert response.status_code == 201

        order = Order.objects.get(user=user)
        assert order.status == OrderStatusChoices.AWAITING_PAYMENT
        assert order.payment_status == PaymentStatusChoices.PENDING
        assert order.vps is None

    def test_successful_payment_triggers_provisioning(
        self,
        django_capture_on_commit_callbacks,
    ):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle()
        order = create_purchase_order(
            user,
            plan.uuid,
            duration.uuid,
            operating_system.uuid,
            vps_name="Provisioned By Payment",
        )

        with patch("apps.vps.tasks.provision_vps_task.delay") as delay:
            with django_capture_on_commit_callbacks(execute=True):
                response = _client(user).post(
                    _pay_url(order),
                    {},
                    format="json",
                )

        assert response.status_code == 200
        delay.assert_called_once_with(str(order.uuid))


@pytest.mark.django_db(transaction=True)
class TestOrderConcurrency:
    @override_settings(MAX_ACTIVE_VPS=2)
    def test_concurrent_purchase_requests_cannot_bypass_resource_limits(self):
        user = UserFactory()
        plan, duration, operating_system = _plan_bundle()

        def purchase(index):
            client = APIClient()
            client.force_authenticate(user=user)
            try:
                response = client.post(
                    reverse("order-purchase"),
                    _purchase_payload(
                        plan,
                        duration,
                        operating_system,
                        name=f"Concurrent VPS {index}",
                    ),
                    format="json",
                )
                return response.status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=5) as executor:
            results = list(executor.map(purchase, range(5)))

        assert results.count(201) == 2
        assert results.count(400) == 3
        assert Order.objects.filter(user=user).count() == 2
