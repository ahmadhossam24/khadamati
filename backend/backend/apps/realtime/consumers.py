"""Authenticated, receive-only updates socket with bounded heartbeat input."""
import asyncio
import json
import time
from types import SimpleNamespace
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth import get_user
from django.contrib.sessions.backends.db import SessionStore
from apps.support.services import staff, owner_role
from .events import STAFF_GROUP, user_group

@database_sync_to_async
def identity(session_key):
    if not session_key:
        return None
    # A new DB-backed session on every check avoids stale scope permissions,
    # expired sessions, previously authenticated users or cached session data.
    user = get_user(SimpleNamespace(session=SessionStore(session_key=session_key)))
    if not user.is_authenticated or not user.is_active:
        return None
    return (user.pk, owner_role(user), staff(user))

class UpdatesConsumer(AsyncWebsocketConsumer):
    subscribed = ()

    async def connect(self):
        self.subscribed = []
        self.session_key = self.scope["session"].session_key
        self.who = None
        self.last_ping = 0.0
        try:
            self.who = await identity(self.session_key)
            if self.who is None:
                await self.close(code=4401)
                return
            pk, _, is_staff = self.who
            groups = [user_group(pk)] + ([STAFF_GROUP] if is_staff else [])
            for group in groups:
                # Track before add: if timeout occurs after Redis wrote it,
                # disconnect still attempts to discard it.
                self.subscribed.append(group)
                await asyncio.wait_for(self.channel_layer.group_add(group, self.channel_name), timeout=2)
            await self.accept()
            await self.send(text_data='{"type":"ready"}')
        except Exception:
            await self.close(code=1013)

    async def verify(self):
        try:
            current = await identity(self.session_key)
        except Exception:
            await self.close(code=1013)
            return False
        if current is None or self.who is None or current[0] != self.who[0]:
            await self.close(code=4401)
            return False
        if current != self.who:
            # Role changes require a new handshake with fresh groups.
            await self.close(code=4403)
            return False
        return True

    async def receive(self, text_data=None, bytes_data=None):
        # There is no subscribe, send-message or mark-read WS command.
        if text_data is None or len(text_data) > 64:
            await self.close(code=4400)
            return
        try:
            data = json.loads(text_data)
        except (ValueError, TypeError):
            await self.close(code=4400)
            return
        if data != {"type": "ping"}:
            await self.close(code=4400)
            return
        now = time.monotonic()
        if now - self.last_ping < 2:
            await self.close(code=4408)
            return
        self.last_ping = now
        if await self.verify():
            await self.send(text_data='{"type":"pong"}')

    async def invalidate(self, event):
        if not await self.verify():
            return
        _, is_customer, is_staff = self.who
        topic, audience = event.get("topic"), event.get("audience")
        if topic == "notifications.changed" and audience == "user":
            pass
        elif topic == "support.changed" and ((audience == "customer" and is_customer) or (audience == "staff" and is_staff)):
            pass
        else:
            return
        # Never forward identifiers, messages, personal data or arbitrary payloads.
        await self.send(text_data=json.dumps({"type": topic}))

    async def disconnect(self, code):
        for group in self.subscribed:
            try:
                await asyncio.wait_for(self.channel_layer.group_discard(group, self.channel_name), timeout=1)
            except Exception:
                pass
        self.subscribed = []
