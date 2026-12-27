import uuid
from unittest.mock import patch
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.sessions.models import Session
from django.db import transaction
from django.test import TransactionTestCase
from apps.accounts.models import User
from apps.accounts.roles import assign_role
from apps.bookings.tests.test_assignments import fixtures, create, client
from apps.notifications.models import Notification
from apps.notifications.services import process_batch
from apps.realtime.events import support_changed, notifications_changed
from apps.support.models import Conversation, Message
from config.asgi import application

ROOT='/api/v1/'
ORIGIN=b'http://localhost:3000'
SUPPORT={'type':'support.changed'}
NOTICE={'type':'notifications.changed'}

class RealtimeTests(TransactionTestCase):
    def setUp(self):
        self.users,self.service=fixtures()
        self.owner,self.manager,self.tech,_,_,self.support=self.users
        self.other=User.objects.create_user('+12025550179')
        assign_role(self.other,'Customer')
        self.booking=create(self.service,self.owner)
        self.clients={u.pk:client(u) for u in (self.owner,self.manager,self.tech,self.support,self.other)}
        self.cookies={pk:c.cookies['sessionid'].value for pk,c in self.clients.items()}
        self.c=self.clients[self.owner.pk]
        self.s=self.clients[self.support.pk]
        self.m=self.clients[self.manager.pk]
        # Drain previous booking event before socket connections.
        process_batch()
        self.conv=self.c.post(ROOT+'support/conversations/start/',{'booking_id':self.booking.pk},format='json').json()['id']
        process_batch()
        self.base=ROOT+f'support/conversations/{self.conv}/'

    def comm(self,user=None,origin=ORIGIN):
        headers=[]
        if origin is not None: headers.append((b'origin',origin))
        if user is not None: headers.append((b'cookie',('sessionid='+self.cookies[user.pk]).encode()))
        return WebsocketCommunicator(application,'/ws/updates/',headers=headers)

    async def connected(self,user):
        comm=self.comm(user)
        accepted,_=await comm.connect(timeout=3)
        self.assertTrue(accepted)
        self.assertEqual(await comm.receive_json_from(),{'type':'ready'})
        return comm

    async def test_origin_and_authentication(self):
        for user,origin in [(None,ORIGIN),(self.owner,b'https://evil.example'),(self.owner,b'http://localhost:3001'),(self.owner,None)]:
            comm=self.comm(user,origin)
            try:
                accepted,_=await comm.connect(timeout=3)
                self.assertFalse(accepted)
            finally: await comm.disconnect()
        comm=await self.connected(self.owner)
        try:
            await comm.send_json_to({'type':'ping'})
            self.assertEqual(await comm.receive_json_from(),{'type':'pong'})
        finally: await comm.disconnect()

    async def test_customer_send_realtime_scoped_and_idempotent(self):
        owner=await self.connected(self.owner)
        manager=await self.connected(self.manager)
        support=await self.connected(self.support)
        other=await self.connected(self.other)
        tech=await self.connected(self.tech)
        try:
            data={'text':'Private test text','client_id':str(uuid.uuid4())}
            response=await database_sync_to_async(self.c.post)(self.base+'messages/',data,format='json')
            self.assertEqual(response.status_code,201)
            for comm in (owner,manager,support):
                self.assertEqual(await comm.receive_json_from(),SUPPORT)
            for comm in (other,tech):
                self.assertTrue(await comm.receive_nothing(timeout=.15))
            response=await database_sync_to_async(self.c.post)(self.base+'messages/',data,format='json')
            self.assertEqual(response.status_code,200)
            self.assertTrue(await owner.receive_nothing(timeout=.15))
            self.assertEqual(await Message.objects.filter(conversation_id=self.conv).acount(),1)
        finally:
            for comm in (owner,manager,support,other,tech): await comm.disconnect()

    async def test_staff_reply_read_status_assignment_and_multi_tab(self):
        owner=await self.connected(self.owner)
        tab=await self.connected(self.owner)
        support=await self.connected(self.support)
        try:
            for path,body in [('assignment/',{'agent_id':self.support.pk}),
                              ('status/',{'status':'pending'}),
                              ('messages/',{'text':'Reply','client_id':str(uuid.uuid4())})]:
                response=await database_sync_to_async(self.s.post)(self.base+path,body,format='json')
                self.assertIn(response.status_code,(200,201))
                for comm in (owner,tab,support): self.assertEqual(await comm.receive_json_from(),SUPPORT)
            response=await database_sync_to_async(self.c.post)(self.base+'read/',{'through_sequence':1},format='json')
            self.assertEqual(response.status_code,200)
            for comm in (owner,tab,support): self.assertEqual(await comm.receive_json_from(),SUPPORT)
            response=await database_sync_to_async(self.c.post)(self.base+'read/',{'through_sequence':1},format='json')
            self.assertEqual(response.status_code,200)
            self.assertTrue(await owner.receive_nothing(timeout=.15))
        finally:
            for comm in (owner,tab,support): await comm.disconnect()

    async def test_worker_notifications_read_and_recipient_isolation(self):
        owner=await self.connected(self.owner)
        second=await self.connected(self.owner)
        other=await self.connected(self.other)
        try:
            response=await database_sync_to_async(self.s.post)(self.base+'messages/',{'text':'Reply','client_id':str(uuid.uuid4())},format='json')
            self.assertEqual(response.status_code,201)
            for comm in (owner,second): self.assertEqual(await comm.receive_json_from(),SUPPORT)
            await database_sync_to_async(process_batch)()
            for comm in (owner,second): self.assertEqual(await comm.receive_json_from(),NOTICE)
            self.assertTrue(await other.receive_nothing(timeout=.15))
            response=await database_sync_to_async(self.c.post)(ROOT+'notifications/read-all/',{},format='json')
            self.assertEqual(response.status_code,200)
            for comm in (owner,second): self.assertEqual(await comm.receive_json_from(),NOTICE)
            self.assertTrue(await other.receive_nothing(timeout=.15))
            self.assertEqual(await Notification.objects.filter(recipient=self.owner,read_at__isnull=True).acount(),0)
        finally:
            for comm in (owner,second,other): await comm.disconnect()

    async def test_rollback_never_publishes(self):
        owner=await self.connected(self.owner)
        @database_sync_to_async
        def rollback():
            with transaction.atomic():
                support_changed(self.owner.pk)
                notifications_changed([self.owner.pk])
                transaction.set_rollback(True)
        try:
            await rollback()
            self.assertTrue(await owner.receive_nothing(timeout=.25))
        finally: await owner.disconnect()

    async def test_session_revocation_before_delivery(self):
        owner=await self.connected(self.owner)
        try:
            await Session.objects.filter(session_key=self.cookies[self.owner.pk]).adelete()
            await database_sync_to_async(notifications_changed)([self.owner.pk])
            frame=await owner.receive_output(timeout=2)
            self.assertEqual(frame['type'],'websocket.close')
            self.assertEqual(frame['code'],4401)
        finally: await owner.disconnect()

    async def test_role_revocation_and_no_subscribe_or_write(self):
        support=await self.connected(self.support)
        try:
            await database_sync_to_async(assign_role)(self.support,'Technician')
            await database_sync_to_async(support_changed)(self.owner.pk)
            frame=await support.receive_output(timeout=2)
            self.assertEqual(frame['type'],'websocket.close')
            self.assertEqual(frame['code'],4403)
        finally: await support.disconnect()
        comm=await self.connected(self.owner)
        try:
            await comm.send_json_to({'type':'subscribe','user_id':self.other.pk})
            frame=await comm.receive_output(timeout=2)
            self.assertEqual(frame['type'],'websocket.close')
            self.assertEqual(frame['code'],4400)
        finally: await comm.disconnect()

    def test_broker_failure_does_not_rollback_rest_or_worker(self):
        with patch('apps.realtime.events._bounded_send',side_effect=ConnectionError('broker down')):
            response=self.c.post(self.base+'messages/',{'text':'Stored without Redis','client_id':str(uuid.uuid4())},format='json')
            self.assertEqual(response.status_code,201)
            self.assertEqual(Message.objects.filter(conversation_id=self.conv).count(),1)
            self.assertEqual(process_batch()[1],0)
            self.assertTrue(Notification.objects.filter(recipient=self.support,event_source='support').exists())
            self.assertEqual(self.c.get(self.base+'messages/').json()['results'][-1]['text'],'Stored without Redis')
