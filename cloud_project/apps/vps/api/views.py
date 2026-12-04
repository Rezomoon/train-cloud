from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from apps.users.permissions import IsAdminUser
from rest_framework import status
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from apps.vps.serializers import VPSPlanSerializer, VPSSerializer, DurationSerializer
from apps.vps.queries import all_vps_plans, get_vps_plan_by_id, all_durations, user_vps_list, get_vps_by_id
from apps.vps.services import request_vps_termination
# Create your views here.


def _is_admin(user):
    return bool(
        user
        and user.is_authenticated
        and user.role == "admin"
        and user.is_superuser
    )


class VPSListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="vps_list",
        responses={200: VPSSerializer(many=True)},
    )
    def get(self, request):
        user = request.user
        vps_list = user_vps_list(user)
        serializer = VPSSerializer(vps_list, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class VPSPlansView(APIView):
    permission_classes = [IsAuthenticated]
    @extend_schema(
        operation_id="vps_plans_list",
        responses={200: VPSPlanSerializer(many=True)},
    )
    def get(self, request):
        query = all_vps_plans(active_only=not _is_admin(request.user))
        serializer = VPSPlanSerializer(query, many=True)
        return Response(serializer.data)

class CreateVPSPlanView(APIView):
    permission_classes = [IsAdminUser]
    @extend_schema(
        request=VPSPlanSerializer,
        responses={
            201: VPSPlanSerializer,
            400: OpenApiTypes.OBJECT,
        },
    )
    def post(self,request):
        data = request.data
        serializer = VPSPlanSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class VPSPlanDetailView(APIView):
    permission_classes = [IsAuthenticated]
    @extend_schema(
        operation_id="vps_plans_retrieve",
        responses={
            200: VPSPlanSerializer,
            404: OpenApiTypes.OBJECT,
        },
    )
    def get(self, request, plan_id):
        query = get_vps_plan_by_id(
            plan_id,
            active_only=not _is_admin(request.user),
        )
        if not query:
            return Response({"detail": "VPS Plan not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = VPSPlanSerializer(query)
        return Response(serializer.data)


class VPSPlanUpdateView(APIView):
    permission_classes = [IsAdminUser]

    @extend_schema(
        request=VPSPlanSerializer,
        responses={
            200: VPSPlanSerializer,
            404: OpenApiTypes.OBJECT,
        },
    )
    def patch(self, request, plan_id):
        return self._update(request, plan_id, partial=True)

    @extend_schema(
        request=VPSPlanSerializer,
        responses={
            200: VPSPlanSerializer,
            404: OpenApiTypes.OBJECT,
        },
    )
    def put(self, request, plan_id):
        return self._update(request, plan_id, partial=False)

    def _update(self, request, plan_id, partial):
        plan = get_vps_plan_by_id(plan_id)
        if not plan:
            return Response(
                {"detail": "VPS Plan not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = VPSPlanSerializer(
            plan,
            data=request.data,
            partial=partial,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)




class DurationListView(APIView):
    permission_classes = [IsAuthenticated]
    @extend_schema(responses={200: DurationSerializer(many=True)})
    def get(self, request):
        durations = all_durations()
        serializer = DurationSerializer(durations, many=True)

        return Response(serializer.data,status=status.HTTP_200_OK)

class PurchaseVPSView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=VPSPlanSerializer,
        responses={
            201: VPSPlanSerializer,
            400: OpenApiTypes.OBJECT,
        },
    )
    def post(self, request):
        # Implement the logic to handle VPS purchase here
        data = request.data
        user = request.user
        serializer = VPSPlanSerializer(data=data)
        if serializer.is_valid():
            serializer.save(user=user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class VPSDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="vps_retrieve",
        responses={
            200: VPSSerializer,
            404: OpenApiTypes.OBJECT,
        },
    )
    def get(self, request, vps_id):
        vps = get_vps_by_id(vps_id, request.user)
        if not vps:
            return Response({"detail": "VPS not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = VPSSerializer(vps)
        return Response(serializer.data, status=status.HTTP_200_OK)


class TerminateVPSAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={
            202: OpenApiTypes.OBJECT,
            400: OpenApiTypes.OBJECT,
            404: OpenApiTypes.OBJECT,
        },
    )
    def post(self, request, vps_id):
        vps = request_vps_termination(user=request.user, vps_uuid=vps_id)
        serializer = VPSSerializer(vps)
        return Response(
            {
                "detail": "VPS termination request accepted.",
                "vps": serializer.data,
            },
            status=status.HTTP_202_ACCEPTED,
        )