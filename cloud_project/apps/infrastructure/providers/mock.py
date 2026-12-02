import random
import uuid

from django.conf import settings


def _should_fail(simulate_failure: bool) -> bool:
    return simulate_failure or getattr(
        settings, "MOCK_SIMULATE_FAILURE", False
    )


def create_instance(
    name: str,
    cpu: int,
    ram: int,
    storage: int,
    os_name: str = "",
    region: str = "",
    flavor_id: str = "",
    image_id: str = "",
    simulate_failure: bool = False,
) -> dict:
    """Simulate creating a VPS instance and return mock ID, IP, and status."""
    if _should_fail(simulate_failure):
        raise RuntimeError(
            "Simulated mock infrastructure failure during server creation."
        )

    return {
        "instance_id": f"mock-inst-{uuid.uuid4().hex[:12]}",
        "ip_address": f"10.20.{random.randint(1, 254)}.{random.randint(2, 254)}",
        "status": "ACTIVE",
    }


def delete_instance(
    instance_id: str,
    simulate_failure: bool = False,
) -> bool:
    """Simulate deleting a VPS instance."""
    if _should_fail(simulate_failure):
        raise RuntimeError(
            "Simulated mock infrastructure failure during server deletion."
        )

    return True


def get_instance_status(instance_id: str) -> dict:
    """Simulate checking a VPS instance status."""
    return {
        "instance_id": instance_id,
        "status": "ACTIVE",
    }
