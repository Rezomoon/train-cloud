import pytest
from django.urls import reverse
from apps.vps.tests.factories import (
    PlanFactory,
    DurationFactory
)
from apps.infrastructure.tests.factories import (
    OperatingSystemFactory
)
from apps.users.tests.factories import (
    UserFactory,
)
from apps.orders.tests.factories import (
    OrderFactories,
)

#


@pytest.mark.django_db
class TestOrdersAPI():

    def test_requires_authentucation(self,api_client):
        plan = PlanFactory()
        duration = DurationFactory()
        operatin_system = OperatingSystemFactory()
        response = api_client.post(
            reverse(
                "order-purchase",
            ),
            data = {
                "plan_uuid": plan.uuid,
                "duration_uuid": duration.uuid,
                "operating_system_uuid": operatin_system.uuid  ,
                "vps_name": "VPS32",
                "payment_method": "wallet",
            },
            format="json",

        )
        assert response.status_code == 401

    def test_user_list_retrieve(self, auth_client, user):

        other_user = UserFactory()

        # other_order = OrderFactories(
        #     user = other_user,
        # )
        order = OrderFactories(
            user=user
        )

        response = auth_client.get(
            reverse("order-list"),
        )

        assert response.status_code == 200
        assert response.data[0]["uuid"] == str(order.uuid)
