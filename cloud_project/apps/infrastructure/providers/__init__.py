from django.conf import settings

from apps.infrastructure.providers import mock


def get_provider():
    provider_name = getattr(
        settings, "INFRASTRUCTURE_PROVIDER", "mock"
    ).strip().lower()

    if provider_name == "mock":
        return mock

    if provider_name == "openstack":
        from apps.infrastructure.providers import openstack

        return openstack

    raise ValueError(
        f"Unsupported INFRASTRUCTURE_PROVIDER: {provider_name}"
    )


# Backwards-compatible aliases for callers that still use the old names.
create_mock_instance = mock.create_instance
delete_mock_instance = mock.delete_instance
get_mock_instance_status = mock.get_instance_status
