import logging

from celery import shared_task
from django.db import transaction

from apps.infrastructure.providers import get_provider
from apps.orders.models import (
    Order,
    OrderStatusChoices,
)
from apps.vps.models import StatusChoices, VPS
from apps.vps.services import create_provisioning_vps_from_order

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def provision_vps_task(self, order_uuid: str):
    """Provision the VPS for a paid order using the configured provider.

    The task is idempotent and safe to retry:

    * the order row is locked while reading/updating lifecycle state;
    * if the order is already active, or the VPS already has a provider
      instance id, the task exits without creating another instance;
    * the provider call happens *outside* the database lock so it never
      holds a row lock;
    * transient provider failures are retried with exponential backoff;
    * only after retries are exhausted are the VPS and order marked failed.
    """
    # ------------------------------------------------------------------
    # Phase 1: lock the order, guard against duplicate work, gather input.
    # ------------------------------------------------------------------
    with transaction.atomic():
        try:
            order = (
                Order.objects.select_for_update(of=("self",))
                .select_related(
                    "plan__data_center__region",
                    "operating_system",
                    "vps",
                )
                .get(uuid=order_uuid)
            )
        except Order.DoesNotExist:
            return {"status": "skipped", "reason": "order_not_found"}

        if order.status == OrderStatusChoices.ACTIVE or (
            order.vps_id and order.vps.provider_instance_id
        ):
            return {"status": "skipped", "reason": "already_provisioned"}

        vps = order.vps
        if vps is None:
            vps = create_provisioning_vps_from_order(order)
            if vps is None:
                return {"status": "failed", "reason": "vps_creation_failed"}

        vps_id = vps.pk

        flavor_id = ""
        if vps.plan_id:
            flavor_id = vps.plan.provider_flavor_id or ""

        image_id = ""
        if vps.operating_system_id:
            image_id = vps.operating_system.provider_image_id or ""

        payload = {
            "name": order.vps_name,
            "cpu": order.cpu_snapshot,
            "ram": order.ram_snapshot,
            "storage": order.storage_snapshot,
            "os_name": (
                f"{order.operating_system.name} "
                f"{order.operating_system.version}"
                if order.operating_system_id
                else "ubuntu"
            ),
            "region": order.plan.data_center.region.name,
            "flavor_id": flavor_id,
            "image_id": image_id,
        }

    # ------------------------------------------------------------------
    # Phase 2: call the configured provider without holding a DB lock.
    # ------------------------------------------------------------------
    try:
        provider = get_provider()
        result = provider.create_instance(**payload)
    except Exception as exc:  # noqa: BLE001 - provider errors are recorded
        if self.request.retries < self.max_retries:
            raise self.retry(
                exc=exc,
                countdown=2 ** self.request.retries,
            )

        logger.exception(
            "Provisioning failed for order %s after %s retries",
            order_uuid,
            self.max_retries,
        )

        with transaction.atomic():
            vps = VPS.objects.select_for_update().get(pk=vps_id)
            vps.status = StatusChoices.ERROR
            vps.save(update_fields=["status", "updated_at"])

            order = Order.objects.select_for_update().get(uuid=order_uuid)
            order.status = OrderStatusChoices.FAILED
            order.save(update_fields=["status", "updated_at"])

        return {"status": "failed", "error": str(exc)}

    # ------------------------------------------------------------------
    # Phase 3: persist the provider result.
    # ------------------------------------------------------------------
    with transaction.atomic():
        vps = VPS.objects.select_for_update().get(pk=vps_id)
        order = Order.objects.select_for_update().get(uuid=order_uuid)

        # Re-check after the network call: another worker may have finished.
        if order.status == OrderStatusChoices.ACTIVE or vps.provider_instance_id:
            return {"status": "skipped", "reason": "already_provisioned"}

        vps.provider_instance_id = result["instance_id"]
        vps.ip_address = result["ip_address"]
        vps.status = StatusChoices.ACTIVE
        vps.save(
            update_fields=[
                "provider_instance_id",
                "ip_address",
                "status",
                "updated_at",
            ]
        )

        order.status = OrderStatusChoices.ACTIVE
        order.save(update_fields=["status", "updated_at"])

    return {
        "status": "active",
        "instance_id": result["instance_id"],
        "ip_address": result["ip_address"],
    }


@shared_task(bind=True, max_retries=3)
def terminate_vps_task(self, vps_uuid: str):
    """Terminate a VPS asynchronously using the configured provider.

    The task is idempotent: if the VPS is already terminated it exits without
    doing any work. The provider call happens outside the database lock so the
    row is not held during the network request. Transient failures are retried
    with exponential backoff before the VPS is marked as errored.
    """
    # ------------------------------------------------------------------
    # Phase 1: lock the row, guard against duplicate work, gather input.
    # ------------------------------------------------------------------
    with transaction.atomic():
        try:
            vps = VPS.objects.select_for_update().get(uuid=vps_uuid)
        except VPS.DoesNotExist:
            return {"status": "skipped", "reason": "vps_not_found"}

        if vps.status == StatusChoices.TERMINATED:
            return {"status": "skipped", "reason": "already_terminated"}

        provider_id = vps.provider_instance_id

    # ------------------------------------------------------------------
    # Phase 2: call the configured provider without holding a DB lock.
    # ------------------------------------------------------------------
    try:
        if provider_id:
            provider = get_provider()
            provider.delete_instance(provider_id)
    except Exception as exc:  # noqa: BLE001 - provider errors are recorded
        if self.request.retries < self.max_retries:
            raise self.retry(
                exc=exc,
                countdown=2 ** self.request.retries,
            )

        logger.exception(
            "Termination failed for VPS %s after %s retries",
            vps_uuid,
            self.max_retries,
        )

        with transaction.atomic():
            vps = VPS.objects.select_for_update().get(uuid=vps_uuid)
            vps.status = StatusChoices.ERROR
            vps.save(update_fields=["status", "updated_at"])

        return {"status": "failed", "error": str(exc)}

    # ------------------------------------------------------------------
    # Phase 3: finalize the database state.
    # ------------------------------------------------------------------
    with transaction.atomic():
        vps = VPS.objects.select_for_update().get(uuid=vps_uuid)
        vps.status = StatusChoices.TERMINATED
        vps.ip_address = None
        vps.save(update_fields=["status", "ip_address", "updated_at"])

        order = getattr(vps, "order", None)
        if order is not None:
            order.status = OrderStatusChoices.CANCELLED
            order.save(update_fields=["status", "updated_at"])

    return {"status": "terminated"}
