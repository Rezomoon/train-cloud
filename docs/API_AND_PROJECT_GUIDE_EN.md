# Mini VPS Provisioning Platform — API & Project Guide (English)

A simple, beginner-friendly guide to the project: what it does, how it is
structured, and how to use its API.

---

## 1. System Overview & Architecture

This is a Django + Django REST Framework backend for buying and managing VPS
instances. Payments and infrastructure are simulated by default, so the whole
flow runs locally without a cloud account.

### Main components

| Component | Role |
| --- | --- |
| Django + DRF | Web framework and REST API |
| PostgreSQL | Primary database |
| Celery | Runs provisioning/termination work asynchronously |
| Redis | Celery broker and result backend |
| drf-spectacular | Generates the OpenAPI schema and Swagger UI |

### Django apps

| App | Responsibility |
| --- | --- |
| `users` | Custom user model, JWT login/refresh, registration, profile |
| `infrastructure` | Regions, data centers, operating systems, provider switch |
| `vps` | Plans, durations, VPS instances, provisioning/termination tasks |
| `orders` | Purchase orders, mock payment gateway, order lifecycle |

Business logic lives in service modules (`apps/orders/services.py`,
`apps/vps/services.py`), not in views or serializers.

---

## 2. Database Models Summary

All models use a UUID primary key (`uuid`) plus `created_at` / `updated_at`
from `AuditModel` unless noted.

| Model | Key fields | Notes |
| --- | --- | --- |
| `User` | `email`, `mobile`, `role`, `national_id`, `is_active` | `mobile` is the login field. `role` is `admin` or `user`. |
| `Region` | `name`, `description`, `is_active` | Top-level location. |
| `DataCenter` | `name`, `region`, `is_active` | Belongs to a `Region`. |
| `OperatingSystem` | `name`, `version`, `is_active`, `provider_image_id` | `provider_image_id` maps to an OpenStack image. |
| `Plan` | `name`, `price`, `cpu`, `ram`, `storage`, `is_active`, `data_center`, `provider_flavor_id` | `provider_flavor_id` maps to an OpenStack flavor. |
| `Duration` | `name`, `duration_in_month`, `data_center` | Must belong to the same data center as the plan. |
| `Order` | `user`, `plan`, `duration`, `operating_system`, `vps`, `vps_name`, snapshots, prices, statuses | Purchase record; starts without a VPS. |
| `VPS` | `user`, `name`, `plan`, `duration`, `operating_system`, `ip_address`, `provider_instance_id`, `status`, `cpu`, `ram`, `storage` | Unique (case-insensitive) name per user. |

### Snapshots and relationships

- When an order is created, the plan's `cpu`, `ram`, `storage`, and `price`
  are copied into the order (`cpu_snapshot`, `ram_snapshot`,
  `storage_snapshot`, `unit_price`, `total_amount`). Later plan edits do not
  change existing orders.
- When the VPS record is created, those snapshot values are copied again, so
  the running VPS keeps the hardware it was bought with.
- `Order.vps` is a one-to-one link. An order starts with `vps = None` and gets
  its VPS after payment.
- `VPS.order` is the reverse relation, used to cancel the order when the VPS is
  terminated.

### Order statuses

`PENDING`, `REJECTED`, `AWAITING_PAYMENT`, `PAYMENT_FAILED`, `APPROVED`,
`PROVISIONING`, `ACTIVE`, `FAILED`, `CANCELLED`.

### Payment statuses

`PENDING`, `SUCCESS`, `FAILED`.

### VPS statuses

`provisioning`, `active`, `inactive`, `error`, `terminating`, `terminated`.

---

## 3. End-to-End Order & VPS Lifecycle

1. **Register / log in**
   - `POST /api/v1/auth/register/` creates a user.
   - `POST /api/v1/auth/token/` returns `access` and `refresh` JWTs.
   - Send `Authorization: Bearer <access>` on protected requests.

2. **Browse plans**
   - `GET /api/v1/vps/plans/` returns active plans (admins also see inactive
     plans).
   - `GET /api/v1/vps/durations/` and
     `GET /api/v1/infrastructure/operating-systems/` list valid options.

3. **Create an order**
   - `POST /api/v1/orders/purchase/` with `plan_uuid`, `duration_uuid`, and
     optional `operating_system_uuid`, `vps_name`, `payment_method`.
   - The server calculates `unit_price = plan.price` and
     `total_amount = plan.price * duration.duration_in_month`. Client-sent
     prices are ignored.
   - Result: `status = AWAITING_PAYMENT`, `payment_status = PENDING`,
     `vps = None`.
   - A per-user quota (`MAX_ACTIVE_VPS`, default 3) is checked inside a
     database lock.

4. **Pay the order**
   - `POST /api/v1/orders/<uuid>/pay/` with `{"simulate_failure": false}`.
   - Success: `payment_status = SUCCESS`, order moves `APPROVED` →
     `PROVISIONING`, a VPS row is created in `provisioning` state, and
     `provision_vps_task` is queued after the transaction commits.
   - Failure: `payment_status = FAILED`, `status = PAYMENT_FAILED`, and no VPS
     is created.

5. **Asynchronous provisioning (Celery)**
   - `provision_vps_task` calls the configured provider's `create_instance`.
   - Success: VPS becomes `active` with an IP address and
     `provider_instance_id`; the order becomes `ACTIVE`.
   - Transient errors are retried 3 times with exponential backoff. Only after
     all retries fail does the VPS become `error` and the order `FAILED`.
   - The task is idempotent: running it twice does not create a second server.

6. **Terminate a VPS**
   - `POST /api/v1/vps/<uuid>/terminate/` sets the VPS to `terminating` and
     queues `terminate_vps_task`.
   - The task calls the provider's `delete_instance`, sets the VPS to
     `terminated`, clears `ip_address`, and sets the linked order to
     `CANCELLED`.
   - Terminated VPS instances no longer count against the user's quota.

---

## 4. API Endpoints Reference

Base URL: `http://localhost:8000`

| Method | Endpoint | Access | Summary |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/register/` | Public | Register a user (`email`, `mobile`, `national_id`, `password`, `role`). |
| POST | `/api/v1/auth/token/` | Public | Log in with `mobile` + `password`; returns JWT access/refresh. |
| POST | `/api/v1/auth/token/refresh/` | Public | Exchange a refresh token for a new access token. |
| GET | `/api/v1/auth/users/` | Admin | List users. |
| GET / PATCH / PUT | `/api/v1/auth/profile/` | Authenticated | Read or update the current user's profile. |
| GET | `/api/v1/vps/` | Authenticated | List the current user's VPS instances. |
| GET | `/api/v1/vps/<vps_id>/` | Authenticated (owner) | VPS detail; `404` if not owned. |
| POST | `/api/v1/vps/<vps_id>/terminate/` | Authenticated (owner) | Request termination; returns `202`. |
| GET | `/api/v1/vps/plans/` | Authenticated | List plans (active only for regular users). |
| GET | `/api/v1/vps/plans/<plan_id>/` | Authenticated | Plan detail; inactive plans return `404` for regular users. |
| POST | `/api/v1/vps/create-plan/` | Admin | Create a plan. |
| PATCH / PUT | `/api/v1/vps/plans/<plan_id>/update/` | Admin | Update a plan or deactivate it with `{"is_active": false}`. |
| GET | `/api/v1/vps/durations/` | Authenticated | List durations. |
| POST | `/api/v1/vps/purchase/` | Authenticated | Legacy endpoint; use `/api/v1/orders/purchase/` instead. |
| POST | `/api/v1/orders/purchase/` | Authenticated | Create a purchase order. |
| GET | `/api/v1/orders/` | Authenticated | List the current user's orders. |
| GET | `/api/v1/orders/<uuid>/` | Authenticated (owner) | Order detail; `404` if not owned. |
| POST | `/api/v1/orders/<uuid>/pay/` | Authenticated (owner) | Pay an order with the mock gateway. |
| GET | `/api/v1/infrastructure/operating-systems/` | Authenticated | List active operating systems. |
| GET | `/api/schema/` | Public | Download the OpenAPI schema. |
| GET | `/api/docs/` | Public | Swagger UI. |

**Swagger UI:** <http://localhost:8000/api/docs/>

---

## 5. Infrastructure Switching & Environment Variables

### Provider switch

Providers are plain function modules in `apps/infrastructure/providers/`:

- `mock.py` — returns fake instance IDs and IP addresses.
- `openstack.py` — uses `openstacksdk` (imported lazily).

`get_provider()` in `apps/infrastructure/providers/__init__.py` reads
`INFRASTRUCTURE_PROVIDER` and returns the matching module.

```env
INFRASTRUCTURE_PROVIDER=mock        # or: openstack
MOCK_SIMULATE_FAILURE=false         # true makes mock create/delete fail
```

In `mock` mode no OpenStack credentials are needed. In `openstack` mode the
following variables are used:

```env
OPENSTACK_AUTH_URL=
OPENSTACK_USERNAME=
OPENSTACK_PASSWORD=
OPENSTACK_PROJECT_NAME=
OPENSTACK_USER_DOMAIN_NAME=Default
OPENSTACK_PROJECT_DOMAIN_NAME=Default
OPENSTACK_REGION_NAME=
OPENSTACK_NETWORK_ID=
OPENSTACK_DEFAULT_FLAVOR_ID=
OPENSTACK_DEFAULT_IMAGE_ID=
```

### Other environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | — | Django secret key (required). |
| `DEBUG` | `False` | Debug mode. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,0.0.0.0` | Allowed HTTP hosts. |
| `DATABASE_NAME` | — | PostgreSQL database name. |
| `DATABASE_USER` | — | PostgreSQL user. |
| `DATABASE_PASSWORD` | — | PostgreSQL password. |
| `DATABASE_SERVICE_HOST` | — | PostgreSQL host. |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Celery broker. |
| `CELERY_RESULT_BACKEND` | `redis://localhost:6379/0` | Celery result backend. |
| `MAX_ACTIVE_VPS` | `3` | Max active/in-flight VPS instances per user. |
| `DJANGO_ENV_FILE` | `cloud_project/.envs/.env` | Path to the env file. |

### Quick start

```bash
# install dependencies
pip install -r requirements.txt

# apply migrations
python manage.py migrate

# run the API
python manage.py runserver

# in a second terminal, run Celery (Redis must be available)
celery -A cloud_project worker -l info
```

Open <http://localhost:8000/api/docs/> to explore the API interactively.
