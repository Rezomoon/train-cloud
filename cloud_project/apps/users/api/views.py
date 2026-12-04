from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from apps.users.serializers import LoginUserSerializer, UserCreateSerializer, UserSerializer, UserProfileSerializer, RefreshTokenSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from apps.users.queris import all_users
from apps.users.permissions import IsAdminUser
#
def generate_main_token(user):
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}

class LoginView(APIView):
    permission_classes = [
        AllowAny,
    ]
    @extend_schema(
        request=LoginUserSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        data = request.data
        serializer = LoginUserSerializer(data=data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]

        tokens = generate_main_token(user)
        return Response(
            {
                "message": "Login successful",
                "user": {
                    "uuid": user.uuid,
                    "mobile": user.mobile,
                    "role": user.role,
                },
                "tokens": tokens,
            },
            status=status.HTTP_200_OK,
        )

class RefreshTokenView(APIView):
    permission_classes = [
        AllowAny,
    ]

    @extend_schema(
        request=RefreshTokenSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        serializer = RefreshTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            refresh = RefreshToken(serializer.validated_data["refresh"])
        except TokenError:
            return Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        return Response(
            {"access": str(refresh.access_token)},
            status=status.HTTP_200_OK,
        )


class RegisterUserView(APIView):
    permission_classes = [
        AllowAny,
    ]
    @extend_schema(
        request=UserCreateSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        data = request.data
        serializer = UserCreateSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response({"message": "User registered successfully"}, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class UserListView(APIView):
    permission_classes = [IsAdminUser]
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        query = all_users()
        serializer = UserSerializer(query, many=True)
        return Response({
                        "data": serializer.data
                    }, status=status.HTTP_200_OK)


class UserProfileView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: UserProfileSerializer})
    def get(self, request):
        serializer = UserProfileSerializer(request.user)
        return Response({
                        "data": serializer.data
                    }, status=status.HTTP_200_OK)

    @extend_schema(
        request=UserProfileSerializer,
        responses={200: UserProfileSerializer},
    )
    def patch(self, request):
        serializer = UserProfileSerializer(
            request.user, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({
                        "data": serializer.data
                    }, status=status.HTTP_200_OK)

    @extend_schema(
        request=UserProfileSerializer,
        responses={200: UserProfileSerializer},
    )
    def put(self, request):
        serializer = UserProfileSerializer(request.user, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({
                        "data": serializer.data
                    }, status=status.HTTP_200_OK)
