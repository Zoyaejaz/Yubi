"""Tamper-evident audit trail: every event is hash-chained (SHA-256) to its predecessor."""
import hashlib
import json
from models import AuditEvent

GENESIS = "0" * 64


def _digest(previous: str, event: AuditEvent) -> str:
    payload = json.dumps([event.day, event.client_id, event.event_type, event.message, event.order_id, event.reason_code], separators=(",", ":"))
    return hashlib.sha256((previous + payload).encode("utf-8")).hexdigest()


def build_chain(events: list[AuditEvent]) -> list[str]:
    hashes, previous = [], GENESIS
    for event in events:
        previous = _digest(previous, event)
        hashes.append(previous)
    return hashes


def verify_chain(events: list[AuditEvent], hashes: list[str]) -> tuple[bool, int | None]:
    """Return (ok, index_of_first_broken_link). Any edit, insertion, deletion or reorder breaks it."""
    if len(events) != len(hashes):
        return False, min(len(events), len(hashes))
    previous = GENESIS
    for i, (event, expected) in enumerate(zip(events, hashes)):
        previous = _digest(previous, event)
        if previous != expected:
            return False, i
    return True, None
