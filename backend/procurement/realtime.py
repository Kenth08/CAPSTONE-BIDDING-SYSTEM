"""Real-time notifications over Server-Sent Events (SSE).

GET /api/notifications/stream/ keeps one HTTP response open and pushes an
event the moment the signed-in user's notifications change (a new one arrives,
or one is marked read in another tab). The bell updates its list and unread
badge from that event, with no page reload and no user action.

How it fits the hosting:
* The app runs under gunicorn (WSGI), where an open stream holds a worker
  thread. So each stream is short-lived (NOTIFICATION_STREAM_SECONDS, 25 s by
  default) and the browser reconnects at once, the standard SSE pattern. That
  also keeps every response well under the hosts' request time limits.
* At most NOTIFICATION_STREAM_MAX_PER_PROCESS streams run at once in a process.
  Past that the endpoint answers 503 straight away and the browser falls back to
  polling, so streams can never take every thread from ordinary requests.
* Inside the stream the server checks the user's notifications every
  NOTIFICATION_STREAM_INTERVAL seconds with one small indexed query, and only
  sends something when the answer changed. Comment lines keep proxies from
  closing a quiet connection.

The browser reads the stream with fetch() (frontend/src/api.js,
apiNotificationStream) so the JWT travels in the Authorization header, never in
the URL where it would end up in server logs.
"""

import json
import threading
import time

from django.conf import settings
from django.db.models import Count, Max, Q
from django.http import StreamingHttpResponse
from rest_framework import renderers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Notification
from .serializers import NotificationSerializer


def _setting(name, default):
    return getattr(settings, name, default)


_lock = threading.Lock()
_active = 0


def _acquire_slot():
    global _active
    with _lock:
        if _active >= int(_setting("NOTIFICATION_STREAM_MAX_PER_PROCESS", 4)):
            return False
        _active += 1
        return True


def _release_slot():
    global _active
    with _lock:
        _active = max(0, _active - 1)


class EventStreamRenderer(renderers.BaseRenderer):
    """Lets DRF accept `Accept: text/event-stream`. Only error bodies (401, 403,
    503) are ever rendered through it; they go out as JSON."""

    media_type = "text/event-stream"
    format = "event-stream"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return json.dumps(data).encode("utf-8")


def _state(user_id):
    """(latest notification id, unread count) in one query."""
    row = Notification.objects.filter(user_id=user_id).aggregate(
        latest=Max("id"), unread=Count("id", filter=Q(is_read=False)))
    return row["latest"] or 0, row["unread"] or 0


def _event(name, payload):
    return f"event: {name}\ndata: {json.dumps(payload, default=str)}\n\n"


def stream_events(user_id, *, seconds, interval, heartbeat=10.0, sleep=time.sleep, clock=time.monotonic):
    """The SSE body for one user. A plain generator, so tests can drive it."""
    deadline = clock() + seconds
    # Tell the browser how soon to reconnect when this stream ends.
    yield "retry: 1500\n\n"
    latest, unread = _state(user_id)
    yield _event("hello", {"latest_id": latest, "unread": unread})
    last_sent = clock()
    while clock() < deadline:
        sleep(interval)
        new_latest, new_unread = _state(user_id)
        if (new_latest, new_unread) != (latest, unread):
            fresh = []
            if new_latest > latest:
                rows = Notification.objects.filter(user_id=user_id, id__gt=latest).order_by("-id")[:5]
                fresh = NotificationSerializer(rows, many=True).data
            latest, unread = new_latest, new_unread
            yield _event("notifications", {"latest_id": latest, "unread": unread, "new": fresh})
            last_sent = clock()
        elif clock() - last_sent >= heartbeat:
            yield ": keep-alive\n\n"
            last_sent = clock()
    yield _event("bye", {"reconnect": True})


class NotificationStreamView(APIView):
    """GET /api/notifications/stream/ — the caller's own notification events."""

    renderer_classes = [EventStreamRenderer, renderers.JSONRenderer]

    def get(self, request):
        if not _acquire_slot():
            return Response(
                {"detail": "Live updates are busy; polling instead.", "code": "stream_busy"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE)
        released = threading.Event()

        def release():
            if not released.is_set():
                released.set()
                _release_slot()

        def body():
            try:
                yield from stream_events(
                    request.user.pk,
                    seconds=float(_setting("NOTIFICATION_STREAM_SECONDS", 25)),
                    interval=float(_setting("NOTIFICATION_STREAM_INTERVAL", 2)),
                )
            finally:
                release()

        response = StreamingHttpResponse(body(), content_type="text/event-stream")
        response["Cache-Control"] = "no-cache, no-transform"
        response["X-Accel-Buffering"] = "no"   # nginx-style proxies: don't buffer
        # Also released when the server closes a response it never iterated.
        response._resource_closers.append(release)
        return response
