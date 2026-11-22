from apps.vps.models import Plan, Duration, VPS
#

def all_vps_plans(active_only=False):
    plans = Plan.objects.all()
    if active_only:
        plans = plans.filter(is_active=True)
    return plans

def get_vps_plan_by_id(plan_id, active_only=False):
    plans = Plan.objects.filter(uuid=plan_id)
    if active_only:
        plans = plans.filter(is_active=True)
    return plans.first()


def all_durations():

    return Duration.objects.all()

def get_duration_by_id(duration_id):

    return Duration.objects.filter(id=duration_id).first()

def user_vps_list(user):
    return VPS.objects.filter(user=user)

def get_vps_by_id(vps_id, user):
    return VPS.objects.filter(uuid=vps_id, user=user).first()
