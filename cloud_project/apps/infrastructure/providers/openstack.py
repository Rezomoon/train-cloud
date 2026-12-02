from django.conf import settings


def _get_connection():
    """Create an OpenStack connection lazily so mock mode needs no SDK."""
    import openstack

    return openstack.connect(
        auth_url=settings.OPENSTACK_AUTH_URL,
        username=settings.OPENSTACK_USERNAME,
        password=settings.OPENSTACK_PASSWORD,
        project_name=settings.OPENSTACK_PROJECT_NAME,
        user_domain_name=settings.OPENSTACK_USER_DOMAIN_NAME,
        project_domain_name=settings.OPENSTACK_PROJECT_DOMAIN_NAME,
        region_name=settings.OPENSTACK_REGION_NAME or None,
    )


def _resolve_flavor(conn, flavor_id: str, cpu: int, ram: int, storage: int):
    flavor_ref = flavor_id or settings.OPENSTACK_DEFAULT_FLAVOR_ID
    if flavor_ref:
        flavor = conn.compute.find_flavor(flavor_ref)
        if flavor is not None:
            return flavor

    for flavor in conn.compute.flavors():
        if (
            flavor.vcpus == cpu
            and flavor.disk == storage
            and flavor.ram in (ram, ram * 1024)
        ):
            return flavor

    raise ValueError("No matching OpenStack flavor found.")


def _resolve_image(conn, image_id: str, os_name: str):
    image_ref = image_id or settings.OPENSTACK_DEFAULT_IMAGE_ID
    if image_ref:
        image = conn.compute.find_image(image_ref)
        if image is not None:
            return image

    if os_name:
        image = conn.compute.find_image(os_name)
        if image is not None:
            return image

    raise ValueError("No matching OpenStack image found.")


def _extract_ip(server) -> str:
    for addresses in (server.addresses or {}).values():
        for address in addresses:
            if address.get("addr"):
                return address["addr"]
    return ""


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
    """Create a server through OpenStack and return its ID, IP, and status."""
    # simulate_failure is accepted for interface parity with the mock provider.
    conn = _get_connection()
    flavor = _resolve_flavor(conn, flavor_id, cpu, ram, storage)
    image = _resolve_image(conn, image_id, os_name)

    server_kwargs = {
        "name": name,
        "flavor_id": flavor.id,
        "image_id": image.id,
    }
    if settings.OPENSTACK_NETWORK_ID:
        server_kwargs["networks"] = [
            {"uuid": settings.OPENSTACK_NETWORK_ID}
        ]

    server = conn.compute.create_server(**server_kwargs)
    server = conn.compute.wait_for_server(server)

    return {
        "instance_id": server.id,
        "ip_address": _extract_ip(server),
        "status": server.status,
    }


def delete_instance(
    instance_id: str,
    simulate_failure: bool = False,
) -> bool:
    """Delete a server through OpenStack."""
    # simulate_failure is accepted for interface parity with the mock provider.
    conn = _get_connection()
    conn.compute.delete_server(instance_id, ignore_missing=True)
    return True


def get_instance_status(instance_id: str) -> dict:
    """Retrieve a server's current status through OpenStack."""
    conn = _get_connection()
    server = conn.compute.get_server(instance_id)
    return {
        "instance_id": instance_id,
        "status": server.status,
    }
