"""JSON endpoints for the chat widget (no models, no migrations)."""
import json

from django.http import HttpResponse
from django.views.decorators.http import require_GET, require_POST

from . import services


def _json(payload, status=200):
    return HttpResponse(
        json.dumps(payload, ensure_ascii=False), content_type="application/json", status=status
    )


@require_GET
def start_view(request):
    """Greeting shown when the widget opens."""
    answer = services.handle_greeting(request.user)
    return _json({"ok": True, **answer})


@require_POST
def message_view(request):
    """One user message -> one assistant answer (live DB lookups)."""
    # Every visitor gets their own session so rate buckets never collide.
    session_key = request.session.session_key
    if not session_key:
        request.session.create()
        session_key = request.session.session_key
    try:
        body = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _json({"ok": False, "reply": "Malformed request."}, 400)

    message = str(body.get("message", "")).strip()[:500]
    if not message:
        return _json({"ok": False, "reply": "Say something and I'll answer!"}, 400)

    if services.rate_limited(session_key):
        return _json(
            {"ok": False, "reply": "You're messaging very fast — give me a few seconds and try again."},
            status=429,
        )

    answer = services.respond(request.user, message, session=request.session)
    return _json({"ok": True, **answer})
