"""Ephemeral invalidations only. PostgreSQL is the source of truth."""
import asyncio
import logging
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

logger = logging.getLogger(__name__)
STAFF_GROUP = "fixpro.support.staff"

def user_group(user_id):
    return f"fixpro.user.{int(user_id)}"

async def _send(updates):
    layer = get_channel_layer()
    if layer is None:
        return
    # Limit concurrency for advertisement fan-out. An unavailable broker must
    # not indefinitely delay the response or the durable notification worker.
    for start in range(0, len(updates), 50):
        await asyncio.gather(*(
            layer.group_send(group, {"type": "invalidate", "topic": topic, "audience": audience})
            for group, topic, audience in updates[start:start+50]
        ))

async def _bounded_send(updates):
    await asyncio.wait_for(_send(updates), timeout=2)

def _publish(updates):
    try:
        async_to_sync(_bounded_send)(updates)
    except Exception as exc:
        # No payloads, user identifiers or customer data in logs.
        logger.warning("Realtime delivery unavailable (%s); REST reconciliation remains active.", type(exc).__name__)

def after_commit(updates):
    updates = tuple(updates)
    if updates:
        transaction.on_commit(lambda: _publish(updates), robust=True)

def support_changed(customer_id):
    after_commit([
        (user_group(customer_id), "support.changed", "customer"),
        (STAFF_GROUP, "support.changed", "staff"),
    ])

def notifications_changed(recipient_ids):
    after_commit((user_group(pk), "notifications.changed", "user") for pk in sorted(set(recipient_ids)))
