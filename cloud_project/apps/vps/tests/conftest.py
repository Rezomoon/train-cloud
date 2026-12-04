import pytest

from .factories import (
    DurationFactory,
    PlanFactory,
    VPSFactory,
)
from apps.users.tests.factories import UserFactory

from rest_framework.test import APIClient

#
class MockToken:
    payload = {}


@pytest.fixture
def user():
    return UserFactory()


@pytest.fixture
def auth_client(api_client, user):
    api_client.force_authenticate(user=user, token=MockToken())
    return api_client



@pytest.fixture
def api_client():
    return APIClient()

@pytest.fixture
def duration():
    return DurationFactory()



@pytest.fixture
def plan():
    return PlanFactory()



@pytest.fixture
def vps():
    return VPSFactory()

