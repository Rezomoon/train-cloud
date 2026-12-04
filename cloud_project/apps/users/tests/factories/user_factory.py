import factory

from apps.users.models import User


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    mobile = factory.Sequence(lambda n: f"091{n:07d}")
    email = factory.Sequence(lambda n: f"user{n}@example.com")
    role = "user"
    national_id = factory.Sequence(lambda n: f"123{n:05d}")
    is_active = True
    is_staff = False
    is_superuser = False


class AdminUserFactory(UserFactory):
    role = "admin"
    is_staff = True
    is_superuser = True
