"""Append-only audit logging service."""

from threading import Lock

from app.core.security import redact_secrets
from app.domain.models import AuditEvent

_MAX_AUDIT_EVENTS = 5000


class AuditLogger:
    """In-memory append-only audit store with secret redaction & bounded retention."""

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []
        self._lock = Lock()

    def log(
        self,
        *,
        user_id: str,
        event_type: str,
        entity_type: str,
        entity_id: str | None = None,
        severity: str = "info",
        payload: dict | None = None,
    ) -> AuditEvent:
        safe_payload = redact_secrets(payload or {})
        event = AuditEvent(
            user_id=user_id,
            event_type=event_type,
            severity=severity,  # type: ignore[arg-type]
            entity_type=entity_type,
            entity_id=entity_id,
            payload=safe_payload if isinstance(safe_payload, dict) else {},
        )
        with self._lock:
            self._events.append(event)
            if len(self._events) > _MAX_AUDIT_EVENTS:
                self._events = self._events[-_MAX_AUDIT_EVENTS:]
        return event

    def list_for_user(self, user_id: str, limit: int = 100) -> list[AuditEvent]:
        with self._lock:
            matched = [e for e in self._events if e.user_id == user_id]
        return list(reversed(matched[-limit:]))


audit_logger = AuditLogger()
