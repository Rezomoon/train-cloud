# پلتفرم کوچک ارائه VPS — راهنمای پروژه و API

یک راهنمای ساده و مبتدی‌پسند از پروژه: این سیستم چه کاری انجام می‌دهد، چگونه
ساختار یافته و چگونه از API آن استفاده کنیم.

---

## ۱. معرفی کلی سیستم و معماری پروژه

این پروژه یک بک‌اند مبتنی بر Django و Django REST Framework برای خرید و مدیریت
سرورهای مجازی (VPS) است. پرداخت و زیرساخت به‌صورت پیش‌فرض شبیه‌سازی می‌شوند،
بنابراین کل چرخه بدون نیاز به حساب ابری اجرا می‌شود.

### اجزای اصلی

| جزء | نقش |
| --- | --- |
| Django + DRF | فریم‌ورک وب و REST API |
| PostgreSQL | دیتابیس اصلی |
| Celery | اجرای ناهمگام عملیات ساخت و حذف سرور |
| Redis | بروکر و بک‌اند نتایج Celery |
| drf-spectacular | تولید OpenAPI و رابط Swagger |

### اپ‌های جنگو

| اپ | مسئولیت |
| --- | --- |
| `users` | مدل کاربر سفارشی، ورود/تمدید JWT، ثبت‌نام و پروفایل |
| `infrastructure` | منطقه‌ها، دیتاسنترها، سیستم‌عامل‌ها و انتخاب ارائه‌دهنده زیرساخت |
| `vps` | پلن‌ها، مدت‌ها، سرورهای VPS و تسک‌های ساخت/حذف |
| `orders` | سفارش‌های خرید، درگاه پرداخت ماک و چرخه عمر سفارش |

منطق کسب‌وکار در ماژول‌های سرویس (`apps/orders/services.py` و
`apps/vps/services.py`) قرار دارد، نه در ویوها یا سریالایزرها.

---

## ۲. ساختار مدل‌های دیتابیس

همه مدل‌ها کلید اصلی UUID (`uuid`) و فیلدهای `created_at` / `updated_at` را از
`AuditModel` دارند مگر اینکه خلاف آن ذکر شود.

| مدل | فیلدهای کلیدی | توضیح |
| --- | --- | --- |
| `User` | `email`, `mobile`, `role`, `national_id`, `is_active` | ورود با `mobile` انجام می‌شود. `role` برابر `admin` یا `user` است. |
| `Region` | `name`, `description`, `is_active` | منطقه جغرافیایی سطح بالا. |
| `DataCenter` | `name`, `region`, `is_active` | متعلق به یک `Region` است. |
| `OperatingSystem` | `name`, `version`, `is_active`, `provider_image_id` | `provider_image_id` به ایمیج OpenStack نگاشت می‌شود. |
| `Plan` | `name`, `price`, `cpu`, `ram`, `storage`, `is_active`, `data_center`, `provider_flavor_id` | `provider_flavor_id` به فلاور OpenStack نگاشت می‌شود. |
| `Duration` | `name`, `duration_in_month`, `data_center` | باید متعلق به همان دیتاسنتر پلن باشد. |
| `Order` | `user`, `plan`, `duration`, `operating_system`, `vps`, `vps_name`، Snapshotها، قیمت‌ها و وضعیت‌ها | رکورد خرید؛ ابتدا بدون VPS ساخته می‌شود. |
| `VPS` | `user`, `name`, `plan`, `duration`, `operating_system`, `ip_address`, `provider_instance_id`, `status`, `cpu`, `ram`, `storage` | نام هر کاربر به‌صورت یکتا (بدون حساسیت به حروف بزرگ/کوچک) است. |

### Snapshotها و روابط

- هنگام ساخت سفارش، مقادیر `cpu`، `ram`، `storage` و `price` پلن در سفارش کپی
  می‌شوند (`cpu_snapshot`، `ram_snapshot`، `storage_snapshot`، `unit_price`،
  `total_amount`). تغییر بعدی پلن روی سفارش‌های قبلی اثر ندارد.
- هنگام ساخت رکورد VPS، همین مقادیر Snapshot دوباره کپی می‌شوند تا سرور با همان
  منابعی که خریداری شده اجرا شود.
- `Order.vps` یک رابطه یک‌به‌یک است. سفارش ابتدا `vps = None` دارد و پس از
  پرداخت VPS آن ساخته می‌شود.
- `VPS.order` رابطه معکوس است و هنگام حذف VPS برای لغو سفارش استفاده می‌شود.

### وضعیت‌های سفارش (Order)

`PENDING`، `REJECTED`، `AWAITING_PAYMENT`، `PAYMENT_FAILED`، `APPROVED`،
`PROVISIONING`، `ACTIVE`، `FAILED`، `CANCELLED`.

### وضعیت‌های پرداخت

`PENDING`، `SUCCESS`، `FAILED`.

### وضعیت‌های VPS

`provisioning`، `active`، `inactive`، `error`، `terminating`، `terminated`.

---

## ۳. چرخه کامل خرید تا حذف سرور (Lifecycle)

1. **ثبت‌نام / ورود**
   - `POST /api/v1/auth/register/` کاربر را می‌سازد.
   - `POST /api/v1/auth/token/` توکن‌های `access` و `refresh` را برمی‌گرداند.
   - در درخواست‌های محافظت‌شده هدر `Authorization: Bearer <access>` را بفرستید.

2. **مشاهده پلن‌ها**
   - `GET /api/v1/vps/plans/` پلن‌های فعال را برمی‌گرداند (ادمین پلن‌های غیرفعال
     را هم می‌بیند).
   - `GET /api/v1/vps/durations/` و
     `GET /api/v1/infrastructure/operating-systems/` گزینه‌های معتبر را نشان
     می‌دهند.

3. **ثبت سفارش**
   - `POST /api/v1/orders/purchase/` با `plan_uuid`، `duration_uuid` و
     به‌صورت اختیاری `operating_system_uuid`، `vps_name`، `payment_method`.
   - سرور قیمت را محاسبه می‌کند: `unit_price = plan.price` و
     `total_amount = plan.price * duration.duration_in_month`. قیمت‌های ارسالی
     از سمت کلاینت نادیده گرفته می‌شوند.
   - نتیجه: `status = AWAITING_PAYMENT`، `payment_status = PENDING` و
     `vps = None`.
   - سهمیه هر کاربر (`MAX_ACTIVE_VPS`، پیش‌فرض ۳) داخل یک قفل دیتابیسی بررسی
     می‌شود.

4. **پرداخت سفارش**
   - `POST /api/v1/orders/<uuid>/pay/` با `{"simulate_failure": false}`.
   - موفق: `payment_status = SUCCESS`، سفارش از `APPROVED` به `PROVISIONING`
     می‌رود، یک رکورد VPS در وضعیت `provisioning` ساخته می‌شود و تسک
     `provision_vps_task` پس از Commit شدن تراکنش در صف قرار می‌گیرد.
   - ناموفق: `payment_status = FAILED`، `status = PAYMENT_FAILED` و هیچ VPS
     ساخته نمی‌شود.

5. **ساخت ناهمگام VPS (Celery)**
   - تسک `provision_vps_task` متد `create_instance` ارائه‌دهنده پیکربندی‌شده را
     صدا می‌زند.
   - موفق: VPS به `active` می‌رسد، `ip_address` و `provider_instance_id` پر
     می‌شوند و سفارش `ACTIVE` می‌شود.
   - خطاهای موقت ۳ بار با Backoff نمایی تلاش مجدد می‌شوند. فقط پس از اتمام
     تلاش‌ها VPS به `error` و سفارش به `FAILED` می‌رسد.
   - تسک Idempotent است: اجرای دوباره آن سرور دوم نمی‌سازد.

6. **حذف VPS**
   - `POST /api/v1/vps/<uuid>/terminate/` وضعیت VPS را `terminating` می‌کند و
     `terminate_vps_task` را در صف می‌گذارد.
   - تسک متد `delete_instance` ارائه‌دهنده را صدا می‌زند، VPS را `terminated`
     می‌کند، `ip_address` را پاک می‌کند و سفارش مرتبط را `CANCELLED` می‌کند.
   - VPSهای حذف‌شده دیگر در سهمیه کاربر حساب نمی‌شوند.

---

## ۴. جدول راهنمای اندپوینت‌های API

آدرس پایه: `http://localhost:8000`

| متد | مسیر | دسترسی | توضیح |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/register/` | عمومی | ثبت‌نام کاربر (`email`, `mobile`, `national_id`, `password`, `role`). |
| POST | `/api/v1/auth/token/` | عمومی | ورود با `mobile` و `password`؛ برگرداندن JWT access/refresh. |
| POST | `/api/v1/auth/token/refresh/` | عمومی | تبدیل Refresh Token به Access Token جدید. |
| GET | `/api/v1/auth/users/` | ادمین | فهرست کاربران. |
| GET / PATCH / PUT | `/api/v1/auth/profile/` | احراز هویت‌شده | خواندن یا ویرایش پروفایل کاربر جاری. |
| GET | `/api/v1/vps/` | احراز هویت‌شده | فهرست VPSهای کاربر جاری. |
| GET | `/api/v1/vps/<vps_id>/` | احراز هویت‌شده (مالک) | جزئیات VPS؛ در صورت عدم مالکیت `404`. |
| POST | `/api/v1/vps/<vps_id>/terminate/` | احراز هویت‌شده (مالک) | درخواست حذف؛ پاسخ `202`. |
| GET | `/api/v1/vps/plans/` | احراز هویت‌شده | فهرست پلن‌ها (برای کاربر عادی فقط فعال‌ها). |
| GET | `/api/v1/vps/plans/<plan_id>/` | احراز هویت‌شده | جزئیات پلن؛ پلن غیرفعال برای کاربر عادی `404`. |
| POST | `/api/v1/vps/create-plan/` | ادمین | ساخت پلن. |
| PATCH / PUT | `/api/v1/vps/plans/<plan_id>/update/` | ادمین | ویرایش پلن یا غیرفعال‌سازی با `{"is_active": false}`. |
| GET | `/api/v1/vps/durations/` | احراز هویت‌شده | فهرست مدت‌ها. |
| POST | `/api/v1/vps/purchase/` | احراز هویت‌شده | اندپوینت قدیمی؛ از `/api/v1/orders/purchase/` استفاده کنید. |
| POST | `/api/v1/orders/purchase/` | احراز هویت‌شده | ثبت سفارش خرید. |
| GET | `/api/v1/orders/` | احراز هویت‌شده | فهرست سفارش‌های کاربر جاری. |
| GET | `/api/v1/orders/<uuid>/` | احراز هویت‌شده (مالک) | جزئیات سفارش؛ در صورت عدم مالکیت `404`. |
| POST | `/api/v1/orders/<uuid>/pay/` | احراز هویت‌شده (مالک) | پرداخت سفارش با درگاه ماک. |
| GET | `/api/v1/infrastructure/operating-systems/` | احراز هویت‌شده | فهرست سیستم‌عامل‌های فعال. |
| GET | `/api/schema/` | عمومی | دریافت OpenAPI Schema. |
| GET | `/api/docs/` | عمومی | رابط Swagger UI. |

**آدرس مستندات Swagger:** <http://localhost:8000/api/docs/>

---

## ۵. نحوه تغییر زیرساخت و متغیرهای محیطی

### تغییر ارائه‌دهنده زیرساخت

ارائه‌دهنده‌ها ماژول‌های تابعی ساده در `apps/infrastructure/providers/` هستند:

- `mock.py` — شناسه و IP ساختگی برمی‌گرداند.
- `openstack.py` — از `openstacksdk` استفاده می‌کند (به‌صورت Lazy ایمپورت
  می‌شود).

تابع `get_provider()` در `apps/infrastructure/providers/__init__.py` مقدار
`INFRASTRUCTURE_PROVIDER` را می‌خواند و ماژول مناسب را برمی‌گرداند.

```env
INFRASTRUCTURE_PROVIDER=mock        # یا: openstack
MOCK_SIMULATE_FAILURE=false         # true باعث خطای ساخت/حذف در حالت mock می‌شود
```

در حالت `mock` هیچ credential مربوط به OpenStack لازم نیست. در حالت
`openstack` این متغیرها استفاده می‌شوند:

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

### سایر متغیرهای محیطی

| متغیر | پیش‌فرض | کاربرد |
| --- | --- | --- |
| `SECRET_KEY` | — | کلید امنیتی جنگو (الزامی). |
| `DEBUG` | `False` | حالت Debug. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,0.0.0.0` | هاست‌های مجاز HTTP. |
| `DATABASE_NAME` | — | نام دیتابیس PostgreSQL. |
| `DATABASE_USER` | — | کاربر PostgreSQL. |
| `DATABASE_PASSWORD` | — | رمز PostgreSQL. |
| `DATABASE_SERVICE_HOST` | — | هاست PostgreSQL. |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | بروکر Celery. |
| `CELERY_RESULT_BACKEND` | `redis://localhost:6379/0` | بک‌اند نتایج Celery. |
| `MAX_ACTIVE_VPS` | `3` | حداکثر VPS فعال/در حال پردازش برای هر کاربر. |
| `DJANGO_ENV_FILE` | `cloud_project/.envs/.env` | مسیر فایل محیطی. |

### اجرای سریع

```bash
# نصب وابستگی‌ها
pip install -r requirements.txt

# اعمال مایگریشن‌ها
python manage.py migrate

# اجرای API
python manage.py runserver

# در ترمینال دوم، اجرای Celery (Redis باید در دسترس باشد)
celery -A cloud_project worker -l info
```

برای بررسی تعاملی API، <http://localhost:8000/api/docs/> را باز کنید.
