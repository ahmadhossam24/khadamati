import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.test import TestCase, TransactionTestCase
from django.db import close_old_connections, transaction, IntegrityError
from apps.accounts.models import User
from apps.accounts.roles import assign_role
from apps.bookings.tests.test_assignments import fixtures, create, client
from apps.notifications.models import Notification
from apps.notifications.services import process_batch,target_links
from apps.support.models import Conversation, Message, SupportEvent

ROOT='/api/v1/support/'
def post(c,url,data=None):
    return c.post(ROOT+url,data or {},format='json')

class SupportTests(TestCase):
    def setUp(self):
        self.users,self.service=fixtures()
        self.owner,self.manager,self.tech,_,_,self.support=self.users
        self.other=User.objects.create_user('+12025550177');assign_role(self.other,'Customer')
        self.agent=User.objects.create_user('+12025550178');assign_role(self.agent,'Support')
        self.booking=create(self.service,self.owner)
        self.c=client(self.owner);self.s=client(self.support);self.m=client(self.manager)
    def start(self,booking=None):
        r=post(self.c,'conversations/start/',{'booking_id':booking.pk} if booking else {})
        self.assertIn(r.status_code,(200,201),r.content)
        return 'conversations/'+str(r.json()['id'])+'/'
    def send(self,c,url,text='Hello',key=None,expected=201):
        r=post(c,url+'messages/',{'text':text,'client_id':str(key or uuid.uuid4())})
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def test_one_active_link_multiple_and_new_after_close(self):
        u=self.start(self.booking)
        self.assertEqual(self.start(create(self.service,self.owner)),u)
        self.assertEqual(self.start(self.booking),u)
        d=self.c.get(ROOT+u).json()
        self.assertEqual(len(d['bookings']),2)
        self.assertEqual(Conversation.objects.count(),1)
        self.assertEqual(post(self.s,u+'status/',{'status':'pending'}).status_code,200)
        self.assertEqual(self.start(),u)
        self.assertEqual(post(self.s,u+'status/',{'status':'closed'}).status_code,200)
        self.assertNotEqual(self.start(),u)
        self.assertEqual(self.c.get(ROOT+'conversations/').json()['count'],2)
        self.send(self.c,u,expected=409)
        self.assertEqual(post(self.s,u+'status/',{'status':'open'}).status_code,409)
    def test_owner_and_role_boundaries(self):
        for user in (None,self.tech,self.support,self.manager):
            self.assertEqual(post(client(user),'conversations/start/').status_code,403)
        u=self.start(self.booking)
        for endpoint in ('','messages/',f'bookings/{self.booking.pk}/'):
            self.assertEqual(client(self.other).get(ROOT+u+endpoint).status_code,404)
            self.assertEqual(client(self.tech).get(ROOT+u+endpoint).status_code,403)
        self.assertEqual(post(self.c,u+'status/',{'status':'closed'}).status_code,403)
        self.assertEqual(post(self.c,u+'assignment/',{'agent_id':self.support.pk}).status_code,403)
        other=create(self.service,self.other); guest=create(self.service)
        for b in (other,guest):
            self.assertEqual(post(self.c,'conversations/start/',{'booking_id':b.pk}).status_code,404)
            self.assertEqual(post(self.c,u+'bookings/',{'booking_id':b.pk}).status_code,404)
            self.assertEqual(self.s.get(ROOT+u+f'bookings/{b.pk}/').status_code,404)
        self.assertEqual(self.s.get(ROOT+u+f'bookings/{self.booking.pk}/').status_code,200)
        self.assertEqual(self.s.get('/api/v1/staff/bookings/'+str(self.booking.pk)+'/').status_code,403)
    def test_messages_retry_read_and_pending(self):
        u=self.start();key=uuid.uuid4()
        self.send(self.c,u,'Hello',key)
        self.send(self.c,u,'Hello',key,200)
        self.send(self.c,u,'Different',key,409)
        self.send(self.c,u,' ',expected=400)
        self.send(self.c,u,'x'*4001,expected=400)
        self.assertEqual(self.s.get(ROOT+u).json()['unread_count'],1)
        self.assertEqual(post(self.s,u+'read/',{'through_sequence':2}).status_code,400)
        self.assertEqual(post(self.s,u+'read/',{'through_sequence':1}).json()['read_through'],1)
        self.assertEqual(post(self.s,u+'read/',{'through_sequence':0}).json()['read_through'],1)
        self.assertEqual(self.s.get(ROOT+u).json()['unread_count'],0)
        self.assertEqual(client(self.agent).get(ROOT+u).json()['unread_count'],1)
        self.assertTrue(self.c.get(ROOT+u+'messages/').json()['results'][0]['seen'])
        self.send(self.s,u,'Reply')
        self.assertEqual(self.c.get(ROOT+u).json()['unread_count'],1)
        self.assertEqual(post(self.s,u+'status/',{'status':'pending'}).status_code,200)
        self.send(self.c,u,'Follow up')
        self.assertEqual(self.c.get(ROOT+u).json()['status'],'open')
        self.assertEqual(self.c.get(ROOT+u+'messages/?limit=2').json()['has_more'],True)
        self.assertEqual([m['sequence'] for m in self.c.get(ROOT+u+'messages/?before=2').json()['results']],[1])
        self.assertEqual([m['sequence'] for m in self.c.get(ROOT+u+'messages/?after=1').json()['results']],[2,3])
        self.assertEqual(self.c.get(ROOT+u+'messages/?before=2&after=1').status_code,400)
    def test_assign_and_filter(self):
        u=self.start(self.booking)
        self.assertEqual(post(self.s,u+'assignment/',{'agent_id':self.agent.pk}).status_code,403)
        self.assertEqual(post(self.s,u+'assignment/',{'agent_id':self.support.pk}).status_code,200)
        self.assertEqual(post(client(self.agent),u+'assignment/',{'agent_id':self.agent.pk}).status_code,409)
        self.assertEqual(post(self.m,u+'assignment/',{'agent_id':self.tech.pk}).status_code,400)
        self.assertEqual(post(self.m,u+'assignment/',{'agent_id':self.agent.pk}).status_code,200)
        self.assertEqual(self.s.get(ROOT+'conversations/?assignment=mine').json()['count'],0)
        self.assertEqual(client(self.agent).get(ROOT+'conversations/?assignment=mine').json()['count'],1)
        self.send(self.c,u)
        self.assertEqual(self.m.get(ROOT+'conversations/?search='+self.booking.reference).json()['results'][0]['unread_count'],1)
        self.assertEqual(post(self.s,u+'assignment/',{'agent_id':None}).status_code,403)
        self.assertEqual(post(self.m,u+'assignment/',{'agent_id':None}).status_code,200)
        self.assertEqual(self.s.get(ROOT+'conversations/?assignment=unassigned').json()['count'],1)
    def test_notification_delivery_and_private_links(self):
        u=self.start();self.send(self.c,u);self.send(self.s,u,'Reply')
        processed,failed=process_batch();self.assertEqual(failed,0)
        self.assertEqual(process_batch(),(0,0))
        rows=Notification.objects.filter(event_source='support')
        self.assertEqual(rows.filter(recipient=self.owner).count(),1)
        self.assertEqual(rows.filter(recipient=self.support).count(),2)
        self.assertEqual(rows.filter(recipient=self.manager).count(),2)
        self.assertFalse(rows.filter(recipient=self.tech).exists())
        row=rows.get(recipient=self.owner)
        self.assertEqual(target_links(self.owner,[row])[row.pk],'/support/'+u)
        self.assertIsNone(target_links(self.other,[row])[row.pk])
        self.assertNotIn('Reply',row.message)
    def test_csrf_strict_fields_and_database_constraint(self):
        u=self.start()
        self.c.credentials()
        self.assertEqual(post(self.c,u+'messages/',{'text':'x','client_id':str(uuid.uuid4())}).status_code,403)
        self.assertEqual(post(client(self.owner),u+'messages/',{'text':'x','client_id':str(uuid.uuid4()),'sender_id':self.support.pk}).status_code,400)
        with self.assertRaises(IntegrityError),transaction.atomic(): Conversation.objects.create(customer=self.owner)

class SupportConcurrencyTests(TransactionTestCase):
    def test_concurrent_starts_and_sends(self):
        users,service=fixtures();owner=users[0]
        barrier=Barrier(2)
        def start():
            close_old_connections()
            try:
                c=client(User.objects.get(pk=owner.pk));barrier.wait(timeout=10)
                r=post(c,'conversations/start/')
                return r.status_code,r.json()['id']
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool: a,b=list(pool.map(lambda _:start(),range(2)))
        self.assertEqual({a[0],b[0]},{200,201});self.assertEqual(a[1],b[1])
        u=f'conversations/{a[1]}/';barrier=Barrier(2)
        def send():
            close_old_connections()
            try:
                c=client(User.objects.get(pk=owner.pk));barrier.wait(timeout=10)
                r=post(c,u+'messages/',{'text':'Hi','client_id':str(uuid.uuid4())})
                return r.status_code,r.json()['sequence']
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool: a,b=list(pool.map(lambda _:send(),range(2)))
        self.assertEqual({a,b},{(201,1),(201,2)})
