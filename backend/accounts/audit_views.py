"""Activity Logs and Audit Trail API.

GET /api/auth/audit-logs/ lists AuditLog entries for the Admin, newest first,
with search and filters. Read-only by construction: there is no create, update
or delete route, the model refuses edits and deletes (accounts/models.py), and
in PostgreSQL a trigger refuses them below the ORM too (migrations 0008, 0013).

Query parameters (all optional):
  q          text in the description, action, username, name or entity id
  user       user id
  role       actor's role at the time (admin, head, staff, bac, supplier)
  module     e.g. "Authentication", "Procurement Projects" (see audit.MODULES)
  action     exact action key, e.g. "project.published"
  status     success, failed or denied
  date_from  YYYY-MM-DD (inclusive, Philippine time)
  date_to    YYYY-MM-DD (inclusive, Philippine time)
  page, page_size (max 100)

GET /api/auth/audit-logs/filters/ returns the choices for the filter menus.
"""

from datetime import datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from procurement.permissions import IsAdminRole

from .audit import MODULES, module_for, status_for
from .models import AuditLog, User

ROLE_LABELS = dict(User.Role.choices)


class AuditLogSerializer(serializers.ModelSerializer):
    username = serializers.SerializerMethodField()
    user_name = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()
    role_label = serializers.SerializerMethodField()
    module = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = ["id", "created_at", "user_id", "username", "user_name", "role", "role_label",
                  "action", "module", "entity_type", "entity_id", "description", "status",
                  "ip_address"]

    def get_username(self, log):
        return log.user.username if log.user else "system"

    def get_user_name(self, log):
        return (log.user.full_name or log.user.username) if log.user else "System"

    def get_role(self, log):
        # Rows written before the role was recorded fall back to the current role.
        return log.user_role or (log.user.role if log.user else "")

    def get_role_label(self, log):
        role = self.get_role(log)
        return ROLE_LABELS.get(role, role.title() if role else "—")

    def get_module(self, log):
        return log.module or module_for(log.action)

    def get_status(self, log):
        # Rows from before the column existed carry the db_default "success";
        # re-derive so an old failed login still shows as failed.
        if log.status == "success":
            return status_for(log.action)
        return log.status


class AuditPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


def _day_start(value):
    try:
        day = datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return timezone.make_aware(datetime.combine(day, time.min))


class AuditLogListView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        params = request.query_params
        logs = AuditLog.objects.select_related("user").order_by("-created_at", "-id")

        q = (params.get("q") or "").strip()
        if q:
            logs = logs.filter(
                Q(description__icontains=q) | Q(action__icontains=q)
                | Q(user__username__icontains=q) | Q(user__full_name__icontains=q)
                | Q(entity_id__iexact=q) | Q(entity_type__icontains=q))
        if params.get("user"):
            logs = logs.filter(user_id=params["user"]) if params["user"].isdigit() else logs.none()
        if params.get("role"):
            role = params["role"]
            # Older rows have no recorded role: match them on the account's role.
            logs = logs.filter(Q(user_role=role) | Q(user_role="", user__role=role))
        if params.get("module"):
            module = params["module"]
            prefixes = [p for p, m in MODULES.items() if m == module]
            cond = Q(module=module)
            for prefix in prefixes:
                cond |= Q(module="", action__startswith=f"{prefix}.")
            logs = logs.filter(cond)
        if params.get("action"):
            logs = logs.filter(action=params["action"])
        if params.get("status") in ("success", "failed", "denied"):
            st = params["status"]
            failed = Q(action__endswith="_failed")
            denied = (Q(action__contains="denied") | Q(action__contains="_blocked")
                      | Q(action__contains="_refused") | Q(action__contains="mismatch")
                      | Q(action__contains="uncertain"))
            if st == "success":
                logs = logs.filter(status="success").exclude(failed).exclude(denied)
            elif st == "failed":
                logs = logs.filter(Q(status="failed") | (Q(status="success") & failed))
            else:
                logs = logs.filter(Q(status="denied") | (Q(status="success") & denied & ~failed))
        start = _day_start(params.get("date_from"))
        if start:
            logs = logs.filter(created_at__gte=start)
        end = _day_start(params.get("date_to"))
        if end:
            logs = logs.filter(created_at__lt=end + timedelta(days=1))

        paginator = AuditPagination()
        page = paginator.paginate_queryset(logs, request, view=self)
        return paginator.get_paginated_response(AuditLogSerializer(page, many=True).data)


class AuditLogFiltersView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        actions = sorted(AuditLog.objects.values_list("action", flat=True).distinct())
        modules = sorted(set(MODULES.values()) | {module_for(a) for a in actions})
        return Response({
            "roles": [{"value": v, "label": l} for v, l in User.Role.choices],
            "modules": modules,
            "actions": actions,
            "statuses": ["success", "failed", "denied"],
        })
