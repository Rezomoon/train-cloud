import pytest
from django.test import override_settings

from apps.infrastructure.providers import mock


def test_mock_provider_creates_server():
    result = mock.create_instance(
        name="test-vps",
        cpu=1,
        ram=2,
        storage=10,
    )

    assert result["instance_id"].startswith("mock-inst-")
    assert result["ip_address"]
    assert result["status"] == "ACTIVE"


def test_mock_provider_simulates_failures():
    with pytest.raises(RuntimeError):
        mock.create_instance(
            name="test-vps",
            cpu=1,
            ram=2,
            storage=10,
            simulate_failure=True,
        )

    with override_settings(MOCK_SIMULATE_FAILURE=True):
        with pytest.raises(RuntimeError):
            mock.create_instance(
                name="test-vps",
                cpu=1,
                ram=2,
                storage=10,
            )
